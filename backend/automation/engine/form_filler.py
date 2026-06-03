"""
Smart form filler — intelligently maps website fields to user data.
Handles multi-step forms, country code dropdowns, and phone number formatting.
"""

import re
import random
import string
import asyncio
import logging
from faker import Faker

try:
    import phonenumbers as _pn
    _PHONENUMBERS_AVAILABLE = True
except ImportError:
    _PHONENUMBERS_AVAILABLE = False

logger = logging.getLogger('automation')

try:
    _faker = Faker()
    FAKER_AVAILABLE = True
except ImportError:
    FAKER_AVAILABLE = False


def _random_string(length=8) -> str:
    return ''.join(random.choices(string.ascii_lowercase, k=length))


def _random_password() -> str:
    chars = string.ascii_letters + string.digits + '!@#$'
    return ''.join(random.choices(chars, k=14))


# Avoid protonmail.com — many sites treat it as disposable/suspicious
_REAL_DOMAINS = ['gmail.com', 'yahoo.com', 'outlook.com', 'hotmail.com', 'icloud.com', 'live.com']


def generate_user_data(phone: str) -> dict:
    if FAKER_AVAILABLE:
        first  = re.sub(r'[^a-z]', '', _faker.first_name().lower())[:10] or 'user'
        last   = re.sub(r'[^a-z]', '', _faker.last_name().lower())[:10] or 'test'
        domain = random.choice(_REAL_DOMAINS)
        email  = f"{first}.{last}{random.randint(10, 99)}@{domain}"
        return {
            'email':      email,
            'password':   _random_password(),
            'username':   _faker.user_name()[:20],
            'first_name': _faker.first_name(),
            'last_name':  _faker.last_name(),
            'phone':      phone,
            'name':       _faker.name(),
        }
    name = _random_string(7).capitalize()
    domain = random.choice(_REAL_DOMAINS)
    return {
        'email':      f"{_random_string(6)}{random.randint(10, 99)}@{domain}",
        'password':   _random_password(),
        'username':   _random_string(10),
        'first_name': name,
        'last_name':  _random_string(6).capitalize(),
        'phone':      phone,
        'name':       f"{name} {_random_string(5).capitalize()}",
    }


# ── Country code → dial code mapping ──────────────────────────────────────────
COUNTRY_DIAL_CODES = {
    'MY': '60', 'US': '1',  'GB': '44', 'SG': '65', 'IN': '91',
    'AU': '61', 'CA': '1',  'ID': '62', 'PH': '63', 'TH': '66',
    'VN': '84', 'BD': '880','PK': '92', 'LK': '94', 'NP': '977',
    'HK': '852','CN': '86', 'JP': '81', 'KR': '82', 'TW': '886',
    'DE': '49', 'FR': '33', 'IT': '39', 'ES': '34', 'NL': '31',
    'SE': '46', 'NO': '47', 'DK': '45', 'FI': '358','PL': '48',
    'BR': '55', 'MX': '52', 'AR': '54', 'ZA': '27', 'NG': '234',
    'EG': '20', 'KE': '254','GH': '233','AE': '971','SA': '966',
}

# Country ISO2 → display name (used for intl-tel-input search box)
COUNTRY_NAMES = {
    'MY': 'Malaysia',       'US': 'United States',  'GB': 'United Kingdom',
    'SG': 'Singapore',      'IN': 'India',           'AU': 'Australia',
    'CA': 'Canada',         'ID': 'Indonesia',       'PH': 'Philippines',
    'TH': 'Thailand',       'VN': 'Vietnam',         'BD': 'Bangladesh',
    'PK': 'Pakistan',       'LK': 'Sri Lanka',       'NP': 'Nepal',
    'HK': 'Hong Kong',      'CN': 'China',           'JP': 'Japan',
    'KR': 'South Korea',    'TW': 'Taiwan',          'DE': 'Germany',
    'FR': 'France',         'IT': 'Italy',           'ES': 'Spain',
    'NL': 'Netherlands',    'SE': 'Sweden',          'NO': 'Norway',
    'DK': 'Denmark',        'FI': 'Finland',         'PL': 'Poland',
    'BR': 'Brazil',         'MX': 'Mexico',          'AR': 'Argentina',
    'ZA': 'South Africa',   'NG': 'Nigeria',         'EG': 'Egypt',
    'KE': 'Kenya',          'GH': 'Ghana',           'AE': 'United Arab Emirates',
    'SA': 'Saudi Arabia',
}

FIELD_MAP = {
    'email':      ['email', 'mail', 'e-mail', 'e_mail'],
    'password':   ['password', 'pass', 'pwd', 'passwd', 'passphrase'],
    'username':   ['username', 'user_name', 'user name', 'login', 'handle', 'nick', 'screen'],
    'first_name': ['first', 'fname', 'given', 'forename', 'firstname'],
    'last_name':  ['last', 'lname', 'surname', 'family', 'lastname'],
    'name':       ['full', 'fullname', 'full name', 'display', 'your name', 'name'],
    'phone':      ['phone', 'mobile', 'tel', 'cell', 'contact', 'number', 'handphone', 'hp'],
}

SKIP_TYPES = {'submit', 'button', 'hidden', 'checkbox', 'radio', 'file', 'image', 'range', 'color'}


class FormFiller:
    def __init__(self, page, user_data: dict):
        self.page      = page
        self.user_data = user_data

    # ── Fill all visible fields on current page/step ──────────────────────────

    async def fill(self, skip_phone: bool = False) -> bool:
        """
        Fill all visible form fields.
        skip_phone=True: skip phone/tel fields (they will be filled by fill_phone_smart later).
        """
        filled = 0
        inputs = await self.page.query_selector_all('input, textarea, select')

        for inp in inputs:
            try:
                inp_type         = (await inp.get_attribute('type') or 'text').lower()
                inp_name         = (await inp.get_attribute('name') or '').lower()
                inp_id           = (await inp.get_attribute('id') or '').lower()
                inp_placeholder  = (await inp.get_attribute('placeholder') or '').lower()
                inp_autocomplete = (await inp.get_attribute('autocomplete') or '').lower()
                aria_label       = (await inp.get_attribute('aria-label') or '').lower()

                if inp_type in SKIP_TYPES:
                    continue
                if not await inp.is_visible():
                    continue

                combined  = f"{inp_name} {inp_id} {inp_placeholder} {inp_autocomplete} {aria_label}"
                field_key = self._classify(combined, inp_type)

                # Skip phone fields during traversal — handled by fill_phone_smart()
                if skip_phone and field_key == 'phone':
                    logger.debug("Skipping phone field during traversal: %s", combined[:40])
                    continue

                if field_key and field_key in self.user_data and self.user_data[field_key]:
                    value = str(self.user_data[field_key])
                    tag = await inp.evaluate('el => el.tagName.toLowerCase()')
                    if tag == 'select':
                        await self._fill_select(inp, field_key, value)
                    else:
                        await inp.click()
                        await inp.fill('')
                        await self._human_type(inp, value)
                    filled += 1
                    logger.debug("Filled '%s' → '%s'", combined[:40], value[:20])

            except Exception as e:
                logger.debug("Could not fill input: %s", e)
                continue

        logger.info("Form fill: %d fields filled (skip_phone=%s)", filled, skip_phone)
        return filled > 0

    async def _fill_select(self, el, field_key: str, value: str):
        """Try to select the best option from a <select> element."""
        try:
            await el.select_option(value=value)
            return
        except Exception:
            pass
        try:
            options = await el.query_selector_all('option')
            for opt in options:
                opt_text = (await opt.inner_text()).lower()
                if value.lower() in opt_text or opt_text in value.lower():
                    opt_val = await opt.get_attribute('value') or ''
                    await el.select_option(value=opt_val)
                    return
        except Exception:
            pass

    # ── Smart phone fill with country code dropdown handling ──────────────────

    async def fill_phone_smart(self, phone: str, country_code: str = 'MY') -> bool:
        """
        Fill phone number with full country code dropdown support.

        Strategy order:
          0. E.164 keyboard-type — type +601129948836 char-by-char; intl-tel-input
             auto-detects +60 = Malaysia from each keystroke. No country setting needed.
          1. intl-tel-input JS API (iti.setCountry) — direct JS API, zero UI interaction.
          2. Universal picker dropdown with Playwright NATIVE click (not DOM .click()).
          3. Standard <select> country dropdown + local number.
          4. Raw fallback.

        CRITICAL: Never use fill() on a phone input after setting country.
        fill() sets input.value programmatically → fires 'input' event with empty/new value
        → intl-tel-input resets the country flag to default. All clearing uses keyboard only.
        """
        dial_code, local_number = self._parse_phone(phone, country_code)
        e164 = f"+{dial_code}{local_number}" if dial_code else f"+{phone.lstrip('+')}"

        logger.info("Phone fill — phone=%s | e164=%s | dial=+%s | local=%s | cc=%s",
                    phone, e164, dial_code, local_number, country_code)

        # ── Strategy 0: E.164 keyboard typing ─────────────────────────────────
        # Type the full +601129948836 character-by-character.
        # intl-tel-input parses each keystroke and auto-updates the country flag
        # when it recognises the +60 prefix → Malaysia.
        # This is how a real user would enter an international number and is the
        # most natural / reliable approach for any picker library.
        if await self._fill_e164(e164, dial_code):
            return True

        # ── Strategy 1: intl-tel-input JS API ─────────────────────────────────
        if await self._try_iti_api(country_code, local_number, dial_code):
            return True

        # ── Strategy 2: Universal picker dropdown (Playwright native click) ───
        if await self._fill_phone_with_picker(local_number, dial_code, country_code):
            return True

        # ── Strategy 3: <select> dropdown + local number ──────────────────────
        if dial_code:
            await self._select_country_code_dropdown(dial_code, country_code)
            await asyncio.sleep(0.5)
        if await self._type_local_number(local_number):
            return True

        # ── Strategy 4: raw phone fallback ────────────────────────────────────
        if await self._type_local_number(phone):
            logger.info("Phone filled with raw number: %s", phone)
            return True

        logger.warning("fill_phone_smart: all strategies exhausted — phone input not found/filled!")
        return False

    async def _type_local_number(self, number: str) -> bool:
        """
        Type a phone number into a tel/phone input using ONLY keyboard events.
        Never uses fill() — avoids triggering reactive-state resets in Vue/React.
        """
        selectors = [
            'input[type="tel"]', 'input[autocomplete="tel"]',
            'input[name*="phone" i]', 'input[name*="mobile" i]', 'input[name*="tel" i]',
            'input[id*="phone" i]',  'input[id*="mobile" i]',
            'input[placeholder*="phone" i]', 'input[placeholder*="mobile" i]',
            'input[placeholder*="number" i]',
            'input[aria-label*="phone" i]', 'input[aria-label*="mobile" i]',
        ]
        for sel in selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    # triple_click selects all existing text; typing replaces it
                    # This avoids the empty-value 'input' event that resets country flags
                    await el.click(click_count=3)
                    await asyncio.sleep(0.1)
                    await self._human_type(el, number)
                    for ev in ['input', 'change', 'blur']:
                        await el.dispatch_event(ev)
                    logger.info("Phone typed keyboard-only (%s) → '%s'", sel, number)
                    return True
            except Exception:
                continue
        return False

    async def _try_iti_api(self, country_code: str, local_number: str,
                            dial_code: str) -> bool:
        """
        Use intl-tel-input's JavaScript API (iti.setCountry) to set the country.
        Checks every known way the iti instance is stored — including
        window.intlTelInputGlobals (internal registry always set by all versions).
        """
        cc_lower = country_code.lower()
        result = await self.page.evaluate(f"""
            () => {{
                const tel = document.querySelector('input[type="tel"]');
                if (!tel) return 'no_tel';

                let iti = null;

                // ── Method 1: v17/v18 public API ────────────────────────────────
                if (window.intlTelInput && typeof window.intlTelInput.getInstance === 'function') {{
                    try {{ iti = window.intlTelInput.getInstance(tel); }} catch(e) {{}}
                }}

                // ── Method 2: intlTelInputGlobals — ALWAYS set by intl-tel-input ─
                // Works even in bundled/module builds where window.intlTelInput isn't exposed
                if (!iti && window.intlTelInputGlobals) {{
                    try {{
                        const id = tel.getAttribute('data-intl-tel-input-id');
                        if (id !== null) {{
                            const store = window.intlTelInputGlobals.instances;
                            // v18 uses Map; v17 uses plain object
                            iti = (store instanceof Map) ? store.get(parseInt(id)) : store[id];
                        }}
                        if (!iti && window.intlTelInputGlobals.getInstance) {{
                            iti = window.intlTelInputGlobals.getInstance(tel);
                        }}
                    }} catch(e) {{}}
                }}

                // ── Method 3: element-stored properties ─────────────────────────
                if (!iti) {{
                    for (const key of ['_intlTelInput', '__iti', '_iti', 'iti', '__intlTelInput']) {{
                        if (tel[key] && typeof tel[key].setCountry === 'function') {{
                            iti = tel[key]; break;
                        }}
                    }}
                }}

                // ── Method 4: jQuery plugin data ─────────────────────────────────
                if (!iti) {{
                    try {{
                        const jq = window.$ || window.jQuery;
                        if (jq && jq.data) iti = jq.data(tel, 'plugin_intlTelInput');
                    }} catch(e) {{}}
                }}

                if (!iti || typeof iti.setCountry !== 'function') return 'no_iti';

                try {{
                    iti.setCountry('{cc_lower}');
                    const d = iti.getSelectedCountryData && iti.getSelectedCountryData();
                    return 'ok:' + (d && d.iso2 || '?');
                }} catch(e) {{
                    return 'err:' + String(e).slice(0, 80);
                }}
            }}
        """)

        if isinstance(result, str) and result.startswith('ok'):
            logger.info("intl-tel-input JS API setCountry('%s') → %s", cc_lower, result)
            await asyncio.sleep(0.4)
            # Type the local number using keyboard ONLY — never fill() after setCountry()
            # fill() fires programmatic input event → iti resets country to default
            tel = await self.page.query_selector('input[type="tel"]')
            if not tel or not await tel.is_visible():
                return False
            # triple_click selects all → typing replaces (no empty-value input event)
            await tel.click(click_count=3)
            await asyncio.sleep(0.1)
            await self._human_type(tel, local_number)
            for ev in ['input', 'change', 'blur']:
                await tel.dispatch_event(ev)
            await asyncio.sleep(0.4)
            # Verify country wasn't overridden during typing
            shown = await self._get_shown_dial_code()
            if shown and shown != dial_code:
                logger.warning(
                    "iti.setCountry ok but typing reset country to +%s (expected +%s) — retrying setCountry",
                    shown, dial_code
                )
                # Re-apply setCountry after typing
                await self.page.evaluate(f"""
                    () => {{
                        const tel = document.querySelector('input[type="tel"]');
                        const id = tel && tel.getAttribute('data-intl-tel-input-id');
                        const store = window.intlTelInputGlobals && window.intlTelInputGlobals.instances;
                        const iti = store && (store instanceof Map ? store.get(parseInt(id)) : store[id]);
                        if (iti && iti.setCountry) iti.setCountry('{cc_lower}');
                    }}
                """)
                await asyncio.sleep(0.3)
                shown2 = await self._get_shown_dial_code()
                if shown2 and shown2 != dial_code:
                    logger.warning("setCountry retry failed (+%s vs +%s)", shown2, dial_code)
                    return False
            return True
        logger.debug("_try_iti_api: %s", result)
        return False

    async def _get_shown_dial_code(self) -> str:
        """Read the currently displayed dial code from any country picker UI."""
        return await self.page.evaluate("""
            () => {
                const sels = [
                    '.iti__selected-dial-code',     // intl-tel-input v18+
                    '.iti__dial-code',              // intl-tel-input v17
                    '.vti__country-code',           // vue-tel-input
                    '[class*="selected-dial"]',
                    '[class*="dialCode"]:not(li)',
                    '[class*="dial-code"]:not(li)',
                    '[class*="phone-code"]:not(li)',
                    '[class*="PhoneCode"]:not(li)',
                    '[class*="CountryCode"]',
                ];
                for (const s of sels) {
                    const el = document.querySelector(s);
                    if (el && el.offsetParent) {
                        return el.textContent.trim().replace('+', '').replace(/\s/g, '');
                    }
                }
                return '';
            }
        """)

    async def _fill_e164(self, e164: str, dial_code: str) -> bool:
        """
        Type the full E.164 number (e.g. +601129948836) into any visible phone input.
        Modern phone pickers (vue-tel-input, react-phone-number-input, intl-tel-input)
        auto-detect the country code from the leading + digits.

        After typing, dispatches events and verifies the displayed prefix matches.
        Returns True if the input accepted the number and the prefix looks correct.
        """
        # Find the first visible phone-type input
        for sel in ['input[type="tel"]', 'input[autocomplete="tel"]',
                    'input[name*="phone" i]', 'input[id*="phone" i]',
                    'input[placeholder*="phone" i]', 'input[placeholder*="number" i]']:
            tel_input = await self.page.query_selector(sel)
            if tel_input and await tel_input.is_visible():
                break
        else:
            return False

        try:
            # Select-all + replace so component state is fully reset
            await tel_input.click()
            await asyncio.sleep(0.2)
            await tel_input.press('Control+a')
            await asyncio.sleep(0.1)
            await tel_input.press('Delete')
            await asyncio.sleep(0.2)

            # Type the E.164 number human-speed
            await self._human_type(tel_input, e164)

            # Fire all validation events the framework might listen to
            for ev in ['input', 'change', 'blur', 'keyup']:
                await tel_input.dispatch_event(ev)
            await asyncio.sleep(0.8)   # give reactive framework time to update

            # Verify: check the displayed dial-code prefix (if any) matches expected
            shown_prefix = await self.page.evaluate("""
                () => {
                    const tries = [
                        '.iti__selected-dial-code',     // intl-tel-input
                        '.iti__dial-code',
                        '.vti__country-code',           // vue-tel-input
                        '[class*="dial-code"]',
                        '[class*="country-code"]',
                        '[class*="phone-code"]',
                        '[class*="PhoneCode"]',
                        '[class*="CountryCode"]',
                        '.selected-flag .iti__dial-code',
                    ];
                    for (const s of tries) {
                        const el = document.querySelector(s);
                        if (el) return el.textContent.trim();
                    }
                    return '';
                }
            """)

            shown_digits = shown_prefix.replace('+', '').strip()
            if shown_digits and shown_digits != dial_code:
                logger.warning(
                    "E.164 strategy: typed '%s' but prefix shows '%s' (expected +%s) — clearing and trying next",
                    e164, shown_prefix, dial_code
                )
                try:
                    await tel_input.click()
                    await tel_input.press('Control+a')
                    await tel_input.press('Delete')
                except Exception:
                    pass
                return False

            # For pickers that embed dial code in the input itself (no separate
            # display element — e.g. miex.one shadcn/cmdk picker), verify that
            # the actual input value starts with the correct dial code.
            # Without this, a React-controlled input that didn't clear properly
            # (value = "+380+601129...") would slip through as a false success.
            if not shown_digits and dial_code:
                actual = await tel_input.input_value()
                actual_clean = re.sub(r'[\s\-().+ ]', '', actual)
                if actual_clean and not actual_clean.startswith(dial_code):
                    logger.warning(
                        "E.164 strategy: input value '%s' doesn't start with +%s — "
                        "clearing and falling through to picker strategy",
                        actual[:30], dial_code
                    )
                    try:
                        await tel_input.click()
                        await tel_input.press('Control+a')
                        await tel_input.press('Delete')
                    except Exception:
                        pass
                    return False

            logger.info("E.164 strategy: filled '%s' ✓  (prefix shown: '%s')", e164, shown_prefix or 'N/A')
            return True

        except Exception as exc:
            logger.debug("E.164 fill error: %s", exc)
            return False

    async def _fill_phone_with_picker(self, local_number: str, dial_code: str,
                                       country_code: str) -> bool:
        """
        Universal phone-picker handler — works for ANY library (intl-tel-input,
        vue-tel-input, react-tel-input, react-phone-number-input, custom pickers).

        Strategy:
          1. Detect whether a country picker exists (CSS class OR position-based JS scan)
          2. Open the picker dropdown via known CSS classes OR JS click of element
             that is LEFT of input[type="tel"] on the same row
          3. Select the target country via data attribute OR text content
          4. Type the local number into the tel input
        """
        cc_lower      = country_code.lower()
        country_name  = COUNTRY_NAMES.get(country_code.upper(), '')

        # ── Step 1: Detect any country picker on page ─────────────────────────
        has_picker = await self.page.evaluate("""
            () => {
                // Known library CSS classes
                if (document.querySelector(
                    '.iti__flag-container, .iti__selected-flag, ' +
                    '.vti__dropdown, .vti__flag-wrapper, ' +
                    '.flag-dropdown, .selected-flag, ' +
                    '.PhoneInputCountry, [class*="country-selector"], ' +
                    '[class*="CountrySelector"], [class*="flag-button"], ' +
                    '[class*="FlagButton"], [class*="phone-flag"], ' +
                    '[data-slot="popover-trigger"]'
                )) return true;

                // Position-based: any clickable element to the LEFT of input[type="tel"]
                const tel = document.querySelector('input[type="tel"]');
                if (!tel) return false;
                const tr = tel.getBoundingClientRect();
                const candidates = document.querySelectorAll(
                    'button, [role="button"], div[class], span[class], select'
                );
                for (const el of candidates) {
                    if (!el.offsetParent || el === tel || el.contains(tel)) continue;
                    const r = el.getBoundingClientRect();
                    if (r.width === 0 || r.height === 0) continue;
                    const sameRow = r.top < tr.bottom && r.bottom > tr.top;
                    const isLeft  = r.right <= tr.left + 5;
                    if (sameRow && isLeft) return true;
                }
                return false;
            }
        """)

        if not has_picker:
            return False

        logger.info("Phone country picker detected — will select %s (+%s)", country_code, dial_code)

        # ── Step 2: Open the picker dropdown ─────────────────────────────────
        dropdown_opened = False

        # Try known CSS class openers first
        opener_selectors = [
            '.iti__flag-container', '.iti__selected-flag',          # intl-tel-input
            '.vti__dropdown', '.vti__flag-wrapper',                 # vue-tel-input
            '.flag-dropdown', '.selected-flag',                     # react-tel-input
            '.PhoneInputCountry',                                   # react-phone-number-input
            'button[data-slot="popover-trigger"]',                  # miex.one / shadcn popover
            '[data-slot="popover-trigger"]',
            '[class*="flag-container"]', '[class*="FlagButton"]',
            '[class*="country-selector"]', '[class*="CountrySelector"]',
            '[class*="phone-country"]',   '[class*="country-picker"]',
            '[class*="PhonePrefix"]',     '[class*="phone-prefix"]',
        ]
        for sel in opener_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await el.click()
                    await asyncio.sleep(0.8)
                    dropdown_opened = True
                    logger.info("Picker opened via CSS: %s", sel)
                    break
            except Exception:
                continue

        if not dropdown_opened:
            # JS position-based: click the element LEFT of input[type="tel"]
            opened = await self.page.evaluate("""
                () => {
                    const tel = document.querySelector('input[type="tel"]');
                    if (!tel) return false;
                    const tr = tel.getBoundingClientRect();
                    // collect candidates left of the tel input, sort by proximity
                    const hits = Array.from(document.querySelectorAll(
                        'button, [role="button"], div[class], span[class]'
                    )).filter(el => {
                        if (!el.offsetParent || el === tel || el.contains(tel) || tel.contains(el)) return false;
                        const r = el.getBoundingClientRect();
                        if (r.width === 0 || r.height === 0 || r.width > 120) return false;
                        return r.top < tr.bottom && r.bottom > tr.top && r.right <= tr.left + 5;
                    });
                    if (!hits.length) return false;
                    // click rightmost (closest to input)
                    hits.sort((a, b) => b.getBoundingClientRect().right - a.getBoundingClientRect().right);
                    hits[0].click();
                    return true;
                }
            """)
            if opened:
                await asyncio.sleep(0.8)
                dropdown_opened = True
                logger.info("Picker opened via JS position-based click")

        if not dropdown_opened:
            logger.warning("Could not open country picker — no dropdown found")
            return False

        # ── Step 3: Type in search box if present (narrow the list) ──────────
        for search_sel in [
            'input.iti__search-input', '.iti__search-input',
            'input[placeholder*="Search" i]', 'input[class*="search" i]',
            '.vti__search-box', 'input[type="search"]',
        ]:
            try:
                sb = await self.page.query_selector(search_sel)
                if sb and await sb.is_visible():
                    await sb.fill('')
                    # Search by country name (unambiguous), not dial code number
                    query = country_name[:5] if country_name else cc_lower
                    await sb.type(query, delay=60)
                    await asyncio.sleep(0.5)
                    logger.debug("Search box filled: '%s'", query)
                    break
            except Exception:
                continue

        # ── Step 4: Select country using Playwright NATIVE click ─────────────
        # IMPORTANT: We use Playwright's element.click() NOT evaluate()+DOM click().
        # intl-tel-input listens to 'mousedown' on list items; a DOM .click() only
        # fires the 'click' event and is silently ignored. Playwright's click()
        # generates the full mouse event sequence (mousedown→mouseup→click).
        country_el = None

        # Priority 1: ISO2 data attribute (unique per country)
        for attr in [f'[data-country-code="{cc_lower}"]', f'[data-iso2="{cc_lower}"]',
                     f'[data-code="{cc_lower}"]', f'[data-value="{cc_lower}"]']:
            el = await self.page.query_selector(attr)
            if el:
                country_el = el
                break

        # Priority 2: visible element with matching dial code
        if not country_el and dial_code:
            els = await self.page.query_selector_all(f'[data-dial-code="{dial_code}"]')
            for el in els:
                try:
                    if await el.is_visible():
                        country_el = el
                        break
                except Exception:
                    pass

        # Priority 3: text content match in visible list items
        if not country_el and country_name:
            for list_sel in ['li', '[role="option"]', '[class*="country"]', '[class*="option"]']:
                els = await self.page.query_selector_all(list_sel)
                for el in els:
                    try:
                        if not await el.is_visible():
                            continue
                        text = (await el.inner_text() or '')
                        if country_name.lower() in text.lower():
                            country_el = el
                            break
                    except Exception:
                        pass
                if country_el:
                    break

        if not country_el:
            logger.warning("Country %s not found in dropdown — closing and falling through", country_code)
            await self.page.keyboard.press('Escape')
            await asyncio.sleep(0.3)
            return False

        # Scroll into view inside the dropdown scroll container, then click natively
        try:
            await self.page.evaluate(
                "el => el.scrollIntoView({block: 'nearest', behavior: 'instant'})",
                country_el
            )
            await asyncio.sleep(0.15)
        except Exception:
            pass

        try:
            await country_el.click(timeout=3000)
            logger.info("Country %s (+%s) clicked via Playwright native click", country_code, dial_code)
        except Exception as e:
            # Visibility timeout — force click bypasses the check
            try:
                await country_el.click(force=True, timeout=2000)
                logger.info("Country %s clicked via force click", country_code)
            except Exception:
                logger.warning("Country click failed (%s) — falling through", e)
                await self.page.keyboard.press('Escape')
                return False

        await asyncio.sleep(0.6)

        # ── Verify the correct country is now showing ─────────────────────────
        # This is critical — if the click didn't actually select the right country,
        # typing the local number would produce the wrong full number.
        shown = await self._get_shown_dial_code()
        if shown and shown != dial_code:
            logger.warning(
                "Picker: clicked country %s but dial code shows +%s (expected +%s) — "
                "closing and falling through to E.164 strategy",
                country_code, shown, dial_code
            )
            # Close dropdown if still open and bail out
            await self.page.keyboard.press('Escape')
            await asyncio.sleep(0.2)
            return False

        logger.info("Country %s (+%s) selected and verified ✓", country_code, dial_code)

        # ── Step 5: Type local number — keyboard ONLY, never fill() ─────────
        tel_input = await self.page.query_selector('input[type="tel"]')
        if not tel_input or not await tel_input.is_visible():
            return False

        # Some pickers (e.g. miex.one shadcn/cmdk) insert the dial code directly
        # into the tel input after country selection (value = "+60").
        # In that case triple_click would SELECT and DELETE the "+60" prefix!
        # Detect this: if current value already starts with the dial code, just
        # move cursor to end and append the local number.
        current_val = await tel_input.input_value()
        dial_prefix = f"+{dial_code}"
        if dial_code and current_val.replace(' ', '').replace('-', '').startswith(dial_prefix.replace(' ', '')):
            logger.info(
                "Picker already inserted dial code '%s' into input — appending local number",
                current_val.strip()
            )
            await tel_input.click()
            await tel_input.press('End')
            await asyncio.sleep(0.1)
            await self._human_type(tel_input, local_number)
        else:
            # Standard case: triple_click selects all existing text; typing replaces it.
            # This avoids the intermediate empty-value 'input' event that resets the
            # country flag back to default.
            await tel_input.click(click_count=3)
            await asyncio.sleep(0.1)
            await self._human_type(tel_input, local_number)

        for ev in ['input', 'change', 'blur']:
            await tel_input.dispatch_event(ev)

        logger.info("Phone picker fill done: country=%s local='%s'", country_code, local_number)
        return True

    # Keep old name as alias so existing call sites don't break
    async def _fill_intl_tel_input(self, local_number: str, dial_code: str,
                                    country_code: str) -> bool:
        return await self._fill_phone_with_picker(local_number, dial_code, country_code)

    async def _fill_tel_input(self, number: str) -> bool:
        """Try all phone-related input selectors and fill with given number (keyboard-only)."""
        selectors = [
            'input[type="tel"]',
            'input[autocomplete="tel"]',
            'input[name*="phone" i]', 'input[name*="mobile" i]', 'input[name*="tel" i]',
            'input[id*="phone" i]',   'input[id*="mobile" i]',
            'input[placeholder*="phone" i]', 'input[placeholder*="mobile" i]',
            'input[placeholder*="number" i]', 'input[placeholder*="Phone" i]',
            'input[aria-label*="phone" i]',  'input[aria-label*="mobile" i]',
            'input[aria-label*="number" i]',
            'input[data-field="phone"]', 'input[data-field="mobile"]',
        ]
        for sel in selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    # Never use fill() on phone inputs — it triggers reactive-state resets
                    await el.click(click_count=3)
                    await asyncio.sleep(0.1)
                    await self._human_type(el, number)
                    await el.dispatch_event('input')
                    await el.dispatch_event('change')
                    await el.dispatch_event('blur')
                    logger.info("Phone input filled (%s) → '%s'", sel, number)
                    return True
            except Exception:
                continue
        return False

    async def _select_country_code_dropdown(self, dial_code: str, country_code: str):
        """Try multiple strategies to select country code in a dropdown."""
        # Strategy 1: <select> elements
        select_selectors = [
            'select[name*="country" i]', 'select[id*="country" i]',
            'select[name*="code" i]',    'select[id*="code" i]',
            'select[name*="phone" i]',   'select[id*="phone" i]',
            'select[aria-label*="country" i]', 'select[aria-label*="code" i]',
            'select[name*="prefix" i]',  'select[id*="prefix" i]',
            'select[name*="dial" i]',
        ]
        for sel in select_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    for val in [f'+{dial_code}', dial_code, country_code, country_code.lower()]:
                        try:
                            await el.select_option(value=val)
                            logger.info("Country code selected via select: +%s", dial_code)
                            return
                        except Exception:
                            pass
                    # Try by label text
                    try:
                        await el.select_option(label=f'+{dial_code}')
                        return
                    except Exception:
                        pass
            except Exception:
                continue

        # Strategy 2: Custom flag/country picker dropdowns
        flag_selectors = [
            f'[data-dial-code="{dial_code}"]',
            f'[data-country-code="{country_code.lower()}"]',
            f'[data-value="+{dial_code}"]',
            f'[data-country="{country_code.lower()}"]',
            f'[data-phone-code="{dial_code}"]',
            f'[data-iso2="{country_code.lower()}"]',
            f'li[data-dial-code="{dial_code}"]',
        ]
        for sel in flag_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el:
                    await el.click()
                    logger.info("Country code selected via flag picker: +%s", dial_code)
                    return
            except Exception:
                continue

        # Strategy 3: Open the dropdown then click the right item
        dropdown_openers = [
            '.phone-code', '.country-code', '.flag-dropdown', '.iti__flag-container',
            '[class*="country-select"]', '[class*="phone-prefix"]', '[class*="dial-code"]',
            '[class*="CountryCode"]', '[class*="PhonePrefix"]',
        ]
        for sel in dropdown_openers:
            try:
                opener = await self.page.query_selector(sel)
                if opener and await opener.is_visible():
                    await opener.click()
                    await asyncio.sleep(0.5)
                    # Now try to click the right country in the opened list
                    for item_sel in [
                        f'li[data-dial-code="{dial_code}"]',
                        f'[data-country-code="{country_code.lower()}"]',
                        f'li:has-text("+{dial_code}")',
                    ]:
                        item = await self.page.query_selector(item_sel)
                        if item:
                            await item.click()
                            logger.info("Country code selected via dropdown opener: +%s", dial_code)
                            return
                    # Close dropdown if nothing matched
                    await self.page.keyboard.press('Escape')
            except Exception:
                continue

    @staticmethod
    def _extract_local_number(phone: str, dial_code: str) -> str:
        """Strip country code from phone number to get local portion."""
        phone = re.sub(r'[\s\-\(\)\.]+', '', phone)  # remove formatting
        if phone.startswith('+'):
            phone = phone[1:]
        if dial_code and phone.startswith(dial_code):
            return phone[len(dial_code):]
        return phone

    @staticmethod
    def _parse_phone(phone: str, country_code: str) -> tuple:
        """
        Parse phone number and return (dial_code_str, local_number_str).

        IMPORTANT: always trusts country_code over phonenumbers' auto-detection.
        phonenumbers can mis-detect the country when the local number starts with
        a digit that matches another country's dial code (e.g. MY '1129948836'
        starts with '1' → phonenumbers returns +1/US instead of +60/MY).
        """
        phone_clean = re.sub(r'[\s\-\(\)\.]+', '', phone)

        # Ground truth dial code from our explicit country_code parameter
        expected_dial = COUNTRY_DIAL_CODES.get(country_code.upper(), '')

        if _PHONENUMBERS_AVAILABLE:
            # Try parsing the number as E.164 if it already has a '+' prefix
            if phone_clean.startswith('+'):
                try:
                    parsed = _pn.parse(phone_clean, None)
                    dial_code    = str(parsed.country_code)
                    local_number = str(parsed.national_number)
                    # Trust this result only if dial matches expected country
                    if not expected_dial or dial_code == expected_dial:
                        logger.info("phonenumbers parsed E.164: +%s %s", dial_code, local_number)
                        return dial_code, local_number
                except Exception:
                    pass

            # Parse with region hint — but ONLY trust if the result's dial code
            # matches what we expect for the given country_code.
            # phonenumbers can incorrectly pick +1 (US) when the local number
            # starts with '1', even when region='MY'.
            try:
                parsed = _pn.parse(phone_clean, country_code)
                dial_code    = str(parsed.country_code)
                local_number = str(parsed.national_number)
                if not expected_dial or dial_code == expected_dial:
                    logger.info("phonenumbers parsed: +%s %s (cc=%s)", dial_code, local_number, country_code)
                    return dial_code, local_number
                else:
                    logger.warning(
                        "phonenumbers returned +%s for cc=%s but expected +%s — ignoring and using dict",
                        dial_code, country_code, expected_dial
                    )
            except Exception:
                pass

        # Fallback: manual dict
        dial_code = COUNTRY_DIAL_CODES.get(country_code.upper(), '')
        local_number = FormFiller._extract_local_number(phone_clean, dial_code)
        return dial_code, local_number

    # ── Confirm password ───────────────────────────────────────────────────────

    async def check_confirm_password(self) -> bool:
        selectors = [
            'input[name*="confirm" i]', 'input[id*="confirm" i]',
            'input[placeholder*="confirm" i]', 'input[name*="repeat" i]',
            'input[name*="retype" i]',   'input[id*="repeat" i]',
            'input[name*="password2"]',  'input[id*="password2"]',
            'input[name*="pass2"]',
        ]
        password = self.user_data.get('password', '')
        for sel in selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await el.click()
                    await el.fill('')
                    await self._human_type(el, password)
                    logger.debug("Confirm-password field filled")
                    return True
            except Exception:
                continue
        return False

    # ── Human typing ──────────────────────────────────────────────────────────

    async def _human_type(self, element, text: str):
        for char in text:
            await element.type(char, delay=random.randint(45, 110))

    # ── Field classifier ──────────────────────────────────────────────────────

    @staticmethod
    def _classify(combined: str, inp_type: str) -> str | None:
        if inp_type == 'email':
            return 'email'
        if inp_type == 'password':
            return 'password'
        if inp_type == 'tel':
            return 'phone'

        combined = combined.lower()
        for key, keywords in FIELD_MAP.items():
            if any(kw in combined for kw in keywords):
                return key
        return None
