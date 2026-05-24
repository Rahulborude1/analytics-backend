"""Tests for API key management."""

from httpx import AsyncClient

from tests.helpers import API, bearer, invite_and_accept, signup


async def test_admin_can_create_api_key(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    response = await client.post(
        f"{API}/api-keys", headers=bearer(token), json={"name": "Production"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["key"].startswith("ak_live_")
    assert body["name"] == "Production"
    assert body["is_active"] is True


async def test_listing_never_exposes_the_secret(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    await client.post(
        f"{API}/api-keys", headers=bearer(token), json={"name": "K1"}
    )
    response = await client.get(f"{API}/api-keys", headers=bearer(token))
    assert response.status_code == 200
    keys = response.json()
    assert len(keys) == 1
    assert "key" not in keys[0]


async def test_revoke_api_key(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key_id = (
        await client.post(
            f"{API}/api-keys", headers=bearer(token), json={"name": "K"}
        )
    ).json()["id"]

    revoke = await client.delete(
        f"{API}/api-keys/{key_id}", headers=bearer(token)
    )
    assert revoke.status_code == 204

    listed = (await client.get(f"{API}/api-keys", headers=bearer(token))).json()
    assert listed[0]["is_active"] is False


async def test_rotate_api_key(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    created = (
        await client.post(
            f"{API}/api-keys", headers=bearer(token), json={"name": "K"}
        )
    ).json()

    rotate = await client.post(
        f"{API}/api-keys/{created['id']}/rotate", headers=bearer(token)
    )
    assert rotate.status_code == 200
    rotated = rotate.json()
    assert rotated["key"].startswith("ak_live_")
    assert rotated["key"] != created["key"]
    assert rotated["id"] != created["id"]


async def test_viewer_cannot_create_api_key(client: AsyncClient) -> None:
    owner = (await signup(client))["access_token"]
    viewer = await invite_and_accept(
        client, owner, email="viewer@example.com", role="viewer"
    )
    response = await client.post(
        f"{API}/api-keys", headers=bearer(viewer), json={"name": "X"}
    )
    assert response.status_code == 403
