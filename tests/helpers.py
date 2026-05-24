"""Shared helpers for the test suite."""

from typing import Any

from httpx import AsyncClient

API = "/api/v1"


def bearer(token: str) -> dict[str, str]:
    """Build an Authorization header for the given access token."""
    return {"Authorization": f"Bearer {token}"}


async def signup(
    client: AsyncClient,
    *,
    email: str = "owner@example.com",
    password: str = "password123",
    full_name: str = "Owner User",
    organization_name: str = "Acme Inc",
) -> dict[str, Any]:
    """Sign up a new owner + organization and return the AuthResponse JSON."""
    response = await client.post(
        f"{API}/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": organization_name,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def invite_and_accept(
    client: AsyncClient,
    owner_token: str,
    *,
    email: str,
    role: str,
) -> str:
    """Invite `email` at `role`, accept the invite, return the member's token."""
    invite = await client.post(
        f"{API}/invites",
        headers=bearer(owner_token),
        json={"email": email, "role": role},
    )
    assert invite.status_code == 201, invite.text

    accepted = await client.post(
        f"{API}/invites/accept",
        json={
            "token": invite.json()["token"],
            "password": "password123",
            "full_name": "Invited Member",
        },
    )
    assert accepted.status_code == 200, accepted.text
    return accepted.json()["access_token"]


async def create_api_key(
    client: AsyncClient, owner_token: str, name: str = "Default Key"
) -> str:
    """Create an API key and return its full secret value."""
    response = await client.post(
        f"{API}/api-keys",
        headers=bearer(owner_token),
        json={"name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()["key"]


async def ingest_events(
    client: AsyncClient, api_key: str, events: list[dict[str, Any]]
) -> None:
    """Ingest a batch of events through the API (processed eagerly in tests)."""
    response = await client.post(
        f"{API}/events/batch",
        headers={"X-API-Key": api_key},
        json={"events": events},
    )
    assert response.status_code == 202, response.text
