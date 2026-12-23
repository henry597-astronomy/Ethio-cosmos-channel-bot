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
        label = "Original educational visualization" if visual["visual_kind"].startswith("original") else visual["visual_kind"]
        source = f"\nSource: {visual['source_url']}" if visual.get("source_url") else ""
        return f"🌌 {item['title']}\n\n{item['body']}\n\nVisual: {label}.{source}\n\n#EthioCosmos #{item['topic'].replace('-', '')}"
