"""Service-level tests for curriculum items, progress logging and the weekly summary."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.domain_events import CurriculumItemUpdated
from backend.core.events import bus
from backend.core.types import CurriculumItemKind, ItemStatus
from backend.modules.tracks import schemas
from backend.modules.tracks import service as service_mod
from backend.modules.tracks.models import CurriculumItem, CurriculumProgressLog
from backend.modules.tracks.service import (
    CurriculumItemNotFoundError,
    TrackAlreadyExistsError,
    TrackNotFoundError,
    TracksService,
)

T1 = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
T2 = datetime(2026, 10, 22, 11, 30, tzinfo=UTC)


def _track(svc: TracksService, key: str = "tradinginterview", **kw: object) -> None:
    payload = {"key": key, "name": key.title(), "tier": 1, "weekly_target_minutes": 600, **kw}
    svc.create_track(schemas.TrackCreate(**payload))


def _item(svc: TracksService, track_key: str = "tradinginterview", **kw: object) -> int:
    payload = {"track_key": track_key, "title": "Module", **kw}
    return svc.create_item(schemas.CurriculumItemCreate(**payload)).id


def _progress(
    svc: TracksService, item_id: int, pct: int, minutes: int = 0, notes: str | None = None
) -> schemas.CurriculumItemOut:
    return svc.set_progress(
        item_id, schemas.CurriculumProgress(progress_pct=pct, minutes_added=minutes, notes=notes)
    )


# --- tracks -------------------------------------------------------------------


def test_create_track_rejects_duplicate_key(db: Session) -> None:
    svc = TracksService(db)
    _track(svc, "fpga")
    with pytest.raises(TrackAlreadyExistsError):
        _track(svc, "fpga")


# --- items: create / list / 404s ----------------------------------------------


def test_create_item_defaults_and_kind_module(db: Session) -> None:
    svc = TracksService(db)
    _track(svc)
    out = svc.create_item(
        schemas.CurriculumItemCreate(
            track_key="tradinginterview", title="Options 101", kind=CurriculumItemKind.MODULE
        )
    )
    assert out.kind is CurriculumItemKind.MODULE
    assert out.status is ItemStatus.TODO
    assert out.progress_pct == 0
    assert out.time_spent_minutes == 0
    assert out.completed_at is None
    assert out.notes is None


def test_create_item_unknown_track_404(db: Session) -> None:
    svc = TracksService(db)
    with pytest.raises(TrackNotFoundError):
        _item(svc, track_key="nope")


def test_list_items_ordered_by_track_order_id(db: Session) -> None:
    svc = TracksService(db)
    _track(svc, "fpga")
    _track(svc, "tradinginterview")
    c = _item(svc, "tradinginterview", title="c", order=2)
    a = _item(svc, "tradinginterview", title="a", order=1)
    b = _item(svc, "tradinginterview", title="b", order=1)
    f = _item(svc, "fpga", title="f", order=9)
    assert [i.id for i in svc.list_items()] == [f, a, b, c]
    assert [i.id for i in svc.list_items("tradinginterview")] == [a, b, c]
    assert [i.id for i in svc.list_items("fpga")] == [f]


def test_list_items_unknown_track_404(db: Session) -> None:
    svc = TracksService(db)
    with pytest.raises(TrackNotFoundError):
        svc.list_items("nope")


def test_unknown_item_raises(db: Session) -> None:
    svc = TracksService(db)
    with pytest.raises(CurriculumItemNotFoundError):
        svc.update_item(999, schemas.CurriculumItemUpdate(title="x"))
    with pytest.raises(CurriculumItemNotFoundError):
        svc.delete_item(999)
    with pytest.raises(CurriculumItemNotFoundError):
        _progress(svc, 999, 10)


# --- set_progress ---------------------------------------------------------------


def test_set_progress_replaces_pct_accumulates_minutes_and_logs(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc)

    out = _progress(svc, item_id, 30, minutes=25)
    assert (out.progress_pct, out.time_spent_minutes, out.status) == (
        30,
        25,
        ItemStatus.IN_PROGRESS,
    )
    out = _progress(svc, item_id, 45, minutes=20, notes="did the Greeks")
    assert (out.progress_pct, out.time_spent_minutes) == (45, 45)
    out = _progress(svc, item_id, 45)  # pct unchanged, no minutes: still one log row per call
    assert (out.progress_pct, out.time_spent_minutes) == (45, 45)

    logs = db.scalars(
        select(CurriculumProgressLog)
        .where(CurriculumProgressLog.item_id == item_id)
        .order_by(CurriculumProgressLog.id)
    ).all()
    assert [(log.day_key, log.minutes_added, log.pct_after, log.note) for log in logs] == [
        ("2026-10-21", 25, 30, None),
        ("2026-10-21", 20, 45, "did the Greeks"),
        ("2026-10-21", 0, 45, None),
    ]


def test_set_progress_appends_dated_notes(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc)

    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    assert _progress(svc, item_id, 10, notes="first  ").notes == "[2026-10-21] first"
    assert _progress(svc, item_id, 20).notes == "[2026-10-21] first"  # no notes → untouched
    assert _progress(svc, item_id, 20, notes="   ").notes == "[2026-10-21] first"  # blank ignored
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-22")
    assert (
        _progress(svc, item_id, 30, notes="second").notes
        == "[2026-10-21] first\n[2026-10-22] second"
    )


def test_set_progress_appends_to_existing_free_text_notes(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc, notes="seed note\n")
    assert _progress(svc, item_id, 5, notes="more").notes == "seed note\n[2026-10-21] more"


def test_set_progress_status_transitions(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc)

    monkeypatch.setattr(service_mod, "now_utc", lambda: T1)
    assert _progress(svc, item_id, 0).status is ItemStatus.TODO  # 0 on todo leaves it
    assert _progress(svc, item_id, 50).status is ItemStatus.IN_PROGRESS
    done = _progress(svc, item_id, 100)
    assert done.status is ItemStatus.DONE
    assert done.completed_at == T1
    assert done.updated_at == T1

    monkeypatch.setattr(service_mod, "now_utc", lambda: T2)
    again = _progress(svc, item_id, 100, minutes=5)
    assert again.completed_at == T1  # set once, not reset on a repeat 100
    assert again.updated_at == T2  # but updated_at bumps
    assert again.status is ItemStatus.DONE

    back = _progress(svc, item_id, 0)  # 0 on a done item → todo, completion cleared
    assert back.status is ItemStatus.TODO
    assert back.completed_at is None

    _progress(svc, item_id, 100)
    regressed = _progress(svc, item_id, 60)  # done → in_progress clears completion
    assert regressed.status is ItemStatus.IN_PROGRESS
    assert regressed.completed_at is None


def test_set_progress_publishes_event_after_commit(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc)
    seen: list[CurriculumItemUpdated] = []

    def handler(event: CurriculumItemUpdated) -> None:
        # By the time a handler runs the row must be committed and visible to a fresh session.
        with Session(db.get_bind()) as other:
            row = other.get(CurriculumItem, event.item_id)
            assert row is not None and row.progress_pct == event.progress_pct
        seen.append(event)

    bus.subscribe(CurriculumItemUpdated, handler)
    _progress(svc, item_id, 40, minutes=15)
    _progress(svc, item_id, 100)

    assert len(seen) == 2
    first, second = seen
    assert (first.item_id, first.track_key) == (item_id, "tradinginterview")
    assert (first.progress_pct, first.minutes_added, first.completed) == (40, 15, False)
    assert first.day_key == "2026-10-21"
    assert (second.progress_pct, second.minutes_added, second.completed) == (100, 0, True)
    assert [e.name for e in bus.published] == ["CurriculumItemUpdated", "CurriculumItemUpdated"]


# --- update_item ------------------------------------------------------------------


def test_update_item_partial_update_and_no_event(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc, title="old", est_minutes=30, url="https://x")
    monkeypatch.setattr(service_mod, "now_utc", lambda: T2)
    out = svc.update_item(item_id, schemas.CurriculumItemUpdate(title="new", order=7))
    assert (out.title, out.order, out.est_minutes, out.url) == ("new", 7, 30, "https://x")
    assert out.updated_at == T2
    assert bus.published == []


def test_update_item_status_done_stamps_completion_and_lifts_pct(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc)
    _progress(svc, item_id, 40)

    monkeypatch.setattr(service_mod, "now_utc", lambda: T1)
    out = svc.update_item(item_id, schemas.CurriculumItemUpdate(status=ItemStatus.DONE))
    assert (out.status, out.progress_pct, out.completed_at) == (ItemStatus.DONE, 100, T1)

    monkeypatch.setattr(service_mod, "now_utc", lambda: T2)
    out = svc.update_item(item_id, schemas.CurriculumItemUpdate(status=ItemStatus.DONE))
    assert out.completed_at == T1  # already done: keep the original stamp

    out = svc.update_item(item_id, schemas.CurriculumItemUpdate(status=ItemStatus.IN_PROGRESS))
    assert (out.status, out.completed_at) == (ItemStatus.IN_PROGRESS, None)
    assert out.progress_pct == 100  # status changes never touch the pct downwards

    out = svc.update_item(item_id, schemas.CurriculumItemUpdate(status=ItemStatus.TODO))
    assert (out.status, out.completed_at) == (ItemStatus.TODO, None)


# --- delete_item ------------------------------------------------------------------


def test_delete_item_removes_item_and_its_log_rows(db: Session) -> None:
    svc = TracksService(db)
    _track(svc)
    keep = _item(svc, title="keep")
    gone = _item(svc, title="gone")
    _progress(svc, gone, 10, minutes=5)
    _progress(svc, keep, 10, minutes=5)

    svc.delete_item(gone)

    assert [i.id for i in svc.list_items()] == [keep]
    remaining = db.scalars(select(CurriculumProgressLog.item_id)).all()
    assert list(remaining) == [keep]


# --- progress_summary -------------------------------------------------------------


def test_progress_summary_counts_ratio_and_week_filter(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = TracksService(db)
    _track(svc, "tradinginterview", tier=1, weekly_target_minutes=600)
    _track(svc, "fpga", tier=2, weekly_target_minutes=240)
    _track(svc, "chess", tier=3, weekly_target_minutes=90)
    svc.update_track("chess", schemas.TrackUpdate(active=False))  # inactive: excluded

    a = _item(svc, "tradinginterview", title="a")
    b = _item(svc, "tradinginterview", title="b")
    _item(svc, "tradinginterview", title="c")
    f = _item(svc, "fpga", title="f")

    # 2026-10-21 is a Wednesday in ISO week 2026-W43 (Mon 19 → Sun 25).
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-18")  # previous week (Sun)
    _progress(svc, a, 100, minutes=100)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-19")  # Monday, in week
    _progress(svc, b, 50, minutes=30)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-25")  # Sunday, in week
    _progress(svc, b, 100, minutes=45)
    _progress(svc, f, 20, minutes=12)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-26")  # next week (Mon)
    _progress(svc, f, 30, minutes=99)

    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    summary = svc.progress_summary()

    assert [s.track_key for s in summary] == ["tradinginterview", "fpga"]
    ti, fpga = summary
    assert (ti.items_total, ti.items_done) == (3, 2)
    assert ti.pct == pytest.approx(2 / 3)
    assert (ti.minutes_this_week, ti.weekly_target_minutes) == (75, 600)
    assert (fpga.items_total, fpga.items_done, fpga.pct) == (1, 0, 0.0)
    assert (fpga.minutes_this_week, fpga.weekly_target_minutes) == (12, 240)


def test_progress_summary_track_without_items(db: Session) -> None:
    svc = TracksService(db)
    _track(svc, "quantum", tier=2, weekly_target_minutes=180)
    (row,) = svc.progress_summary()
    assert row == schemas.TrackProgress(
        track_key="quantum",
        items_total=0,
        items_done=0,
        pct=0.0,
        minutes_this_week=0,
        weekly_target_minutes=180,
    )


def test_log_rows_are_queryable_per_day(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TracksService(db)
    _track(svc)
    item_id = _item(svc)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-20")
    _progress(svc, item_id, 10, minutes=10)
    _progress(svc, item_id, 20, minutes=15)
    monkeypatch.setattr(service_mod, "today_key", lambda: "2026-10-21")
    _progress(svc, item_id, 30, minutes=7)
    per_day = db.execute(
        select(CurriculumProgressLog.day_key, func.sum(CurriculumProgressLog.minutes_added))
        .group_by(CurriculumProgressLog.day_key)
        .order_by(CurriculumProgressLog.day_key)
    ).all()
    assert [tuple(r) for r in per_day] == [("2026-10-20", 25), ("2026-10-21", 7)]
