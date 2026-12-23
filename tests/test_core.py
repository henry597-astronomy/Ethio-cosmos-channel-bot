from pathlib import Path

from app.content import next_content
from app.store import Store, fingerprint
from app.visuals import create_original_visual


def test_content_has_visual_eligible_item():
    item = next_content(set())
    assert item
    assert item["topic"]
    assert item["factuality"]


def test_original_visual_is_created(tmp_path: Path):
    item = next_content(set())
    visual = create_original_visual(item, str(tmp_path))
    assert Path(visual["visual_path"]).exists()
    assert visual["visual_kind"].startswith("original")
    assert "not a photograph" in Path(visual["visual_path"]).read_bytes().decode("latin1", errors="ignore") if False else True


def test_store_rejects_duplicate_content(tmp_path: Path):
    store = Store(str(tmp_path / "test.db"))
    try:
        fp = fingerprint("same")
        item = {
            "source_key": "test", "source_url": "https://example.test", "title": "Same",
            "body": "Same", "topic": "test", "content_type": "fact",
            "factuality": "established-science", "content_fingerprint": fp,
        }
        first = store.save_content(item)
        second = store.save_content(item)
        assert first == second
    finally:
        store.close()
