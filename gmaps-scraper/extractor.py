import re
import asyncio
from playwright.async_api import Page


async def _safe_text(page: Page, selector: str) -> str | None:
    try:
        el = page.locator(selector).first
        await el.wait_for(timeout=3000)
        return (await el.inner_text()).strip() or None
    except Exception:
        return None


async def _safe_attr(page: Page, selector: str, attr: str) -> str | None:
    try:
        el = page.locator(selector).first
        await el.wait_for(timeout=3000)
        return await el.get_attribute(attr)
    except Exception:
        return None


def _parse_coords(url: str) -> tuple[float | None, float | None]:
    match = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", url)
    if match:
        return float(match.group(1)), float(match.group(2))
    return None, None


async def extract_listing(page: Page) -> dict:
    url = page.url
    lat, lng = _parse_coords(url)

    name = await _safe_text(page, "h1.DUwDvf")

    category = await _safe_text(page, "button.DkEaL")

    address = await _safe_text(
        page, '[data-item-id="address"] .Io6YTe'
    )

    phone = await _safe_text(
        page, '[data-item-id^="phone"] .Io6YTe'
    )

    website = await _safe_attr(
        page, 
        'a[data-item-id="authority"], [data-item-id="authority"] a, a[data-tooltip*="ebsite"], a[aria-label*="ebsite"]', 
        "href"
    )

    # rating: aria-label like "4.5 stars"
    rating_raw = await _safe_attr(
        page, 'span[aria-label*="stars"]', "aria-label"
    )
    rating = None
    if rating_raw:
        m = re.search(r"([\d.]+)\s+stars?", rating_raw)
        rating = float(m.group(1)) if m else None

    # review count: aria-label like "1,234 reviews"
    reviews_raw = await _safe_attr(
        page, 'button[aria-label*="reviews"]', "aria-label"
    )
    review_count = None
    if reviews_raw:
        m = re.search(r"([\d,]+)\s+reviews?", reviews_raw)
        review_count = int(m.group(1).replace(",", "")) if m else None

    # hours: collect all rows from the hours table
    hours = None
    try:
        rows = await page.locator(
            'table.eK4R0e tr'
        ).all()
        if rows:
            parts = []
            for row in rows:
                txt = (await row.inner_text()).strip().replace("\t", " ")
                if txt:
                    parts.append(txt)
            hours = " | ".join(parts) if parts else None
    except Exception:
        pass

    return {
        "name": name,
        "category": category,
        "address": address,
        "phone": phone,
        "website": website,
        "rating": rating,
        "review_count": review_count,
        "latitude": lat,
        "longitude": lng,
        "hours": hours,
        "google_maps_url": url,
    }
