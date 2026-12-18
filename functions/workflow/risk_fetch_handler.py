"""Step Functions state: FetchRisk (T2.1/TECHNICAL.md step 3).

Cache-or-fetch is the only non-trivial logic here (everything else is
already built and tested: risk_lookup_adapter.real_risk_lookup for the live
AQI/weather/outbreak fetch, data_layer.py for the DynamoDB 30-min cache).
Kept as a pure, injectable function so it's testable without AWS; the real
lambda_handler is thin glue wiring the real cache/fetch backends together.
"""
from __future__ import annotations

from typing import Callable, Optional


def get_risk_with_cache(
    city: str,
    get_cached_fn: Callable[[str], Optional[dict]],
    fetch_fn: Callable[[str], dict],
    put_cache_fn: Callable[[str, dict], dict],
) -> dict:
    """Return cached risk data for `city` if still fresh (get_cached_fn
    returns None once data_layer.get_risk_cache's TTL has lapsed), otherwise
    fetch live and cache the result."""
    cached = get_cached_fn(city)
    if cached is not None:
        return cached

    fresh = fetch_fn(city)
    put_cache_fn(city, fresh)
    return fresh


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, no sandbox AWS access
    from data_layer import PatientRepo, get_table
    from risk_lookup_adapter import real_risk_lookup

    repo = PatientRepo(get_table())
    city = event["city"]
    return get_risk_with_cache(city, repo.get_risk_cache, real_risk_lookup, repo.put_risk_cache)
