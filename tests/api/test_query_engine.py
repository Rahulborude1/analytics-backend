"""Tests for the analytics query engine."""

from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from tests.helpers import API, bearer, create_api_key, ingest_events, signup


async def _setup(client: AsyncClient) -> tuple[str, str]:
    """Sign up and return (access token, API key)."""
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)
    return token, key


async def _run(
    client: AsyncClient, token: str, spec: dict[str, Any]
) -> dict[str, Any]:
    response = await client.post(
        f"{API}/queries/run", headers=bearer(token), json=spec
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_count_measure(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(client, key, [{"event_name": "click"}] * 5)
    result = await _run(client, token, {"measure": "count"})
    assert result["points"][0]["value"] == 5


async def test_count_filtered_by_event_name(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(
        client,
        key,
        [{"event_name": "click"}] * 3 + [{"event_name": "view"}] * 2,
    )
    result = await _run(
        client, token, {"measure": "count", "event_name": "click"}
    )
    assert result["points"][0]["value"] == 3


async def test_unique_measure(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(
        client,
        key,
        [
            {"event_name": "e", "distinct_id": "u1"},
            {"event_name": "e", "distinct_id": "u1"},
            {"event_name": "e", "distinct_id": "u2"},
        ],
    )
    result = await _run(client, token, {"measure": "unique"})
    assert result["points"][0]["value"] == 2


async def test_sum_measure(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(
        client,
        key,
        [
            {"event_name": "purchase", "properties": {"amount": 10}},
            {"event_name": "purchase", "properties": {"amount": 20}},
            {"event_name": "purchase", "properties": {"amount": 30}},
        ],
    )
    result = await _run(
        client,
        token,
        {"measure": "sum", "measure_property": "amount"},
    )
    assert result["points"][0]["value"] == 60


async def test_property_filter(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(
        client,
        key,
        [
            {"event_name": "e", "properties": {"country": "US"}},
            {"event_name": "e", "properties": {"country": "US"}},
            {"event_name": "e", "properties": {"country": "UK"}},
        ],
    )
    result = await _run(
        client,
        token,
        {
            "measure": "count",
            "filters": [
                {"property": "country", "operator": "eq", "value": "US"}
            ],
        },
    )
    assert result["points"][0]["value"] == 2


async def test_breakdown(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(
        client,
        key,
        [
            {"event_name": "e", "properties": {"country": "US"}},
            {"event_name": "e", "properties": {"country": "US"}},
            {"event_name": "e", "properties": {"country": "UK"}},
        ],
    )
    result = await _run(
        client, token, {"measure": "count", "breakdown": "country"}
    )
    by_group = {p["group"]: p["value"] for p in result["points"]}
    assert by_group == {"US": 2.0, "UK": 1.0}


async def test_interval_time_series(client: AsyncClient) -> None:
    token, key = await _setup(client)
    now = datetime.now(UTC)
    day_one = (now - timedelta(days=1)).isoformat()
    day_two = (now - timedelta(days=2)).isoformat()
    await ingest_events(
        client,
        key,
        [
            {"event_name": "e", "timestamp": day_one},
            {"event_name": "e", "timestamp": day_one},
            {"event_name": "e", "timestamp": day_two},
        ],
    )
    result = await _run(client, token, {"measure": "count", "interval": "day"})
    assert len(result["points"]) == 2
    assert all(point["bucket"] is not None for point in result["points"])
    assert sum(point["value"] for point in result["points"]) == 3


async def test_result_is_cached_on_second_run(client: AsyncClient) -> None:
    token, key = await _setup(client)
    await ingest_events(client, key, [{"event_name": "e"}])
    spec = {"measure": "count"}
    first = await _run(client, token, spec)
    second = await _run(client, token, spec)
    assert first["cached"] is False
    assert second["cached"] is True
