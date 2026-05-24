"""Tests for the event ingestion pipeline.

Celery runs eagerly here (see conftest), so a `POST /events` flows all the way
through the worker into the events table within the test.
"""

import uuid

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.helpers import API, bearer, create_api_key, signup


async def test_ingest_single_event(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)

    response = await client.post(
        f"{API}/events",
        headers={"X-API-Key": key},
        json={"event_name": "page_view", "properties": {"path": "/home"}},
    )
    assert response.status_code == 202
    assert response.json()["accepted"] == 1

    events = (await client.get(f"{API}/events", headers=bearer(token))).json()
    assert len(events) == 1
    assert events[0]["event_name"] == "page_view"
    assert events[0]["properties"]["path"] == "/home"


async def test_ingest_batch(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)

    batch = {
        "events": [
            {"event_name": "click"},
            {"event_name": "click"},
            {"event_name": "scroll"},
        ]
    }
    response = await client.post(
        f"{API}/events/batch", headers={"X-API-Key": key}, json=batch
    )
    assert response.status_code == 202
    assert response.json()["accepted"] == 3

    events = (await client.get(f"{API}/events", headers=bearer(token))).json()
    assert len(events) == 3


async def test_ingest_requires_api_key(client: AsyncClient) -> None:
    await signup(client)
    response = await client.post(f"{API}/events", json={"event_name": "x"})
    assert response.status_code == 401


async def test_ingest_rejects_invalid_api_key(client: AsyncClient) -> None:
    await signup(client)
    response = await client.post(
        f"{API}/events",
        headers={"X-API-Key": "ak_live_not_a_real_key"},
        json={"event_name": "x"},
    )
    assert response.status_code == 401


async def test_ingest_rejects_revoked_api_key(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    created = (
        await client.post(
            f"{API}/api-keys", headers=bearer(token), json={"name": "K"}
        )
    ).json()
    await client.delete(
        f"{API}/api-keys/{created['id']}", headers=bearer(token)
    )

    response = await client.post(
        f"{API}/events",
        headers={"X-API-Key": created["key"]},
        json={"event_name": "x"},
    )
    assert response.status_code == 401


async def test_ingest_rejects_invalid_payload(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)
    response = await client.post(
        f"{API}/events", headers={"X-API-Key": key}, json={"properties": {}}
    )
    assert response.status_code == 422


async def test_ingest_rejects_unknown_source(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)
    response = await client.post(
        f"{API}/events",
        headers={"X-API-Key": key},
        json={"event_name": "x", "source_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404


async def test_csv_import(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    csv_text = "event_name,distinct_id,country\nsignup,u1,US\nlogin,u2,UK\n"
    files = {"file": ("events.csv", csv_text, "text/csv")}

    response = await client.post(
        f"{API}/events/import", headers=bearer(token), files=files
    )
    assert response.status_code == 202
    task_id = response.json()["task_id"]

    status = await client.get(
        f"{API}/events/import/{task_id}", headers=bearer(token)
    )
    assert status.status_code == 200
    body = status.json()
    assert body["state"] == "SUCCESS"
    assert body["result"]["inserted"] == 2

    events = (await client.get(f"{API}/events", headers=bearer(token))).json()
    assert len(events) == 2


async def test_csv_import_reports_bad_rows(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    # The middle row has no event_name and must be rejected.
    csv_text = "event_name,distinct_id\nsignup,u1\n,u2\nlogin,u3\n"
    files = {"file": ("events.csv", csv_text, "text/csv")}

    response = await client.post(
        f"{API}/events/import", headers=bearer(token), files=files
    )
    task_id = response.json()["task_id"]
    result = (
        await client.get(
            f"{API}/events/import/{task_id}", headers=bearer(token)
        )
    ).json()["result"]
    assert result["total"] == 3
    assert result["inserted"] == 2
    assert result["failed"] == 1


async def test_webhook_ingestion(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    source = (
        await client.post(
            f"{API}/sources",
            headers=bearer(token),
            json={"name": "Hook", "type": "webhook"},
        )
    ).json()

    # The webhook URL needs no authentication — the token is the credential.
    response = await client.post(
        source["webhook_url"],
        json={"events": [{"event_name": "webhook_event"}]},
    )
    assert response.status_code == 202

    events = (await client.get(f"{API}/events", headers=bearer(token))).json()
    assert len(events) == 1
    assert events[0]["event_name"] == "webhook_event"


async def test_events_are_organization_scoped(client: AsyncClient) -> None:
    owner_a = (
        await signup(client, email="a@example.com", organization_name="Org A")
    )["access_token"]
    owner_b = (
        await signup(client, email="b@example.com", organization_name="Org B")
    )["access_token"]
    key_a = await create_api_key(client, owner_a)

    await client.post(
        f"{API}/events",
        headers={"X-API-Key": key_a},
        json={"event_name": "a_event"},
    )

    assert (await client.get(f"{API}/events", headers=bearer(owner_b))).json() == []
    assert len(
        (await client.get(f"{API}/events", headers=bearer(owner_a))).json()
    ) == 1


async def test_rate_limit_enforced(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Drop the ingestion limit to 3/min for this test only.
    monkeypatch.setenv("RATE_LIMIT_INGEST_PER_MINUTE", "3")
    get_settings.cache_clear()
    try:
        token = (await signup(client))["access_token"]
        key = await create_api_key(client, token)
        statuses = []
        for _ in range(5):
            response = await client.post(
                f"{API}/events",
                headers={"X-API-Key": key},
                json={"event_name": "x"},
            )
            statuses.append(response.status_code)
        assert statuses.count(202) == 3
        assert statuses.count(429) == 2
    finally:
        get_settings.cache_clear()
