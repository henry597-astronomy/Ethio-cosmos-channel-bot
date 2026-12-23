# EthioCosmos AstroBot

A separate, visual-first Telegram astronomy media bot for the EthioCosmos community.

## Principles

- This repository is isolated from the existing EthioCosmos bot setup.
- Every published item must include a relevant image or original visual.
- Pinterest is used only as visual inspiration; images are sourced from approved reusable libraries or created originally.
- Fictional artwork and scientific imagery are labeled clearly.
- Published items, sources, visuals, topics, and fingerprints are stored for duplicate detection.
- The first publishing target is a private Telegram test channel.
- No paid APIs, subscriptions, image credits, or hosting are required by the baseline implementation.

## Initial architecture

- Python application with a provider/renderer/publisher split.
- Cloudflare D1 database: `ethiocosmos-astrobot`.
- GitHub Actions for scheduled runs.
- Telegram Bot API for publication.
- Pillow and SVG generation for original visual fallbacks.
- Public/free astronomy and image sources can be added as adapters without changing the database contract.

## Local development

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m app --dry-run
pytest -q
```

## Required secrets for a real test-channel publish

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_TEST_CHANNEL_ID`
- `CLOUDFLARE_ACCOUNT_ID`
- `CLOUDFLARE_API_TOKEN`
- `D1_DATABASE_ID`

Production channel publishing is intentionally not enabled in the initial configuration.
