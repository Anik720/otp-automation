"""
Intelligent page analyser — 3-layer strategy:
URL patterns → CSS selectors → full-text keyword scan.
"""

import re
import logging
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

logger = logging.getLogger('automation')

# ── URL patterns ───────────────────────────────────────────────────────────────
REGISTER_URL_PATTERNS = [
    r'/register', r'/signup', r'/sign-up', r'/create.?account',
    r'/join', r'/new.?account', r'/registration', r'/enroll',
    r'/get.?started', r'/open.?account',
]
LOGIN_URL_PATTERNS = [
    r'/login', r'/signin', r'/sign.?in', r'/auth',
    r'/account/login', r'/user/login', r'/session/new',
    r'/log.?in', r'/access',
]
OTP_URL_PATTERNS = [
    r'/otp', r'/verify', r'/verification', r'/phone',
    r'/mobile', r'/sms', r'/two.?factor', r'/2fa',
    r'/security', r'/confirm',
]

# ── CSS selectors ──────────────────────────────────────────────────────────────
REGISTER_SELECTORS = [
    'form[id*="register"]', 'form[id*="signup"]', 'form[id*="registration"]',
    'form[class*="register"]', 'form[class*="signup"]',
    '[data-testid*="register"]', '[data-testid*="signup"]',
    'a[href*="register"]', 'a[href*="signup"]', 'a[href*="sign-up"]',
]
OTP_INPUT_SELECTORS = [
    'input[type="tel"]',
    'input[autocomplete="tel"]',
    # name attribute variants (camelCase, snake_case, lowercase)
    'input[name*="phone"]',       'input[name*="mobile"]',  'input[name*="tel"]',
    'input[name*="Phone"]',       'input[name*="Mobile"]',  'input[name*="number"]',
    'input[name*="phoneNumber"]', 'input[name*="phone_number"]',
    'input[name*="mobileNumber"]','input[name*="contactNumber"]',
    # id attribute variants
    'input[id*="phone"]',     'input[id*="mobile"]',    'input[id*="tel"]',
    'input[id*="Phone"]',     'input[id*="Mobile"]',    'input[id*="phoneNumber"]',
    # placeholder
    'input[placeholder*="phone" i]',  'input[placeholder*="mobile" i]',
    'input[placeholder*="number" i]', 'input[placeholder*="handphone" i]',
    'input[placeholder*="hp" i]',     'input[placeholder*="cell" i]',
    'input[placeholder*="手机" i]',   'input[placeholder*="电话" i]',
    # aria-label
    'input[aria-label*="phone" i]',   'input[aria-label*="mobile" i]',
    'input[aria-label*="number" i]',  'input[aria-label*="cell" i]',
    'input[aria-label*="手机" i]',
    # data attributes
    '[data-field="phone"]', '[data-field="mobile"]',
    '[data-type="phone"]',  '[data-type="mobile"]',
    # class name
    'input[class*="phone" i]', 'input[class*="mobile" i]',
]

# ── OTP button text keywords ───────────────────────────────────────────────────
OTP_BUTTON_TEXTS = [
    'send otp', 'get otp', 'send code', 'get code', 'send sms',
    'verify phone', 'verify mobile', 'verify number', 'verify',
    'request otp', 'resend otp', 'send verification', 'get verification',
    'send verification code', 'get verification code', 'send sms code',
    'send text', 'receive code', 'receive sms', 'send me a code',
    'confirm phone', 'confirm number', 'confirm mobile',
]

# ── Text keywords for OTP page detection ──────────────────────────────────────
OTP_PAGE_KEYWORDS = [
    'otp', 'one-time password', 'one time password',
    'verification code', 'send code', 'phone verification',
    'mobile verification', 'sms code', 'sms verification',
    'verify your phone', 'verify your mobile', 'verify your number',
    'phone number', 'mobile number', 'enter your phone',
]

# ── Success indicators after OTP click ────────────────────────────────────────
OTP_SENT_INDICATORS = [
    'code sent', 'otp sent', 'sms sent', 'message sent',
    'check your phone', 'check your mobile', 'sent to your phone',
    'verification code sent', 'code has been sent', 'sent successfully',
    'please enter the code', 'enter the otp', 'enter verification code',
    'enter the code', 'resend code', 'didn\'t receive',
]


class PageAnalyzer:
    def __init__(self, page):
        self.page = page

    # ── Find register page URL ─────────────────────────────────────────────────

    async def find_registration_url(self) -> str | None:
        base_url = self.page.url
        html     = await self.page.content()
        soup     = BeautifulSoup(html, 'lxml')

        # Layer 1 — current page URL already is registration
        if self._url_matches(base_url, REGISTER_URL_PATTERNS):
            return base_url

        # Layer 2 — scan all links
        for a in soup.find_all('a', href=True):
            href = a['href']
            full = urljoin(base_url, href)
            text = a.get_text(strip=True).lower()
            if self._url_matches(full, REGISTER_URL_PATTERNS):
                return full
            if any(kw in text for kw in ['register', 'sign up', 'signup', 'create account', 'join now', 'get started']):
                return full

        # Layer 3 — guess common paths (try domain/register first)
        domain = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
        for suffix in ['/register', '/signup', '/sign-up', '/registration']:
            return domain + suffix  # Return best guess

        return None

    # ── Find login page URL ────────────────────────────────────────────────────

    async def find_login_url(self) -> str | None:
        base_url = self.page.url
        html     = await self.page.content()
        soup     = BeautifulSoup(html, 'lxml')

        if self._url_matches(base_url, LOGIN_URL_PATTERNS):
            return base_url

        for a in soup.find_all('a', href=True):
            href = a['href']
            full = urljoin(base_url, href)
            text = a.get_text(strip=True).lower()
            if self._url_matches(full, LOGIN_URL_PATTERNS):
                return full
            if any(kw in text for kw in ['login', 'log in', 'sign in', 'signin']):
                return full

        domain = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
        return domain + '/login'

    # ── Detect phone/OTP input on current page ────────────────────────────────

    async def has_otp_input(self) -> bool:
        """True if the current page/step has a visible phone input field."""
        # Layer 1: CSS selector scan
        for sel in OTP_INPUT_SELECTORS:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    logger.debug("has_otp_input: found via CSS selector: %s", sel)
                    return True
            except Exception:
                pass

        # Layer 2: JS label/placeholder/surrounding-text scan
        # Catches inputs with type="text" or type="number" that are phone fields
        # (common on Asian education/fintech platforms)
        try:
            found = await self.page.evaluate("""
                () => {
                    const PHONE_WORDS = [
                        'phone', 'mobile', 'handphone', 'cell', 'contact',
                        'hp', 'tel', 'number', '手机', '电话', '号码', '手机号',
                        '手机号码', 'nombor', 'no hp', 'phonenumber', 'phone_number',
                        'contactnumber', 'mobilenumber',
                    ];
                    const inputs = Array.from(document.querySelectorAll(
                        'input[type="text"], input[type="number"], input:not([type])'
                    )).filter(el => el.offsetParent && el.getBoundingClientRect().height > 0);

                    for (const inp of inputs) {
                        // Check the input's own attributes
                        const attrs = [
                            inp.placeholder, inp.name, inp.id,
                            inp.getAttribute('aria-label'),
                            inp.getAttribute('data-placeholder'),
                            inp.getAttribute('data-field'),
                            inp.getAttribute('data-type'),
                            inp.className,
                        ].filter(Boolean).join(' ').toLowerCase();

                        if (PHONE_WORDS.some(w => attrs.includes(w))) return true;

                        // Check nearby label elements (parent chain)
                        const label = (inp.id && document.querySelector(`label[for="${inp.id}"]`))
                            || inp.closest('label')
                            || inp.closest('[class*="field"], [class*="input"], [class*="form"], [class*="group"]')
                                  ?.querySelector('label, span, p, div');
                        if (label) {
                            const lt = label.textContent.toLowerCase();
                            if (PHONE_WORDS.some(w => lt.includes(w))) return true;
                        }

                        // Detect by maxlength — phone numbers are 8-15 digits
                        const ml = inp.maxLength;
                        if (ml >= 8 && ml <= 15) {
                            // Check surrounding text for phone context
                            const parent = inp.closest('form, [class*="field"], [class*="group"]');
                            if (parent) {
                                const pt = parent.textContent.toLowerCase();
                                if (PHONE_WORDS.some(w => pt.includes(w))) return true;
                            }
                        }
                    }
                    return false;
                }
            """)
            if found:
                return True
        except Exception:
            pass

        # Layer 3: page text keyword scan
        try:
            html = await self.page.content()
            soup = BeautifulSoup(html, 'lxml')
            text = soup.get_text(' ', strip=True).lower()
            if any(kw in text for kw in OTP_PAGE_KEYWORDS):
                logger.debug("has_otp_input Layer3: keyword in page text → True")
                return True
        except Exception:
            pass

        # Layer 4: we're on a login/auth URL + any visible plain text input + phone context in page
        # Catches phone-only login pages (e.g. Think Academy) where inputs have no phone keywords
        # but the page text clearly says "phone" / "mobile" / "手机"
        try:
            url_lower = self.page.url.lower()
            if any(re.search(p, url_lower) for p in LOGIN_URL_PATTERNS):
                visible_inp = await self.page.query_selector(
                    'input[type="text"], input[type="number"], input:not([type])'
                )
                if visible_inp and await visible_inp.is_visible():
                    html  = await self.page.content()
                    ptext = BeautifulSoup(html, 'lxml').get_text(' ', strip=True).lower()
                    PHONE_CTX = [
                        'phone', 'mobile', 'tel', 'handphone', '手机', '电话',
                        'nombor', 'hp ', 'whatsapp', 'cell',
                    ]
                    if any(w in ptext for w in PHONE_CTX):
                        logger.info(
                            "has_otp_input Layer4: login-URL + visible input + phone text → True"
                        )
                        return True
        except Exception:
            pass

        # Debug: log first visible input's attributes so we can diagnose failures
        try:
            inp = await self.page.query_selector('input')
            if inp and await inp.is_visible():
                attrs = await self.page.evaluate(
                    "el => ({t: el.type, n: el.name, id: el.id, ph: el.placeholder, cls: el.className.slice(0,80)})",
                    inp
                )
                logger.debug("has_otp_input: FAILED — first visible input attrs: %s", attrs)
        except Exception:
            pass

        return False

    # ── Find OTP page URL ──────────────────────────────────────────────────────

    async def find_otp_page(self) -> str | None:
        # Already on OTP page?
        if await self.has_otp_input():
            return self.page.url

        html   = await self.page.content()
        soup   = BeautifulSoup(html, 'lxml')
        base   = self.page.url
        base_netloc = urlparse(base).netloc

        # Scan links for OTP-related URLs — SAME DOMAIN ONLY
        # Never follow links to other domains (e.g. marketing site's /verify)
        for a in soup.find_all('a', href=True):
            full = urljoin(base, a['href'])
            link_netloc = urlparse(full).netloc
            # Reject cross-domain links
            if link_netloc and link_netloc != base_netloc:
                continue
            if self._url_matches(full, OTP_URL_PATTERNS):
                return full

        # No OTP URL found — return None (never guess /verify blindly)
        return None

    # ── Find OTP send button ───────────────────────────────────────────────────

    async def find_otp_send_button(self):
        """Return Playwright handle for the Send OTP / Verify button, or None."""
        html = await self.page.content()
        soup = BeautifulSoup(html, 'lxml')

        # Scan HTML elements for matching text
        for el in soup.find_all(['button', 'a', 'input', 'span', 'div']):
            text = el.get_text(strip=True).lower()
            if any(kw in text for kw in OTP_BUTTON_TEXTS):
                orig_text = el.get_text(strip=True)
                # Try exact text match first
                for selector in [
                    f'button:has-text("{orig_text}")',
                    f'[role="button"]:has-text("{orig_text}")',
                    f'text="{orig_text}"',
                ]:
                    try:
                        pw_el = await self.page.query_selector(selector)
                        if pw_el and await pw_el.is_visible():
                            return pw_el
                    except Exception:
                        pass

        # Fallback: look for any submit-type button near a phone field
        for sel in ['button[type="submit"]', 'input[type="submit"]']:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    return el
            except Exception:
                pass

        return None

    # ── Verify OTP was actually sent ──────────────────────────────────────────

    async def verify_otp_sent(self) -> bool:
        """
        After clicking Send OTP, check if success indicators appear on page.
        Returns True if we can confirm OTP was triggered.
        """
        try:
            html = await self.page.content()
            text = BeautifulSoup(html, 'lxml').get_text(' ', strip=True).lower()
            if any(kw in text for kw in OTP_SENT_INDICATORS):
                return True

            # Check if a new input appeared (OTP entry field)
            otp_entry_selectors = [
                'input[placeholder*="code" i]',
                'input[placeholder*="otp" i]',
                'input[name*="otp"]', 'input[name*="code"]',
                'input[id*="otp"]', 'input[id*="code"]',
                'input[maxlength="4"]', 'input[maxlength="5"]', 'input[maxlength="6"]',
            ]
            for sel in otp_entry_selectors:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    return True
        except Exception:
            pass

        return False

    # ── Page type detection ────────────────────────────────────────────────────

    async def get_page_type(self) -> str:
        url  = self.page.url.lower()
        html = await self.page.content()
        text = BeautifulSoup(html, 'lxml').get_text(' ', strip=True).lower()

        if self._url_matches(url, REGISTER_URL_PATTERNS):
            return 'register'
        if self._url_matches(url, LOGIN_URL_PATTERNS):
            # Login page — but if it has a phone field or phone tab it's OTP-capable
            if any(kw in text for kw in OTP_PAGE_KEYWORDS):
                return 'otp'
            return 'login'
        if any(kw in text for kw in OTP_PAGE_KEYWORDS):
            return 'otp'
        if 'password' in text and ('email' in text or 'username' in text):
            return 'login'
        return 'unknown'

    # ── Utility ───────────────────────────────────────────────────────────────

    @staticmethod
    def _url_matches(url: str, patterns: list) -> bool:
        url_lower = url.lower()
        return any(re.search(p, url_lower) for p in patterns)
