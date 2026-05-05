import asyncio
from playwright.async_api import Page

async def solve_google_captcha(page: Page, emit_func=None) -> bool:
    """
    Detects if a Google Captcha page is blocking the way.
    If so, it pauses execution and waits for the user to solve it manually in the browser window.
    Returns True if a captcha was found and resolved, False otherwise.
    """
    try:
        # Check if we hit the Google abuse/captcha page
        captcha_locator = page.locator('div.g-recaptcha, #captcha-form')
        is_captcha = await captcha_locator.count() > 0

        if not is_captcha:
            return False

        if emit_func:
            await emit_func("  [!!!] ACTION REQUIRED: CAPTCHA DETECTED! [!!!]")
            await emit_func("  [!!!] Please look at the browser window and solve the CAPTCHA manually.")
            await emit_func("  [!!!] Waiting up to 120 seconds for you to solve it...")

        # Wait for the captcha element to disappear (meaning it was solved and page navigated)
        # We wait up to 120 seconds.
        try:
            # We wait for the specific element to be detached or hidden.
            # Usually solving it automatically navigates away or hides the captcha box.
            await captcha_locator.first.wait_for(state="hidden", timeout=120000)
            
            if emit_func:
                await emit_func("  [+] CAPTCHA solved manually. Resuming automation...")
            
            # Wait for the new page load after manual solve
            await page.wait_for_load_state('networkidle')
            return True
            
        except Exception:
            if emit_func:
                await emit_func("  [-] Timeout: CAPTCHA was not solved in 120 seconds.")
            return False

    except Exception as e:
        if emit_func:
            await emit_func(f"  [!] Error during manual CAPTCHA wait: {e}")
        return False
