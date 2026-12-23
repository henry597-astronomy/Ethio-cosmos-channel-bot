from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import requests
from PIL import Image, ImageDraw, ImageFilter

from .store import fingerprint


HEADERS = {"User-Agent": "EthioCosmos-AstroBot/0.1 (educational astronomy project)"}

# These phrases describe the visual mood only. They are not Pinterest URLs or scraped content.
VISUAL_QUERY_HINTS = {
    "jupiter": ["cinematic fictional Jupiter fantasy landscape digital art", "Jupiter storm surreal space concept art"],
    "black holes": ["dramatic fictional black hole cosmic landscape concept art", "black hole gravitational lensing digital artwork"],
    "exoplanets": ["cinematic fictional exoplanet alien landscape concept art", "planet with two suns surreal digital artwork"],
    "galaxies": ["surreal colorful galaxy landscape fantasy digital art", "cinematic galaxy world concept art with planets"],
    "neutron stars": ["neutron star cosmic fantasy landscape concept art", "pulsar energy field cinematic digital artwork"],
    "space exploration": ["dramatic fictional spacecraft alien planet concept art", "astronaut cosmic city cinematic digital illustration"],
    "mars": ["fictional Mars alien landscape cinematic concept art", "Mars future colony surreal digital artwork"],
    "moon": ["fictional moon landscape fantasy galaxy digital art", "surreal lunar world cinematic concept artwork"],
    "stars": ["surreal stellar nursery cosmic fantasy landscape digital art", "star formation galaxy dreamscape concept art"],
}

FICTIONAL_VISUAL_TERMS = {
    "artist concept", "cinematic", "digital art", "science fiction",
    "imagined", "fictional", "concept art", "fantasy", "visualization",
}
PHOTO_TERMS = {"photograph", "photo", "rover", "hubble", "telescope", "observatory", "press release"}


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
    fictional_bonus = 0.35 if any(term in " ".join(searchable) for term in FICTIONAL_VISUAL_TERMS) else 0
    photo_penalty = 0.30 if searchable & PHOTO_TERMS else 0
    resolution_bonus = min(float(candidate.get("width", 0)) / 12000, 0.18)
    return overlap + title_bonus + source_bonus + artwork_bonus + fictional_bonus + resolution_bonus - photo_penalty


def _nasa_candidates(query: str, session: requests.Session) -> list[dict]:
    response = session.get("https://images-api.nasa.gov/search", headers=HEADERS, params={"q": query, "media_type": "image", "page_size": 20}, timeout=25)
    response.raise_for_status()
    data = response.json().get("collection", {}).get("items", [])
    candidates = []
    for entry in data:
        data_block = (entry.get("data") or [{}])[0]
        image_link = next((link.get("href") for link in entry.get("links", []) if link.get("rel") == "preview"), None)
        if not image_link:
            continue
        searchable = _tokens(f"{data_block.get('title', '')} {data_block.get('description', '')} {' '.join(data_block.get('keywords', []))}")
        if not searchable & {"concept", "illustration", "visualization", "art", "artist"}:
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
    response = session.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, params=params, timeout=25)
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
    response = session.get("https://api.openverse.org/v1/images/", headers=HEADERS, params={"q": query, "page_size": 20}, timeout=25)
    response.raise_for_status()
    candidates = []
    for entry in response.json().get("results", []):
        image_url = entry.get("url") or entry.get("thumbnail")
        license_name = entry.get("license") or "open license; verify item details"
        if not image_url:
            continue
        candidates.append({
            "source": "Openverse",
            "title": entry.get("title") or "Openly licensed astronomy image",
            "description": entry.get("description") or "",
            "tags": _tag_text(entry.get("tags")),
            "image_url": image_url,
            "width": entry.get("width", 0),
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
    queries = [f"{query} cinematic fictional artist concept ultra detailed 4k" for query in _topic_terms(item)[1:3]]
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
    import random
    rng = random.Random(visual_fp)
    image = Image.new("RGB", (3840, 2160))
    pixels = image.load()
    for y in range(2160):
        t = y / 2159
        for x in range(3840):
            glow = max(0, 1 - abs(x / 3840 - 0.53) * 2.3)
            pixels[x, y] = (int(5 + 20 * glow), int(7 + 10 * (1 - t) + 12 * glow), int(24 + 32 * (1 - t) + 45 * glow))
    stars = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(stars)
    for _ in range(1200):
        x, y = rng.randrange(3840), rng.randrange(2160)
        radius = rng.choice((1, 1, 2, 3, 4))
        brightness = rng.randrange(120, 255)
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=(brightness, brightness, min(255, brightness + 30), 220))
    nebula = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ndraw = ImageDraw.Draw(nebula)
    for _ in range(45):
        x = rng.randrange(500, 3400)
        y = rng.randrange(250, 1450)
        rx, ry = rng.randrange(180, 650), rng.randrange(50, 260)
        color = rng.choice([(160, 35, 220, 32), (20, 170, 255, 30), (255, 75, 155, 28), (255, 155, 35, 24)])
        ndraw.ellipse((x-rx, y-ry, x+rx, y+ry), fill=color)
    nebula = nebula.filter(ImageFilter.GaussianBlur(85))
    image = Image.alpha_composite(image.convert("RGBA"), nebula)
    image = Image.alpha_composite(image, stars)
    draw = ImageDraw.Draw(image)
    # A giant ringed world and two moons establish a fictional scene rather than a flat diagram.
    draw.ellipse((2580, 260, 3660, 1340), fill=(42, 76, 150, 255), outline=(150, 215, 255, 255), width=18)
    draw.ellipse((2470, 670, 3770, 1000), outline=(255, 170, 235, 220), width=42)
    draw.ellipse((2620, 710, 3620, 960), outline=(90, 220, 255, 180), width=22)
    draw.ellipse((520, 330, 820, 630), fill=(255, 120, 75, 255), outline=(255, 220, 145, 255), width=12)
    draw.ellipse((1750, 430, 1900, 580), fill=(180, 210, 255, 255))
    # Layered alien mountain silhouettes create depth at the bottom of the frame.
    for base, color, peak_count in [(2160, (20, 18, 65, 255), 18), (2050, (31, 24, 85, 255), 14), (1950, (50, 30, 100, 255), 11)]:
        points = [(0, 2160)]
        for i in range(peak_count + 1):
            x = int(i * 3840 / peak_count)
            peak = base - rng.randrange(100, 650)
            points.extend([(x, peak), (x + int(3840 / peak_count / 2), base + rng.randrange(-100, 80))])
        points.append((3840, 2160))
        draw.polygon(points, fill=color)
    image.save(path, format="PNG", optimize=True)
    return {
        "visual_kind": "original-fictional-space-art",
        "visual_path": str(path),
        "source_url": None,
        "license_note": "Original graphic generated by EthioCosmos AstroBot code.",
        "visual_fingerprint": visual_fp,
    }
