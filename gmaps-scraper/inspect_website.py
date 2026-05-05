import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(locale="en-US")
        url = "https://www.google.com/maps/place/Leticias+Restaurant/data=!4m7!3m6!1s0x89c25fc7b163c1ff:0x43f5143d35375f05!8m2!3d40.748968!4d-73.8633132!16s%2Fg%2F11cry9vy43!19sChIJ_8FjscdfwokRBV83NT0U9UM?authuser=0&hl=bn&rclk=1"
        await page.goto(url, wait_until="networkidle")
        
        selector = 'a[data-item-id="authority"], [data-item-id="authority"] a, a[data-tooltip*="ebsite"], a[aria-label*="ebsite"]'
        
        try:
            el = page.locator(selector).first
            await el.wait_for(timeout=3000)
            href = await el.get_attribute("href")
            print(f"Result from extractor logic: {href}")
        except Exception as e:
            print(f"Extractor logic failed: {e}")
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
