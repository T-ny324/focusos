from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.modules.profile.models import StatAttribute
from backend.modules.profile.tests.conftest import FakeClock

BASE = "/api/profile/stats"


@pytest.fixture(autouse=True)
def _empty_stats(client: TestClient, db: Session) -> None:
    """The app seeds the six default attributes at startup; these tests want a blank slate."""
    db.execute(delete(StatAttribute))
    db.commit()


def make(client: TestClient, key: str, value: float | None = 50, **kw: Any) -> Any:
    body = {
        "key": key,
        "name": key.upper(),
        "sources": [{"kind": "self_rating", "value": value}],
        **kw,
    }
    return client.post(f"{BASE}/attributes", json=body)


def make3(client: TestClient) -> None:
    for i, k in enumerate(("a", "b", "c")):
        assert make(client, k, 10 * (i + 1)).status_code == 201


def test_status_and_best_hours(client: TestClient) -> None:
    assert client.get("/api/profile/_status").json()["implemented"] is True
    assert client.get("/api/profile/best-hours").status_code == 200


def test_attribute_endpoints(client: TestClient, clock: FakeClock) -> None:
    r = make(client, "a", 10)
    assert r.status_code == 201
    body = r.json()
    assert body["key"] == "a" and body["sources"][0]["value_day"] == "2026-11-11"
    assert make(client, "a").status_code == 409
    assert make(client, "Bad Key").status_code == 422
    bad = make(client, "x", sources=[{"kind": "tutor_track", "ref": "Nope"}])
    assert bad.status_code == 422
    r = client.post(
        f"{BASE}/attributes",
        json={"key": "t", "name": "T", "sources": [{"kind": "track_progress"}]},
    )
    assert r.status_code == 422
    assert client.get(f"{BASE}/attributes/a").json()["name"] == "A"
    assert client.get(f"{BASE}/attributes/zz").status_code == 404
    assert client.put(f"{BASE}/attributes/zz", json={"name": "x"}).status_code == 404
    assert client.delete(f"{BASE}/attributes/zz").status_code == 404
    put = client.put(
        f"{BASE}/attributes/a",
        json={
            "name": "Renamed",
            "sort_order": 3,
            "sources": [{"kind": "self_rating", "value": 10}],
        },
    )
    assert put.status_code == 200 and put.json()["name"] == "Renamed"


def test_limits_and_include_inactive(client: TestClient) -> None:
    make3(client)
    assert client.delete(f"{BASE}/attributes/a").status_code == 409
    r = client.put(f"{BASE}/attributes/a", json={"name": "A", "active": False})
    assert r.status_code == 409
    assert make(client, "d").status_code == 201
    r = client.put(f"{BASE}/attributes/d", json={"name": "D", "active": False})
    assert r.status_code == 200
    assert [a["key"] for a in client.get(f"{BASE}/attributes").json()] == ["a", "b", "c"]
    full = client.get(f"{BASE}/attributes", params={"include_inactive": "true"}).json()
    assert [a["key"] for a in full] == ["a", "b", "c", "d"]
    assert client.delete(f"{BASE}/attributes/d").status_code == 204
    for k in "efghijk":
        make(client, k)
    assert make(client, "z").status_code == 409  # 3 + 7 = 10 active


def test_current_radar(client: TestClient) -> None:
    make3(client)
    body = client.get(f"{BASE}/current").json()
    assert [a["attribute_key"] for a in body["axes"]] == ["a", "b", "c"]
    assert body["strengths"] == ["c", "b"] and body["weaknesses"] == ["a"]
    assert body["axes"][0]["sources"][0]["used"] is True


def test_snapshot_endpoints(client: TestClient, clock: FakeClock) -> None:
    make3(client)
    r = client.post(f"{BASE}/snapshots", json={"label": "first", "note": "hi"})
    assert r.status_code == 201
    snap = r.json()
    assert snap["trigger"] == "manual" and len(snap["values"]) == 3
    clock.advance(days=1)
    assert client.post(f"{BASE}/snapshots", json={}).status_code == 201
    rows = client.get(f"{BASE}/snapshots").json()
    assert [x["label"] for x in rows] == [None, "first"]
    assert rows[0]["mean_score"] == 20.0 and rows[0]["attribute_count"] == 3
    assert len(client.get(f"{BASE}/snapshots", params={"limit": 1}).json()) == 1
    assert client.get(f"{BASE}/snapshots", params={"limit": 0}).status_code == 422
    assert client.get(f"{BASE}/snapshots/{snap['id']}").json() == snap
    assert client.get(f"{BASE}/snapshots/999").status_code == 404


def test_snapshots_are_immutable_over_http(client: TestClient) -> None:
    make3(client)
    sid = client.post(f"{BASE}/snapshots", json={}).json()["id"]
    url = f"{BASE}/snapshots/{sid}"
    assert client.put(url, json={}).status_code == 405
    assert client.patch(url, json={}).status_code == 405
    assert client.delete(url).status_code == 405
    assert client.delete(f"{BASE}/snapshots").status_code == 405
    client.put(f"{BASE}/attributes/a", json={"name": "Changed"})
    assert client.get(url).json()["values"][0]["attribute_name"] == "A"


def test_history_endpoint(client: TestClient) -> None:
    make3(client)
    client.post(f"{BASE}/snapshots", json={})
    h = client.get(f"{BASE}/history", params={"attribute_key": "a"}).json()
    assert h["name"] == "A" and len(h["points"]) == 1 and h["current"]["score"] == 10.0
    make(client, "d")
    client.delete(f"{BASE}/attributes/d")
    assert client.get(f"{BASE}/history", params={"attribute_key": "d"}).status_code == 404
    client.post(f"{BASE}/snapshots", json={})
    assert client.get(f"{BASE}/history", params={"attribute_key": "nope"}).status_code == 404
    assert client.get(f"{BASE}/history").status_code == 422


def test_history_of_deleted_attribute(client: TestClient) -> None:
    for k in "abcd":
        make(client, k)
    client.post(f"{BASE}/snapshots", json={})
    assert client.delete(f"{BASE}/attributes/d").status_code == 204
    h = client.get(f"{BASE}/history", params={"attribute_key": "d"}).json()
    assert h["name"] == "D" and h["current"] is None and len(h["points"]) == 1
