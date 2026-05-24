"""Tests for the invitation lifecycle."""

from httpx import AsyncClient

from tests.helpers import API, bearer, invite_and_accept, signup


async def test_admin_can_create_invitation(client: AsyncClient) -> None:
    owner_token = (await signup(client))["access_token"]
    response = await client.post(
        f"{API}/invites",
        headers=bearer(owner_token),
        json={"email": "new@example.com", "role": "analyst"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["token"]
    assert body["status"] == "pending"
    assert body["role"] == "analyst"


async def test_accept_invitation_creates_member(client: AsyncClient) -> None:
    owner_token = (await signup(client))["access_token"]
    member_token = await invite_and_accept(
        client, owner_token, email="new@example.com", role="analyst"
    )

    # The accepted invitee can act with their new session.
    me = await client.get(f"{API}/auth/me", headers=bearer(member_token))
    assert me.status_code == 200
    assert me.json()["role"] == "analyst"

    members = await client.get(f"{API}/members", headers=bearer(owner_token))
    assert {m["email"] for m in members.json()} == {
        "owner@example.com",
        "new@example.com",
    }


async def test_accept_rejects_unknown_token(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/invites/accept",
        json={
            "token": "not-a-real-token",
            "password": "password123",
            "full_name": "Nobody",
        },
    )
    assert response.status_code == 404


async def test_viewer_cannot_create_invitation(client: AsyncClient) -> None:
    owner_token = (await signup(client))["access_token"]
    viewer_token = await invite_and_accept(
        client, owner_token, email="viewer@example.com", role="viewer"
    )
    response = await client.post(
        f"{API}/invites",
        headers=bearer(viewer_token),
        json={"email": "another@example.com", "role": "viewer"},
    )
    assert response.status_code == 403
