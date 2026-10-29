"""Applications service — public interface (see README for the rules)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.clock import (
    DayKey,
    now_utc,
    parse_day_key,
    shift_day,
    today_key,
    week_bounds,
    week_key_for,
)
from backend.core.domain_events import ApplicationUpdated
from backend.core.events import bus
from backend.core.types import ApplicationStage
from backend.modules.applications import schemas
from backend.modules.applications.models import Application

INACTIVE = (ApplicationStage.REJECTED, ApplicationStage.WITHDRAWN)
SENT = (
    ApplicationStage.APPLIED,
    ApplicationStage.ONLINE_TEST,
    ApplicationStage.INTERVIEW,
    ApplicationStage.FINAL,
    ApplicationStage.OFFER,
)
_LIMITS = {"company": 120, "role": 160, "next_action": 300, "url": 500}
_CLEARABLE = ("next_action", "url", "notes")


class ApplicationNotFoundError(LookupError):
    pass


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _check_len(field: str, value: str | None) -> None:
    limit = _LIMITS.get(field)
    if value is not None and limit is not None and len(value) > limit:
        raise ValueError(f"{field} is longer than {limit} characters")


def _order() -> tuple[Any, ...]:
    return (
        Application.priority.asc(),
        Application.deadline.is_(None),
        Application.deadline.asc(),
        Application.updated_at.desc(),
        Application.id.desc(),
    )


def _due_key(r: Application) -> tuple[date, int]:
    assert r.deadline is not None
    return (r.deadline, r.priority)


def _out(rows: list[Application]) -> list[schemas.ApplicationOut]:
    return [schemas.ApplicationOut.model_validate(r) for r in rows]


class ApplicationsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _active(self) -> list[Application]:
        stmt = select(Application).where(Application.stage.not_in(INACTIVE)).order_by(*_order())
        return list(self.session.scalars(stmt))

    def _row(self, application_id: int) -> Application:
        row = self.session.get(Application, application_id)
        if row is None:
            raise ApplicationNotFoundError(application_id)
        return row

    def list_applications(
        self, *, stage: ApplicationStage | None = None, active_only: bool = True
    ) -> list[schemas.ApplicationOut]:
        stmt = select(Application)
        if stage is not None:
            stmt = stmt.where(Application.stage == stage)
        if active_only:
            stmt = stmt.where(Application.stage.not_in(INACTIVE))
        return _out(list(self.session.scalars(stmt.order_by(*_order()))))

    def get(self, application_id: int) -> schemas.ApplicationOut:
        return schemas.ApplicationOut.model_validate(self._row(application_id))

    def create(self, data: schemas.ApplicationCreate) -> schemas.ApplicationOut:
        company = (data.company or "").strip()
        role = (data.role or "").strip()
        if not company or not role:
            raise ValueError("company and role must not be blank")
        fields = {k: _clean(getattr(data, k)) for k in ("next_action", "url", "notes")}
        for name, value in (("company", company), ("role", role), *fields.items()):
            _check_len(name, value)
        today = today_key()
        sent = data.stage in SENT
        applied_day = (data.applied_day or today) if sent else None
        if applied_day is not None:
            parse_day_key(applied_day)
        day = today
        now = now_utc()
        row = Application(
            company=company,
            role=role,
            role_type=data.role_type,
            stage=data.stage,
            deadline=data.deadline,
            priority=data.priority,
            applied_day=applied_day,
            created_at=now,
            updated_at=now,
            **fields,
        )
        self.session.add(row)
        self.session.commit()
        bus.publish(
            ApplicationUpdated(
                application_id=row.id,
                stage=row.stage.value,
                newly_applied=sent and applied_day == today,
                day_key=day,
            )
        )
        return schemas.ApplicationOut.model_validate(row)

    def update(
        self, application_id: int, data: schemas.ApplicationUpdate
    ) -> schemas.ApplicationOut:
        """Partial update. None = unchanged; "" clears next_action/deadline/url/notes.
        First move to a sent stage stamps applied_day (newly_applied=True)."""
        row = self._row(application_id)
        given = data.model_dump(exclude_unset=True)
        for name in ("company", "role"):
            if given.get(name) is not None:
                value = given[name].strip()
                if not value:
                    raise ValueError(f"{name} must not be blank")
                _check_len(name, value)
                setattr(row, name, value)
        for name in _CLEARABLE:
            if given.get(name) is not None:
                value = _clean(given[name])
                _check_len(name, value)
                setattr(row, name, value)
        if given.get("deadline") is not None:
            row.deadline = None if given["deadline"] == "" else data.deadline  # type: ignore[assignment]
        if data.role_type is not None:
            row.role_type = data.role_type
        if data.priority is not None:
            row.priority = data.priority

        day = today_key()
        stage_changed = data.stage is not None and data.stage != row.stage
        newly_applied = False
        if data.stage is not None:
            row.stage = data.stage
            if data.stage in SENT and row.applied_day is None:
                row.applied_day = day
                newly_applied = True
        row.updated_at = now_utc()
        self.session.commit()
        if newly_applied or stage_changed:
            bus.publish(
                ApplicationUpdated(
                    application_id=row.id,
                    stage=row.stage.value,
                    newly_applied=newly_applied,
                    day_key=day,
                )
            )
        return schemas.ApplicationOut.model_validate(row)

    def delete(self, application_id: int) -> None:
        self.session.delete(self._row(application_id))
        self.session.commit()

    def _applied_days(self) -> list[str]:
        stmt = select(Application.applied_day).where(Application.applied_day.is_not(None))
        return [d for d in self.session.scalars(stmt) if d is not None]

    def summary(self, day_key: DayKey | None = None) -> schemas.PipelineSummary:
        day = day_key or today_key()
        parse_day_key(day)  # ValueError on malformed
        rows = list(self.session.scalars(select(Application).order_by(*_order())))
        by_stage = {s: 0 for s in ApplicationStage}
        for r in rows:
            by_stage[r.stage] += 1
        start, end = week_bounds(week_key_for(day))
        days = self._applied_days()
        horizon = parse_day_key(shift_day(day, 7))
        active = [r for r in rows if r.stage not in INACTIVE]
        due = [
            r
            for r in active
            if r.deadline is not None and r.deadline <= horizon and r.stage not in SENT
        ]
        due.sort(key=_due_key)
        return schemas.PipelineSummary(
            by_stage=by_stage,
            applied_today=sum(1 for d in days if d == day),
            applied_this_week=sum(1 for d in days if start <= d <= end),
            due_soon=_out(due),
            next_actions=_out([r for r in active if r.next_action][:10]),
        )

    def sent_count(self, day_key: DayKey) -> int:
        parse_day_key(day_key)
        return sum(1 for d in self._applied_days() if d == day_key)

    def deadlines(self, days: int = 7) -> list[schemas.ApplicationOut]:
        limit = parse_day_key(today_key()) + timedelta(days=max(0, days))
        rows = [r for r in self._active() if r.deadline is not None and r.deadline <= limit]
        rows.sort(key=_due_key)
        return _out(rows)

    def unsent_deadlines(self, from_day: DayKey, days: int = 7) -> list[schemas.ApplicationOut]:
        """Active, not-yet-sent rows due by from_day + days (overdue included), soonest first."""
        limit = parse_day_key(from_day) + timedelta(days=max(0, days))
        rows = [
            r
            for r in self._active()
            if r.deadline is not None and r.deadline <= limit and r.stage not in SENT
        ]
        rows.sort(key=_due_key)
        return _out(rows)
