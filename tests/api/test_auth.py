"""Tests for the authentication endpoints."""

from httpx import AsyncClient

from tests.helpers import API, bearer, signup


async def test_signup_creates_owner_session(client: AsyncClient) -> None:
    body = await signup(client)
    assert body["access_token"]
    assert body["token_type"] == "bearer"
    assert body["role"] == "owner"
    assert body["user"]["email"] == "owner@example.com"
    assert body["organization"]["name"] == "Acme Inc"


async def test_signup_rejects_duplicate_email(client: AsyncClient) -> None:
    await signup(client)
    response = await client.post(
        f"{API}/auth/signup",
        json={
            "email": "owner@example.com",
            "password": "password123",
            "full_name": "Someone Else",
            "organization_name": "Other Org",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


async def test_login_succeeds_with_correct_credentials(
    client: AsyncClient,
) -> None:
    await signup(client)
    response = await client.post(
        f"{API}/auth/login",
        json={"email": "owner@example.com", "password": "password123"},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


async def test_login_fails_with_wrong_password(client: AsyncClient) -> None:
    await signup(client)
    response = await client.post(
        f"{API}/auth/login",
        json={"email": "owner@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


async def test_me_returns_current_session(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    response = await client.get(f"{API}/auth/me", headers=bearer(token))
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "owner@example.com"
    assert body["role"] == "owner"


async def test_me_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(f"{API}/auth/me")
    assert response.status_code == 401


async def test_refresh_rotates_the_token(client: AsyncClient) -> None:
    # signup sets the refresh-token cookie on the client's cookie jar.
    await signup(client)
    first = await client.post(f"{API}/auth/refresh")
    assert first.status_code == 200
    assert first.json()["access_token"]
    # The cookie rotated; refreshing again with the new cookie still works.
    second = await client.post(f"{API}/auth/refresh")
    assert second.status_code == 200


async def test_refresh_detects_token_reuse(client: AsyncClient) -> None:
    await signup(client)
    stale_token = client.cookies.get("refresh_token")
    assert stale_token is not None

    rotated = await client.post(f"{API}/auth/refresh")
    assert rotated.status_code == 200

    # Replaying the now-spent token must be rejected as reuse.
    client.cookies.clear()
    client.cookies.set("refresh_token", stale_token)
    replay = await client.post(f"{API}/auth/refresh")
    assert replay.status_code == 401
