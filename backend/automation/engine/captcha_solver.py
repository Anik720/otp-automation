"""
CAPTCHA detection and solving service.
Supports: reCAPTCHA v2/v3, hCaptcha, Cloudflare Turnstile, FunCaptcha, Image CAPTCHA.
Uses 2captcha.com (primary) and CapSolver.com (Turnstile / advanced).
"""

import logging
import asyncio
import re
import httpx
from django.conf import settings

logger = logging.getLogger('automation')

# ── CAPTCHA type identifiers ───────────────────────────────────────────────────
RECAPTCHA_V2   = 'recaptcha_v2'
RECAPTCHA_V3   = 'recaptcha_v3'
HCAPTCHA       = 'hcaptcha'
TURNSTILE      = 'turnstile'
FUNCAPTCHA     = 'funcaptcha'
IMAGE_CAPTCHA  = 'image_captcha'
NONE           = 'none'


class CaptchaSolver:
    """Detect and solve any CAPTCHA type using 2captcha / CapSolver APIs."""

    TWOCAPTCHA_SUBMIT  = 'https://2captcha.com/in.php'
    TWOCAPTCHA_RESULT  = 'https://2captcha.com/res.php'
    CAPSOLVER_BASE     = 'https://api.capsolver.com'

    # Placeholder values that mean "not configured"
    _PLACEHOLDERS = {
        '', 'your_2captcha_api_key_here', 'your_capsolver_api_key_here',
        'none', 'null', 'placeholder', 'changeme', 'xxx',
    }

    def __init__(self):
        raw_two = settings.TWOCAPTCHA_API_KEY or ''
        raw_cap = settings.CAPSOLVER_API_KEY or ''
        self.two_key = raw_two if raw_two.lower() not in self._PLACEHOLDERS else ''
        self.cap_key = raw_cap if raw_cap.lower() not in self._PLACEHOLDERS else ''
        self._client = None
        if not self.two_key and not self.cap_key:
            logger.warning("CAPTCHA API keys not configured — CAPTCHA bypass disabled")

    async def _client_(self):
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=120)
        return self._client

    # ── Detection ──────────────────────────────────────────────────────────────

    def detect(self, page_source: str) -> dict:
        """
        Return {'type': CAPTCHA_TYPE, 'site_key': '...', 'action': '...'}.
        Analyses raw HTML for known CAPTCHA fingerprints.
        """
        src = page_source.lower()

        # reCAPTCHA v3 — invisible / score-based
        if 'grecaptcha.execute' in src or ('recaptcha' in src and 'v3' in src):
            site_key = self._extract_site_key(page_source, 'recaptcha')
            action   = self._extract_recaptcha_action(page_source)
            return {'type': RECAPTCHA_V3, 'site_key': site_key, 'action': action}

        # reCAPTCHA v2 — checkbox
        if 'recaptcha' in src or 'g-recaptcha' in src:
            site_key = self._extract_site_key(page_source, 'recaptcha')
            return {'type': RECAPTCHA_V2, 'site_key': site_key, 'action': None}

        # hCaptcha
        if 'hcaptcha' in src:
            site_key = self._extract_site_key(page_source, 'hcaptcha')
            return {'type': HCAPTCHA, 'site_key': site_key, 'action': None}

        # Cloudflare Turnstile
        if 'cloudflare' in src and ('turnstile' in src or 'challenges.cloudflare' in src):
            site_key = self._extract_site_key(page_source, 'turnstile')
            return {'type': TURNSTILE, 'site_key': site_key, 'action': None}

        # FunCaptcha / Arkose Labs
        if 'arkoselabs' in src or 'funcaptcha' in src:
            return {'type': FUNCAPTCHA, 'site_key': None, 'action': None}

        # Custom image CAPTCHA
        if re.search(r'<img[^>]*captcha[^>]*>', src):
            return {'type': IMAGE_CAPTCHA, 'site_key': None, 'action': None}

        return {'type': NONE, 'site_key': None, 'action': None}

    def _extract_site_key(self, html: str, service: str) -> str:
        patterns = {
            'recaptcha': [
                r'data-sitekey=["\']([^"\']+)["\']',
                r'grecaptcha\.render\([^,]+,\s*\{[^}]*["\']sitekey["\']\s*:\s*["\']([^"\']+)["\']',
                r'sitekey["\s:=]+["\']([0-9A-Za-z_\-]{30,})["\']',
            ],
            'hcaptcha': [
                r'data-sitekey=["\']([^"\']+)["\']',
                r'hcaptcha\.render\([^,]+,\s*\{[^}]*["\']sitekey["\']\s*:\s*["\']([^"\']+)["\']',
            ],
            'turnstile': [
                r'data-sitekey=["\']([^"\']+)["\']',
                r'turnstile\.render\([^,]+,\s*\{[^}]*["\']sitekey["\']\s*:\s*["\']([^"\']+)["\']',
            ],
        }
        for pat in patterns.get(service, []):
            m = re.search(pat, html, re.IGNORECASE)
            if m:
                return m.group(1)
        return ''

    def _extract_recaptcha_action(self, html: str) -> str:
        m = re.search(r"grecaptcha\.execute\([^,]+,\s*\{action:\s*['\"]([^'\"]+)['\"]", html)
        return m.group(1) if m else 'submit'

    # ── Solving via 2captcha ───────────────────────────────────────────────────

    async def solve(self, captcha_info: dict, page_url: str) -> str | None:
        """
        Main entry point. Returns the token/solution string, or None if unsolvable.
        captcha_info = {'type': ..., 'site_key': ..., 'action': ...}
        """
        ctype = captcha_info.get('type', NONE)
        key   = captcha_info.get('site_key', '')

        if ctype == NONE:
            return None

        if not self.two_key and not self.cap_key:
            logger.warning("No CAPTCHA API keys configured — cannot solve %s", ctype)
            return None

        logger.info("Solving CAPTCHA type=%s site_key=%s", ctype, key[:20] if key else 'N/A')

        try:
            if ctype == RECAPTCHA_V2:
                return await self._solve_2captcha_recaptcha_v2(key, page_url)
            elif ctype == RECAPTCHA_V3:
                return await self._solve_2captcha_recaptcha_v3(key, page_url, captcha_info.get('action', 'submit'))
            elif ctype == HCAPTCHA:
                return await self._solve_2captcha_hcaptcha(key, page_url)
            elif ctype == TURNSTILE:
                return await self._solve_capsolver_turnstile(key, page_url)
            elif ctype == FUNCAPTCHA:
                return await self._solve_capsolver_funcaptcha(key, page_url)
            else:
                logger.warning("Unsupported CAPTCHA type: %s", ctype)
                return None
        except Exception as e:
            logger.error("CAPTCHA solve failed: %s", e)
            return None

    # ── 2captcha helpers ───────────────────────────────────────────────────────

    async def _2cap_submit(self, params: dict) -> str:
        """Submit task to 2captcha, return task ID."""
        params['key'] = self.two_key
        params['json'] = 1
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(self.TWOCAPTCHA_SUBMIT, data=params)
        data = r.json()
        if data.get('status') != 1:
            raise RuntimeError(f"2captcha submit error: {data}")
        return str(data['request'])

    async def _2cap_poll(self, task_id: str, max_wait: int = 120) -> str:
        """Poll 2captcha for result, return solution string."""
        params = {'key': self.two_key, 'action': 'get', 'id': task_id, 'json': 1}
        await asyncio.sleep(15)
        for _ in range(max_wait // 5):
            await asyncio.sleep(5)
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(self.TWOCAPTCHA_RESULT, params=params)
            data = r.json()
            if data.get('status') == 1:
                return data['request']
            if data.get('request') == 'ERROR_CAPTCHA_UNSOLVABLE':
                raise RuntimeError("2captcha: CAPTCHA unsolvable")
        raise TimeoutError("2captcha: polling timeout")

    async def _solve_2captcha_recaptcha_v2(self, site_key: str, url: str) -> str:
        task_id = await self._2cap_submit({
            'method': 'userrecaptcha',
            'googlekey': site_key,
            'pageurl': url,
        })
        return await self._2cap_poll(task_id)

    async def _solve_2captcha_recaptcha_v3(self, site_key: str, url: str, action: str) -> str:
        task_id = await self._2cap_submit({
            'method': 'userrecaptcha',
            'version': 'v3',
            'googlekey': site_key,
            'pageurl': url,
            'action': action,
            'min_score': '0.7',
        })
        return await self._2cap_poll(task_id)

    async def _solve_2captcha_hcaptcha(self, site_key: str, url: str) -> str:
        task_id = await self._2cap_submit({
            'method': 'hcaptcha',
            'sitekey': site_key,
            'pageurl': url,
        })
        return await self._2cap_poll(task_id)

    # ── CapSolver helpers ──────────────────────────────────────────────────────

    async def _capsolver_create(self, task: dict) -> str:
        payload = {'clientKey': self.cap_key, 'task': task}
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(f'{self.CAPSOLVER_BASE}/createTask', json=payload)
        data = r.json()
        if data.get('errorId', 1) != 0:
            raise RuntimeError(f"CapSolver error: {data}")
        return data['taskId']

    async def _capsolver_poll(self, task_id: str, max_wait: int = 120) -> str:
        payload = {'clientKey': self.cap_key, 'taskId': task_id}
        await asyncio.sleep(10)
        for _ in range(max_wait // 5):
            await asyncio.sleep(5)
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(f'{self.CAPSOLVER_BASE}/getTaskResult', json=payload)
            data = r.json()
            if data.get('status') == 'ready':
                sol = data.get('solution', {})
                return sol.get('token') or sol.get('gRecaptchaResponse', '')
        raise TimeoutError("CapSolver: polling timeout")

    async def _solve_capsolver_turnstile(self, site_key: str, url: str) -> str:
        task_id = await self._capsolver_create({
            'type': 'AntiTurnstileTaskProxyLess',
            'websiteURL': url,
            'websiteKey': site_key,
        })
        return await self._capsolver_poll(task_id)

    async def _solve_capsolver_funcaptcha(self, public_key: str, url: str) -> str:
        task_id = await self._capsolver_create({
            'type': 'FunCaptchaTaskProxyLess',
            'websiteURL': url,
            'websitePublicKey': public_key or '',
        })
        return await self._capsolver_poll(task_id)

    # ── Dev-mode bypass (no API key needed) ───────────────────────────────────

    async def bypass_dev(self, page, captcha_info: dict) -> bool:
        """
        Dev-mode CAPTCHA bypass without spending any API credits.
        Strategy per type:
          reCAPTCHA v2 / hCaptcha : click checkbox inside iframe (passes easy challenges)
          reCAPTCHA v3             : score-based, no click needed — relies on stealth JS
          Cloudflare Turnstile     : wait for auto-verification (non-headless often passes)
          Cloudflare JS challenge  : wait for the 5s JS proof-of-work to auto-complete
          FunCaptcha / Image       : cannot solve without API — log and continue
        Returns True if bypass likely succeeded.
        """
        ctype = captcha_info.get('type', NONE)
        if ctype == NONE:
            return True

        logger.info("Dev bypass attempt — CAPTCHA type: %s", ctype)

        if ctype == RECAPTCHA_V2:
            return await self._click_recaptcha_checkbox(page)

        if ctype == HCAPTCHA:
            return await self._click_hcaptcha_checkbox(page)

        if ctype == RECAPTCHA_V3:
            # Invisible / score-based — nothing to click.
            # With non-headless + stealth JS the score is usually high enough.
            logger.info(
                "reCAPTCHA v3 is score-based (invisible). "
                "Stealth mode active. Set PLAYWRIGHT_HEADLESS=False in .env for best results."
            )
            return True  # optimistic — stealth handles it

        if ctype == TURNSTILE:
            return await self._wait_turnstile(page)

        if ctype == IMAGE_CAPTCHA:
            logger.warning("Image CAPTCHA detected — cannot solve without API key. Continuing anyway.")
            return False

        if ctype == FUNCAPTCHA:
            logger.warning("FunCaptcha detected — cannot solve without API key. Continuing anyway.")
            return False

        return False

    async def _click_recaptcha_checkbox(self, page) -> bool:
        """Click reCAPTCHA v2 checkbox inside its anchor iframe."""
        try:
            # reCAPTCHA renders two iframes:
            #   1) anchor iframe — contains the checkbox
            #   2) bframe iframe — contains the image challenge (if triggered)
            frame_el = await page.query_selector('iframe[src*="recaptcha"][src*="anchor"]')
            if not frame_el:
                # Some sites use a slightly different src pattern
                frame_el = await page.query_selector('iframe[title*="reCAPTCHA"]')
            if not frame_el:
                logger.warning("reCAPTCHA v2 iframe not found")
                return False

            frame = await frame_el.content_frame()
            if not frame:
                return False

            # Click the checkbox
            checkbox = await frame.query_selector('#recaptcha-anchor, .recaptcha-checkbox')
            if not checkbox:
                logger.warning("reCAPTCHA checkbox element not found inside iframe")
                return False

            await checkbox.click()
            logger.info("reCAPTCHA v2: checkbox clicked — waiting to see if it passes...")
            await asyncio.sleep(3)

            # Check if it passed (aria-checked="true" means no image puzzle needed)
            passed = await frame.query_selector('.recaptcha-checkbox-checked, [aria-checked="true"]')
            if passed:
                logger.info("reCAPTCHA v2: PASSED (no image challenge — easy token granted)")
                return True

            # Image challenge appeared — we can't solve it without API
            logger.warning(
                "reCAPTCHA v2: image challenge appeared. "
                "Cannot solve without API key. Set TWOCAPTCHA_API_KEY in .env to solve these."
            )
            # Press Escape to close the challenge and let automation continue
            try:
                await page.keyboard.press('Escape')
            except Exception:
                pass
            return False

        except Exception as e:
            logger.debug("reCAPTCHA checkbox click error: %s", e)
            return False

    async def _click_hcaptcha_checkbox(self, page) -> bool:
        """Click hCaptcha checkbox inside its iframe."""
        try:
            frame_el = await page.query_selector(
                'iframe[src*="hcaptcha"], iframe[data-hcaptcha-widget-id]'
            )
            if not frame_el:
                logger.warning("hCaptcha iframe not found")
                return False

            frame = await frame_el.content_frame()
            if not frame:
                return False

            checkbox = await frame.query_selector('.checkbox, #checkbox, [role="checkbox"]')
            if not checkbox:
                return False

            await checkbox.click()
            logger.info("hCaptcha: checkbox clicked — waiting...")
            await asyncio.sleep(4)

            # hCaptcha almost always requires image challenge — just log result
            checked = await frame.query_selector('[aria-checked="true"], .checkbox.checked')
            if checked:
                logger.info("hCaptcha: PASSED without image challenge")
                return True

            logger.warning(
                "hCaptcha requires image challenge. "
                "Set TWOCAPTCHA_API_KEY in .env to solve these."
            )
            try:
                await page.keyboard.press('Escape')
            except Exception:
                pass
            return False

        except Exception as e:
            logger.debug("hCaptcha checkbox click error: %s", e)
            return False

    async def _wait_turnstile(self, page, timeout_s: int = 15) -> bool:
        """
        Wait for Cloudflare Turnstile to auto-verify.
        In non-headless mode Turnstile often passes automatically within a few seconds.
        """
        logger.info("Cloudflare Turnstile: waiting up to %ds for auto-verification...", timeout_s)
        try:
            # Wait for the hidden input to get a value (means challenge passed)
            await page.wait_for_function(
                """() => {
                    const el = document.querySelector('input[name="cf-turnstile-response"]');
                    return el && el.value && el.value.length > 0;
                }""",
                timeout=timeout_s * 1000,
            )
            logger.info("Cloudflare Turnstile: auto-verified!")
            return True
        except Exception:
            pass

        # Fallback: wait for the page to move past the challenge automatically
        await asyncio.sleep(timeout_s)
        logger.warning(
            "Cloudflare Turnstile: auto-verification timed out. "
            "Set CAPSOLVER_API_KEY in .env for reliable bypass."
        )
        return False

    # ── Token injection into page ──────────────────────────────────────────────

    async def inject_token(self, page, token: str, captcha_type: str):
        """Inject solved CAPTCHA token into the page DOM."""
        if captcha_type in (RECAPTCHA_V2, RECAPTCHA_V3):
            await page.evaluate(f"""
                document.getElementById('g-recaptcha-response') &&
                (document.getElementById('g-recaptcha-response').innerHTML = '{token}');
                window.grecaptcha && window.grecaptcha.execute && window.grecaptcha.execute();
            """)
        elif captcha_type == HCAPTCHA:
            await page.evaluate(f"""
                document.querySelector('[name=h-captcha-response]') &&
                (document.querySelector('[name=h-captcha-response]').value = '{token}');
                document.querySelector('[name=g-recaptcha-response]') &&
                (document.querySelector('[name=g-recaptcha-response]').value = '{token}');
            """)
        elif captcha_type == TURNSTILE:
            await page.evaluate(f"""
                let el = document.querySelector('[name=cf-turnstile-response]');
                if (el) el.value = '{token}';
            """)
        logger.info("CAPTCHA token injected (type=%s)", captcha_type)
