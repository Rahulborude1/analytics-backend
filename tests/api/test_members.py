"""Tests for RBAC enforcement and cross-organization data isolation."""

from httpx import AsyncClient

from tests.helpers import API, bearer, invite_and_accept, signup


async def test_viewer_cannot_update_organization(client: AsyncClient) -> None:
    owner_token = (await signup(client))["access_token"]
    viewer_token = await invite_and_accept(
        client, owner_token, email="viewer@example.com", role="viewer"
    )
    response = await client.patch(
        f"{API}/organizations/current",
        headers=bearer(viewer_token),
        json={"name": "Renamed"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


async def test_admin_can_update_organization(client: AsyncClient) -> None:
    owner_token = (await signup(client))["access_token"]
    admin_token = await invite_and_accept(
        client, owner_token, email="admin@example.com", role="admin"
    )
    response = await client.patch(
        f"{API}/organizations/current",
        headers=bearer(admin_token),
        json={"name": "Renamed Co"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Renamed Co"


async def test_members_list_is_organization_scoped(client: AsyncClient) -> None:
    owner_a = (
        await signup(client, email="a@example.com", organization_name="Org A")
    )["access_token"]
    owner_b = (
        await signup(client, email="b@example.com", organization_name="Org B")
    )["access_token"]

    members_a = await client.get(f"{API}/members", headers=bearer(owner_a))
    members_b = await client.get(f"{API}/members", headers=bearer(owner_b))

    assert {m["email"] for m in members_a.json()} == {"a@example.com"}
    assert {m["email"] for m in members_b.json()} == {"b@example.com"}


async def test_cannot_modify_member_of_another_organization(
    client: AsyncClient,
) -> None:
    owner_a = (
        await signup(client, email="a@example.com", organization_name="Org A")
    )["access_token"]
    owner_b = (
        await signup(client, email="b@example.com", organization_name="Org B")
    )["access_token"]

    member_a_id = (
        await client.get(f"{API}/members", headers=bearer(owner_a))
    ).json()[0]["id"]

    # Org B's owner must not be able to reach org A's membership.
    response = await client.patch(
        f"{API}/members/{member_a_id}/role",
        headers=bearer(owner_b),
        json={"role": "viewer"},
    )
    assert response.status_code == 404


async def test_last_owner_cannot_be_removed(client: AsyncClient) -> None:
    owner_token = (await signup(client))["access_token"]
    own_membership_id = (
        await client.get(f"{API}/members", headers=bearer(owner_token))
    ).json()[0]["id"]

    response = await client.delete(
        f"{API}/members/{own_membership_id}", headers=bearer(owner_token)
    )
    assert response.status_code == 409
