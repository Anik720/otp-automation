"""
DOM Inspector — runs Playwright against each test site and dumps:
  - What phone input exists (type, name, id, placeholder, class)
  - What country picker library is used
  - What tab/toggle switcher for phone login exists
  - What CAPTCHA is present
  - What submit buttons exist

Run: python inspect_sites.py
"""
import asyncio
import json
from playwright.async_api import async_playwright

SITES = [
    {
        'name': 'miex.one',
        'url': 'https://app.miex.one/en/sign-up?type=phone',
    },
    {
        'name': 'Think Academy',
        'url': 'https://touch.thethinkacademy.com/login?successUrl=%2Fevaluation&triggerSource=jump-header',
    },
    {
        'name': 'SiTickets',
        'url': 'https://www.sitickets.com/my-account/profile',
    },
    {
        'name': 'iTalki',
        'url': 'https://www.italki.com/',
    },
]

INSPECT_JS = """
() => {
    const result = {};

    // ── 1. All visible inputs ────────────────────────────────────────────────
    result.inputs = Array.from(document.querySelectorAll('input')).filter(el => {
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && el.offsetParent !== null;
    }).map(el => ({
        type:        el.type,
        name:        el.name,
        id:          el.id,
        placeholder: el.placeholder,
        cls:         el.className.slice(0, 80),
        autocomplete:el.autocomplete,
        ariaLabel:   el.getAttribute('aria-label'),
        maxLength:   el.maxLength,
        value:       el.value.slice(0, 30),
    }));

    // ── 2. intl-tel-input detection ─────────────────────────────────────────
    result.iti = {
        wrapperFound:   !!document.querySelector('.iti'),
        flagContainer:  !!document.querySelector('.iti__flag-container, .iti__selected-flag'),
        searchInput:    !!document.querySelector('.iti__search-input'),
        globalsFound:   !!window.intlTelInputGlobals,
        instanceCount:  window.intlTelInputGlobals
            ? (window.intlTelInputGlobals.instances instanceof Map
                ? window.intlTelInputGlobals.instances.size
                : Object.keys(window.intlTelInputGlobals.instances || {}).length)
            : 0,
        itiIds: Array.from(document.querySelectorAll('[data-intl-tel-input-id]'))
                     .map(el => el.getAttribute('data-intl-tel-input-id')),
        selectedDialCode: (document.querySelector('.iti__selected-dial-code') || {}).textContent || '',
    };

    // ── 3. vue-tel-input / react-tel-input detection ─────────────────────────
    result.vueTelInput    = !!document.querySelector('.vti__dropdown, .vti__input');
    result.reactTelInput  = !!document.querySelector('.flag-dropdown, .react-tel-input');
    result.phoneInputLib  = !!document.querySelector('.PhoneInputCountry, .PhoneInput');

    // ── 4. Tab / login-type switchers ────────────────────────────────────────
    const tabTexts = [];
    document.querySelectorAll('[role="tab"], .tab-item, [class*="tab"], [class*="Tab"]').forEach(el => {
        if (el.offsetParent && el.getBoundingClientRect().height < 80) {
            const t = el.textContent.trim().slice(0, 60);
            if (t) tabTexts.push({text: t, cls: el.className.slice(0, 60), tag: el.tagName});
        }
    });
    result.tabs = tabTexts.slice(0, 10);

    // ── 5. All visible buttons ───────────────────────────────────────────────
    result.buttons = Array.from(document.querySelectorAll('button, [role="button"], input[type="submit"]'))
        .filter(el => el.offsetParent && el.getBoundingClientRect().height > 0)
        .map(el => ({
            text: el.textContent.trim().slice(0, 60) || el.value,
            type: el.type,
            cls:  el.className.slice(0, 60),
            id:   el.id,
        })).slice(0, 15);

    // ── 6. CAPTCHA ───────────────────────────────────────────────────────────
    result.captcha = {
        recaptchaV2:  !!document.querySelector('.g-recaptcha, iframe[src*="recaptcha"]'),
        recaptchaV3:  typeof grecaptcha !== 'undefined' && !!grecaptcha.execute,
        hcaptcha:     !!document.querySelector('.h-captcha, iframe[src*="hcaptcha"]'),
        turnstile:    !!document.querySelector('.cf-turnstile, [data-sitekey]'),
    };

    // ── 7. Forms ─────────────────────────────────────────────────────────────
    result.forms = Array.from(document.querySelectorAll('form')).map(f => ({
        id:     f.id,
        action: f.action,
        method: f.method,
        cls:    f.className.slice(0, 60),
    }));

    // ── 8. Page URL + title ──────────────────────────────────────────────────
    result.url   = location.href;
    result.title = document.title;

    return result;
}
"""


def safe_print(s):
    print(s.encode('ascii', 'replace').decode())


async def inspect_site(page, site):
    safe_print(f"\n{'='*60}")
    safe_print(f"  {site['name']}  ({site['url']})")
    safe_print('='*60)
    fname = f"inspect_{site['name'].replace(' ', '_').replace('/', '_')}.json"
    try:
        await page.goto(site['url'], wait_until='domcontentloaded', timeout=30000)
        await asyncio.sleep(4)
        data = await page.evaluate(INSPECT_JS)

        # Save JSON FIRST before any printing that might fail
        with open(fname, 'w', encoding='utf-8') as fp:
            json.dump(data, fp, indent=2, ensure_ascii=False)
        safe_print(f"  [saved {fname}]")

        safe_print(f"Final URL : {data['url']}")
        safe_print(f"Title     : {data['title']}")

        safe_print(f"\n-- INPUTS ({len(data['inputs'])}) --")
        for inp in data['inputs']:
            safe_print(f"  type={inp['type']:<8} name={str(inp['name']):<25} "
                       f"id={str(inp['id']):<20} ph={repr(inp['placeholder'][:30])} "
                       f"cls={inp['cls'][:50]}")

        safe_print(f"\n-- intl-tel-input --")
        iti = data['iti']
        safe_print(f"  .iti wrapper      : {iti['wrapperFound']}")
        safe_print(f"  flagContainer     : {iti['flagContainer']}")
        safe_print(f"  searchInput       : {iti['searchInput']}")
        safe_print(f"  intlTelInputGlobals: {iti['globalsFound']}  ({iti['instanceCount']} instances)")
        safe_print(f"  data-iti-id attrs : {iti['itiIds']}")
        safe_print(f"  selected dial     : {repr(iti['selectedDialCode'])}")
        safe_print(f"  vue-tel-input     : {data['vueTelInput']}")
        safe_print(f"  react-tel-input   : {data['reactTelInput']}")
        safe_print(f"  PhoneInput*       : {data['phoneInputLib']}")

        safe_print(f"\n-- TABS --")
        for t in data['tabs']:
            safe_print(f"  <{t['tag']}> {repr(t['text'])} cls={t['cls'][:50]}")

        safe_print(f"\n-- BUTTONS --")
        for b in data['buttons'][:10]:
            safe_print(f"  {repr(b['text'][:50]):<55} type={b['type']:<12} id={b['id']}")

        safe_print(f"\n-- CAPTCHA --")
        active = [k for k, v in data['captcha'].items() if v]
        safe_print(f"  {active if active else 'none detected'}")

        safe_print(f"\n-- FORMS --")
        for fm in data['forms']:
            safe_print(f"  id={fm['id']:<20} action={fm['action'][:60]}")

    except Exception as e:
        safe_print(f"  ERROR: {e}")
        try:
            with open(fname, 'w', encoding='utf-8') as fp:
                json.dump({'error': str(e), 'url': site['url']}, fp)
        except Exception:
            pass


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False, args=[
            '--disable-blink-features=AutomationControlled',
            '--no-sandbox',
        ])
        ctx = await browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            viewport={'width': 1366, 'height': 768},
        )
        page = await ctx.new_page()

        for site in SITES:
            await inspect_site(page, site)

        await browser.close()
        print("\nDone. Check inspect_*.json files for full details.")


if __name__ == '__main__':
    asyncio.run(main())
