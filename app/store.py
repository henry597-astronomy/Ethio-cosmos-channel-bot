from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import requests

SCHEMA = Path(__file__).resolve().parents[1] / "schema.sql"


def fingerprint(*parts: str) -> str:
    value = "\n".join(part.strip().lower() for part in parts)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class Store:
    def __init__(self, path: str = "ethio_cosmos.db") -> None:
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA.read_text())

    def close(self) -> None:
        self.connection.close()

    def existing_content_fingerprints(self) -> set[str]:
        return {row[0] for row in self.connection.execute("SELECT content_fingerprint FROM content_items").fetchall()}

    def has_visual(self, visual_fp: str) -> bool:
        return self.connection.execute("SELECT 1 FROM visuals WHERE visual_fingerprint = ? LIMIT 1", (visual_fp,)).fetchone() is not None

    def save_content(self, item: dict) -> int:
        self.connection.execute(
            "INSERT OR IGNORE INTO content_items (source_key, source_url, title, body, topic, content_type, factuality, content_fingerprint) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            tuple(item[key] for key in ("source_key", "source_url", "title", "body", "topic", "content_type", "factuality", "content_fingerprint")),
        )
        self.connection.commit()
        return self.connection.execute("SELECT id FROM content_items WHERE content_fingerprint = ?", (item["content_fingerprint"],)).fetchone()[0]

    def save_visual(self, content_id: int, visual: dict) -> int:
        self.connection.execute(
            "INSERT OR IGNORE INTO visuals (content_id, visual_kind, visual_path, source_url, license_note, visual_fingerprint) VALUES (?, ?, ?, ?, ?, ?)",
            (content_id, visual["visual_kind"], visual["visual_path"], visual.get("source_url"), visual["license_note"], visual["visual_fingerprint"]),
        )
        self.connection.commit()
        return self.connection.execute("SELECT id FROM visuals WHERE visual_fingerprint = ?", (visual["visual_fingerprint"],)).fetchone()[0]

    def save_publication(self, content_id: int, visual_id: int, channel_id: str, mode: str, message_id: str | None = None) -> None:
        self.connection.execute("INSERT OR IGNORE INTO published_posts (content_id, visual_id, channel_id, telegram_message_id, mode) VALUES (?, ?, ?, ?, ?)", (content_id, visual_id, channel_id, message_id, mode))
        self.connection.commit()


class D1Store:
    """Cloudflare D1 HTTP API adapter with the same operations used by the bot."""

    def __init__(self, account_id: str, api_token: str, database_id: str) -> None:
        self.url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/d1/database/{database_id}/query"
        self.headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}

    def _query(self, sql: str, params: list | None = None) -> list[dict]:
        response = requests.post(self.url, headers=self.headers, json={"sql": sql, "params": params or []}, timeout=45)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("success"):
            raise RuntimeError(payload)
        return payload.get("result", [{}])[0].get("results", [])

    def close(self) -> None:
        pass

    def existing_content_fingerprints(self) -> set[str]:
        return {row["content_fingerprint"] for row in self._query("SELECT content_fingerprint FROM content_items")}

    def has_visual(self, visual_fp: str) -> bool:
        return bool(self._query("SELECT 1 FROM visuals WHERE visual_fingerprint = ? LIMIT 1", [visual_fp]))

    def save_content(self, item: dict) -> int:
        self._query("INSERT OR IGNORE INTO content_items (source_key, source_url, title, body, topic, content_type, factuality, content_fingerprint) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [item[key] for key in ("source_key", "source_url", "title", "body", "topic", "content_type", "factuality", "content_fingerprint")])
        return self._query("SELECT id FROM content_items WHERE content_fingerprint = ?", [item["content_fingerprint"]])[0]["id"]

    def save_visual(self, content_id: int, visual: dict) -> int:
        self._query("INSERT OR IGNORE INTO visuals (content_id, visual_kind, visual_path, source_url, license_note, visual_fingerprint) VALUES (?, ?, ?, ?, ?, ?)", [content_id, visual["visual_kind"], visual["visual_path"], visual.get("source_url"), visual["license_note"], visual["visual_fingerprint"]])
        return self._query("SELECT id FROM visuals WHERE visual_fingerprint = ?", [visual["visual_fingerprint"]])[0]["id"]

    def save_publication(self, content_id: int, visual_id: int, channel_id: str, mode: str, message_id: str | None = None) -> None:
        self._query("INSERT OR IGNORE INTO published_posts (content_id, visual_id, channel_id, telegram_message_id, mode) VALUES (?, ?, ?, ?, ?)", [content_id, visual_id, channel_id, message_id, mode])
