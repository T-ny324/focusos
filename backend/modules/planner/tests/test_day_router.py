"""Day-plan endpoints through the app (real seed, handlers registered by the lifespan)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from backend.modules.planner.tests.conftest import DAY, FakeClock

BASE = "/api/planner"
TOMORROW = "2026-10-27"


def _blk(start: str, end: str, action: str = "work", **extra: Any) -> dict[str, Any]:
    return {
        "start_time": start,
        "end_time": end,
        "action": action,
        "learning_track": "probability-quant",
        **extra,
    }


def _put(client: TestClient, *blocks: dict[str, Any], day: str = DAY, **extra: Any) -> Any:
    return client.put(f"{BASE}/day", json={"day_key": day, "blocks": list(blocks), **extra})


def test_get_day_without_plan_never_404(client: TestClient, clock: FakeClock) -> None:
    response = client.get(f"{BASE}/day")
    assert response.status_code == 200
    body = response.json()
    assert body["exists"] is False and body["day_key"] == DAY and body["blocks"] == []
    assert body["coverage"]["unscheduled"] == [] and body["window"]["from_plan"] is False
    assert client.get(f"{BASE}/day", params={"day_key": "nope"}).status_code == 422


def test_put_day_round_trip_and_revision(client: TestClient, clock: FakeClock) -> None:
    response = _put(client, _blk("09:00", "10:00", notes="`x`"), summary="Mon")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["revision"] == 1 and body["source"] == "chat" and body["blocks"][0]["track_key"]
    assert body["blocks"][0]["notes"] == "`x`" and body["warnings"] == []
    assert client.get(f"{BASE}/day").json()["blocks"][0]["id"] == body["blocks"][0]["id"]
    second = _put(client, _blk("09:00", "10:00"), expected_revision=1).json()
    assert second["revision"] == 2


def test_put_day_revision_mismatch_detail(client: TestClient, clock: FakeClock) -> None:
    _put(client, _blk("09:00", "10:00", "kept"))
    response = _put(client, _blk("11:00", "12:00"), expected_revision=0)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["error"] == "revision_mismatch" and detail["current_revision"] == 1
    assert detail["plan"]["revision"] == 1 and detail["plan"]["blocks"][0]["action"] == "kept"
    assert isinstance(detail["message"], str)


def test_put_day_overlap_detail_and_validation(client: TestClient, clock: FakeClock) -> None:
    created = _put(client, _blk("09:00", "10:00", "first")).json()
    block_id = created["blocks"][0]["id"]
    assert client.patch(f"{BASE}/blocks/{block_id}", json={"status": "done"}).status_code == 200
    clash = _put(client, _blk("09:30", "10:30", "clash"))
    assert clash.status_code == 409
    detail = clash.json()["detail"]
    assert (
        detail["error"] == "overlap" and "↔" in detail["message"] and "(done)" in detail["message"]
    )

    assert _put(client, _blk("11:00", "11:00")).status_code == 422
    assert _put(client, _blk("11:00", "12:00", topic_slugs=["zzz"])).status_code == 422
    assert _put(client, _blk("11:00", "12:00", attempt_ids=[999])).status_code == 422
    assert _put(client, _blk("11:00", "12:00", track_key="nope")).status_code == 404
    assert _put(client, _blk("11:00", "12:00", learning_track=None)).status_code == 422
    assert _put(client, _blk("11:00", "12:00"), day="2026-01-01").status_code == 422


def test_block_get_patch_move_and_carry_over(client: TestClient, clock: FakeClock) -> None:
    body = _put(client, _blk("09:00", "10:00", "a"), _blk("10:00", "11:00", "b")).json()
    first, second = (b["id"] for b in body["blocks"])
    assert client.get(f"{BASE}/blocks/{first}").json()["action"] == "a"
    assert client.get(f"{BASE}/blocks/999").status_code == 404
    patched = client.patch(f"{BASE}/blocks/{first}", json={"notes": "n", "priority": 1})
    assert patched.status_code == 200 and patched.json()["notes"] == "n"
    clash = client.patch(
        f"{BASE}/blocks/{first}", json={"start_time": "09:30", "end_time": "10:30"}
    )
    assert clash.status_code == 409 and clash.json()["detail"]["error"] == "overlap"
    backwards = {"start_time": "10:00", "end_time": "09:00"}
    bad = client.patch(f"{BASE}/blocks/{first}", json=backwards)
    assert bad.status_code == 422
    assert client.patch(f"{BASE}/blocks/{first}", json={"status": "moved"}).status_code == 422

    moved = client.post(f"{BASE}/blocks/{first}/move", json={"to_day_key": TOMORROW})
    assert moved.status_code == 200, moved.text
    assert moved.json()["original"]["status"] == "moved"
    assert moved.json()["moved_to"]["status"] == "planned"
    again = client.post(f"{BASE}/blocks/{first}/move", json={"to_day_key": TOMORROW})
    assert again.status_code == 409 and isinstance(again.json()["detail"], str)
    same = client.post(f"{BASE}/blocks/{second}/move", json={"to_day_key": DAY})
    assert same.status_code == 422

    carried = client.post(
        f"{BASE}/day/carry-over", json={"from_day_key": DAY, "to_day_key": "2026-10-28"}
    )
    assert carried.status_code == 200
    assert len(carried.json()["moved"]) == 1 and carried.json()["unmoved"] == []
    assert carried.json()["plan"]["source"] == "carryover"
    nothing = client.post(
        f"{BASE}/day/carry-over", json={"from_day_key": "2026-10-20", "to_day_key": DAY}
    )
    assert nothing.status_code == 404
    equal = client.post(f"{BASE}/day/carry-over", json={"from_day_key": DAY, "to_day_key": DAY})
    assert equal.status_code == 422


def test_export_endpoint(client: TestClient, clock: FakeClock) -> None:
    assert client.get(f"{BASE}/day/export").json() == []
    _put(
        client,
        _blk("09:00", "10:00", "study"),
        _blk("10:00", "10:15", "tea", kind="break", learning_track=None),
    )
    events = client.get(f"{BASE}/day/export", params={"day_key": DAY}).json()
    assert [e["title"] for e in events] == ["study"]
    assert events[0]["uid"].startswith("focusos-block-") and events[0]["start"].startswith(DAY)


def test_tutor_session_flow_over_http(client: TestClient, clock: FakeClock) -> None:
    """The real handlers (registered by the app lifespan) close a block when its tutor session
    ends; the chat's `block_status` is honoured."""
    from backend.core.events import bus

    body = _put(client, _blk("09:00", "10:00", "tutor block")).json()
    block_id = body["blocks"][0]["id"]
    from backend.core.db import session_factory
    from backend.modules.tutor.schemas import TutorSessionMode
    from backend.modules.tutor.service import TutorService

    with session_factory()() as db:
        service = TutorService(db)
        session = service.start_session(TutorSessionMode.LEARN, "go", plan_block_id=block_id)
    assert client.get(f"{BASE}/blocks/{block_id}").json()["status"] == "active"
    with session_factory()() as db:
        TutorService(db).end_session(session.id, block_status="partial")
    out = client.get(f"{BASE}/blocks/{block_id}").json()
    assert out["status"] == "partial" and out["actual_end"] is not None
    assert bus is not None
