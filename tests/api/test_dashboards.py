"""Tests for saved queries, dashboards, widgets, and public sharing."""

from typing import Any

from httpx import AsyncClient

from tests.helpers import (
    API,
    bearer,
    create_api_key,
    ingest_events,
    invite_and_accept,
    signup,
)


async def _create_saved_query(
    client: AsyncClient,
    token: str,
    name: str = "Total Events",
    spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = await client.post(
        f"{API}/queries",
        headers=bearer(token),
        json={"name": name, "spec": spec or {"measure": "count"}},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_saved_query_crud(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    created = await _create_saved_query(client, token)
    assert created["spec"]["measure"] == "count"

    listed = await client.get(f"{API}/queries", headers=bearer(token))
    assert len(listed.json()) == 1

    updated = await client.patch(
        f"{API}/queries/{created['id']}",
        headers=bearer(token),
        json={"name": "Renamed"},
    )
    assert updated.json()["name"] == "Renamed"

    deleted = await client.delete(
        f"{API}/queries/{created['id']}", headers=bearer(token)
    )
    assert deleted.status_code == 204
    missing = await client.get(
        f"{API}/queries/{created['id']}", headers=bearer(token)
    )
    assert missing.status_code == 404


async def test_dashboard_crud(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    created = (
        await client.post(
            f"{API}/dashboards", headers=bearer(token), json={"name": "Sales"}
        )
    ).json()
    assert created["name"] == "Sales"
    assert created["widgets"] == []
    assert created["is_public"] is False

    fetched = await client.get(
        f"{API}/dashboards/{created['id']}", headers=bearer(token)
    )
    assert fetched.status_code == 200


async def test_widget_lifecycle_and_data(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)
    await ingest_events(client, key, [{"event_name": "click"}] * 4)

    saved_query = await _create_saved_query(client, token)
    dashboard = (
        await client.post(
            f"{API}/dashboards", headers=bearer(token), json={"name": "D"}
        )
    ).json()
    widget = await client.post(
        f"{API}/widgets",
        headers=bearer(token),
        json={
            "dashboard_id": dashboard["id"],
            "saved_query_id": saved_query["id"],
            "type": "kpi",
            "title": "Total",
        },
    )
    assert widget.status_code == 201

    data = await client.get(
        f"{API}/widgets/{widget.json()['id']}/data", headers=bearer(token)
    )
    assert data.status_code == 200
    assert data.json()["points"][0]["value"] == 4

    full = (
        await client.get(
            f"{API}/dashboards/{dashboard['id']}", headers=bearer(token)
        )
    ).json()
    assert len(full["widgets"]) == 1


async def test_public_sharing(client: AsyncClient) -> None:
    token = (await signup(client))["access_token"]
    key = await create_api_key(client, token)
    await ingest_events(client, key, [{"event_name": "e"}] * 3)

    saved_query = await _create_saved_query(client, token)
    dashboard = (
        await client.post(
            f"{API}/dashboards",
            headers=bearer(token),
            json={"name": "Public D"},
        )
    ).json()
    await client.post(
        f"{API}/widgets",
        headers=bearer(token),
        json={
            "dashboard_id": dashboard["id"],
            "saved_query_id": saved_query["id"],
            "type": "kpi",
            "title": "T",
        },
    )

    shared = await client.patch(
        f"{API}/dashboards/{dashboard['id']}/share",
        headers=bearer(token),
        json={"public": True},
    )
    public_token = shared.json()["public_token"]
    assert public_token is not None

    # Public access — no authentication.
    public = await client.get(f"{API}/public/dashboards/{public_token}")
    assert public.status_code == 200
    assert public.json()["name"] == "Public D"
    assert len(public.json()["widgets"]) == 1

    widget_id = public.json()["widgets"][0]["id"]
    public_data = await client.get(
        f"{API}/public/dashboards/{public_token}/widgets/{widget_id}/data"
    )
    assert public_data.status_code == 200
    assert public_data.json()["points"][0]["value"] == 3

    # Revoking sharing makes the public link 404.
    await client.patch(
        f"{API}/dashboards/{dashboard['id']}/share",
        headers=bearer(token),
        json={"public": False},
    )
    revoked = await client.get(f"{API}/public/dashboards/{public_token}")
    assert revoked.status_code == 404


async def test_dashboards_are_organization_scoped(
    client: AsyncClient,
) -> None:
    owner_a = (
        await signup(client, email="a@example.com", organization_name="Org A")
    )["access_token"]
    owner_b = (
        await signup(client, email="b@example.com", organization_name="Org B")
    )["access_token"]

    dashboard_a = (
        await client.post(
            f"{API}/dashboards",
            headers=bearer(owner_a),
            json={"name": "A dashboard"},
        )
    ).json()

    assert (
        await client.get(f"{API}/dashboards", headers=bearer(owner_b))
    ).json() == []
    cross = await client.get(
        f"{API}/dashboards/{dashboard_a['id']}", headers=bearer(owner_b)
    )
    assert cross.status_code == 404


async def test_viewer_cannot_create_dashboard(client: AsyncClient) -> None:
    owner = (await signup(client))["access_token"]
    viewer = await invite_and_accept(
        client, owner, email="viewer@example.com", role="viewer"
    )
    response = await client.post(
        f"{API}/dashboards", headers=bearer(viewer), json={"name": "X"}
    )
    assert response.status_code == 403


async def test_viewer_can_run_queries(client: AsyncClient) -> None:
    owner = (await signup(client))["access_token"]
    key = await create_api_key(client, owner)
    await ingest_events(client, key, [{"event_name": "e"}])
    viewer = await invite_and_accept(
        client, owner, email="viewer@example.com", role="viewer"
    )
    response = await client.post(
        f"{API}/queries/run", headers=bearer(viewer), json={"measure": "count"}
    )
    assert response.status_code == 200
