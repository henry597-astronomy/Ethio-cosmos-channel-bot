from __future__ import annotations

from pathlib import Path

import requests


class TelegramPublisher:
    def __init__(self, token: str, mode: str = "test", test_channel: str = "", production_channel: str = "") -> None:
        self.base = f"https://api.telegram.org/bot{token}"
        self.mode = mode
        self.channel = test_channel if mode != "production" else production_channel
        if not self.channel:
            raise ValueError("A Telegram channel ID is required for the selected publish mode")

    def publish(self, item: dict, visual: dict) -> str:
        caption = self._caption(item, visual)
        with Path(visual["visual_path"]).open("rb") as photo:
            response = requests.post(
                f"{self.base}/sendPhoto",
                data={"chat_id": self.channel, "caption": caption},
                files={"photo": photo},
                timeout=45,
            )
        payload = response.json()
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram API rejected the post: {payload.get('description', 'unknown error')}")
        return str(payload["result"]["message_id"])

    @staticmethod
    def _caption(item: dict, visual: dict) -> str:
        why = item.get("why_it_matters", "This gives us another way to understand the scale and variety of the universe.")
        caption = (
            f"🌌 {item['title']}\n\n"
            f"What’s happening?\n{item['body']}\n\n"
            f"Why it matters\n{why}\n\n"
            f"#EthioCosmos #{item['topic'].replace('-', '')}"
        )
        return caption[:1020]
