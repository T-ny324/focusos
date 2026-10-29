"""Projects: service rules and endpoints."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.clock import day_key_for
from backend.core.domain_events import ProjectLogged
from backend.core.events import bus
from backend.core.types import ProjectStatus
from backend.modules.tracks import schemas
from backend.modules.tracks import service as service_mod
from backend.modules.tracks.models import ProjectLogEntry
from backend.modules.tracks.service import (
    ProjectLogEntryNotFoundError,
    ProjectNotFoundError,
    TrackNotFoundError,
    TracksService,
)

T0 = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)


def _track(svc: TracksService, key: str = "fpga") -> None:
    svc.create_track(schemas.TrackCreate(key=key, name=key, tier=2, weekly_target_minutes=300))


def _project(svc: TracksService, name: str = "P", track: str = "fpga", **kw: object) -> int:
    payload = {"track_key": track, "name": name, "goal": "ship", **kw}
    return svc.create_project(schemas.ProjectCreate(**payload)).id


def _log(svc: TracksService, pid: int, minutes: int = 10, text: str = "did stuff") -> None:
    svc.log_entry(pid, schemas.ProjectLogCreate(text=text, minutes=minutes))


# --- service ------------------------------------------------------------------


def test_create_get_and_unknown(db: Session) -> None:
    svc = TracksService(db)
    _track(svc)
    out = svc.create_project(schemas.ProjectCreate(track_key="fpga", name="UART", goal="g"))
    assert out.status == ProjectStatus.ACTIVE and out.total_minutes == 0
    assert out.last_entry_at is None
    assert svc.get_project(out.id).name == "UART"
    with pytest.raises(TrackNotFoundError):
        svc.create_project(schemas.ProjectCreate(track_key="nope", name="x", goal="g"))
    with pytest.raises(ProjectNotFoundError):
        svc.get_project(999)


def test_list_ordering_and_include_done(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    _track(svc, "dsp")
    times = iter(T0 + timedelta(minutes=i) for i in range(20))
    monkeypatch.setattr(service_mod, "now_utc", lambda: next(times))
    done = _project(svc, "done", status=ProjectStatus.DONE)
    paused = _project(svc, "paused", status=ProjectStatus.PAUSED)
    a1 = _project(svc, "a1")
    a2 = _project(svc, "a2", track="dsp")
    _log(svc, a1)  # a1 now most recently updated
    assert [p.id for p in svc.list_projects()] == [a1, a2, paused]
    assert [p.id for p in svc.list_projects(include_done=True)] == [a1, a2, paused, done]
    assert [p.id for p in svc.list_projects("dsp")] == [a2]
    with pytest.raises(TrackNotFoundError):
        svc.list_projects("nope")


def test_aggregates(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    pid = _project(svc)
    other = _project(svc, "other")
    monkeypatch.setattr(service_mod, "now_utc", lambda: T0)
    _log(svc, pid, 20)
    monkeypatch.setattr(service_mod, "now_utc", lambda: T0 + timedelta(hours=1))
    _log(svc, pid, 15)
    by_id = {p.id: p for p in svc.list_projects()}
    assert by_id[pid].total_minutes == 35
    assert by_id[pid].last_entry_at == T0 + timedelta(hours=1)
    assert by_id[other].total_minutes == 0 and by_id[other].last_entry_at is None
    assert svc.get_project(pid).total_minutes == 35


def test_update_partial_strips_and_bumps(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    monkeypatch.setattr(service_mod, "now_utc", lambda: T0)
    pid = _project(svc, next_action="old")
    monkeypatch.setattr(service_mod, "now_utc", lambda: T0 + timedelta(days=1))
    out = svc.update_project(pid, schemas.ProjectUpdate(name="  New  ", blockers=" b "))
    assert (out.name, out.blockers, out.next_action, out.goal) == ("New", "b", "old", "ship")
    assert out.updated_at == T0 + timedelta(days=1)
    out = svc.update_project(pid, schemas.ProjectUpdate(status=ProjectStatus.PAUSED))
    assert out.status == ProjectStatus.PAUSED and out.name == "New"
    with pytest.raises(ValueError):
        svc.update_project(pid, schemas.ProjectUpdate(name="   "))
    with pytest.raises(ProjectNotFoundError):
        svc.update_project(999, schemas.ProjectUpdate(name="x"))


def test_log_entry_rules_and_event(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    monkeypatch.setattr(service_mod, "now_utc", lambda: T0)
    pid = _project(svc)
    seen: list[ProjectLogged] = []
    bus.subscribe(ProjectLogged, seen.append)
    monkeypatch.setattr(service_mod, "now_utc", lambda: T0 + timedelta(hours=2))
    entry = svc.log_entry(pid, schemas.ProjectLogCreate(text="wired", minutes=25))
    assert entry.day_key == "2026-10-21" and entry.minutes == 25
    assert svc.get_project(pid).updated_at == T0 + timedelta(hours=2)
    assert len(seen) == 1
    assert (seen[0].project_id, seen[0].track_key, seen[0].minutes) == (pid, "fpga", 25)
    assert seen[0].day_key == "2026-10-21"
    assert [e.name for e in bus.published] == ["ProjectLogged"]

    svc.update_project(pid, schemas.ProjectUpdate(status=ProjectStatus.DONE))
    with pytest.raises(ValueError, match="project is done"):
        svc.log_entry(pid, schemas.ProjectLogCreate(text="x"))
    assert len(seen) == 1
    with pytest.raises(ProjectNotFoundError):
        svc.log_entry(999, schemas.ProjectLogCreate(text="x"))


def test_list_entries_newest_first_and_limit(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    pid = _project(svc)
    for i in range(3):
        monkeypatch.setattr(service_mod, "now_utc", lambda i=i: T0 + timedelta(minutes=i))
        _log(svc, pid, text=f"e{i}")
    assert [e.text for e in svc.list_entries(pid)] == ["e2", "e1", "e0"]
    assert [e.text for e in svc.list_entries(pid, limit=2)] == ["e2", "e1"]
    with pytest.raises(ProjectNotFoundError):
        svc.list_entries(999)


def test_delete_cascades_entries(db: Session) -> None:
    svc = TracksService(db)
    _track(svc)
    pid = _project(svc)
    _log(svc, pid)
    svc.delete_project(pid)
    assert db.scalar(select(func.count(ProjectLogEntry.id))) == 0
    with pytest.raises(ProjectNotFoundError):
        svc.delete_project(pid)


def test_progress_summary_and_minutes_on_day_include_projects(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = TracksService(db)
    _track(svc)
    item = svc.create_item(schemas.CurriculumItemCreate(track_key="fpga", title="m")).id
    pid = _project(svc)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")  # Wed
    svc.set_progress(item, schemas.CurriculumProgress(progress_pct=10, minutes_added=30))
    _log(svc, pid, 45)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-14")  # previous week
    _log(svc, pid, 100)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    row = next(r for r in svc.progress_summary() if r.track_key == "fpga")
    assert row.minutes_this_week == 75
    assert svc.minutes_on_day("fpga", "2026-10-21") == 75
    assert svc.minutes_on_day("fpga", "2026-10-14") == 100
    assert svc.minutes_on_day("fpga", "2026-10-01") == 0


def test_create_strips_and_rejects_blank(db: Session) -> None:
    svc = TracksService(db)
    _track(svc)
    out = svc.create_project(
        schemas.ProjectCreate(
            track_key="fpga", name="  UART ", goal=" ship ", next_action="  ", blockers=" wait "
        )
    )
    assert (out.name, out.goal, out.next_action, out.blockers) == ("UART", "ship", None, "wait")
    for bad in ({"name": "   "}, {"goal": "  "}):
        with pytest.raises(ValueError):
            _project(svc, **bad)


def test_update_empty_string_clears_next_action_and_blockers(db: Session) -> None:
    svc = TracksService(db)
    _track(svc)
    pid = _project(svc, next_action="sim", blockers="clock")
    out = svc.update_project(pid, schemas.ProjectUpdate(next_action="", blockers=" "))
    assert out.next_action is None and out.blockers is None
    out = svc.update_project(pid, schemas.ProjectUpdate(name="N"))
    assert out.next_action is None
    with pytest.raises(ValueError):
        svc.update_project(pid, schemas.ProjectUpdate(goal=" "))


def test_delete_entry(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    pid = _project(svc)
    other = _project(svc, "other")
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    _log(svc, pid, 20)
    _log(svc, other, 5)
    first = svc.list_entries(pid)[0]
    foreign = svc.list_entries(other)[0]
    with pytest.raises(ProjectLogEntryNotFoundError):
        svc.delete_entry(pid, foreign.id)
    with pytest.raises(ProjectNotFoundError):
        svc.list_entries(999)
    assert svc.get_project(pid).total_minutes == 20
    svc.delete_entry(pid, first.id)
    assert svc.get_project(pid).total_minutes == 0
    assert svc.list_entries(pid) == []
    row = next(r for r in svc.progress_summary() if r.track_key == "fpga")
    assert row.minutes_this_week == 5
    with pytest.raises(ProjectLogEntryNotFoundError):
        svc.delete_entry(pid, first.id)


def test_minutes_this_week_sunday_monday_boundary(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = TracksService(db)
    _track(svc)
    pid = _project(svc)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-25")  # Sunday
    _log(svc, pid, 11)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-26")  # Monday
    _log(svc, pid, 22)
    # 02:00 London on Monday 26th is still logical Sunday the 25th -> previous week.
    early = datetime(2026, 10, 26, 2, 0, tzinfo=UTC)
    assert day_key_for(early) == "2026-10-25"
    monkeypatch.setattr(service_mod, "today_key", lambda: day_key_for(early))
    _log(svc, pid, 33)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-27")  # Tuesday
    row = next(r for r in svc.progress_summary() if r.track_key == "fpga")
    assert row.minutes_this_week == 22
    assert svc.get_project(pid).total_minutes == 66


# --- API ----------------------------------------------------------------------


def _api_project(client: TestClient, **kw: object) -> dict[str, object]:
    r = client.post(
        "/api/tracks/projects", json={"track_key": "fpga", "name": "UART", "goal": "g", **kw}
    )
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


def test_api_project_crud(client: TestClient) -> None:
    p = _api_project(client)
    pid = p["id"]
    assert p["total_minutes"] == 0 and p["status"] == "active"
    assert client.get(f"/api/tracks/projects/{pid}").json()["name"] == "UART"
    r = client.patch(f"/api/tracks/projects/{pid}", json={"next_action": "sim"})
    assert r.status_code == 200 and r.json()["next_action"] == "sim"
    assert client.patch(f"/api/tracks/projects/{pid}", json={"name": " "}).status_code == 422
    assert client.get("/api/tracks/projects?track_key=fpga").json()[0]["id"] == pid
    assert client.delete(f"/api/tracks/projects/{pid}").status_code == 204
    assert client.get(f"/api/tracks/projects/{pid}").status_code == 404
    assert client.delete(f"/api/tracks/projects/{pid}").status_code == 404
    assert client.patch("/api/tracks/projects/999", json={"name": "x"}).status_code == 404


def test_api_unknown_track_404(client: TestClient) -> None:
    assert client.get("/api/tracks/projects?track_key=nope").status_code == 404
    r = client.post("/api/tracks/projects", json={"track_key": "nope", "name": "x", "goal": "g"})
    assert r.status_code == 404


def test_api_log_and_list(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    pid = _api_project(client)["id"]
    r = client.post(f"/api/tracks/projects/{pid}/log", json={"text": "a", "minutes": 20})
    assert r.status_code == 201 and r.json()["day_key"] == "2026-10-21"
    client.post(f"/api/tracks/projects/{pid}/log", json={"text": "b", "minutes": 5})
    entries = client.get(f"/api/tracks/projects/{pid}/log?limit=1").json()
    assert [e["text"] for e in entries] == ["b"]
    assert client.get(f"/api/tracks/projects/{pid}").json()["total_minutes"] == 25
    assert client.post("/api/tracks/projects/999/log", json={"text": "x"}).status_code == 404
    assert client.get("/api/tracks/projects/999/log").status_code == 404


def test_api_log_on_done_project_is_409(client: TestClient) -> None:
    pid = _api_project(client, status="done")["id"]
    r = client.post(f"/api/tracks/projects/{pid}/log", json={"text": "x"})
    assert r.status_code == 409
    assert client.get("/api/tracks/projects").json() == []
    assert len(client.get("/api/tracks/projects?include_done=true").json()) == 1


def test_log_minutes_by_track_sums_curriculum_and_project_logs(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both log tables feed the planner's weekly 'done' minutes, grouped by track."""
    svc = TracksService(db)
    _track(svc, "fpga")
    _track(svc, "quantum")
    item = svc.create_item(schemas.CurriculumItemCreate(track_key="fpga", title="m")).id
    pid = _project(svc, track="fpga")
    qid = _project(svc, name="Q", track="quantum")
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")  # Wed
    svc.set_progress(item, schemas.CurriculumProgress(progress_pct=10, minutes_added=30))
    _log(svc, pid, 15)
    _log(svc, qid, 20)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-14")  # previous week
    _log(svc, pid, 100)
    assert svc.log_minutes_by_track("2026-10-19", "2026-10-25") == {"fpga": 45, "quantum": 20}
    assert svc.log_minutes_by_track("2026-10-26", "2026-11-01") == {}


def test_api_delete_entry(client: TestClient) -> None:
    p = _api_project(client)
    q = _api_project(client, name="other")
    e1 = client.post(
        f"/api/tracks/projects/{p['id']}/log", json={"text": "a", "minutes": 30}
    ).json()
    e2 = client.post(f"/api/tracks/projects/{q['id']}/log", json={"text": "b", "minutes": 5}).json()
    base = f"/api/tracks/projects/{p['id']}/log"
    assert client.delete(f"{base}/{e2['id']}").status_code == 404  # foreign entry
    assert client.delete(f"/api/tracks/projects/999/log/{e1['id']}").status_code == 404
    assert client.get(f"/api/tracks/projects/{p['id']}").json()["total_minutes"] == 30
    assert client.delete(f"{base}/{e1['id']}").status_code == 204
    assert client.get(f"/api/tracks/projects/{p['id']}").json()["total_minutes"] == 0
    assert client.delete(f"{base}/{e1['id']}").status_code == 404
    assert client.get(f"/api/tracks/projects/{q['id']}").json()["total_minutes"] == 5


def test_api_log_minutes_capped_at_1440(client: TestClient) -> None:
    p = _api_project(client)
    url = f"/api/tracks/projects/{p['id']}/log"
    assert client.post(url, json={"text": "a", "minutes": 1441}).status_code == 422
    assert client.post(url, json={"text": "a", "minutes": 1440}).status_code == 201


def test_api_create_blank_422_and_clear_with_empty_string(client: TestClient) -> None:
    body = {"track_key": "fpga", "goal": "g"}
    assert client.post("/api/tracks/projects", json={**body, "name": "  "}).status_code == 422
    assert (
        client.post(
            "/api/tracks/projects", json={"track_key": "fpga", "name": "n", "goal": " "}
        ).status_code
        == 422
    )
    p = _api_project(client, next_action="sim", blockers="clock")
    r = client.patch(f"/api/tracks/projects/{p['id']}", json={"next_action": "", "blockers": ""})
    assert r.status_code == 200
    assert r.json()["next_action"] is None and r.json()["blockers"] is None
