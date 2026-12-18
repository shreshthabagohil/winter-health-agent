import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))

from risk_fetch_handler import get_risk_with_cache  # noqa: E402


def test_cache_hit_never_calls_fetch_or_put():
    def get_cached(city):
        return {"aqi": 180, "cached": True}

    def fetch(city):
        raise AssertionError("must not fetch on a cache hit")

    def put_cache(city, data):
        raise AssertionError("must not re-cache on a cache hit")

    result = get_risk_with_cache("Rajkot", get_cached, fetch, put_cache)
    assert result == {"aqi": 180, "cached": True}


def test_cache_miss_fetches_live_and_caches_it():
    put_calls = []

    def get_cached(city):
        return None

    def fetch(city):
        return {"aqi": 260, "city": city}

    def put_cache(city, data):
        put_calls.append((city, data))
        return data

    result = get_risk_with_cache("Rajkot", get_cached, fetch, put_cache)
    assert result == {"aqi": 260, "city": "Rajkot"}
    assert put_calls == [("Rajkot", {"aqi": 260, "city": "Rajkot"})]
