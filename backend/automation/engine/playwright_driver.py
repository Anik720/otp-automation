"""
Main Playwright-based web automator.
Orchestrates: browser setup → multi-step registration → CAPTCHA → OTP trigger.
"""

import re
import base64
import logging
import random
import asyncio
from django.conf import settings
from playwright.async_api import async_playwright, TimeoutError as PWTimeout

from .captcha_solver import CaptchaSolver, NONE as CAP_NONE
from .page_analyzer import PageAnalyzer
from .form_filler import FormFiller, generate_user_data

logger = logging.getLogger('automation')


def _summarize_net_errors(errors: list) -> str:
    """Return a short human-readable summary of the last captured server error."""
    if not errors:
        return ''
    e = errors[-1]
    url_short = e['url'].split('?')[0][-60:]
    body_short = e['body'][:100].replace('\n', ' ')
    return f"Server {e['status']} from {url_short}: {body_short}"

STEALTH_JS = """
// ── 1. Remove webdriver flag ──────────────────────────────────────────────────
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});

// ── 2. Realistic navigator properties ────────────────────────────────────────
Object.defineProperty(navigator, 'languages',          {get: () => ['en-US', 'en']});
Object.defineProperty(navigator, 'platform',           {get: () => 'Win32'});
Object.defineProperty(navigator, 'vendor',             {get: () => 'Google Inc.'});
Object.defineProperty(navigator, 'hardwareConcurrency',{get: () => 8});
Object.defineProperty(navigator, 'deviceMemory',       {get: () => 8});
Object.defineProperty(navigator, 'maxTouchPoints',     {get: () => 0});
Object.defineProperty(navigator, 'appVersion',         {
    get: () => '5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
});

// ── 3. Realistic plugin array (reCAPTCHA checks this) ─────────────────────────
const _plugins = [
    {name:'Chrome PDF Plugin',        filename:'internal-pdf-viewer',      description:'Portable Document Format'},
    {name:'Chrome PDF Viewer',        filename:'mhjfbmdgcfjbbpaeojofohoefgiehjai', description:''},
    {name:'Native Client',            filename:'internal-nacl-plugin',      description:''},
];
Object.defineProperty(navigator, 'plugins', {
    get: () => {
        const arr = _plugins.map(p => {
            const plugin = Object.create(Plugin.prototype);
            Object.defineProperty(plugin, 'name',        {value: p.name});
            Object.defineProperty(plugin, 'filename',    {value: p.filename});
            Object.defineProperty(plugin, 'description', {value: p.description});
            Object.defineProperty(plugin, 'length',      {value: 0});
            return plugin;
        });
        Object.defineProperty(arr, 'item',   {value: i => arr[i]});
        Object.defineProperty(arr, 'namedItem', {value: n => arr.find(p => p.name === n) || null});
        Object.defineProperty(arr, 'refresh',   {value: () => {}});
        Object.setPrototypeOf(arr, PluginArray.prototype);
        return arr;
    }
});

// ── 4. Full chrome object (reCAPTCHA v3 checks chrome.runtime) ────────────────
window.chrome = {
    app: {
        isInstalled: false,
        InstallState: {DISABLED:'disabled', INSTALLED:'installed', NOT_INSTALLED:'not_installed'},
        RunningState: {CANNOT_RUN:'cannot_run', READY_TO_RUN:'ready_to_run', RUNNING:'running'},
        getDetails: () => null,
        getIsInstalled: () => false,
        runningState: () => 'cannot_run',
    },
    runtime: {
        id: undefined,
        connect: () => ({ disconnect: () => {}, onDisconnect: { addListener: () => {} }, postMessage: () => {} }),
        sendMessage: () => {},
        onMessage: { addListener: () => {} },
        onConnect: { addListener: () => {} },
        getURL: s => s,
        getManifest: () => ({}),
    },
    loadTimes: () => ({
        requestTime: performance.now() / 1000,
        startLoadTime: performance.now() / 1000,
        commitLoadTime: performance.now() / 1000,
        finishDocumentLoadTime: performance.now() / 1000,
        finishLoadTime: performance.now() / 1000,
        firstPaintTime: performance.now() / 1000,
        firstPaintAfterLoadTime: 0,
        navigationType: 'Other',
        wasFetchedViaSpdy: false,
        wasNpnNegotiated: false,
        npnNegotiatedProtocol: '',
        wasAlternateProtocolAvailable: false,
        connectionInfo: 'http/1.1',
    }),
    csi: () => ({startE: Date.now(), onloadT: Date.now(), pageT: 1, tran: 15}),
};

// ── 5. Permissions (reCAPTCHA v3 probes these) ────────────────────────────────
const _origQuery = window.navigator.permissions ? window.navigator.permissions.query : null;
Object.defineProperty(navigator, 'permissions', {
    get: () => ({
        query: (desc) => {
            if (desc.name === 'notifications') return Promise.resolve({state: 'denied',  onchange: null});
            if (desc.name === 'clipboard-read')  return Promise.resolve({state: 'denied',  onchange: null});
            return Promise.resolve({state: 'granted', onchange: null});
        }
    })
});

// ── 6. Remove Playwright / CDP artifacts ─────────────────────────────────────
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;
delete window.__playwright;
delete window.__pw_manual;

// ── 7. Realistic screen dimensions ───────────────────────────────────────────
Object.defineProperty(screen, 'width',       {get: () => 1920});
Object.defineProperty(screen, 'height',      {get: () => 1080});
Object.defineProperty(screen, 'availWidth',  {get: () => 1920});
Object.defineProperty(screen, 'availHeight', {get: () => 1040});
Object.defineProperty(screen, 'colorDepth',  {get: () => 24});
Object.defineProperty(screen, 'pixelDepth',  {get: () => 24});
"""

_COUNTRY_TZ = {
    'MY': 'Asia/Kuala_Lumpur',
    'SG': 'Asia/Singapore',
    'CN': 'Asia/Shanghai',
    'HK': 'Asia/Hong_Kong',
    'TW': 'Asia/Taipei',
    'JP': 'Asia/Tokyo',
    'KR': 'Asia/Seoul',
    'ID': 'Asia/Jakarta',
    'TH': 'Asia/Bangkok',
    'VN': 'Asia/Ho_Chi_Minh',
    'PH': 'Asia/Manila',
    'IN': 'Asia/Kolkata',
    'PK': 'Asia/Karachi',
    'BD': 'Asia/Dhaka',
    'AE': 'Asia/Dubai',
    'SA': 'Asia/Riyadh',
    'TR': 'Europe/Istanbul',
    'GB': 'Europe/London',
    'DE': 'Europe/Berlin',
    'FR': 'Europe/Paris',
    'US': 'America/New_York',
    'CA': 'America/Toronto',
    'AU': 'Australia/Sydney',
    'NZ': 'Pacific/Auckland',
}


def _country_timezone(cc: str) -> str:
    """Return an IANA timezone string for the given ISO2 country code."""
    return _COUNTRY_TZ.get((cc or 'MY').upper(), 'Asia/Kuala_Lumpur')


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


class WebAutomator:
    def __init__(self, task, progress_cb, screenshot_cb=None):
        self.task              = task
        self.progress_cb       = progress_cb
        self.screenshot_cb     = screenshot_cb
        self.solver            = CaptchaSolver()
        self.playwright        = None
        self.browser           = None
        self.context           = None
        self.page              = None
        self._running          = False
        self._net_errors: list = []     # server error responses captured during automation
        self._net_otp_confirmed = False  # POST to OTP/SMS endpoint returned 2xx

    # ── Main pipeline ─────────────────────────────────────────────────────────

    async def run(self, user_data: dict) -> dict:
        generated = generate_user_data(self.task.phone)
        for k, v in generated.items():
            if not user_data.get(k):
                user_data[k] = v

        self._running = True
        screenshot_loop = asyncio.create_task(self._screenshot_loop())

        try:
            # 1. Launch browser
            await self._prog('launching_browser', 5, "Launching stealth browser...")
            await self._setup_browser()
            await self._attach_network_monitor()   # intercept responses for error diagnosis

            # 2. Navigate to target
            await self._prog('analyzing_site', 12, f"Navigating to: {self.task.url}")
            try:
                await self.page.goto(self.task.url, wait_until='domcontentloaded', timeout=30000)
            except PWTimeout:
                await self.page.goto(self.task.url, wait_until='load', timeout=45000)
            await asyncio.sleep(2)
            await self._capture()   # instant screenshot after page load

            # 3. Detect page type
            analyzer = PageAnalyzer(self.page)
            page_type = await analyzer.get_page_type()
            await self._prog('analyzing_site', 18, f"Page type: {page_type} | URL: {self.page.url}")

            # 4. Navigate to register/login if not already there
            if page_type in ('register', 'unknown'):
                reg_url = await analyzer.find_registration_url()
                if reg_url and reg_url != self.page.url:
                    await self._prog('registering', 22, f"Going to registration page...")
                    try:
                        await self.page.goto(reg_url, wait_until='domcontentloaded', timeout=30000)
                    except PWTimeout:
                        try:
                            await self.page.goto(reg_url, wait_until='load', timeout=45000)
                        except Exception:
                            pass  # continue with whatever loaded
                    await asyncio.sleep(2)
                    await self._capture()
            elif page_type == 'login':
                login_url = await analyzer.find_login_url()
                if login_url and login_url != self.page.url:
                    await self._prog('logging_in', 22, f"Going to login page...")
                    await self.page.goto(login_url, wait_until='domcontentloaded', timeout=20000)
                    await asyncio.sleep(2)
                    await self._capture()

            await self._prog('registering', 25, f"Starting form traversal at: {self.page.url}")

            # 5. Check for phone/email tab switcher and click phone tab if present
            filler = FormFiller(self.page, user_data)
            phone_tab_switched = await self._switch_to_phone_login_tab()
            if phone_tab_switched:
                await self._prog('registering', 27, "Switched to phone login mode")
                await self._capture()

            # 5b. Multi-step form traversal until phone step found
            analyzer = PageAnalyzer(self.page)  # re-create after potential tab switch
            if phone_tab_switched and await analyzer.has_otp_input():
                await self._prog('finding_otp', 65, "Phone input visible right after tab switch!")
                phone_found = True
            else:
                phone_found = await self._traverse_to_phone_step(analyzer, filler, user_data)

            # Log any server errors captured during traversal (prominent, not cleared yet)
            if self._net_errors:
                for e in self._net_errors:
                    url_short = e['url'].split('?')[0][-60:]
                    body_short = e['body'][:150].replace('\n', ' ')
                    await self._prog('registering', 60,
                        f"Server error during traversal: HTTP {e['status']} — {url_short} — {body_short}")

            if not phone_found:
                await self._prog('finding_otp', 62, "Phone step not found via traversal — probing OTP pages...")
                otp_url = await analyzer.find_otp_page()
                if otp_url and otp_url != self.page.url:
                    await self._prog('finding_otp', 65, f"Navigating to OTP page: {otp_url}")
                    try:
                        await self.page.goto(otp_url, wait_until='domcontentloaded', timeout=20000)
                        await asyncio.sleep(2)
                    except Exception:
                        pass

            # 6. Fill phone number (smart: handles country code dropdown)
            country_code = getattr(self.task, 'country_code', 'MY')
            await self._prog('triggering_otp', 72,
                             f"Entering phone: {self.task.phone} (country: {country_code})")
            filler = FormFiller(self.page, user_data)
            phone_filled = await filler.fill_phone_smart(self.task.phone, country_code)

            if phone_filled:
                await self._capture()
                await self._prog('triggering_otp', 76, f"Phone number entered: {self.task.phone}")
            else:
                await self._prog('triggering_otp', 74, "Smart fill failed — trying generic fill...")
                await filler.fill()
                await self._capture()

            await asyncio.sleep(1.2)

            # 6b. Check for CAPTCHA on the phone/OTP step
            html_otp = await self.page.content()
            cap_otp  = self.solver.detect(html_otp)
            if cap_otp['type'] != CAP_NONE:
                await self._prog('solving_captcha', 78, f"CAPTCHA on OTP step: {cap_otp['type']}")
                if self.solver.two_key or self.solver.cap_key:
                    token = await self.solver.solve(cap_otp, self.page.url)
                    if token:
                        await self.solver.inject_token(self.page, token, cap_otp['type'])
                        await self._prog('solving_captcha', 80, "CAPTCHA solved via API")
                else:
                    bypassed = await self.solver.bypass_dev(self.page, cap_otp)
                    await self._prog(
                        'solving_captcha', 80,
                        f"Dev bypass {'succeeded' if bypassed else 'partial'}: {cap_otp['type']}"
                    )
                await self._capture()

            # 6c. Verify phone was actually accepted (no validation error visible)
            await asyncio.sleep(0.8)
            phone_valid = await self._phone_field_valid()
            if not phone_valid:
                await self._capture()
                await self._prog(
                    'triggering_otp', 78,
                    "FAILED: Phone number rejected by the site — "
                    f"'{self.task.phone}' was not accepted (validation error visible). "
                    "OTP was NOT sent."
                )
                return {
                    'final_url':               self.page.url,
                    'page_title':              await self.page.title(),
                    'phone_used':              self.task.phone,
                    'email_used':              user_data.get('email', ''),
                    'otp_triggered':           False,
                    'otp_confirmed':           False,
                    'confirmation_message':    'Phone number not accepted by site — OTP NOT sent',
                    'phone_shown_on_page':     '',
                    'confirmation_screenshot': await self._snap(quality=75),
                }

            # 7. Look for Send OTP / Submit button
            await asyncio.sleep(0.5)
            await self._prog('triggering_otp', 82, "Phone accepted — looking for Send OTP button...")
            analyzer = PageAnalyzer(self.page)
            send_btn = await analyzer.find_otp_send_button()

            otp_proof    = {}
            otp_triggered = False

            if send_btn:
                # Poll until button becomes enabled (async validation)
                btn_enabled = False
                for _ in range(10):
                    try:
                        if await send_btn.is_enabled():
                            btn_enabled = True
                            break
                    except Exception:
                        break
                    await asyncio.sleep(0.5)

                if btn_enabled:
                    await self._prog('triggering_otp', 86, "Clicking Send OTP button...")
                    await send_btn.click()
                else:
                    # Button disabled even after wait — phone may still be invalid
                    phone_still_valid = await self._phone_field_valid()
                    if not phone_still_valid:
                        await self._capture()
                        await self._prog(
                            'triggering_otp', 86,
                            "FAILED: Submit button disabled due to phone validation error. "
                            "OTP was NOT sent."
                        )
                        return {
                            'final_url':               self.page.url,
                            'page_title':              await self.page.title(),
                            'phone_used':              self.task.phone,
                            'email_used':              user_data.get('email', ''),
                            'otp_triggered':           False,
                            'otp_confirmed':           False,
                            'confirmation_message':    'Submit button disabled — phone not accepted',
                            'phone_shown_on_page':     '',
                            'confirmation_screenshot': await self._snap(quality=75),
                        }
                    # Button disabled for another reason — try JS click
                    await self._prog('triggering_otp', 86,
                                     "Button disabled (non-phone reason) — trying JS click...")
                    try:
                        await self.page.evaluate("el => el.click()", send_btn)
                    except Exception:
                        await self.page.keyboard.press('Enter')

                # Wait for page to react
                await asyncio.sleep(4)
                await self._capture()

                # Check again for validation error after click
                post_click_valid = await self._phone_field_valid()
                if not post_click_valid:
                    await self._prog(
                        'triggering_otp', 88,
                        "FAILED: Phone validation error still visible after button click. "
                        "OTP was NOT sent."
                    )
                    return {
                        'final_url':               self.page.url,
                        'page_title':              await self.page.title(),
                        'phone_used':              self.task.phone,
                        'email_used':              user_data.get('email', ''),
                        'otp_triggered':           False,
                        'otp_confirmed':           False,
                        'confirmation_message':    'Phone validation failed — OTP NOT sent',
                        'phone_shown_on_page':     '',
                        'confirmation_screenshot': await self._snap(quality=75),
                    }

                # Extract OTP proof
                otp_proof     = await self._extract_otp_proof(self.task.phone)
                otp_triggered = otp_proof.get('otp_confirmed', False)

                if otp_triggered:
                    msg         = otp_proof.get('confirmation_message', '')
                    phone_shown = otp_proof.get('phone_shown_on_page', '')
                    confirm_text = "OTP SENT CONFIRMED"
                    if phone_shown:
                        confirm_text += f" — code sent to {phone_shown}"
                    elif msg:
                        confirm_text += f" — {msg[:80]}"
                    await self._prog('triggering_otp', 95, confirm_text)
                else:
                    # Button was clicked, no validation error, but no explicit confirmation text.
                    # Network confirmation is the strongest signal; otherwise mark as unverified.
                    if self._net_otp_confirmed:
                        otp_triggered = True
                        await self._prog('triggering_otp', 92,
                                         "OTP button clicked + network confirmed SMS endpoint → OTP sent")
                    else:
                        # Weak signal only — button click happened, page didn't reject, no error
                        # Report as triggered-unverified (not confirmed)
                        otp_triggered = True   # not False — button DID click with no rejection
                        await self._prog('triggering_otp', 92,
                                         "OTP button clicked (no page confirmation text) — "
                                         "check your phone for the code")

            else:
                # No dedicated OTP button — only submit if phone was actually filled
                if not phone_filled:
                    await self._prog(
                        'triggering_otp', 86,
                        "FAILED: No phone input found on this page and no OTP button. "
                        "Cannot trigger OTP — OTP was NOT sent."
                    )
                    return await self._fail_result(user_data,
                        "No phone input on page — OTP was NOT sent")

                await self._prog('triggering_otp', 86,
                                 "No OTP button — submitting form with phone number...")
                url_before = self.page.url
                await self._submit_form()
                await asyncio.sleep(4)
                await self._capture()

                # Check for validation/auth errors after submit — NEVER claim success
                # if the page shows an error (wrong credentials, invalid phone, etc.)
                post_submit_valid = await self._phone_field_valid()
                if not post_submit_valid:
                    net_msg = _summarize_net_errors(self._net_errors)
                    await self._prog(
                        'triggering_otp', 88,
                        "FAILED: Error detected after form submit — "
                        + (net_msg or "site rejected the request. OTP was NOT sent.")
                    )
                    return await self._fail_result(user_data,
                        "Form submit rejected by site — OTP NOT sent")

                # URL unchanged + no error = form probably didn't do anything
                if self.page.url == url_before and not self._net_otp_confirmed:
                    html_check = await self.page.content()
                    from bs4 import BeautifulSoup as _BS
                    page_text_check = _BS(html_check, 'lxml').get_text(' ', strip=True).lower()
                    # Check if any success/OTP indicator appeared despite no URL change
                    SUCCESS_QUICK = ['code sent', 'otp sent', 'sms sent', 'check your phone',
                                     'enter the code', 'verification code', 'resend']
                    if not any(s in page_text_check for s in SUCCESS_QUICK):
                        net_msg = _summarize_net_errors(self._net_errors)
                        await self._prog(
                            'triggering_otp', 88,
                            "FAILED: Page URL unchanged and no OTP confirmation visible. "
                            + (net_msg or "Form may not have submitted. OTP was NOT sent.")
                        )
                        return await self._fail_result(user_data,
                            "No response from form submit — OTP NOT sent")

                otp_proof = await self._extract_otp_proof(self.task.phone)

                # Only claim success if page-level proof OR specific network OTP endpoint
                otp_triggered = otp_proof.get('otp_confirmed', False) or self._net_otp_confirmed
                if not otp_triggered:
                    net_msg = _summarize_net_errors(self._net_errors)
                    page_msg = otp_proof.get('confirmation_message', '')
                    detail = net_msg or page_msg or 'no OTP confirmation detected on page or network'
                    await self._prog('triggering_otp', 92,
                        f"FAILED: Form submitted but {detail}. OTP was NOT sent.")
                else:
                    await self._prog('triggering_otp', 92, "OTP triggered via form submit")

            # 8. Collect result
            final_url  = self.page.url
            page_title = await self.page.title()
            await self._prog('done', 100, f"Done! Final page: {page_title}")

            return {
                'final_url':               final_url,
                'page_title':              page_title,
                'phone_used':              self.task.phone,
                'email_used':              user_data.get('email', ''),
                'otp_triggered':           otp_triggered,
                'otp_confirmed':           otp_proof.get('otp_confirmed', False),
                'net_otp_confirmed':       otp_proof.get('net_otp_confirmed', False),
                'confirmation_message':    otp_proof.get('confirmation_message', ''),
                'phone_shown_on_page':     otp_proof.get('phone_shown_on_page', ''),
                'confirmation_screenshot': otp_proof.get('confirmation_screenshot', ''),
                'net_errors':              self._net_errors[-3:],
            }

        finally:
            self._running = False
            screenshot_loop.cancel()
            try:
                await screenshot_loop
            except asyncio.CancelledError:
                pass
            await self._teardown()

    # ── Network monitoring ─────────────────────────────────────────────────────

    async def _attach_network_monitor(self):
        """
        Intercept all HTTP responses to:
        - Detect OTP/SMS success: POST to an OTP endpoint returning 2xx
        - Capture server error responses: gives us the real server error message
        These are logged into _net_errors and _net_otp_confirmed.
        """
        async def _on_response(response):
            try:
                url    = response.url
                status = response.status
                method = response.request.method

                # OTP sent confirmation: POST to a specific OTP-send endpoint → 2xx
                # Deliberately narrow — /verify, /code, /phone alone are too generic
                # and match auth/login endpoints (e.g. WorldFirst /login?goto=.../verify)
                if method == 'POST' and status in (200, 201, 204):
                    if re.search(
                        r'send[_\-]?otp|send[_\-]?sms|send[_\-]?code|'
                        r'otp[_\-]?send|sms[_\-]?send|request[_\-]?otp|'
                        r'request[_\-]?sms|request[_\-]?code|'
                        r'/api/otp|/api/sms|/api/phone.?code|'
                        r'generate.?otp|trigger.?sms|trigger.?otp',
                        url, re.I
                    ):
                        self._net_otp_confirmed = True
                        logger.info("NET OTP confirmed: POST %s → %d", url, status)

                # Server errors on form submissions / API calls
                if method in ('POST', 'PUT', 'PATCH') and status >= 400:
                    try:
                        body = await response.text()
                        snippet = body[:400].strip()
                    except Exception:
                        snippet = '(unreadable body)'
                    self._net_errors.append({'url': url, 'status': status, 'body': snippet})
                    logger.info("NET error: %s %s → %d | %s", method, url, status, snippet[:150])
            except Exception:
                pass  # never crash the automation due to network listener errors

        self.page.on('response', _on_response)

    # ── Multi-step form traversal ──────────────────────────────────────────────

    async def _traverse_to_phone_step(self, analyzer: PageAnalyzer, filler: FormFiller,
                                       user_data: dict, max_steps: int = 15) -> bool:
        """
        Iterate through multi-step registration form until phone/OTP input appears.
        Returns True if phone step is found.
        """
        from urllib.parse import urlparse
        start_domain = urlparse(self.page.url).netloc

        for step_num in range(max_steps):
            current_url = self.page.url
            pct = 28 + step_num * 2

            # At step 0: wait for SPA to finish rendering before checking anything
            if step_num == 0:
                try:
                    await self.page.wait_for_load_state('networkidle', timeout=4000)
                except Exception:
                    await asyncio.sleep(1.5)

            # Abort if we navigated to a completely different domain
            current_domain = urlparse(self.page.url).netloc
            if current_domain != start_domain:
                logger.warning(
                    "Traversal aborted — domain changed from %s to %s at step %d",
                    start_domain, current_domain, step_num + 1
                )
                await self._prog('registering', pct,
                    f"Traversal stopped — navigated away from {start_domain} to {current_domain}")
                return False

            # Check if phone field is visible NOW
            if await analyzer.has_otp_input():
                await self._prog('finding_otp', 65, f"Phone/OTP field found at step {step_num + 1}!")
                return True

            await self._prog('registering', pct, f"Step {step_num + 1}: filling visible fields...")

            # Fill visible fields — skip phone so fill_phone_smart() handles it
            filled = await filler.fill(skip_phone=True)
            await filler.check_confirm_password()
            await self._capture()   # show filled fields immediately
            await asyncio.sleep(0.8)

            # Check for CAPTCHA on this step
            html = await self.page.content()
            cap  = self.solver.detect(html)
            if cap['type'] != CAP_NONE:
                await self._prog('solving_captcha', pct, f"CAPTCHA detected: {cap['type']}")
                if self.solver.two_key or self.solver.cap_key:
                    # API keys configured — use paid solver
                    token = await self.solver.solve(cap, self.page.url)
                    if token:
                        await self.solver.inject_token(self.page, token, cap['type'])
                        await self._prog('solving_captcha', pct, "CAPTCHA solved via API")
                else:
                    # Dev mode — attempt free bypass (checkbox click / auto-wait)
                    bypassed = await self.solver.bypass_dev(self.page, cap)
                    await self._prog(
                        'solving_captcha', pct,
                        f"Dev bypass {'succeeded' if bypassed else 'partial/failed'}: {cap['type']} "
                        f"(add API key in .env for 100% solve)"
                    )
                await self._capture()

            # Try to advance to next step
            advanced = await self._click_advance_button()
            await self._capture()   # capture right after button click
            await self._prog('registering', pct, f"Step {step_num + 1}: {'advancing...' if advanced else 'no advance button found'}")

            # Log any server errors that appeared during this step
            server_error_this_step = False
            if self._net_errors:
                for err in self._net_errors[-2:]:
                    url_short = err['url'].split('?')[0][-60:]
                    body_short = err['body'][:120].replace('\n', ' ')
                    await self._prog('registering', pct,
                        f"Server error {err['status']} from {url_short}: {body_short}")
                server_error_this_step = True
                self._net_errors.clear()

            # If the server keeps rejecting (e.g. CAPTCHA required, 422/500) after
            # multiple steps without the page URL changing, stop looping — we're stuck.
            if not hasattr(self, '_consecutive_server_errors'):
                self._consecutive_server_errors = 0
            if server_error_this_step and self.page.url == current_url:
                self._consecutive_server_errors += 1
                if self._consecutive_server_errors >= 3:
                    logger.warning(
                        "Traversal aborting — server rejected %d times on same URL %s "
                        "(likely CAPTCHA required — add API key to .env)",
                        self._consecutive_server_errors, current_url
                    )
                    await self._prog('registering', pct,
                        "Registration blocked by server (CAPTCHA API key needed) — stopping traversal")
                    break
            else:
                self._consecutive_server_errors = 0

            if not advanced and not filled:
                logger.warning("Traversal stuck at step %d, url=%s", step_num + 1, current_url)
                break

            # Wait for page/DOM change
            try:
                await self.page.wait_for_load_state('domcontentloaded', timeout=5000)
            except Exception:
                pass
            await asyncio.sleep(3)

            # Re-check if phone appeared after advancing
            if await analyzer.has_otp_input():
                await self._prog('finding_otp', 65, f"Phone field appeared after step {step_num + 1}!")
                return True

        return False

    async def _click_advance_button(self) -> bool:
        """
        Click the Next/Continue/Submit button to advance a multi-step form.
        ONLY clicks buttons and same-domain links — never navigates away from current domain.
        """
        from urllib.parse import urlparse
        current_domain = urlparse(self.page.url).netloc

        candidates = [
            'button[type="submit"]:visible',
            'input[type="submit"]:visible',
        ]
        # Words used for buttons/role=button — safe because they don't navigate away
        btn_text_candidates = [
            'Next', 'Continue', 'Proceed', 'Submit', 'Register',
            'Sign up', 'Create account', 'Create',
            'Done', 'Confirm', 'Agree', 'Accept',
            # Intentionally excluded: 'Start' — matches "Get started" marketing CTAs
        ]
        # For <a> links only allow unambiguous form-step words to avoid following nav links
        link_text_candidates = ['Next', 'Continue', 'Proceed']

        # Try buttons and role=button first (safe — never navigate away)
        for text in btn_text_candidates:
            for tag in ['button', '[role="button"]']:
                sel = f'{tag}:has-text("{text}")'
                try:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible() and await el.is_enabled():
                        await el.click()
                        logger.info("Advance button clicked: %s '%s'", tag, text)
                        return True
                except Exception:
                    continue

        # Try <a> tags ONLY for unambiguous step-forward words AND only same-domain hrefs
        for text in link_text_candidates:
            sel = f'a:has-text("{text}")'
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible() and await el.is_enabled():
                    href = await el.get_attribute('href') or ''
                    # Allow: fragment/JS links (no navigation)
                    if href.startswith('#') or href.startswith('javascript'):
                        await el.click()
                        logger.info("Advance button clicked: a '%s' (js/fragment)", text)
                        return True
                    if href and not href.startswith('http'):
                        # Relative URL — stays on same domain
                        await el.click()
                        logger.info("Advance button clicked: a '%s' (relative)", text)
                        return True
                    if href:
                        link_domain = urlparse(href).netloc
                        if link_domain == current_domain:
                            await el.click()
                            logger.info("Advance button clicked: a '%s' (same-domain)", text)
                            return True
                        else:
                            logger.debug(
                                "Skipping a '%s' — href goes to different domain: %s",
                                text, link_domain
                            )
            except Exception:
                continue

        # Fallback: any visible submit-type button
        for sel in candidates:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_enabled():
                    await el.click()
                    return True
            except Exception:
                continue

        return False

    # ── Live screenshot streaming ──────────────────────────────────────────────

    async def _snap(self, quality: int = 60) -> str:
        """Take a screenshot and return base64 string (empty string on failure)."""
        if not self.page:
            return ''
        try:
            img_bytes = await self.page.screenshot(type='jpeg', quality=quality)
            return base64.b64encode(img_bytes).decode('utf-8')
        except Exception:
            return ''

    async def _capture(self):
        """Push a standalone screenshot via screenshot_cb (background loop)."""
        if not self.screenshot_cb or not self.page:
            return
        b64 = await self._snap()
        if b64:
            await self.screenshot_cb(str(self.task.id), b64, self.page.url)

    async def _screenshot_loop(self):
        while self._running and self.page is None:
            await asyncio.sleep(0.3)
        while self._running:
            await self._capture()
            await asyncio.sleep(0.8)

    # ── OTP proof extraction ───────────────────────────────────────────────────

    async def _extract_otp_proof(self, phone: str) -> dict:
        """
        After clicking Send OTP, scan the page for confirmation evidence.
        Returns a dict with confirmed flag, message, phone shown, and screenshot.
        """
        import re
        from bs4 import BeautifulSoup

        proof = {
            'otp_confirmed': False,
            'confirmation_message': '',
            'phone_shown_on_page': '',
            'confirmation_screenshot': '',
            'net_otp_confirmed': self._net_otp_confirmed,
        }

        SUCCESS_PATTERNS = [
            'code sent', 'otp sent', 'sms sent', 'message sent', 'sent successfully',
            'check your phone', 'check your mobile', 'sent to your phone',
            'verification code sent', 'code has been sent', 'successfully sent',
            'please enter the code', 'enter the otp', 'enter the code',
            'enter verification', "didn't receive", 'resend code', 'resend otp',
            'we have sent', "we've sent", 'a code was sent', 'sms has been sent',
        ]

        try:
            html = await self.page.content()
            soup = BeautifulSoup(html, 'lxml')
            full_text = soup.get_text(' ', strip=True)
            text_lower = full_text.lower()

            for pattern in SUCCESS_PATTERNS:
                if pattern in text_lower:
                    idx = text_lower.index(pattern)
                    # Extract ±80 chars around the match for context
                    ctx = full_text[max(0, idx - 80): idx + 120].strip()
                    proof['otp_confirmed'] = True
                    proof['confirmation_message'] = ctx
                    break

            # Also detect OTP entry field appearing (strong signal)
            otp_entry_sels = [
                'input[placeholder*="code" i]', 'input[placeholder*="otp" i]',
                'input[name*="otp"]', 'input[name*="code"]',
                'input[maxlength="4"]', 'input[maxlength="5"]', 'input[maxlength="6"]',
                'input[id*="otp"]', 'input[id*="code"]',
            ]
            for sel in otp_entry_sels:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    proof['otp_confirmed'] = True
                    if not proof['confirmation_message']:
                        proof['confirmation_message'] = 'OTP entry field appeared — code was sent'
                    break

            # Try to find the masked/partial phone number displayed on page
            phone_patterns = [
                r'\+\d{1,3}[\s\-]?\(?\d{1,4}\)?[\s\-]?\d{3,4}[\s\-]?\d{3,4}',
                r'\*{2,}\d{3,6}',
                r'\d{2,3}\*{3,}\d{2,4}',
            ]
            for pat in phone_patterns:
                m = re.search(pat, full_text)
                if m:
                    proof['phone_shown_on_page'] = m.group().strip()
                    break

            # Network-level OTP confirmation (strongest signal — server confirmed send)
            if self._net_otp_confirmed and not proof['otp_confirmed']:
                proof['otp_confirmed'] = True
                proof['confirmation_message'] = (
                    proof['confirmation_message'] or
                    'OTP confirmed via network — SMS endpoint returned success'
                )
                logger.info("OTP proof: network-confirmed (POST to OTP endpoint → 2xx)")

            # High-quality screenshot of confirmation state
            proof['confirmation_screenshot'] = await self._snap(quality=75)

        except Exception as e:
            logger.debug("OTP proof extraction error: %s", e)

        return proof

    # ── Browser setup ──────────────────────────────────────────────────────────

    async def _setup_browser(self):
        self.playwright = await async_playwright().start()

        launch_args = {
            'headless': settings.PLAYWRIGHT_HEADLESS,
            'args': [
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-infobars',
                '--window-size=1366,768',
                '--disable-extensions',
            ],
        }
        if settings.USE_PROXY and settings.PROXY_URL:
            launch_args['proxy'] = {'server': settings.PROXY_URL}

        self.browser = await self.playwright.chromium.launch(**launch_args)
        # Resolve timezone from task's country_code (fall back to Asia/Kuala_Lumpur for MY)
        country_code = getattr(self.task, 'country_code', 'MY')
        timezone_id = _country_timezone(country_code)

        self.context = await self.browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={'width': 1366, 'height': 768},
            locale='en-US',
            timezone_id=timezone_id,
            java_script_enabled=True,
        )
        await self.context.add_init_script(STEALTH_JS)
        self.page = await self.context.new_page()
        self.page.set_default_timeout(settings.PLAYWRIGHT_TIMEOUT)

    async def _teardown(self):
        try:
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
        except Exception:
            pass

    # ── CAPTCHA ────────────────────────────────────────────────────────────────

    async def _handle_captcha(self, progress_at: int):
        html = await self.page.content()
        captcha_info = self.solver.detect(html)
        if captcha_info['type'] == CAP_NONE:
            return
        await self._prog('solving_captcha', progress_at, f"CAPTCHA detected: {captcha_info['type']}")
        token = await self.solver.solve(captcha_info, self.page.url)
        if token:
            await self.solver.inject_token(self.page, token, captcha_info['type'])
            await self._prog('solving_captcha', progress_at + 3, "CAPTCHA solved!")
        else:
            await self._prog('solving_captcha', progress_at, "CAPTCHA could not be solved — continuing")

    # ── Form submit fallback ───────────────────────────────────────────────────

    async def _submit_form(self):
        submit_selectors = [
            'button[type="submit"]', 'input[type="submit"]',
            'button:has-text("Submit")', 'button:has-text("Continue")',
            'button:has-text("Register")', 'button:has-text("Sign up")',
            'button:has-text("Send")', 'button:has-text("Next")',
        ]
        for sel in submit_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    if await el.is_enabled():
                        await el.click()
                    else:
                        await self.page.evaluate("el => el.click()", el)
                    return
            except Exception:
                continue
        await self.page.keyboard.press('Enter')

    # ── Phone-login tab detection ──────────────────────────────────────────────

    async def _switch_to_phone_login_tab(self) -> bool:
        """
        Many sites (WorldFirst, Shopee, Grab, Think Academy) have tabbed login:
        Phone login | Email login. Detect and click the Phone tab so we can fill
        the phone number directly instead of trying email+password.
        Returns True if a phone tab was found and clicked.
        """
        PHONE_KEYWORDS = [
            'phone', 'mobile', 'điện thoại', 'số điện thoại', 'handphone',
            'sms', '手机', '电话', 'hp', 'nomor hp', 'số dt', 'celular',
        ]
        try:
            # Strategy A: explicit role=tab elements
            tabs = await self.page.query_selector_all('[role="tab"]:visible')
            for tab in tabs:
                text = (await tab.text_content() or '').lower().strip()
                if any(kw in text for kw in PHONE_KEYWORDS):
                    await tab.click()
                    await asyncio.sleep(1.2)
                    logger.info("Phone login tab clicked (role=tab): '%s'", text)
                    return True

            # Strategy B: common tab container CSS class patterns
            tab_selectors = [
                '.tab-item:visible', '.login-tab:visible', '.auth-tab:visible',
                '.nav-tab:visible', '[class*="loginTab"]:visible',
                '[class*="login-tab"]:visible', '[class*="authTab"]:visible',
                '[class*="LoginType"]:visible', '[class*="login-type"]:visible',
                '[class*="SignType"]:visible', '[class*="switchTab"]:visible',
                '[class*="loginSwitch"]:visible', '[class*="tabItem"]:visible',
            ]
            for sel in tab_selectors:
                try:
                    els = await self.page.query_selector_all(sel)
                    for el in els:
                        text = (await el.text_content() or '').lower().strip()
                        if any(kw in text for kw in PHONE_KEYWORDS):
                            await el.click()
                            await asyncio.sleep(1.2)
                            logger.info("Phone login tab clicked (%s): '%s'", sel, text)
                            return True
                except Exception:
                    continue

            # Strategy C: button/div/span/li/a with phone keyword AND siblings ≥ 2
            # sibling count ≥ 2 distinguishes tab items from standalone nav links
            for kw in PHONE_KEYWORDS:
                for tag in ['button', 'div', 'span', 'li', 'a', 'label']:
                    sel = f'{tag}:has-text("{kw}")'
                    try:
                        el = await self.page.query_selector(sel)
                        if el and await el.is_visible():
                            sibling_count = await self.page.evaluate(
                                "el => el.parentElement ? el.parentElement.children.length : 0",
                                el,
                            )
                            if sibling_count >= 2:
                                await el.click()
                                await asyncio.sleep(1.2)
                                logger.info("Phone tab clicked (%s '%s')", tag, kw)
                                # Verify a phone input actually appeared after click
                                from .page_analyzer import PageAnalyzer as _PA
                                if await _PA(self.page).has_otp_input():
                                    return True
                                # If not, the click may have been wrong — try next
                    except Exception:
                        continue

            # Strategy D: scan ALL visible elements whose text contains phone keywords
            # and are inside a container that looks like a tab/toggle group
            phone_tab = await self.page.evaluate("""
                (keywords) => {
                    const allEls = Array.from(document.querySelectorAll('*')).filter(el => {
                        if (!el.offsetParent) return false;
                        const r = el.getBoundingClientRect();
                        if (r.width === 0 || r.height === 0 || r.height > 80) return false;
                        const t = el.textContent.trim().toLowerCase();
                        return keywords.some(k => t.includes(k)) && t.length < 60;
                    });
                    for (const el of allEls) {
                        const siblings = el.parentElement ? el.parentElement.children.length : 0;
                        if (siblings >= 2 && siblings <= 6) {
                            el.click();
                            return el.textContent.trim().slice(0, 50);
                        }
                    }
                    return null;
                }
            """, PHONE_KEYWORDS)
            if phone_tab:
                await asyncio.sleep(1.2)
                logger.info("Phone tab clicked via DOM scan: '%s'", phone_tab)
                return True

        except Exception as e:
            logger.debug("_switch_to_phone_login_tab error: %s", e)
        return False

    # ── Helpers ────────────────────────────────────────────────────────────────

    async def _fail_result(self, user_data: dict, msg: str) -> dict:
        """Return a standardised FAILED result dict."""
        await self._capture()
        return {
            'final_url':               self.page.url,
            'page_title':              await self.page.title(),
            'phone_used':              self.task.phone,
            'email_used':              user_data.get('email', ''),
            'otp_triggered':           False,
            'otp_confirmed':           False,
            'net_otp_confirmed':       False,
            'confirmation_message':    msg,
            'phone_shown_on_page':     '',
            'net_errors':              self._net_errors[-3:],
            'confirmation_screenshot': await self._snap(quality=75),
        }

    # ── Phone validation check ─────────────────────────────────────────────────

    async def _phone_field_valid(self) -> bool:
        """
        Returns False if a phone validation error message is currently visible on the page.
        Used to detect when the phone number was rejected by the site's own validation.
        Never claims OTP sent when this returns False.
        """
        ERROR_PHRASES = [
            # Phone-specific validation errors
            'enter a valid phone', 'invalid phone', 'phone number is invalid',
            'not a valid phone', 'incorrect phone', 'phone is not valid',
            'valid phone number', 'phone format', 'phone number format',
            'invalid number', 'number is not valid', 'please enter a valid',
            'phone.*invalid', 'invalid.*phone',
            # Auth / credential errors — means the whole flow failed (wrong page)
            'incorrect username or password', 'wrong password', 'invalid credentials',
            'account not found', 'user not found', 'login failed', 'authentication failed',
            'wrong credentials', 'account does not exist', 'no account',
            # Vietnamese auth errors (WorldFirst, etc.)
            r'tài khoản.*không đúng', r'mật khẩu.*không đúng',
            'không tìm thấy tài khoản',
            # Chinese auth errors
            '账号或密码错误', '用户名或密码不正确', '登录失败',
        ]
        try:
            # Check visible text on page for error phrases
            page_text = await self.page.evaluate("""
                () => document.body ? document.body.innerText.toLowerCase() : ''
            """)
            for phrase in ERROR_PHRASES:
                import re as _re
                if _re.search(phrase, page_text):
                    logger.warning("Phone validation error detected: '%s'", phrase)
                    return False

            # Also check for red/error-styled elements near the tel input
            has_error_element = await self.page.evaluate("""
                () => {
                    const tel = document.querySelector('input[type="tel"]');
                    if (!tel) return false;
                    // Check parent chain for error class/aria
                    let el = tel.parentElement;
                    for (let i = 0; i < 4 && el; i++) {
                        const cls = (el.className || '').toLowerCase();
                        if (cls.includes('error') || cls.includes('invalid') || cls.includes('danger')) {
                            // Confirm there's visible error text nearby
                            const errEl = el.querySelector('[class*="error"], [class*="invalid"], [class*="hint"]');
                            if (errEl && errEl.offsetParent && errEl.innerText.trim()) return true;
                        }
                        el = el.parentElement;
                    }
                    return false;
                }
            """)
            if has_error_element:
                logger.warning("Phone validation error element visible near tel input")
                return False

        except Exception as e:
            logger.debug("_phone_field_valid check error: %s", e)

        return True

    # ── Progress helper — screenshot always travels with the log ──────────────

    async def _prog(self, step: str, pct: int, log: str):
        """Send progress update. Screenshot is captured HERE and embedded in the
        same payload so the live browser view is always in sync with the log."""
        current_url = self.page.url if self.page else ''
        screenshot  = await self._snap()          # capture NOW, before anything changes
        await self.progress_cb(
            self.task, step, pct, log,
            current_url=current_url,
            screenshot=screenshot,
        )
