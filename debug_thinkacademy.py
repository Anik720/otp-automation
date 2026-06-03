"""
Diagnostic script — dumps Think Academy login page input structure.
Run with: python debug_thinkacademy.py
"""
import asyncio
from playwright.async_api import async_playwright

URL = "https://touch.thethinkacademy.com/login?successUrl=%2Fevaluation&triggerSource=jump-header"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={'width': 1366, 'height': 768},
            locale='en-US',
        )
        page = await ctx.new_page()

        print(f"\n[1] Navigating to: {URL}")
        await page.goto(URL, wait_until='domcontentloaded', timeout=30000)
        await asyncio.sleep(3)  # Let JS render

        print(f"\n[2] Final URL: {page.url}")
        print(f"[2] Title: {await page.title()}")

        # Dump ALL inputs on the page
        inputs = await page.evaluate("""
            () => {
                return Array.from(document.querySelectorAll('input')).map(el => ({
                    type:        el.type,
                    name:        el.name,
                    id:          el.id,
                    placeholder: el.placeholder,
                    className:   el.className,
                    autocomplete: el.autocomplete,
                    maxlength:   el.maxLength,
                    ariaLabel:   el.getAttribute('aria-label'),
                    dataField:   el.getAttribute('data-field'),
                    visible:     el.offsetParent !== null && el.getBoundingClientRect().height > 0,
                    value:       el.value,
                    parentClass: el.parentElement ? el.parentElement.className : '',
                    grandpaClass: el.parentElement && el.parentElement.parentElement
                                  ? el.parentElement.parentElement.className : '',
                }));
            }
        """)

        print(f"\n[3] All inputs found ({len(inputs)}):")
        for i, inp in enumerate(inputs):
            print(f"\n  Input #{i+1}:")
            for k, v in inp.items():
                if v not in (None, '', -1, 0, False):
                    print(f"    {k}: {v!r}")

        # Dump all buttons
        buttons = await page.evaluate("""
            () => {
                return Array.from(document.querySelectorAll('button, [role="button"], input[type="submit"]')).map(el => ({
                    tag:     el.tagName,
                    type:    el.type,
                    text:    el.innerText.trim().slice(0, 80),
                    id:      el.id,
                    className: el.className,
                    visible: el.offsetParent !== null,
                    enabled: !el.disabled,
                }));
            }
        """)

        print(f"\n[4] All buttons/submit elements ({len(buttons)}):")
        for b in buttons:
            if b.get('visible'):
                print(f"  [{b['tag']}] text={b['text']!r} id={b['id']!r} enabled={b['enabled']}")

        # Check page text snippet (first 1000 chars)
        body_text = await page.evaluate("() => document.body ? document.body.innerText.slice(0, 2000) : ''")
        print(f"\n[5] Page text (first 2000 chars):\n{body_text}")

        # Save screenshot
        await page.screenshot(path='thinkacademy_debug.png', full_page=False)
        print("\n[6] Screenshot saved: thinkacademy_debug.png")

        await browser.close()

asyncio.run(main())
