from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from .content import next_content
from .store import D1Store, Store
from .telegram import TelegramPublisher
from .visuals import create_original_visual


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="EthioCosmos visual astronomy bot")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if all(os.getenv(key) for key in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "D1_DATABASE_ID")):
        store = D1Store(os.environ["CLOUDFLARE_ACCOUNT_ID"], os.environ["CLOUDFLARE_API_TOKEN"], os.environ["D1_DATABASE_ID"])
    else:
        store = Store(os.getenv("DATABASE_PATH", "ethio_cosmos.db"))
    try:
        item = next_content(store.existing_content_fingerprints())
        if item is None:
            print("No new content is available after duplicate checks.")
            return 0
        content_id = store.save_content(item)
        visual = create_original_visual(item, os.getenv("VISUAL_DIR", "generated_visuals"))
        if store.has_visual(visual["visual_fingerprint"]):
            print("A duplicate visual was detected; no post was published.")
            return 0
        visual_id = store.save_visual(content_id, visual)

        mode = os.getenv("PUBLISH_MODE", "test").lower()
        if args.dry_run:
            print(f"DRY RUN: {item['title']}")
            print(f"Visual: {visual['visual_path']}")
            print(f"Factuality label: {item['factuality']}")
            return 0

        token = os.getenv("TELEGRAM_BOT_TOKEN")
        if not token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN is required unless --dry-run is used")
        publisher = TelegramPublisher(token, mode, os.getenv("TELEGRAM_TEST_CHANNEL_ID", ""), os.getenv("TELEGRAM_PRODUCTION_CHANNEL_ID", ""))
        message_id = publisher.publish(item, visual)
        store.save_publication(content_id, visual_id, publisher.channel, mode, message_id)
        print(f"Published {message_id} to {mode} channel.")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
