"""Endpoint tests through the app (`client` fixture: lifespan, auto-seed → 5 seeded habits)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.core.domain_events import HabitChecked, HabitUnchecked
from backend.core.events import bus
from backend.modules.habits.tests.conftest import Freeze

WED, THU = "2026-10-21", "2026-10-22"
SEEDED = 5


def create(client: TestClient, name: str, **extra: object) -> dict[str, object]:
    r = client.post("/api/habits", json={"name": name, **extra})
    assert r.status_code == 201, r.text
    return dict(r.json())


def test_status_and_seed_list(client: TestClient) -> None:
    assert client.get("/api/habits/_status").json()["implemented"] is True
    habits = client.get("/api/habits").json()
    assert len(habits) == SEEDED
    assert [h["name"] for h in habits][:2] == ["Up by 08:00", "No phone for the first hour"]


def test_create_patch_archive_flow(client: TestClient) -> None:
    created = create(client, "Stretch", description="5 min", target_per_week=3, sort_order=9)
    assert created["cadence"] == "daily" and created["target_per_week"] == 3
    assert created["active"] is True and "created_at" in created
    hid = created["id"]

    r = client.patch(f"/api/habits/{hid}", json={"name": "Mobility", "cadence": "weekly"})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["cadence"], r.json()["target_per_week"]) == (
        "Mobility",
        "weekly",
        3,
    )

    assert client.delete(f"/api/habits/{hid}").status_code == 204
    assert client.delete(f"/api/habits/{hid}").status_code == 204  # idempotent
    ids = {h["id"] for h in client.get("/api/habits").json()}
    assert hid not in ids and len(ids) == SEEDED
    hidden = client.get("/api/habits", params={"include_inactive": "true"}).json()
    row = next(h for h in hidden if h["id"] == hid)
    assert row["active"] is False
    assert hid not in {i["habit"]["id"] for i in client.get("/api/habits/today").json()["items"]}


def test_check_uncheck_and_today(client: TestClient, freeze: Freeze) -> None:
    freeze(WED)
    hid = create(client, "Read")["id"]

    r = client.post(f"/api/habits/{hid}/check")  # no body needed
    assert r.status_code == 200
    body = r.json()
    assert body["habit"]["id"] == hid and body["checked"] is True and body["streak"] == 1

    assert client.post(f"/api/habits/{hid}/check", json={}).json()["checked"] is True
    assert len([e for e in bus.published if isinstance(e, HabitChecked)]) == 1

    today = client.get("/api/habits/today").json()
    assert today["day_key"] == WED
    assert (today["checked"], today["total"]) == (1, SEEDED + 1)
    mine = next(i for i in today["items"] if i["habit"]["id"] == hid)
    assert mine["checked"] is True and mine["never_miss_twice_warning"] is False

    r = client.delete(f"/api/habits/{hid}/check")
    assert r.status_code == 200 and r.json()["checked"] is False
    assert client.delete(f"/api/habits/{hid}/check").status_code == 200  # no-op
    unchecked = [e for e in bus.published if isinstance(e, HabitUnchecked)]
    assert len(unchecked) == 1 and (unchecked[0].habit_id, unchecked[0].day_key) == (hid, WED)
    assert client.get("/api/habits/today").json()["checked"] == 0


def test_check_with_explicit_day_keys(client: TestClient, freeze: Freeze) -> None:
    freeze(WED)
    hid = create(client, "Read")["id"]

    r = client.post(f"/api/habits/{hid}/check", json={"day_key": "2026-10-20"})
    assert r.status_code == 200 and r.json()["checked"] is True
    assert client.post(f"/api/habits/{hid}/check").json()["streak"] == 2

    view = client.get("/api/habits/today", params={"day_key": "2026-10-20"}).json()
    assert view["day_key"] == "2026-10-20"
    assert next(i for i in view["items"] if i["habit"]["id"] == hid)["checked"] is True

    r = client.delete(f"/api/habits/{hid}/check", params={"day_key": "2026-10-20"})
    assert r.status_code == 200 and r.json()["checked"] is False
    assert client.get("/api/habits/today").json()["checked"] == 1  # today's check untouched


def test_never_miss_twice_flag_in_today(client: TestClient, freeze: Freeze) -> None:
    freeze("2026-10-01")
    hid = create(client, "Read")["id"]
    freeze(WED)
    client.post(f"/api/habits/{hid}/check", json={"day_key": "2026-10-19"})  # Mon; Tue missed

    mine = next(
        i for i in client.get("/api/habits/today").json()["items"] if i["habit"]["id"] == hid
    )
    assert mine["missed_yesterday"] is True
    assert mine["never_miss_twice_warning"] is True
    assert mine["streak"] == 0


def test_streaks_endpoint(client: TestClient, freeze: Freeze) -> None:
    freeze(WED)
    hid = create(client, "Read")["id"]
    for day in ("2026-10-19", "2026-10-20", WED):
        client.post(f"/api/habits/{hid}/check", json={"day_key": day})

    rows = client.get("/api/habits/streaks").json()
    assert len(rows) == SEEDED + 1
    mine = next(s for s in rows if s["habit_id"] == hid)
    assert mine == {
        "habit_id": hid,
        "current_streak": 3,
        "longest_streak": 3,
        "last_checked_day": WED,
        "checks_this_week": 3,
    }
    seeded = next(s for s in rows if s["habit_id"] != hid)
    assert seeded["current_streak"] == 0 and seeded["last_checked_day"] is None


def test_heatmap_endpoint(client: TestClient, freeze: Freeze) -> None:
    freeze(WED)
    hid = create(client, "Read")["id"]
    client.post(f"/api/habits/{hid}/check")

    default = client.get(f"/api/habits/{hid}/heatmap").json()
    assert default["weeks"] == 26 and default["cells"][-1] == {"day_key": WED, "checked": True}

    hm = client.get(f"/api/habits/{hid}/heatmap", params={"weeks": 1}).json()
    assert [c["day_key"] for c in hm["cells"]] == ["2026-10-19", "2026-10-20", WED]
    assert hm["completion_rate"] == 1.0  # created today → one eligible day, checked


def test_404_for_unknown_habit(client: TestClient) -> None:
    missing = 999_999
    assert client.patch(f"/api/habits/{missing}", json={"name": "x"}).status_code == 404
    assert client.delete(f"/api/habits/{missing}").status_code == 404
    assert client.post(f"/api/habits/{missing}/check").status_code == 404
    assert client.delete(f"/api/habits/{missing}/check").status_code == 404
    assert client.get(f"/api/habits/{missing}/heatmap").status_code == 404
    assert bus.published == []


def test_422_validation(client: TestClient) -> None:
    hid = create(client, "Read")["id"]
    assert client.post("/api/habits", json={"name": ""}).status_code == 422
    assert client.post("/api/habits", json={"name": "x", "target_per_week": 8}).status_code == 422
    assert client.patch(f"/api/habits/{hid}", json={"cadence": "monthly"}).status_code == 422
    assert client.post(f"/api/habits/{hid}/check", json={"day_key": "today"}).status_code == 422
    assert (
        client.post(f"/api/habits/{hid}/check", json={"day_key": "2026-13-45"}).status_code == 422
    )
    assert client.delete(f"/api/habits/{hid}/check", params={"day_key": "nope"}).status_code == 422
    assert client.get("/api/habits/today", params={"day_key": "2026-02-30"}).status_code == 422
    assert client.get(f"/api/habits/{hid}/heatmap", params={"weeks": 0}).status_code == 422
    assert client.patch("/api/habits/abc", json={"name": "x"}).status_code == 422
    assert bus.published == []


def test_409_on_duplicate_name(client: TestClient) -> None:
    r = client.post("/api/habits", json={"name": "Exercise"})  # seeded name
    assert r.status_code == 409
    hid = create(client, "Read")["id"]
    assert client.patch(f"/api/habits/{hid}", json={"name": "Exercise"}).status_code == 409
    assert client.get("/api/habits").json().__len__() == SEEDED + 1
