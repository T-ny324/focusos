from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.core.domain_events import ChessEntryLogged
from backend.core.events import DomainEvent
from backend.core.types import ChessEntryKind
from backend.modules.braingym import schemas
from backend.modules.braingym.service import BraingymService, ChessEntryNotFoundError

from .conftest import DAY, NOW, SetNow


def _chess(svc: BraingymService, **kw: object) -> schemas.ChessEntryOut:
    kw.setdefault("kind", ChessEntryKind.STUDY)
    return svc.log_chess(schemas.ChessEntryCreate(**kw))


def test_game_requires_valid_result(svc: BraingymService) -> None:
    with pytest.raises(ValueError):
        _chess(svc, kind=ChessEntryKind.GAME)
    with pytest.raises(ValueError):
        _chess(svc, kind=ChessEntryKind.GAME, result="won")
    out = _chess(svc, kind=ChessEntryKind.GAME, result=" Win ")
    assert out.result == "win"


def test_normalisation(svc: BraingymService, frozen_now: datetime) -> None:
    out = _chess(
        svc,
        kind=ChessEntryKind.GAME,
        result="draw",
        color=" White ",
        opening="  Sicilian ",
        time_control=" 10+0 ",
    )
    assert (out.color, out.opening, out.time_control) == ("white", "Sicilian", "10+0")
    assert out.logged_at == NOW and out.day_key == DAY


def test_puzzles_default_and_study_ignores(svc: BraingymService) -> None:
    assert _chess(svc, kind=ChessEntryKind.PUZZLES).puzzles_count == 0
    assert _chess(svc, kind=ChessEntryKind.PUZZLES, puzzles_count=7).puzzles_count == 7
    study = _chess(svc, kind=ChessEntryKind.STUDY, result="win", puzzles_count=5)
    assert study.result is None and study.puzzles_count is None
    game = _chess(svc, kind=ChessEntryKind.GAME, result="loss", puzzles_count=5)
    assert game.puzzles_count is None


def test_event_published(
    svc: BraingymService, frozen_now: datetime, events: list[DomainEvent]
) -> None:
    out = _chess(svc, kind=ChessEntryKind.PUZZLES, minutes=15)
    assert len(events) == 1
    ev = events[0]
    assert isinstance(ev, ChessEntryLogged)
    assert (ev.entry_id, ev.kind, ev.minutes, ev.day_key) == (out.id, "puzzles", 15, DAY)


def test_no_event_on_invalid(svc: BraingymService, events: list[DomainEvent]) -> None:
    with pytest.raises(ValueError):
        _chess(svc, kind=ChessEntryKind.GAME)
    assert events == []


def test_summary_empty(svc: BraingymService) -> None:
    s = svc.chess_summary()
    assert (s.games, s.win_rate, s.puzzles_total, s.latest_rating) == (0, None, 0, None)
    assert s.openings_studied == [] and s.minutes_total == 0


def test_summary_maths(svc: BraingymService, set_now: SetNow) -> None:
    t = NOW
    for kw in [
        dict(kind=ChessEntryKind.GAME, result="win", opening="Sicilian", rating=1500, minutes=20),
        dict(kind=ChessEntryKind.GAME, result="win", opening="Italian", minutes=10),
        dict(kind=ChessEntryKind.GAME, result="loss", opening="Sicilian", minutes=30),
        dict(kind=ChessEntryKind.PUZZLES, puzzles_count=12, rating=1600, minutes=15),
        dict(kind=ChessEntryKind.STUDY, opening="French", minutes=25),
        dict(kind=ChessEntryKind.STUDY, opening="  ", minutes=5),
    ]:
        t += timedelta(minutes=1)
        set_now(t)
        _chess(svc, **kw)
    s = svc.chess_summary()
    assert (s.games, s.wins, s.losses, s.draws) == (3, 2, 1, 0)
    assert s.win_rate == 0.6667
    assert s.puzzles_total == 12
    assert s.latest_rating == 1600
    assert s.openings_studied == ["French", "Sicilian", "Italian"]
    assert s.minutes_total == 105


def test_openings_capped_at_ten(svc: BraingymService, set_now: SetNow) -> None:
    for i in range(12):
        set_now(NOW + timedelta(minutes=i))
        _chess(svc, opening=f"op{i}")
    s = svc.chess_summary()
    assert len(s.openings_studied) == 10 and s.openings_studied[0] == "op11"


def test_list_newest_first_and_delete(svc: BraingymService, set_now: SetNow) -> None:
    ids = []
    for i in range(3):
        set_now(NOW + timedelta(minutes=i))
        ids.append(_chess(svc, minutes=i).id)
    assert [e.id for e in svc.list_chess(limit=2)] == [ids[2], ids[1]]
    svc.delete_chess(ids[2])
    assert len(svc.list_chess()) == 2
    with pytest.raises(ChessEntryNotFoundError):
        svc.delete_chess(ids[2])


def test_minutes_on_day(svc: BraingymService, set_now: SetNow) -> None:
    set_now(NOW)
    _chess(svc, minutes=20)
    svc.log_solve(schemas.SolveCreate(time_ms=150_000))  # 2.5 min
    svc.log_solve(schemas.SolveCreate(time_ms=60_000))  # total 210 s = 3.5 min
    set_now(NOW + timedelta(days=1))
    _chess(svc, minutes=7)
    assert svc.minutes_on_day(DAY) == 20 + 4  # 3.5 min rounds half-up to 4
    assert svc.minutes_on_day("2026-10-27") == 7
    assert svc.minutes_on_day("2026-01-01") == 0


def test_minutes_by_track(svc: BraingymService, set_now: SetNow) -> None:
    set_now(NOW)
    _chess(svc, minutes=20)
    svc.log_solve(schemas.SolveCreate(time_ms=150_000))
    svc.log_solve(schemas.SolveCreate(time_ms=60_000))  # 3.5 min → 4
    set_now(NOW + timedelta(days=1))
    _chess(svc, minutes=7)
    assert svc.minutes_by_track(DAY, "2026-10-27") == {"chess": 27, "cube": 4}
    assert svc.minutes_by_track("2026-01-01", "2026-01-07") == {}


def test_chess_api_status_codes(client: TestClient) -> None:
    assert client.post("/api/braingym/chess", json={"kind": "game"}).status_code == 422
    assert client.post("/api/braingym/chess", json={"kind": "nope"}).status_code == 422
    r = client.post("/api/braingym/chess", json={"kind": "game", "result": "win", "minutes": 10})
    assert r.status_code == 201
    eid = r.json()["id"]
    assert len(client.get("/api/braingym/chess").json()) == 1
    assert client.get("/api/braingym/chess?limit=0").status_code == 422
    summary = client.get("/api/braingym/chess/summary")
    assert summary.status_code == 200 and summary.json()["wins"] == 1
    assert client.delete(f"/api/braingym/chess/{eid}").status_code == 204
    assert client.delete(f"/api/braingym/chess/{eid}").status_code == 404


def test_status_route(client: TestClient) -> None:
    assert client.get("/api/braingym/_status").status_code == 200
