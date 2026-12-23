from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import requests
from PIL import Image, ImageDraw

from .store import fingerprint


HEADERS = {"User-Agent": "EthioCosmos-AstroBot/0.1 (educational astronomy project)"}

# These phrases describe the visual mood only. They are not Pinterest URLs or scraped content.
VISUAL_QUERY_HINTS = {
    "jupiter": ["cinematic Jupiter atmosphere close-up", "Jupiter Great Red Spot scientific visualization"],
    "black holes": ["dramatic black hole accretion disk visualization", "black hole gravitational lensing illustration"],
    "exoplanets": ["cinematic fictional exoplanet alien landscape artist concept", "planet with two suns space illustration"],
    "galaxies": ["colorful interacting galaxy deep space photograph", "spiral galaxy cosmic dust scientific image"],
    "neutron stars": ["neutron star magnetic field scientific visualization", "pulsar space illustration"],
    "space exploration": ["dramatic spacecraft deep space artist concept", "astronaut planet space exploration illustration"],
    "mars": ["Mars landscape rover photograph", "Mars surface planetary exploration image"],
    "moon": ["cinematic Moon surface lunar landscape photograph", "Moon phases astronomical image"],
    "stars": ["colorful stellar nursery nebula photograph", "star formation cosmic cloud image"],
}

FICTIONAL_VISUAL_TERMS = {
    "artist concept", "cinematic", "digital art", "science fiction",
    "imagined", "fictional", "concept art", "fantasy", "visualization",
}


def _topic_terms(item: dict) -> list[str]:
    topic = item["topic"].replace("-", " ").lower()
    hints = VISUAL_QUERY_HINTS.get(topic, [f"{topic} astronomy artist concept", f"{topic} scientific visualization"])
    return [item["title"], topic, *hints]


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def _tag_text(tags: Any) -> str:
    if not tags:
        return ""
    if isinstance(tags, str):
        return tags
    if isinstance(tags, list):
        return " ".join(item if isinstance(item, str) else str(item.get("name", "")) for item in tags)
    return str(tags)


def _score(candidate: dict, item: dict) -> float:
    target = _tokens(" ".join(_topic_terms(item)))
    searchable = _tokens(" ".join(str(candidate.get(k, "")) for k in ("title", "description", "tags", "source")))
    overlap = len(target & searchable) / max(len(target), 1)
    title_bonus = 0.25 if _tokens(item["topic"]) & _tokens(candidate.get("title", "")) else 0
    source_bonus = {"NASA": 0.15, "Wikimedia Commons": 0.10, "Openverse": 0.08}.get(candidate.get("source"), 0)
    artwork_bonus = 0.05 if any(word in searchable for word in ("illustration", "visualization", "concept", "art")) else 0
    fictional_bonus = 0.16 if any(term in " ".join(searchable) for term in FICTIONAL_VISUAL_TERMS) else 0
    resolution_bonus = min(float(candidate.get("width", 0)) / 12000, 0.18)
    return overlap + title_bonus + source_bonus + artwork_bonus + fictional_bonus + resolution_bonus


def _nasa_candidates(query: str, session: requests.Session) -> list[dict]:
    response = session.get("https://images-api.nasa.gov/search", params={"q": query, "media_type": "image", "page_size": 20}, timeout=25)
    response.raise_for_status()
    data = response.json().get("collection", {}).get("items", [])
    candidates = []
    for entry in data:
        data_block = (entry.get("data") or [{}])[0]
        image_link = next((link.get("href") for link in entry.get("links", []) if link.get("rel") == "preview"), None)
        if not image_link:
            continue
        candidates.append({
            "source": "NASA",
            "title": data_block.get("title", "NASA astronomy image"),
            "description": data_block.get("description", ""),
            "tags": " ".join(data_block.get("keywords", [])),
            "image_url": image_link,
            "source_url": f"https://images.nasa.gov/details/{data_block.get('nasa_id') or entry.get('href', '').rstrip('/').split('/')[-1]}",
            "license_note": "NASA Image and Video Library; retain NASA/source credit and verify item-specific restrictions.",
        })
    return candidates


def _wikimedia_candidates(query: str, session: requests.Session) -> list[dict]:
    params = {
        "action": "query", "generator": "search", "gsrsearch": query, "gsrnamespace": 6,
        "gsrlimit": 20, "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1600,
        "format": "json", "formatversion": "2",
    }
    response = session.get("https://commons.wikimedia.org/w/api.php", params=params, timeout=25)
    response.raise_for_status()
    pages = response.json().get("query", {}).get("pages", [])
    candidates = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        license_name = meta.get("LicenseShortName", {}).get("value", "")
        if not license_name:
            continue
        candidates.append({
            "source": "Wikimedia Commons",
            "title": page.get("title", "").replace("File:", "").strip(),
            "description": meta.get("ImageDescription", {}).get("value", ""),
            "tags": meta.get("Categories", {}).get("value", ""),
            "image_url": info.get("url") or info.get("thumburl"),
            "source_url": f"https://commons.wikimedia.org/wiki/{quote_plus(page.get('title', '').replace(' ', '_'))}",
            "license_note": f"Wikimedia Commons license: {license_name}. Check the file page for attribution details.",
        })
    return candidates


def _openverse_candidates(query: str, session: requests.Session) -> list[dict]:
    response = session.get("https://api.openverse.org/v1/images/", params={"q": query, "page_size": 20}, timeout=25)
    response.raise_for_status()
    candidates = []
    for entry in response.json().get("results", []):
        image_url = entry.get("thumbnail") or entry.get("url")
        license_name = entry.get("license") or "open license; verify item details"
        if not image_url:
            continue
        candidates.append({
            "source": "Openverse",
            "title": entry.get("title") or "Openly licensed astronomy image",
            "description": entry.get("description") or "",
            "tags": _tag_text(entry.get("tags")),
            "image_url": image_url,
            "source_url": entry.get("foreign_landing_url") or entry.get("detail_url"),
            "license_note": f"Openverse listing license: {license_name}; verify attribution requirements before reuse.",
        })
    return candidates


def _download_image(candidate: dict, destination: Path, session: requests.Session) -> bool:
    response = session.get(candidate["image_url"], headers=HEADERS, timeout=35, stream=True)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").lower()
    if content_type and not content_type.startswith("image/"):
        return False
    data = response.content
    if len(data) < 10_000 or len(data) > 15_000_000:
        return False
    destination.write_bytes(data)
    try:
        with Image.open(destination) as image:
            image.verify()
        with Image.open(destination) as image:
            candidate["width"], candidate["height"] = image.size
    except Exception:
        destination.unlink(missing_ok=True)
        return False
    return True


def discover_visual(item: dict, directory: str = "generated_visuals", session: requests.Session | None = None) -> dict:
    """Find and download the best topic-matched reusable visual; never queries Pinterest directly."""
    session = session or requests.Session()
    session.headers.update(HEADERS)
    queries = [
        f"{query} cinematic fictional artist concept ultra detailed 4k" if index > 0 else query
        for index, query in enumerate(_topic_terms(item))
    ]
    candidates: list[dict] = []
    provider_calls = ((_nasa_candidates, "NASA"), (_wikimedia_candidates, "Wikimedia Commons"), (_openverse_candidates, "Openverse"))
    for query in queries:
        for provider, _name in provider_calls:
            try:
                candidates.extend(provider(query, session))
            except requests.RequestException:
                continue
    ranked = sorted(candidates, key=lambda candidate: _score(candidate, item), reverse=True)
    out_dir = Path(directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    for candidate in ranked[:12]:
        visual_fp = fingerprint(candidate.get("source_url", ""), candidate.get("image_url", ""))
        path = out_dir / f"{item['topic'].replace(' ', '-')}-{visual_fp[:12]}.jpg"
        try:
            if _download_image(candidate, path, session):
                candidate.update({
                    "visual_kind": "licensed-source-image",
                    "visual_path": str(path),
                    "visual_fingerprint": visual_fp,
                })
                return candidate
        except requests.RequestException:
            path.unlink(missing_ok=True)
    return create_original_visual(item, directory)


def create_original_visual(item: dict, directory: str = "generated_visuals") -> dict:
    out_dir = Path(directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    visual_fp = fingerprint("original-visual", item["title"], item["topic"])
    path = out_dir / f"{item['topic'].replace(' ', '-')}-{visual_fp[:12]}.png"
    image = Image.new("RGB", (3840, 2160), (5, 7, 24))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 3840, 2160), fill=(5, 7, 24))
    import random
    rng = random.Random(visual_fp)
    for _ in range(650):
        x, y = rng.randrange(3840), rng.randrange(2160)
        radius = rng.choice((1, 1, 2, 3, 4))
        brightness = rng.randrange(120, 255)
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=(brightness, brightness, min(255, brightness + 20)))
    for x, y, r, color in [(580, 500, 250, (255, 155, 72)), (2960, 760, 370, (82, 145, 255)), (1950, 1600, 150, (255, 90, 205)), (3320, 260, 65, (240, 240, 255))]:
        draw.ellipse((x-r, y-r, x+r, y+r), fill=color)
    draw.ellipse((1550, 610, 1650, 710), outline=(255, 255, 255), width=12)
    draw.arc((1320, 430, 1880, 990), 200, 340, fill=(170, 210, 255), width=18)
    image.save(path, format="PNG", optimize=True)
    return {
        "visual_kind": "original-educational-graphic",
        "visual_path": str(path),
        "source_url": None,
        "license_note": "Original graphic generated by EthioCosmos AstroBot code.",
        "visual_fingerprint": visual_fp,
    }
