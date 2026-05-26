"""Anti-bot detection stealth utilities for Playwright."""
import random
import asyncio


async def stealth_page(page):
    """Apply stealth techniques to a Playwright page."""

    # 1. Override navigator.webdriver
    await page.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['ko-KR', 'ko', 'en-US', 'en'] });
        window.chrome = { runtime: {} };
        Object.defineProperty(navigator, 'permissions', {
            get: () => ({ query: (p) => Promise.resolve({ state: 'granted' }) })
        });
    """)

    # 2. Set realistic viewport
    await page.set_viewport_size({"width": 1366, "height": 768})


async def human_type(page, selector: str, text: str):
    """Type like a human — random delays between keystrokes."""
    await page.click(selector)
    await asyncio.sleep(random.uniform(0.3, 0.7))
    for char in text:
        await page.keyboard.type(char, delay=random.randint(50, 150))
    await asyncio.sleep(random.uniform(0.2, 0.5))


async def human_click(page, selector: str):
    """Click with slight random offset and delay."""
    element = await page.query_selector(selector)
    if element:
        box = await element.bounding_box()
        if box:
            x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
            y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
            await page.mouse.move(x, y, steps=random.randint(5, 15))
            await asyncio.sleep(random.uniform(0.1, 0.3))
            await page.mouse.click(x, y)
            await asyncio.sleep(random.uniform(0.5, 1.0))
            return
    await page.click(selector)


async def random_delay(min_s: float = 1.0, max_s: float = 3.0):
    """Human-like random delay."""
    await asyncio.sleep(random.uniform(min_s, max_s))


async def random_scroll(page):
    """Random scroll to simulate reading behavior."""
    scroll_amount = random.randint(200, 500)
    await page.evaluate(f"window.scrollBy(0, {scroll_amount})")
    await random_delay(0.5, 1.5)
