"""Endpoint tests against the seeded app (14 tracks incl. `tradinginterview`)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.core.domain_events import CurriculumItemUpdated
from backend.core.events import bus
from backend.modules.tracks import service as service_mod

ITEM = {"track_key": "tradinginterview", "title": "Options pricing", "kind": "module"}


def _create(client: TestClient, **overrides: object) -> dict[str, object]:
    r = client.post("/api/tracks/items", json={**ITEM, **overrides})
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


def test_status_reports_implemented(client: TestClient) -> None:
    assert client.get("/api/tracks/_status").json() == {
        "module": "tracks",
        "milestone": "M1",
        "implemented": True,
    }


# --- tracks -------------------------------------------------------------------


def test_list_and_patch_tracks_still_work(client: TestClient) -> None:
    keys = [t["key"] for t in client.get("/api/tracks").json()]
    assert keys[0] == "tradinginterview" and len(keys) == 14
    r = client.patch("/api/tracks/fpga", json={"weekly_target_minutes": 300})
    assert r.status_code == 200 and r.json()["weekly_target_minutes"] == 300
    assert client.patch("/api/tracks/nope", json={"weight": 1}).status_code == 404


def test_create_track_201_then_409_on_duplicate(client: TestClient) -> None:
    body = {"key": "rust", "name": "Rust", "tier": 2, "weekly_target_minutes": 120}
    r = client.post("/api/tracks", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["key"] == "rust" and r.json()["default_preset"] == "deepwork"
    assert "rust" in [t["key"] for t in client.get("/api/tracks").json()]

    assert client.post("/api/tracks", json=body).status_code == 409
    assert (
        client.post("/api/tracks", json={"key": "tradinginterview", "name": "x"}).status_code == 409
    )


def test_create_track_validates_key(client: TestClient) -> None:
    assert client.post("/api/tracks", json={"key": "Bad Key", "name": "x"}).status_code == 422


# --- items --------------------------------------------------------------------


def test_item_crud_round_trip(client: TestClient) -> None:
    created = _create(client, order=1, est_minutes=90, url="https://tradinginterview.com/m1")
    item_id = created["id"]
    assert created["kind"] == "module" and created["status"] == "todo"
    assert created["progress_pct"] == 0 and created["time_spent_minutes"] == 0

    r = client.get("/api/tracks/items", params={"track_key": "tradinginterview"})
    assert r.status_code == 200 and [i["id"] for i in r.json()] == [item_id]
    assert [i["id"] for i in client.get("/api/tracks/items").json()] == [item_id]
    assert client.get("/api/tracks/items", params={"track_key": "fpga"}).json() == []

    r = client.patch(f"/api/tracks/items/{item_id}", json={"title": "Renamed", "status": "done"})
    assert r.status_code == 200
    assert r.json()["title"] == "Renamed" and r.json()["status"] == "done"
    assert r.json()["progress_pct"] == 100 and r.json()["completed_at"] is not None
    assert bus.published == []  # update_item is silent

    r = client.delete(f"/api/tracks/items/{item_id}")
    assert r.status_code == 204 and r.content == b""
    assert client.get("/api/tracks/items").json() == []


def test_items_list_ordering_across_tracks(client: TestClient) -> None:
    c = _create(client, title="c", order=2)["id"]
    a = _create(client, title="a", order=1)["id"]
    b = _create(client, title="b", order=1)["id"]
    f = _create(client, track_key="fpga", title="f", kind="milestone", order=5)["id"]
    assert [i["id"] for i in client.get("/api/tracks/items").json()] == [f, a, b, c]


def test_item_404s(client: TestClient) -> None:
    assert client.get("/api/tracks/items", params={"track_key": "nope"}).status_code == 404
    assert client.post("/api/tracks/items", json={**ITEM, "track_key": "nope"}).status_code == 404
    assert client.patch("/api/tracks/items/999", json={"title": "x"}).status_code == 404
    assert client.delete("/api/tracks/items/999").status_code == 404
    assert (
        client.post("/api/tracks/items/999/progress", json={"progress_pct": 1}).status_code == 404
    )


def test_item_validation(client: TestClient) -> None:
    assert client.post("/api/tracks/items", json={**ITEM, "title": ""}).status_code == 422
    assert client.post("/api/tracks/items", json={**ITEM, "kind": "video"}).status_code == 422


# --- progress -----------------------------------------------------------------


def test_progress_endpoint_logs_and_publishes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    item_id = _create(client)["id"]

    r = client.post(
        f"/api/tracks/items/{item_id}/progress",
        json={"progress_pct": 40, "minutes_added": 35, "notes": "finished intro"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["progress_pct"], body["time_spent_minutes"], body["status"]) == (
        40,
        35,
        "in_progress",
    )
    assert body["notes"] == "[2026-10-21] finished intro"
    assert body["completed_at"] is None

    r = client.post(f"/api/tracks/items/{item_id}/progress", json={"progress_pct": 100})
    body = r.json()
    assert (body["status"], body["time_spent_minutes"]) == ("done", 35)
    assert body["completed_at"] is not None

    names = [e.name for e in bus.published]
    assert names == ["CurriculumItemUpdated", "CurriculumItemUpdated"]
    first, second = bus.published
    assert isinstance(first, CurriculumItemUpdated)
    assert isinstance(second, CurriculumItemUpdated)
    assert first.minutes_added == 35 and first.completed is False
    assert second.completed is True and second.day_key == "2026-10-21"

    assert (
        client.post(f"/api/tracks/items/{item_id}/progress", json={"progress_pct": 101}).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/tracks/items/{item_id}/progress", json={"progress_pct": 5, "minutes_added": -1}
        ).status_code
        == 422
    )


def test_progress_summary_covers_every_active_seeded_track(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    a = _create(client, title="a")["id"]
    _create(client, title="b")
    client.post(f"/api/tracks/items/{a}/progress", json={"progress_pct": 100, "minutes_added": 50})
    client.patch("/api/tracks/puzzles", json={"active": False})

    r = client.get("/api/tracks/progress")
    assert r.status_code == 200
    rows = {row["track_key"]: row for row in r.json()}
    assert len(rows) == 13 and "puzzles" not in rows
    assert r.json()[0]["track_key"] == "tradinginterview"  # seeded order
    ti = rows["tradinginterview"]
    assert ti == {
        "track_key": "tradinginterview",
        "items_total": 2,
        "items_done": 1,
        "pct": 0.5,
        "minutes_this_week": 50,
        "weekly_target_minutes": 600,
    }
    assert rows["fpga"] == {
        "track_key": "fpga",
        "items_total": 0,
        "items_done": 0,
        "pct": 0.0,
        "minutes_this_week": 0,
        "weekly_target_minutes": 240,
    }
