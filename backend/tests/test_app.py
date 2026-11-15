from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.core.prefs import PrefsService
from backend.core.seed import run_seed
from backend.modules.registry import MODULE_NAMES, load_modules


def test_health(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["env"] == "test"
    assert len(body["day_key"]) == 10


def test_every_module_is_mounted_with_status(client: TestClient) -> None:
    names = [m["name"] for m in client.get("/api/modules").json()]
    assert tuple(names) == MODULE_NAMES
    for name in names:
        r = client.get(f"/api/{name}/_status")
        assert r.status_code == 200, name
        assert r.json()["module"] == name


def test_seed_loads_tracks_habits_prefs(client: TestClient) -> None:
    tracks = client.get("/api/tracks").json()
    assert len(tracks) == 14
    assert {t["tier"] for t in tracks} == {1, 2, 3}
    assert tracks[0]["key"] == "tradinginterview"  # ordered by tier, sort_order
    habits = client.get("/api/habits").json()
    assert len(habits) == 5
    prefs = client.get("/api/prefs").json()
    assert prefs["wake_time"] == "08:00"
    assert prefs["budget_minutes"]["mon"] == 480


def test_seed_is_idempotent_and_keeps_edits(client: TestClient, db: Session) -> None:
    client.patch("/api/tracks/cube", json={"weekly_target_minutes": 120})
    client.put("/api/prefs/wake_time", json={"value": "07:30"})
    results = run_seed(db, load_modules())
    assert results == {"prefs": 0, "tracks": 0, "habits": 0, "stats": 0, "tutor": 0}
    assert PrefsService(db).get("wake_time") == "07:30"
    assert (
        next(t for t in client.get("/api/tracks").json() if t["key"] == "cube")[
            "weekly_target_minutes"
        ]
        == 120
    )


def test_prefs_crud(client: TestClient) -> None:
    assert client.get("/api/prefs/nope").status_code == 404
    r = client.put("/api/prefs/theme", json={"value": "light"})
    assert r.status_code == 200 and r.json()["value"] == "light"
    assert client.get("/api/prefs/theme").json()["value"] == "light"
    assert client.delete("/api/prefs/theme").status_code == 204
    assert client.get("/api/prefs/theme").status_code == 404


def test_track_patch_404(client: TestClient) -> None:
    assert client.patch("/api/tracks/missing", json={"weight": 0.1}).status_code == 404


def test_best_hours_default_from_wake_time(client: TestClient) -> None:
    body = client.get("/api/profile/best-hours").json()
    assert body["confidence"] == 0.0
    assert body["hours"][:4] == [9, 10, 11, 12]
