"""Endpoint tests for the review module (`client` = TestClient with lifespan + in-memory DB)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.core.domain_events import DayShutdown, MorningPlanDone
from backend.core.events import bus
from backend.modules.review import service

TODAY = "2026-10-26"
YESTERDAY = "2026-10-25"
BASE = "/api/review"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "today_key", lambda: TODAY)


def test_status_reports_implemented(client: TestClient) -> None:
    body = client.get(f"{BASE}/_status").json()
    assert body == {"module": "review", "milestone": "M1", "implemented": True}
    mods = {m["name"]: m for m in client.get("/api/modules").json()}
    assert mods["review"]["implemented"] is True


def test_get_day_creates_with_defaults(client: TestClient) -> None:
    r = client.get(f"{BASE}/day")
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "day_key": TODAY,
        "morning_done_at": None,
        "top3": [],
        "energy": None,
        "shutdown_at": None,
        "rating": None,
        "lesson": None,
        "top3_tomorrow": [],
        "notes": None,
    }
    assert client.get(f"{BASE}/day").json() == body  # idempotent


def test_get_day_explicit_and_invalid_day_key(client: TestClient) -> None:
    r = client.get(f"{BASE}/day", params={"day_key": "2026-10-20"})
    assert r.status_code == 200 and r.json()["day_key"] == "2026-10-20"
    assert client.get(f"{BASE}/day", params={"day_key": "nope"}).status_code == 422
    assert client.get(f"{BASE}/day", params={"day_key": "2026-13-45"}).status_code == 422


def test_morning_endpoint_cleans_validates_and_replaces(client: TestClient) -> None:
    r = client.post(f"{BASE}/day/morning", json={"top3": [" A ", "", "B"], "energy": 4})
    assert r.status_code == 200
    body = r.json()
    assert body["top3"] == ["A", "B"]
    assert body["energy"] == 4
    assert body["morning_done_at"] is not None
    assert body["day_key"] == TODAY
    four = {"top3": ["1", "2", "3", "4"]}
    assert client.post(f"{BASE}/day/morning", json=four).status_code == 422
    assert client.post(f"{BASE}/day/morning", json={"top3": ["1"], "energy": 0}).status_code == 422
    assert client.post(f"{BASE}/day/morning", json={}).status_code == 422
    # re-submit replaces
    again = client.post(f"{BASE}/day/morning", json={"top3": ["C"]}).json()
    assert again["top3"] == ["C"] and again["energy"] is None
    assert [type(e) for e in bus.published] == [MorningPlanDone, MorningPlanDone]


def test_morning_endpoint_explicit_day_key(client: TestClient) -> None:
    r = client.post(f"{BASE}/day/morning", params={"day_key": "2026-10-20"}, json={"top3": ["x"]})
    assert r.status_code == 200 and r.json()["day_key"] == "2026-10-20"
    bad = client.post(f"{BASE}/day/morning", params={"day_key": "nope"}, json={"top3": ["x"]})
    assert bad.status_code == 422


def test_shutdown_endpoint_and_next_day_prefill(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(service, "backup_now", lambda: calls.append(1))
    payload = {
        "rating": 4,
        "lesson": "Less scrolling",
        "top3_tomorrow": [" P1 ", "", "P2"],
        "notes": None,
    }
    r = client.post(f"{BASE}/day/shutdown", params={"day_key": YESTERDAY}, json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["day_key"] == YESTERDAY
    assert body["rating"] == 4 and body["lesson"] == "Less scrolling"
    assert body["top3_tomorrow"] == ["P1", "P2"]
    assert body["shutdown_at"] is not None
    assert body["notes"] is None
    assert calls == [1]
    assert [type(e) for e in bus.published] == [DayShutdown]
    # today's row (created on first read) is pre-filled from yesterday's top3_tomorrow
    today = client.get(f"{BASE}/day").json()
    assert today["top3"] == ["P1", "P2"]
    assert today["morning_done_at"] is None


def test_shutdown_endpoint_validation(client: TestClient) -> None:
    bad = [
        {"rating": 0, "lesson": "x", "top3_tomorrow": []},
        {"rating": 3, "lesson": "", "top3_tomorrow": []},
        {"rating": 3, "lesson": "   ", "top3_tomorrow": []},
        {"rating": 3, "top3_tomorrow": []},
        {"rating": 3, "lesson": "x", "top3_tomorrow": ["1", "2", "3", "4"]},
    ]
    for payload in bad:
        assert client.post(f"{BASE}/day/shutdown", json=payload).status_code == 422, payload
    ok = {"rating": 3, "lesson": "x", "top3_tomorrow": []}
    r = client.post(f"{BASE}/day/shutdown", params={"day_key": "nope"}, json=ok)
    assert r.status_code == 422
    assert bus.published == []


def test_full_ritual_in_order(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "backup_now", lambda: None)
    client.post(f"{BASE}/day/morning", json={"top3": ["a"], "energy": 3})
    r = client.post(
        f"{BASE}/day/shutdown",
        json={"rating": 5, "lesson": "l", "top3_tomorrow": ["b"], "notes": "n"},
    )
    body = r.json()
    assert body["top3"] == ["a"] and body["energy"] == 3  # morning data kept
    assert body["top3_tomorrow"] == ["b"] and body["notes"] == "n"
    assert [type(e) for e in bus.published] == [MorningPlanDone, DayShutdown]


def test_recent_endpoint(client: TestClient) -> None:
    for key in ("2026-10-12", "2026-10-13", "2026-10-26"):
        client.get(f"{BASE}/day", params={"day_key": key})
    keys = [r["day_key"] for r in client.get(f"{BASE}/recent").json()]
    assert keys == ["2026-10-26", "2026-10-13"]  # default 14-day window; 10-12 falls outside
    one = client.get(f"{BASE}/recent", params={"days": 1}).json()
    assert [r["day_key"] for r in one] == ["2026-10-26"]
    assert client.get(f"{BASE}/recent", params={"days": 0}).status_code == 422
    assert client.get(f"{BASE}/recent", params={"days": 366}).status_code == 422
