"""Tests for ingestion source management."""

from httpx import AsyncClient

from tests.helpers import API, bearer, invite_and_accept, signup


async def test_create_api_source(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    response = await client.post(
        f"{API}/sources",
        headers=bearer(token),
        json={"name": "Web App", "type": "api"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["type"] == "api"
    assert body["webhook_url"] is None


async def test_create_webhook_source_gets_receiver_url(
    client: AsyncClient,
) -> None:
    token = (await signup(client))["access_token"]
    response = await client.post(
        f"{API}/sources",
        headers=bearer(token),
        json={"name": "Stripe Hook", "type": "webhook"},
    )
    assert response.status_code == 201
    webhook_url = response.json()["webhook_url"]
    assert webhook_url is not None
    assert webhook_url.startswith("/api/v1/webhooks/")


async def test_update_source(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    source_id = (
        await client.post(
            f"{API}/sources",
            headers=bearer(token),
            json={"name": "Old", "type": "api"},
        )
    ).json()["id"]

    response = await client.patch(
        f"{API}/sources/{source_id}",
        headers=bearer(token),
        json={"name": "New Name", "is_active": False},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"
    assert response.json()["is_active"] is False


async def test_delete_source_is_soft(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    source_id = (
        await client.post(
            f"{API}/sources",
            headers=bearer(token),
            json={"name": "Temp", "type": "api"},
        )
    ).json()["id"]

    deleted = await client.delete(
        f"{API}/sources/{source_id}", headers=bearer(token)
    )
    assert deleted.status_code == 204
    # a soft-deleted source is no longer visible
    fetched = await client.get(
        f"{API}/sources/{source_id}", headers=bearer(token)
    )
    assert fetched.status_code == 404


async def test_sources_are_organization_scoped(client: AsyncClient) -> None:
    owner_a = (
        await signup(client, email="a@example.com", organization_name="Org A")
    )["access_token"]
    owner_b = (
        await signup(client, email="b@example.com", organization_name="Org B")
    )["access_token"]

    source_a = (
        await client.post(
            f"{API}/sources",
            headers=bearer(owner_a),
            json={"name": "A source", "type": "api"},
        )
    ).json()["id"]

    assert (await client.get(f"{API}/sources", headers=bearer(owner_b))).json() == []
    cross = await client.get(
        f"{API}/sources/{source_a}", headers=bearer(owner_b)
    )
    assert cross.status_code == 404


async def test_viewer_cannot_create_source(client: AsyncClient) -> None:
    owner = (await signup(client))["access_token"]
    viewer = await invite_and_accept(
        client, owner, email="viewer@example.com", role="viewer"
    )
    response = await client.post(
        f"{API}/sources",
        headers=bearer(viewer),
        json={"name": "X", "type": "api"},
    )
    assert response.status_code == 403
