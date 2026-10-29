from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.core.domain_events import ApplicationUpdated
from backend.core.types import ApplicationStage as S
from backend.modules.applications import schemas
from backend.modules.applications.service import ApplicationNotFoundError, ApplicationsService

from .conftest import Freeze


def mk(svc: ApplicationsService, company: str = "Acme", **kw: object) -> schemas.ApplicationOut:
    return svc.create(schemas.ApplicationCreate(company=company, role="Quant", **kw))


def upd(svc: ApplicationsService, i: int, **kw: object) -> schemas.ApplicationOut:
    return svc.update(i, schemas.ApplicationUpdate(**kw))


# --- create -------------------------------------------------------------------


def test_create_strips_and_defaults(svc: ApplicationsService) -> None:
    a = svc.create(
        schemas.ApplicationCreate(company="  Acme ", role=" Quant ", notes="  ", url=" u ")
    )
    assert (a.company, a.role, a.notes, a.url) == ("Acme", "Quant", None, "u")
    assert a.stage == S.TO_APPLY and a.applied_day is None and a.priority == 2


def test_create_blank_company_rejected(svc: ApplicationsService) -> None:
    with pytest.raises(ValueError):
        svc.create(schemas.ApplicationCreate(company="  ", role="x"))


def test_create_sent_stage_stamps_and_publishes(
    svc: ApplicationsService, events: list[ApplicationUpdated], today: str
) -> None:
    a = mk(svc, stage=S.APPLIED)
    assert a.applied_day == today
    e = events[-1]
    assert (e.application_id, e.stage, e.newly_applied, e.day_key) == (a.id, "applied", True, today)


def test_create_unsent_publishes_not_newly_applied(
    svc: ApplicationsService, events: list[ApplicationUpdated]
) -> None:
    mk(svc)
    assert len(events) == 1 and events[0].newly_applied is False


# --- update -------------------------------------------------------------------


def test_newly_applied_exactly_once(
    svc: ApplicationsService, events: list[ApplicationUpdated], freeze: Freeze
) -> None:
    a = mk(svc)
    events.clear()
    upd(svc, a.id, stage=S.APPLIED)
    assert [e.newly_applied for e in events] == [True]
    freeze("2026-10-30")
    upd(svc, a.id, stage=S.INTERVIEW)
    upd(svc, a.id, stage=S.TO_APPLY)
    upd(svc, a.id, stage=S.APPLIED)  # back again: not new
    assert [e.newly_applied for e in events] == [True, False, False, False]
    assert svc.get(a.id).applied_day == "2026-10-28"


def test_update_without_stage_change_publishes_nothing(
    svc: ApplicationsService, events: list[ApplicationUpdated]
) -> None:
    a = mk(svc)
    events.clear()
    upd(svc, a.id, notes="hi")
    upd(svc, a.id, stage=S.TO_APPLY)  # same stage
    assert events == []


def test_update_partial_and_clear_with_empty_string(svc: ApplicationsService) -> None:
    a = mk(svc, next_action="email", deadline=date(2026, 11, 1), url="http://x", notes="n")
    b = upd(svc, a.id, priority=1)
    assert (b.next_action, b.deadline, b.url, b.notes, b.priority) == (
        "email",
        date(2026, 11, 1),
        "http://x",
        "n",
        1,
    )
    c = upd(svc, a.id, next_action="", deadline="", url="  ", notes="")
    assert (c.next_action, c.deadline, c.url, c.notes) == (None, None, None, None)


def test_update_blank_company_or_role(svc: ApplicationsService) -> None:
    a = mk(svc)
    with pytest.raises(ValueError):
        upd(svc, a.id, company=" ")
    with pytest.raises(ValueError):
        upd(svc, a.id, role="")
    assert svc.get(a.id).company == "Acme"


def test_update_bumps_updated_at(svc: ApplicationsService, freeze: Freeze) -> None:
    a = mk(svc)
    freeze("2026-10-30")
    assert upd(svc, a.id, notes="x").updated_at > a.updated_at


def test_not_found(svc: ApplicationsService) -> None:
    with pytest.raises(ApplicationNotFoundError):
        svc.get(99)
    with pytest.raises(ApplicationNotFoundError):
        upd(svc, 99, notes="x")
    with pytest.raises(ApplicationNotFoundError):
        svc.delete(99)


def test_delete(svc: ApplicationsService) -> None:
    a = mk(svc)
    svc.delete(a.id)
    assert svc.list_applications() == []


# --- list ---------------------------------------------------------------------


def test_list_order_and_filters(svc: ApplicationsService) -> None:
    mk(svc, "NoDeadline", priority=1)
    mk(svc, "Late", priority=1, deadline=date(2026, 11, 20))
    mk(svc, "Soon", priority=1, deadline=date(2026, 11, 1))
    mk(svc, "Low", priority=3, deadline=date(2026, 10, 30))
    mk(svc, "Rej", stage=S.REJECTED)
    assert [a.company for a in svc.list_applications()] == ["Soon", "Late", "NoDeadline", "Low"]
    assert len(svc.list_applications(active_only=False)) == 5
    assert [a.company for a in svc.list_applications(stage=S.REJECTED, active_only=False)] == [
        "Rej"
    ]
    assert svc.list_applications(stage=S.REJECTED) == []


def test_list_updated_at_desc_tiebreak(svc: ApplicationsService, freeze: Freeze) -> None:
    a = mk(svc, "A")
    b = mk(svc, "B")
    freeze("2026-10-30")
    upd(svc, a.id, notes="touch")
    assert [x.company for x in svc.list_applications()] == ["A", "B"]
    assert b.id != a.id


# --- summary / sent_count / deadlines -----------------------------------------


def test_summary_counts_across_week_boundary(svc: ApplicationsService, freeze: Freeze) -> None:
    freeze("2026-10-25")  # Sunday of W43
    mk(svc, "Sun", stage=S.APPLIED)
    freeze("2026-10-26")  # Monday W44
    mk(svc, "Mon", stage=S.APPLIED)
    freeze("2026-11-01")  # Sunday W44
    mk(svc, "SunEnd", stage=S.ONLINE_TEST)
    freeze("2026-11-02")  # Monday W45
    mk(svc, "Next", stage=S.APPLIED)
    s = svc.summary("2026-10-28")
    assert s.applied_today == 0
    assert s.applied_this_week == 2
    assert svc.summary("2026-11-01").applied_today == 1
    assert svc.summary("2026-10-25").applied_this_week == 1
    assert svc.sent_count("2026-10-26") == 1
    assert svc.sent_count("2026-10-27") == 0


def test_summary_by_stage_has_every_stage(svc: ApplicationsService) -> None:
    mk(svc, stage=S.OFFER)
    mk(svc, "R", stage=S.REJECTED)
    s = svc.summary()
    assert set(s.by_stage) == set(S)
    assert s.by_stage[S.OFFER] == 1 and s.by_stage[S.REJECTED] == 1 and s.by_stage[S.APPLIED] == 0


def test_summary_due_soon(svc: ApplicationsService) -> None:
    mk(svc, "Overdue", deadline=date(2026, 10, 20))
    mk(svc, "Edge", deadline=date(2026, 11, 4))  # exactly today + 7
    mk(svc, "TooFar", deadline=date(2026, 11, 5))
    mk(svc, "Sent", stage=S.APPLIED, deadline=date(2026, 10, 29))
    mk(svc, "Rej", stage=S.REJECTED, deadline=date(2026, 10, 29))
    mk(svc, "Mid", deadline=date(2026, 10, 30))
    assert [a.company for a in svc.summary().due_soon] == ["Overdue", "Mid", "Edge"]


def test_summary_next_actions(svc: ApplicationsService) -> None:
    for i in range(12):
        mk(svc, f"C{i}", next_action="do it")
    mk(svc, "None")
    mk(svc, "Rej", next_action="x", stage=S.WITHDRAWN)
    na = svc.summary().next_actions
    assert len(na) == 10 and all(a.next_action for a in na)


def test_summary_bad_day(svc: ApplicationsService) -> None:
    with pytest.raises(ValueError):
        svc.summary("2026-13-45")


def test_deadlines(svc: ApplicationsService) -> None:
    mk(svc, "None")
    mk(svc, "Later", deadline=date(2026, 11, 3))
    mk(svc, "Overdue", deadline=date(2026, 10, 1))
    mk(svc, "Today", deadline=date(2026, 10, 28))
    mk(svc, "Far", deadline=date(2026, 12, 1))
    mk(svc, "Rej", deadline=date(2026, 10, 29), stage=S.REJECTED)
    assert [a.company for a in svc.deadlines()] == ["Overdue", "Today", "Later"]
    assert [a.company for a in svc.deadlines(0)] == ["Overdue", "Today"]
    assert [a.company for a in svc.deadlines(-5)] == ["Overdue", "Today"]
    assert len(svc.deadlines(60)) == 4


def test_unsent_deadlines_from_day(svc: ApplicationsService) -> None:
    mk(svc, "Sent", deadline=date(2026, 10, 1), stage=S.APPLIED)
    mk(svc, "Overdue", deadline=date(2026, 10, 1))
    mk(svc, "Edge", deadline=date(2026, 11, 4))
    mk(svc, "Beyond", deadline=date(2026, 11, 5))
    mk(svc, "Rej", deadline=date(2026, 10, 30), stage=S.REJECTED)
    mk(svc, "None")
    assert [a.company for a in svc.unsent_deadlines("2026-10-28")] == ["Overdue", "Edge"]
    assert [a.company for a in svc.unsent_deadlines("2026-10-28", 0)] == ["Overdue"]
    assert [a.company for a in svc.unsent_deadlines("2026-11-05")] == ["Overdue", "Edge", "Beyond"]


def test_create_backfill_applied_day(
    svc: ApplicationsService, events: list[ApplicationUpdated]
) -> None:
    app = mk(svc, "Old", stage=S.INTERVIEW, applied_day="2026-10-20")
    assert app.applied_day == "2026-10-20"
    backfilled = events[-1].newly_applied
    summary = svc.summary("2026-10-28")
    assert (summary.applied_today, summary.applied_this_week) == (0, 0)
    today = mk(svc, "Today", stage=S.APPLIED, applied_day="2026-10-28")
    assert backfilled is False
    assert events[-1].newly_applied is True and today.applied_day == "2026-10-28"
    assert mk(svc, "Default", stage=S.APPLIED).applied_day == "2026-10-28"
    assert mk(svc, "Unsent", applied_day="2026-10-20").applied_day is None


# --- API ----------------------------------------------------------------------


def test_api_flow(client: TestClient) -> None:
    r = client.post("/api/applications", json={"company": "Acme", "role": "Quant"})
    assert r.status_code == 201
    i = r.json()["id"]
    assert client.get(f"/api/applications/{i}").json()["company"] == "Acme"
    r = client.patch(f"/api/applications/{i}", json={"stage": "applied", "deadline": "2026-11-01"})
    assert r.json()["applied_day"] == "2026-10-28"
    r = client.patch(f"/api/applications/{i}", json={"deadline": ""})
    assert r.status_code == 200 and r.json()["deadline"] is None
    assert len(client.get("/api/applications").json()) == 1
    assert client.get("/api/applications?stage=applied").json()[0]["id"] == i
    assert client.get("/api/applications/deadlines?days=30").json() == []
    s = client.get("/api/applications/summary").json()
    assert s["by_stage"]["applied"] == 1 and len(s["by_stage"]) == len(S)
    assert client.delete(f"/api/applications/{i}").status_code == 204
    assert client.get(f"/api/applications/{i}").status_code == 404


def test_api_errors(client: TestClient) -> None:
    assert client.get("/api/applications/99").status_code == 404
    assert client.patch("/api/applications/99", json={"notes": "x"}).status_code == 404
    assert client.delete("/api/applications/99").status_code == 404
    assert client.get("/api/applications?stage=nope").status_code == 422
    assert client.get("/api/applications/summary?day_key=2026-1-1").status_code == 422
    assert client.get("/api/applications/summary?day_key=2026-13-45").status_code == 422
    assert client.get("/api/applications/deadlines?days=366").status_code == 422
    assert client.get("/api/applications/deadlines?days=-1").status_code == 422
    assert client.post("/api/applications", json={"company": "", "role": "x"}).status_code == 422
    assert client.post("/api/applications", json={"company": "  ", "role": "x"}).status_code == 422
    i = client.post("/api/applications", json={"company": "A", "role": "B"}).json()["id"]
    assert client.patch(f"/api/applications/{i}", json={"company": " "}).status_code == 422
    assert client.patch(f"/api/applications/{i}", json={"priority": 9}).status_code == 422
