from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.core.domain_events import CubeSolveLogged
from backend.core.events import DomainEvent
from backend.core.types import CubePenalty
from backend.modules.braingym import schemas
from backend.modules.braingym.service import (
    AlgorithmNotFoundError,
    BraingymService,
    SolveNotFoundError,
    average_of,
)

from .conftest import DAY, NOW, SetNow

# --- average_of -------------------------------------------------------------


def test_average_fewer_than_three_is_none() -> None:
    assert average_of([]) is None
    assert average_of([10, 12]) is None


def test_average_drops_best_and_worst() -> None:
    assert average_of([10, 12, 11, 20, 13]) == 12  # mean(11,12,13)


def test_average_one_dnf_is_dropped_as_worst() -> None:
    assert average_of([10, 12, 11, None, 13]) == 12  # drop 10 and DNF -> mean(12,11,13)


def test_average_two_dnfs_is_none() -> None:
    assert average_of([10, None, 11, None, 13]) is None


def test_average_ties_and_rounding() -> None:
    assert average_of([10, 10, 10, 10, 10]) == 10
    assert average_of([5, 5, 6, 7, 9]) == 6  # mean(5,6,7)
    assert average_of([1, 2, 3, 4, 100]) == 3  # mean(2,3,4)
    assert average_of([1000, 1001, 1002, 1003, 1004]) == 1002
    assert average_of([1, 2, 2, 9, 9]) == 4  # mean(2,2,9)=4.33 -> 4
    assert average_of([1, 2, 3]) == 2


def test_average_plus2_values_are_just_numbers() -> None:
    # 10000 with +2 is 12000: window 12000,11000,12000,13000,14000 -> mean(12000,12000,13000)
    assert average_of([12000, 11000, 12000, 13000, 14000]) == 12333


# --- solves -----------------------------------------------------------------


def _solve(svc: BraingymService, ms: int, penalty: CubePenalty = CubePenalty.NONE) -> None:
    svc.log_solve(schemas.SolveCreate(time_ms=ms, penalty=penalty))


def test_log_solve_effective_and_day(svc: BraingymService, frozen_now: datetime) -> None:
    a = svc.log_solve(schemas.SolveCreate(time_ms=10000))
    b = svc.log_solve(schemas.SolveCreate(time_ms=10000, penalty=CubePenalty.PLUS2))
    c = svc.log_solve(schemas.SolveCreate(time_ms=10000, penalty=CubePenalty.DNF))
    assert (a.effective_ms, b.effective_ms, c.effective_ms) == (10000, 12000, None)
    assert a.day_key == DAY
    assert a.solved_at == NOW


def test_solve_event_published_after_commit(
    svc: BraingymService, frozen_now: datetime, events: list[DomainEvent]
) -> None:
    out = svc.log_solve(schemas.SolveCreate(time_ms=9000))
    assert len(events) == 1
    ev = events[0]
    assert isinstance(ev, CubeSolveLogged)
    assert (ev.solve_id, ev.time_ms, ev.day_key) == (out.id, 9000, DAY)


def test_stats_empty(svc: BraingymService, frozen_now: datetime) -> None:
    s = svc.solve_stats()
    assert s.count == 0
    assert s.today_count == 0
    assert s.dnf_count == 0
    assert (s.best_ms, s.mean_ms, s.ao5_ms, s.ao12_ms, s.ao100_ms) == (None,) * 5
    assert (s.best_ao5_ms, s.best_ao12_ms) == (None, None)


def test_stats_best_mean_and_dnf(svc: BraingymService, advance: object) -> None:
    _solve(svc, 10000)
    _solve(svc, 20000, CubePenalty.PLUS2)  # 22000
    _solve(svc, 5000, CubePenalty.DNF)
    s = svc.solve_stats()
    assert s.count == 3
    assert s.best_ms == 10000
    assert s.mean_ms == 16000
    assert s.ao5_ms is None
    assert s.today_count == 3
    assert s.dnf_count == 1


def test_stats_ao5_uses_most_recent_five(svc: BraingymService, advance: object) -> None:
    for ms in (1, 99999, 10000, 12000, 11000, 15000, 13000):
        _solve(svc, ms)
    s = svc.solve_stats()
    # last five: 10000,12000,11000,15000,13000 -> mean(11000,12000,13000)
    assert s.ao5_ms == 12000
    assert s.ao12_ms is None


def test_stats_ao5_with_dnf_and_double_dnf(svc: BraingymService, advance: object) -> None:
    for ms, pen in [
        (10000, CubePenalty.NONE),
        (12000, CubePenalty.NONE),
        (11000, CubePenalty.NONE),
        (1, CubePenalty.DNF),
        (13000, CubePenalty.NONE),
    ]:
        _solve(svc, ms, pen)
    assert svc.solve_stats().ao5_ms == 12000
    _solve(svc, 1, CubePenalty.DNF)  # window now 12,11,DNF,13,DNF
    assert svc.solve_stats().ao5_ms is None


def test_best_rolling_averages(svc: BraingymService, advance: object) -> None:
    times = [20000] * 5 + [10000] * 5 + [20000] * 5
    for ms in times:
        _solve(svc, ms)
    s = svc.solve_stats()
    assert s.best_ao5_ms == 10000
    assert s.ao5_ms == 20000
    assert s.ao12_ms is not None
    assert s.best_ao12_ms is not None and s.best_ao12_ms <= s.ao12_ms


def test_best_ao5_skips_dnf_windows(svc: BraingymService, advance: object) -> None:
    for ms, pen in [(1, CubePenalty.DNF), (1, CubePenalty.DNF)] + [(9000, CubePenalty.NONE)] * 3:
        _solve(svc, ms, pen)
    s = svc.solve_stats()
    assert s.ao5_ms is None
    assert s.best_ao5_ms is None  # the only window has 2 DNFs


def test_stats_filter_by_event_and_today(svc: BraingymService, set_now: SetNow) -> None:
    set_now(NOW - timedelta(days=1))
    svc.log_solve(schemas.SolveCreate(time_ms=9000))
    set_now(NOW)
    svc.log_solve(schemas.SolveCreate(time_ms=9000))
    svc.log_solve(schemas.SolveCreate(time_ms=5000, event="222"))
    s = svc.solve_stats("333")
    assert (s.count, s.today_count) == (2, 1)
    assert svc.solve_stats("222").count == 1


def test_list_and_delete(svc: BraingymService, advance: object) -> None:
    for ms in (1000, 2000, 3000):
        _solve(svc, ms)
    rows = svc.list_solves(limit=2)
    assert [r.time_ms for r in rows] == [3000, 2000]
    svc.delete_solve(rows[0].id)
    assert len(svc.list_solves()) == 2
    with pytest.raises(SolveNotFoundError):
        svc.delete_solve(rows[0].id)


# --- algorithms -------------------------------------------------------------


def _alg(**kw: object) -> schemas.AlgorithmCreate:
    base: dict[str, object] = {"name": "T-perm", "group": "PLL", "notation": "R U R' U'"}
    base.update(kw)
    return schemas.AlgorithmCreate(**base)


def test_algorithm_ordering(svc: BraingymService) -> None:
    svc.create_algorithm(_alg(name="Z", group="PLL"))
    svc.create_algorithm(_alg(name="B", group="PLL"))
    svc.create_algorithm(_alg(name="A", group="OLL"))
    assert [(a.group, a.name) for a in svc.list_algorithms()] == [
        ("OLL", "A"),
        ("PLL", "B"),
        ("PLL", "Z"),
    ]


def test_learned_at_stamped_once(svc: BraingymService, set_now: SetNow) -> None:
    set_now(NOW)
    alg = svc.create_algorithm(_alg())
    assert alg.learned_at is None
    first = svc.update_algorithm(alg.id, _alg(learned=True))
    assert first.learned_at == NOW
    set_now(NOW + timedelta(days=3))
    again = svc.update_algorithm(alg.id, _alg(learned=True, notes="x"))
    assert again.learned_at == NOW
    assert again.notes == "x"
    cleared = svc.update_algorithm(alg.id, _alg(learned=False))
    assert cleared.learned_at is None and not cleared.learned
    restamped = svc.update_algorithm(alg.id, _alg(learned=True))
    assert restamped.learned_at == NOW + timedelta(days=3)


def test_create_learned_stamps(svc: BraingymService, frozen_now: datetime) -> None:
    assert svc.create_algorithm(_alg(learned=True)).learned_at == NOW


def test_algorithm_unknown_and_delete(svc: BraingymService) -> None:
    with pytest.raises(AlgorithmNotFoundError):
        svc.update_algorithm(99, _alg())
    with pytest.raises(AlgorithmNotFoundError):
        svc.delete_algorithm(99)
    alg = svc.create_algorithm(_alg())
    svc.delete_algorithm(alg.id)
    assert svc.list_algorithms() == []


# --- API --------------------------------------------------------------------


def test_cube_api_status_codes(client: TestClient) -> None:
    r = client.post("/api/braingym/solves", json={"time_ms": 12345})
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["effective_ms"] == 12345
    assert client.post("/api/braingym/solves", json={"time_ms": -1}).status_code == 422
    assert len(client.get("/api/braingym/solves").json()) == 1
    assert client.get("/api/braingym/solves?limit=0").status_code == 422
    assert client.get("/api/braingym/solves?limit=1001").status_code == 422
    stats = client.get("/api/braingym/solves/stats")
    assert stats.status_code == 200 and stats.json()["count"] == 1
    assert client.delete(f"/api/braingym/solves/{sid}").status_code == 204
    assert client.delete(f"/api/braingym/solves/{sid}").status_code == 404


def test_algorithm_api_status_codes(client: TestClient) -> None:
    body = {"name": "Sune", "group": "OLL", "notation": "R U R' U R U2 R'"}
    r = client.post("/api/braingym/algorithms", json=body)
    assert r.status_code == 201
    aid = r.json()["id"]
    put = client.put(f"/api/braingym/algorithms/{aid}", json={**body, "learned": True})
    assert put.status_code == 200 and put.json()["learned_at"] is not None
    assert client.put("/api/braingym/algorithms/999", json=body).status_code == 404
    assert len(client.get("/api/braingym/algorithms").json()) == 1
    assert client.delete(f"/api/braingym/algorithms/{aid}").status_code == 204
    assert client.delete(f"/api/braingym/algorithms/{aid}").status_code == 404


def test_minutes_on_day_solves(svc: BraingymService, frozen_now: datetime) -> None:
    _solve(svc, 90000)
    _solve(svc, 60000)
    assert svc.minutes_on_day(DAY) == 3  # 150 s = 2.5 min, rounded half-up


# --- ao12 / ao100 DNF tolerance, penalty edit ---------------------------------


def test_ao12_one_dnf_ok_two_dnfs_none() -> None:
    window: list[int | None] = [1000 + i for i in range(12)]
    window[3] = None
    assert average_of(window) is not None
    window[7] = None
    assert average_of(window) is None


def test_ao100_trims_five_each_end_and_tolerates_five_dnfs() -> None:
    times: list[int | None] = [1000 + i for i in range(100)]
    assert average_of(times) == round(sum(range(1005, 1095)) / 90)
    for i in range(5):
        times[i * 10] = None
    # DNFs fill the top trim, so 5 real times are dropped at the bottom only
    assert average_of(times) is not None
    times[99] = None
    assert average_of(times) is None


def test_set_penalty_keeps_time_and_day(
    svc: BraingymService, frozen_now: datetime, events: list[DomainEvent]
) -> None:
    solve = svc.log_solve(schemas.SolveCreate(time_ms=12000))
    events.clear()
    out = svc.set_penalty(solve.id, CubePenalty.PLUS2)
    assert (out.penalty, out.effective_ms, out.time_ms) == (CubePenalty.PLUS2, 14000, 12000)
    assert (out.solved_at, out.day_key) == (solve.solved_at, solve.day_key)
    assert svc.set_penalty(solve.id, CubePenalty.DNF).effective_ms is None
    assert svc.set_penalty(solve.id, CubePenalty.NONE).effective_ms == 12000
    assert events == []
    with pytest.raises(SolveNotFoundError):
        svc.set_penalty(999, CubePenalty.DNF)


def test_set_penalty_api(client: TestClient) -> None:
    sid = client.post("/api/braingym/solves", json={"time_ms": 9000}).json()["id"]
    r = client.patch(f"/api/braingym/solves/{sid}", json={"penalty": "+2"})
    assert r.status_code == 200 and r.json()["effective_ms"] == 11000
    assert client.patch(f"/api/braingym/solves/{sid}", json={"penalty": "bad"}).status_code == 422
    assert client.patch("/api/braingym/solves/999", json={"penalty": "dnf"}).status_code == 404
