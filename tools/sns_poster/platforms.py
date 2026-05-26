"""SNS platform adapters — each platform implements post() and schedule()."""
import os
import json
import httpx
from datetime import datetime
from abc import ABC, abstractmethod


class Platform(ABC):
    name: str = ""

    @abstractmethod
    async def post(self, text: str, media_paths: list[str] = None) -> dict:
        """Post content. Returns {"success": bool, "url": str, "error": str}"""
        pass

    def is_configured(self) -> bool:
        return False


class TwitterPlatform(Platform):
    name = "twitter"

    def is_configured(self) -> bool:
        return bool(os.environ.get("TWITTER_BEARER_TOKEN"))

    async def post(self, text: str, media_paths: list[str] = None) -> dict:
        try:
            import tweepy
            auth = tweepy.OAuth1UserHandler(
                os.environ["TWITTER_API_KEY"],
                os.environ["TWITTER_API_SECRET"],
                os.environ["TWITTER_ACCESS_TOKEN"],
                os.environ["TWITTER_ACCESS_SECRET"],
            )
            api = tweepy.API(auth)
            client = tweepy.Client(
                bearer_token=os.environ["TWITTER_BEARER_TOKEN"],
                consumer_key=os.environ["TWITTER_API_KEY"],
                consumer_secret=os.environ["TWITTER_API_SECRET"],
                access_token=os.environ["TWITTER_ACCESS_TOKEN"],
                access_token_secret=os.environ["TWITTER_ACCESS_SECRET"],
            )

            media_ids = []
            if media_paths:
                for path in media_paths:
                    media = api.media_upload(path)
                    media_ids.append(media.media_id)

            result = client.create_tweet(
                text=text,
                media_ids=media_ids if media_ids else None,
            )
            tweet_id = result.data["id"]
            return {"success": True, "url": f"https://twitter.com/i/web/status/{tweet_id}", "id": tweet_id}
        except Exception as e:
            return {"success": False, "error": str(e)}


class FacebookPlatform(Platform):
    name = "facebook"

    def is_configured(self) -> bool:
        return bool(os.environ.get("FACEBOOK_PAGE_TOKEN"))

    async def post(self, text: str, media_paths: list[str] = None) -> dict:
        try:
            token = os.environ["FACEBOOK_PAGE_TOKEN"]
            page_id = os.environ["FACEBOOK_PAGE_ID"]

            async with httpx.AsyncClient() as client:
                if media_paths:
                    # Photo post
                    with open(media_paths[0], "rb") as f:
                        resp = await client.post(
                            f"https://graph.facebook.com/v18.0/{page_id}/photos",
                            data={"message": text, "access_token": token},
                            files={"source": f},
                        )
                else:
                    resp = await client.post(
                        f"https://graph.facebook.com/v18.0/{page_id}/feed",
                        data={"message": text, "access_token": token},
                    )

                data = resp.json()
                if "id" in data:
                    return {"success": True, "url": f"https://facebook.com/{data['id']}", "id": data["id"]}
                return {"success": False, "error": json.dumps(data)}
        except Exception as e:
            return {"success": False, "error": str(e)}


class InstagramPlatform(Platform):
    name = "instagram"

    def is_configured(self) -> bool:
        return bool(os.environ.get("INSTAGRAM_BUSINESS_ID"))

    async def post(self, text: str, media_paths: list[str] = None) -> dict:
        try:
            if not media_paths:
                return {"success": False, "error": "Instagram requires at least one image"}

            token = os.environ["FACEBOOK_PAGE_TOKEN"]  # Same token
            ig_id = os.environ["INSTAGRAM_BUSINESS_ID"]

            async with httpx.AsyncClient() as client:
                # Step 1: Create media container (needs public URL for image)
                # For local files, you'd need to upload to a public URL first
                return {"success": False, "error": "Instagram requires images hosted on public URLs. Upload image first."}
        except Exception as e:
            return {"success": False, "error": str(e)}


# Demo platform for testing without API keys
class DemoPlatform(Platform):
    name = "demo"

    def is_configured(self) -> bool:
        return True

    async def post(self, text: str, media_paths: list[str] = None) -> dict:
        import asyncio
        await asyncio.sleep(1)  # Simulate API call
        return {
            "success": True,
            "url": f"https://demo.example.com/post/{datetime.now().strftime('%H%M%S')}",
            "id": f"demo-{datetime.now().strftime('%H%M%S')}",
            "note": "Demo mode — no actual post made",
        }


ALL_PLATFORMS = {
    "twitter": TwitterPlatform(),
    "facebook": FacebookPlatform(),
    "instagram": InstagramPlatform(),
    "demo": DemoPlatform(),
}


def get_configured_platforms() -> dict[str, Platform]:
    return {k: v for k, v in ALL_PLATFORMS.items() if v.is_configured()}
