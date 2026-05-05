import asyncio
import random
import os
from urllib.parse import quote_plus
import re

from playwright.async_api import async_playwright
from playwright_stealth import Stealth

from extractor import extract_listing
from captcha import solve_google_captcha


def load_proxies(filepath="proxies.txt"):
    """Load proxies from a file, each line as host:port"""
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r") as f:
        lines = [line.strip() for line in f if line.strip()]
    # Format expected by Playwright: {"server": "http://host:port"}
    return [{"server": f"http://{proxy}"} for proxy in lines]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


async def _scroll_to_load(page, panel_selector: str, target: int) -> list[str]:
    """Scroll results panel, collect listing hrefs until target count or end."""
    seen: set[str] = set()
    stale_rounds = 0

    while len(seen) < target and stale_rounds < 5:
        # collect current visible links
        links = await page.locator('a[href*="/maps/place/"]').all()
        before = len(seen)
        for link in links:
            href = await link.get_attribute("href")
            if href:
                if "hl=" in href:
                    href = re.sub(r'hl=[a-zA-Z-]+', 'hl=en', href)
                elif "?" in href:
                    href += "&hl=en"
                else:
                    href += "?hl=en"
                seen.add(href)

        if len(seen) == before:
            stale_rounds += 1
        else:
            stale_rounds = 0

        # check for "end of list" indicator
        end = await page.locator('span.HlvSq').count()
        if end > 0:
            break

        # scroll the panel
        try:
            await page.locator(panel_selector).evaluate(
                "el => el.scrollBy(0, 800)"
            )
        except Exception:
            pass

        await page.wait_for_timeout(random.randint(700, 1200))

    return list(seen)[:target]


async def scrape(
    query: str,
    location: str,
    max_results: int = 20,
    headless: bool = True,
    progress_callback=None,
    proxies=None,  # Optional list of proxy dicts, if None loads from proxies.txt
    user_data_dir=None,  # Optional persistent user data directory
) -> list[dict]:
    search_term = quote_plus(f"{query} {location}")
    url = f"https://www.google.com/maps/search/{search_term}?hl=en"

    async def _emit(msg: str):
        print(msg)
        if progress_callback:
            await progress_callback(msg)

    results = []

    # Load proxies if not provided
    if proxies is None:
        proxies = load_proxies()

    async with async_playwright() as pw:
        # Select a random proxy if any are available
        proxy_config = random.choice(proxies) if proxies else None

        browser = await pw.chromium.launch(
            headless=headless,
            proxy=proxy_config,
        )
        # Use persistent context if user_data_dir is provided, else regular context
        if user_data_dir:
            ctx = await browser.new_context(
                user_agent=random.choice(USER_AGENTS),
                viewport={"width": 1280, "height": 900},
                locale="en-US",
                user_data_dir=user_data_dir,
            )
        else:
            ctx = await browser.new_context(
                user_agent=random.choice(USER_AGENTS),
                viewport={"width": 1280, "height": 900},
                locale="en-US",
            )
        page = await ctx.new_page()
        await Stealth().apply_stealth_async(page)

        await _emit("  Navigating to Google Maps...")
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except Exception:
            pass # Ignore timeouts if the page partially loaded

        # Check and solve CAPTCHA if present
        await solve_google_captcha(page, emit_func=_emit)

        # dismiss consent/cookie banner if present
        try:
            await page.locator('button[aria-label*="Accept"]').first.click(timeout=3000)
        except Exception:
            pass

        panel_selector = 'div[role="feed"]'
        await _emit(f"  Scrolling results panel (target: {max_results})...")
        hrefs = await _scroll_to_load(page, panel_selector, max_results)
        await _emit(f"  Found {len(hrefs)} listings. Extracting details...")

        for i, href in enumerate(hrefs, 1):
            try:
                try:
                    await page.goto(href, wait_until="domcontentloaded", timeout=20000)
                except Exception:
                    pass # Ignore timeout if partially loaded
                data = await extract_listing(page)
                results.append(data)
                await _emit(f"  [{i}/{len(hrefs)}] {data.get('name', 'unknown')}")
            except Exception as e:
                await _emit(f"  [{i}/{len(hrefs)}] ERROR: {e}")
                results.append({"google_maps_url": href, "error": str(e)})

            await page.wait_for_timeout(random.randint(800, 1500))

        await browser.close()

    return results
