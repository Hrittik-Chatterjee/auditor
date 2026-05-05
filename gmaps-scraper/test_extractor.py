import asyncio
from playwright.async_api import async_playwright
import re

async def test_selectors():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page()
        # Navigate to a known restaurant in Queens that has a website
        url = "https://www.google.com/maps/place/Taverna+Kyclades/@40.7744318,-73.910543,17z/data=!3m1!4b1!4m6!3m5!1s0x89c25f6168e3678b:0x5e2ea85bf777ee62!8m2!3d40.7744318!4d-73.910543!16s%2Fm%2F0104m65n?entry=ttu"
        
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_selector('h1', timeout=10000)
        
        # Test original selector
        original = await page.locator('[data-item-id="authority"] a').get_attribute('href')
        print(f"Original selector ([data-item-id='authority'] a): {original}")
        
        # Test alternative: a[data-item-id="authority"]
        alt1 = await page.locator('a[data-item-id="authority"]').get_attribute('href')
        print(f"Alt 1 (a[data-item-id='authority']): {alt1}")
        
        # Test alternative: aria-label containing 'Website' or 'website'
        try:
            alt2 = await page.locator('a[aria-label*="Website"], a[aria-label*="website"]').first.get_attribute('href')
            print(f"Alt 2 (aria-label): {alt2}")
        except Exception as e:
            print(f"Alt 2 failed: {e}")
            
        # Test alternative: Open website tooltip
        try:
            alt3 = await page.locator('a[data-tooltip*="website"], a[data-tooltip*="Website"]').first.get_attribute('href')
            print(f"Alt 3 (data-tooltip): {alt3}")
        except Exception:
            print("Alt 3 failed")
            
        await browser.close()

if __name__ == "__main__":
    asyncio.run(test_selectors())
