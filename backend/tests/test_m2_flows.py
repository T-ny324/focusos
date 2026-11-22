"""Cross-module M2 flows through the HTTP API (SRS, projects, applications, planner draft, gym)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from backend.core.clock import shift_day


def _json(resp: Any) -> Any:
    assert resp.status_code < 400, (resp.status_code, resp.text)
    return resp.json()


def _today(client: TestClient) -> str:
    return str(_json(client.get("/api/health"))["day_key"])


def _log_failed_question(client: TestClient, title: str = "Two envelopes") -> dict[str, Any]:
    return dict(
        _json(
            client.post(
                "/api/practice/questions",
                json={
                    "kind": "probability",
                    "source": "TradingInterview",
                    "title": title,
                    "topics": ["conditional-prob"],
                    "difficulty": 3,
                    "outcome": "failed",
                    "insight": "Condition on the observed amount",
                },
            )
        )
    )


def test_failed_question_enters_review_queue_and_good_review_schedules_it(
    client: TestClient,
) -> None:
    today = _today(client)
    tomorrow = shift_day(today, 1)
    question = _log_failed_question(client)

    assert _json(client.get(f"/api/practice/reviews/due?day_key={today}")) == []
    due = _json(client.get(f"/api/practice/reviews/due?day_key={tomorrow}"))
    assert [d["question"]["id"] for d in due] == [question["id"]]
    item = due[0]
    assert item["due_day"] == tomorrow and item["reps"] == 0

    summary = _json(client.get("/api/practice/reviews/summary"))
    assert summary["due_tomorrow"] == 1 and summary["reviewed_today"] == 0

    reviewed = _json(client.post(f"/api/practice/reviews/{item['id']}", json={"result": "good"}))
    assert reviewed["interval_days"] == 1
    assert reviewed["reps"] == 1 and reviewed["last_result"] == "good"
    assert reviewed["last_reviewed_day"] == today
    assert reviewed["due_day"] == shift_day(today, reviewed["interval_days"])

    after = _json(client.get("/api/practice/reviews/summary"))
    assert after["reviewed_today"] == 1 and after["total_items"] == 1


def test_project_minutes_count_toward_track_weekly_minutes(client: TestClient) -> None:
    before = {t["track_key"]: t for t in _json(client.get("/api/tracks/progress"))}
    assert before["fpga"]["minutes_this_week"] == 0

    project = _json(
        client.post(
            "/api/tracks/projects",
            json={"track_key": "fpga", "name": "UART receiver", "goal": "Loopback on the board"},
        )
    )
    entry = _json(
        client.post(
            f"/api/tracks/projects/{project['id']}/log",
            json={"text": "Wrote the baud generator", "minutes": 30},
        )
    )
    assert entry["minutes"] == 30

    progress = {t["track_key"]: t for t in _json(client.get("/api/tracks/progress"))}
    assert progress["fpga"]["minutes_this_week"] == 30


def test_application_deadline_surfaces_and_applying_is_counted(client: TestClient) -> None:
    today = _today(client)
    app = _json(
        client.post(
            "/api/applications",
            json={
                "company": "Acme Labs",
                "role": "Research Engineer",
                "role_type": "quant_trader",
                "stage": "to_apply",
                "deadline": shift_day(today, 3),
            },
        )
    )
    summary = _json(client.get("/api/applications/summary"))
    assert [a["id"] for a in summary["due_soon"]] == [app["id"]]
    assert summary["applied_today"] == 0

    patched = _json(client.patch(f"/api/applications/{app['id']}", json={"stage": "applied"}))
    assert patched["stage"] == "applied" and patched["applied_day"] == today

    summary = _json(client.get("/api/applications/summary"))
    assert summary["applied_today"] == 1
    assert summary["due_soon"] == []


def test_generate_draft_includes_review_and_application_blocks(client: TestClient) -> None:
    tomorrow = shift_day(_today(client), 1)
    _log_failed_question(client)
    item = _json(client.get(f"/api/practice/reviews/due?day_key={tomorrow}"))[0]
    _json(
        client.post(
            "/api/applications",
            json={"company": "Nimbus Analytics", "role": "Data Scientist", "stage": "to_apply"},
        )
    )

    body = {"day_key": tomorrow}
    first = client.post("/api/planner/generate", json=body)
    assert first.status_code == 201, first.text
    result = first.json()
    assert result["unplaced_top3"] == []
    blocks = result["plan"]["blocks"]
    review = [b for b in blocks if b["kind"] == "review"]
    assert len(review) == 1 and review[0]["review_item_ids"] == [item["id"]]
    admin = [b for b in blocks if b["kind"] == "admin"]
    assert [b["track_key"] for b in admin] == ["applications"]

    assert client.post("/api/planner/generate", json=body).status_code == 409
    again = client.post("/api/planner/generate", json={**body, "replace": True})
    assert again.status_code == 200, again.text
    assert any(b["kind"] == "review" for b in again.json()["plan"]["blocks"])

    pinned = client.post(
        "/api/planner/generate", json={**body, "replace": True, "top3": ["fix my website"]}
    )
    assert pinned.status_code == 200, pinned.text
    assert pinned.json()["unplaced_top3"] == ["fix my website"]
    assert not any("website" in b["action"] for b in pinned.json()["plan"]["blocks"])


def test_cube_stats_need_five_solves_for_ao5(client: TestClient) -> None:
    for ms in (12000, 13000, 14000):
        _json(client.post("/api/braingym/solves", json={"time_ms": ms}))
    stats = _json(client.get("/api/braingym/solves/stats"))
    assert stats["count"] == 3
    assert stats["ao5_ms"] is None
    assert stats["best_ms"] == 12000


def test_modules_endpoint_reports_m2_modules_implemented(client: TestClient) -> None:
    modules = {m["name"]: m for m in _json(client.get("/api/modules"))}
    assert modules["applications"]["implemented"] is True
    assert modules["braingym"]["implemented"] is True
