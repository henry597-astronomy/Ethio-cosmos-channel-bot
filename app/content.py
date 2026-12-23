from __future__ import annotations

from .store import fingerprint


SEED_CONTENT = [
    {
        "source_key": "ethio-original",
        "source_url": "https://science.nasa.gov/universe/galaxies/",
        "title": "What if a galaxy had a front-row seat to a cosmic collision?",
        "body": "Galaxies are not solid islands. Over immense stretches of time, gravity can draw them together, stretch their shapes, and trigger new waves of star formation.",
        "topic": "galaxies",
        "content_type": "why-it-matters",
        "factuality": "established-science",
    },
    {
        "source_key": "ethio-original",
        "source_url": "https://exoplanets.nasa.gov/",
        "title": "Could an exoplanet have two sunsets?",
        "body": "Yes—in a binary-star system, a planet could orbit both stars and see two suns in its sky. The famous example is fictional, but circumbinary planets are real.",
        "topic": "exoplanets",
        "content_type": "hypothetical-scenario",
        "factuality": "mixed-clearly-labeled",
    },
]


def next_content(existing_fingerprints: set[str]) -> dict | None:
    for raw in SEED_CONTENT:
        item = dict(raw)
        item["content_fingerprint"] = fingerprint(item["title"], item["body"], item["topic"])
        if item["content_fingerprint"] not in existing_fingerprints:
            return item
    return None
