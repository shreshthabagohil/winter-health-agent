import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "web"))

from upload_url_handler import build_object_key  # noqa: E402


def test_builds_a_stable_key_under_the_phones_own_prefix():
    key = build_object_key("+919000000001", "abc-123")
    assert key == "web-uploads/+919000000001/abc-123.webm"


def test_strips_unsafe_characters_from_phone():
    key = build_object_key("+91 9000-000-001", "abc-123")
    assert key == "web-uploads/+919000000001/abc-123.webm"


def test_falls_back_to_unknown_for_an_empty_phone():
    key = build_object_key("", "abc-123")
    assert key == "web-uploads/unknown/abc-123.webm"


def test_different_upload_ids_never_collide():
    key1 = build_object_key("+919000000001", "id-1")
    key2 = build_object_key("+919000000001", "id-2")
    assert key1 != key2
