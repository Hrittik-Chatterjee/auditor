import os
import re
import urllib.parse
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup

# Global client for reusing connections where possible
_timeout = httpx.Timeout(10.0, connect=5.0)

def extract_deep_info(html: str) -> dict:
    soup = BeautifulSoup(html, 'html.parser')
    text = soup.get_text(separator=' ', strip=True)
    
    emails = set()
    for a in soup.find_all('a', href=True):
        href = a['href']
        if href.startswith('mailto:'):
            emails.add(href.replace('mailto:', '').split('?')[0].strip().lower())
    
    email_matches = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    for e in email_matches:
        if not e.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp')):
            emails.add(e.lower())
    
    socials = set()
    social_domains = ['facebook.com', 'instagram.com', 'linkedin.com', 'twitter.com', 'x.com']
    for a in soup.find_all('a', href=True):
        href = a['href'].lower()
        for domain in social_domains:
            if domain in href and 'share' not in href and 'tweet' not in href:
                socials.add(a['href'])

    built_by_agency = None
    footers = soup.find_all('footer')
    footer_text = ""
    for f in footers:
        footer_text += f.get_text(separator=' ', strip=True).lower() + " "
    
    if not footer_text:
        text_len = len(text)
        footer_text = text[int(text_len * 0.9):].lower()
    
    agency_keywords = ["website by", "designed by", "developed by", "powered by"]
    for kw in agency_keywords:
        if kw in footer_text:
            idx = footer_text.find(kw)
            built_by_agency = footer_text[idx:idx+50].strip()
            # truncate nicely
            built_by_agency = built_by_agency.split('|')[0].split('-')[0].strip()
            break

    return {
        "owner_contact": ", ".join(emails) if emails else None,
        "social_profiles": ", ".join(socials) if socials else None,
        "built_by_agency": built_by_agency
    }


async def check_website_status(url: str) -> dict:
    """
    Checks if a website is up, detects its tech stack, and checks basic SEO tags.
    Implements a smart URL fallback (e.g. adding https://www.) if the original map URL fails.
    """
    target_url = url
    response = None
    bad_map_url = False

    async def attempt_fetch(test_url: str):
        try:
            async with httpx.AsyncClient(timeout=_timeout, verify=False, follow_redirects=True) as client:
                res = await client.get(test_url, headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.5'
                })
                res.raise_for_status()
                return res
        except Exception:
            return None

    # 1. Try the exact URL
    response = await attempt_fetch(target_url)

    # 2. Smart Retry
    if not response:
        try:
            parsed = urlparse(url)
            base_host = re.sub(r'^www\.', '', parsed.hostname or '')
            if base_host:
                secure_fallback = f"https://www.{base_host}{parsed.path}"
                response = await attempt_fetch(secure_fallback)
                if response:
                    target_url = secure_fallback
                    bad_map_url = True
        except Exception:
            pass

    # 3. Complete failure
    if not response:
        return {
            "is_up": 0, "has_ssl": 0, "tech_stack": "Unknown", 
            "seo_issues": "", "working_url": None, "bad_map_url": 0,
            "owner_contact": None, "social_profiles": None, "built_by_agency": None
        }

    # 4. Extract Stack & SEO
    server_header = response.headers.get('server', '').lower()
    powered_by = response.headers.get('x-powered-by', '').lower()

    tech_stack = 'Custom/Unknown'
    if 'nginx' in server_header and 'php' in powered_by:
        tech_stack = 'Likely WordPress/PHP'
    if 'squarespace' in server_header:
        tech_stack = 'Squarespace'
    if 'cloudflare' in server_header:
        tech_stack = 'Cloudflare (Protected)'
    if 'next.js' in powered_by:
        tech_stack = 'Next.js'
    if 'wix' in server_header or response.headers.get('x-wix-request-id'):
        tech_stack = 'Wix'

    seo_issues = []
    html = response.text
    soup = BeautifulSoup(html, 'html.parser')

    title = soup.find('title')
    if not title or not title.string or not title.string.strip():
        seo_issues.append("Missing/Empty <title> Tag")

    desc = soup.find('meta', attrs={'name': lambda x: x and x.lower() == 'description'})
    if not desc or not desc.get('content') or not desc.get('content').strip():
        seo_issues.append("Missing/Empty Meta Description")

    is_https = target_url.startswith('https') or str(response.url).startswith('https')

    deep_info = extract_deep_info(html)

    return {
        "is_up": 1,
        "has_ssl": 1 if is_https else 0,
        "tech_stack": tech_stack,
        "seo_issues": ", ".join(seo_issues) if seo_issues else None,
        "working_url": target_url,
        "bad_map_url": 1 if bad_map_url else 0,
        **deep_info
    }

async def get_mobile_metrics(url: str) -> dict:
    """
    Pings the Google PageSpeed Insights API.
    """
    api_key = os.getenv("PAGESPEED_API_KEY")
    if not api_key:
        return {}

    encoded_url = urllib.parse.quote_plus(url)
    api_url = f"https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url={encoded_url}&strategy=mobile&key={api_key}"

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.get(api_url)
            res.raise_for_status()
            data = res.json()

        lighthouse = data.get("lighthouseResult", {})
        categories = lighthouse.get("categories", {})
        audits = lighthouse.get("audits", {})

        perf = categories.get("performance", {}).get("score")
        acc = categories.get("accessibility", {}).get("score")
        cls = audits.get("cumulative-layout-shift", {}).get("numericValue")
        tti = audits.get("interactive", {}).get("displayValue")

        return {
            "performance_score": (perf * 100) if perf is not None else None,
            "accessibility_score": (acc * 100) if acc is not None else None,
            "cls": cls if cls is not None else None,
            "tti": tti if tti is not None else None
        }
    except Exception as e:
        return {}

async def run_full_audit(url: str) -> dict:
    """
    Orchestrates the full audit on a single URL and returns a dict mapping to the DB columns.
    """
    if not url:
        return {
            "is_up": 0, "has_ssl": 0, "tech_stack": None, "seo_issues": None,
            "performance_score": None, "accessibility_score": None, "cls": None, "tti": None,
            "working_url": None, "bad_map_url": 0
        }

    status = await check_website_status(url)
    metrics = {}

    if status.get("is_up") and status.get("working_url"):
        metrics = await get_mobile_metrics(status["working_url"])

    # Merge dictionaries
    return {**status, **metrics}
