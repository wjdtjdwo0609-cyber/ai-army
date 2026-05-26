"""Platform-specific uploaders for web novels."""
import os
import asyncio
from abc import ABC, abstractmethod
from playwright.async_api import async_playwright
from stealth import stealth_page, human_type, human_click, random_delay, random_scroll


class NovelUploader(ABC):
    name: str = ""
    risk_level: str = "low"  # low, medium, high

    @abstractmethod
    async def login(self, page) -> bool:
        pass

    @abstractmethod
    async def upload_chapter(self, page, novel_id: str, title: str, content: str) -> dict:
        pass


class MunpiaUploader(NovelUploader):
    name = "문피아"
    risk_level = "low"

    async def login(self, page) -> bool:
        try:
            await page.goto("https://www.munpia.com/login", wait_until="networkidle")
            await random_delay(1, 2)
            await human_type(page, 'input[name="id"]', os.environ["MUNPIA_ID"])
            await human_type(page, 'input[name="pwd"]', os.environ["MUNPIA_PW"])
            await human_click(page, 'button[type="submit"]')
            await page.wait_for_load_state("networkidle")
            await random_delay(2, 3)
            # Check login success
            return "login" not in page.url.lower()
        except Exception as e:
            return False

    async def upload_chapter(self, page, novel_id: str, title: str, content: str) -> dict:
        try:
            await page.goto(f"https://www.munpia.com/novel/{novel_id}/write", wait_until="networkidle")
            await random_delay(1, 2)

            # Fill title
            await human_type(page, 'input[name="title"], #title, .title-input', title)
            await random_delay(0.5, 1)

            # Fill content — try common editor selectors
            content_selectors = ['.ql-editor', '#content', 'textarea[name="content"]', '.editor-content', '[contenteditable="true"]']
            for sel in content_selectors:
                try:
                    elem = await page.query_selector(sel)
                    if elem:
                        await page.click(sel)
                        await page.keyboard.type(content, delay=5)  # Fast but not instant
                        break
                except:
                    continue

            await random_delay(1, 2)
            await random_scroll(page)

            # Submit
            submit_selectors = ['button[type="submit"]', '.submit-btn', '#submit', 'button:has-text("등록")', 'button:has-text("발행")']
            for sel in submit_selectors:
                try:
                    btn = await page.query_selector(sel)
                    if btn:
                        await human_click(page, sel)
                        break
                except:
                    continue

            await page.wait_for_load_state("networkidle")
            await random_delay(2, 3)
            return {"success": True, "url": page.url, "platform": self.name}

        except Exception as e:
            return {"success": False, "error": str(e), "platform": self.name}


class NovelpiaUploader(NovelUploader):
    name = "노벨피아"
    risk_level = "low"

    async def login(self, page) -> bool:
        try:
            await page.goto("https://novelpia.com/login", wait_until="networkidle")
            await random_delay(1, 2)
            await human_type(page, 'input[type="email"], input[name="email"], #email', os.environ["NOVELPIA_ID"])
            await human_type(page, 'input[type="password"], input[name="password"], #password', os.environ["NOVELPIA_PW"])
            await human_click(page, 'button[type="submit"]')
            await page.wait_for_load_state("networkidle")
            await random_delay(2, 3)
            return "login" not in page.url.lower()
        except Exception:
            return False

    async def upload_chapter(self, page, novel_id: str, title: str, content: str) -> dict:
        try:
            await page.goto(f"https://novelpia.com/novel/{novel_id}/write", wait_until="networkidle")
            await random_delay(1, 2)

            await human_type(page, 'input[name="title"], #title', title)
            await random_delay(0.5, 1)

            content_selectors = ['.ql-editor', '#content', 'textarea', '[contenteditable="true"]']
            for sel in content_selectors:
                try:
                    elem = await page.query_selector(sel)
                    if elem:
                        await page.click(sel)
                        await page.keyboard.type(content, delay=5)
                        break
                except:
                    continue

            await random_delay(1, 2)
            submit_selectors = ['button[type="submit"]', 'button:has-text("등록")', 'button:has-text("발행")', '.submit']
            for sel in submit_selectors:
                try:
                    btn = await page.query_selector(sel)
                    if btn:
                        await human_click(page, sel)
                        break
                except:
                    continue

            await page.wait_for_load_state("networkidle")
            await random_delay(2, 3)
            return {"success": True, "url": page.url, "platform": self.name}

        except Exception as e:
            return {"success": False, "error": str(e), "platform": self.name}


# Demo uploader for testing
class DemoUploader(NovelUploader):
    name = "데모"
    risk_level = "none"

    async def login(self, page) -> bool:
        await asyncio.sleep(1)
        return True

    async def upload_chapter(self, page, novel_id: str, title: str, content: str) -> dict:
        await asyncio.sleep(2)
        return {"success": True, "url": "https://demo.example.com/chapter/123", "platform": self.name, "note": "Demo — no actual upload"}


ALL_UPLOADERS = {
    "munpia": MunpiaUploader(),
    "novelpia": NovelpiaUploader(),
    "demo": DemoUploader(),
}


def get_configured_uploaders() -> dict[str, NovelUploader]:
    configured = {"demo": ALL_UPLOADERS["demo"]}
    if os.environ.get("MUNPIA_ID"):
        configured["munpia"] = ALL_UPLOADERS["munpia"]
    if os.environ.get("NOVELPIA_ID"):
        configured["novelpia"] = ALL_UPLOADERS["novelpia"]
    return configured
