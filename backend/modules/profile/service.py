"""Profile service — public interface. M3, except `best_hours` (wake-time default since M0) and the
**stats radar** (2026-11, implemented; contract in README.md "Stats radar").

Consumes events to materialise daily/hourly stats; `rebuild()` recomputes everything from the other
modules' services so a bug here can never lose data. Stat snapshots are NOT materialised stats: they
are immutable history and `rebuild()` must never touch them.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.clock import DayKey, now_utc, shift_day, today_key, week_bounds, week_key_for
from backend.core.events import EventBus
from backend.core.prefs import PrefsService
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice.service import PracticeService
from backend.modules.profile import schemas, scoring
from backend.modules.profile.enums import SnapshotTrigger, StatSourceKind
from backend.modules.profile.models import (
    StatAttribute,
    StatAttributeSource,
    StatSnapshot,
    StatSnapshotTrack,
    StatSnapshotValue,
)
from backend.modules.tracks.service import TracksService
from backend.modules.tutor.service import TrackNotFoundError, TutorService

PRACTICE_KINDS = {
    "probability": QuestionKind.PROBABILITY,
    "brainteasers": QuestionKind.BRAINTEASER,
    "leetcode": QuestionKind.LEETCODE,
}
DONE_STATUS = "done"
MIN_ACTIVE = schemas.MIN_ACTIVE_ATTRIBUTES
MAX_ACTIVE = schemas.MAX_ACTIVE_ATTRIBUTES


class AttributeNotFoundError(LookupError):
    """Unknown attribute key (router → 404)."""


class SnapshotNotFoundError(LookupError):
    """Unknown snapshot id (router → 404)."""


class TrackHistoryNotFoundError(LookupError):
    """Unknown learning track with no snapshot history (router → 404)."""


class AttributeExistsError(ValueError):
    """Attribute key already taken (router → 409)."""


class AttributeLimitError(Exception):
    """The change would leave fewer than 3 or more than 10 active attributes (router → 409)."""


class ProfileService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- M0 default ----------------------------------------------------------------
    def best_hours(self) -> schemas.BestHours:
        """Until M3 adds real data: the 3 hours after the first hour awake, then late morning."""
        wake = str(PrefsService(self.session).get("wake_time", "08:00"))
        wake_hour = int(wake.split(":")[0])
        hours = [(wake_hour + 1 + i) % 24 for i in range(4)] + [
            (wake_hour + 6 + i) % 24 for i in range(3)
        ]
        return schemas.BestHours(
            hours=hours, best_dows=[0, 1, 2, 3, 4], confidence=0.0, basis_sessions=0
        )

    # --- stats radar (2026-11) -------------------------------------------------------
    def skill_radar(self) -> list[schemas.SkillRadarAxis]:
        """Live score of every active attribute, in sort order (= `stats_current().axes`)."""
        return _Radar(self.session).axes(self._attribute_rows(include_inactive=False))

    def stats_current(self) -> schemas.StatsRadar:
        """The live radar with strengths/weaknesses (top/bottom 2 among axes with data)."""
        axes = self.skill_radar()
        strengths, weaknesses = scoring.rank([(a.attribute_key, a.score) for a in axes])
        return schemas.StatsRadar(
            computed_at=now_utc(),
            day_key=today_key(),
            axes=axes,
            strengths=strengths,
            weaknesses=weaknesses,
        )

    def _attribute_rows(self, *, include_inactive: bool) -> list[StatAttribute]:
        stmt = select(StatAttribute).order_by(StatAttribute.sort_order, StatAttribute.id)
        if not include_inactive:
            stmt = stmt.where(StatAttribute.active.is_(True))
        return list(self.session.scalars(stmt).all())

    def _row(self, key: str) -> StatAttribute:
        row = self.session.scalar(select(StatAttribute).where(StatAttribute.key == key))
        if row is None:
            raise AttributeNotFoundError(f"attribute {key!r} not found")
        return row

    def _active_count(self) -> int:
        return int(
            self.session.scalar(
                select(func.count())
                .select_from(StatAttribute)
                .where(StatAttribute.active.is_(True))
            )
            or 0
        )

    def list_attributes(self, *, include_inactive: bool = False) -> list[schemas.StatAttributeOut]:
        rows = self._attribute_rows(include_inactive=include_inactive)
        return [schemas.StatAttributeOut.model_validate(r) for r in rows]

    def get_attribute(self, key: str) -> schemas.StatAttributeOut:
        return schemas.StatAttributeOut.model_validate(self._row(key))

    def create_attribute(self, data: schemas.StatAttributeCreate) -> schemas.StatAttributeOut:
        """409 AttributeExistsError on a duplicate key; AttributeLimitError past 10 active."""
        if self.session.scalar(select(StatAttribute.id).where(StatAttribute.key == data.key)):
            raise AttributeExistsError(f"attribute {data.key!r} already exists")
        if data.active and self._active_count() + 1 > schemas.MAX_ACTIVE_ATTRIBUTES:
            raise AttributeLimitError(
                f"at most {schemas.MAX_ACTIVE_ATTRIBUTES} attributes can be active"
            )
        sources = self._check_sources([_normalise_source(s) for s in data.sources])
        now = now_utc()
        row = StatAttribute(
            key=data.key,
            name=data.name.strip(),
            sort_order=data.sort_order,
            active=data.active,
            created_at=now,
            updated_at=now,
        )
        row.sources = _build_sources(sources, [])
        self.session.add(row)
        self.session.commit()
        return schemas.StatAttributeOut.model_validate(row)

    def update_attribute(
        self, key: str, data: schemas.StatAttributeUpdate
    ) -> schemas.StatAttributeOut:
        """Full replace (PUT). Deactivating below 3 active → AttributeLimitError. A self_rating
        source keeps its `value_day` unless `value` changed."""
        row = self._row(key)
        if data.active and not row.active and self._active_count() + 1 > MAX_ACTIVE:
            raise AttributeLimitError(f"at most {MAX_ACTIVE} attributes can be active")
        if row.active and not data.active and self._active_count() - 1 < MIN_ACTIVE:
            raise AttributeLimitError(f"at least {MIN_ACTIVE} attributes must stay active")
        sources = self._check_sources([_normalise_source(s) for s in data.sources])
        old = [s for s in row.sources if s.kind == StatSourceKind.SELF_RATING]
        new_sources = _build_sources(sources, old)
        row.name = data.name.strip()
        row.sort_order = data.sort_order
        row.active = data.active
        row.updated_at = now_utc()
        row.sources = new_sources
        self.session.commit()
        return schemas.StatAttributeOut.model_validate(row)

    def _check_sources(self, sources: list[schemas.StatSourceIn]) -> list[schemas.StatSourceIn]:
        """A `tutor_track` source must name an existing learning track (archived ones are fine:
        they simply score as no data); the ref is canonicalised to the slug."""
        tutor = TutorService(self.session)
        out: list[schemas.StatSourceIn] = []
        for src in sources:
            if src.kind == StatSourceKind.TUTOR_TRACK:
                try:
                    track = tutor.get_track(src.ref or "")
                except TrackNotFoundError as exc:
                    raise ValueError(f"unknown learning track {src.ref!r} (see Settings)") from exc
                src = src.model_copy(update={"ref": track.slug})
            out.append(src)
        return out

    def delete_attribute(self, key: str) -> None:
        """Hard delete (snapshots keep the name). Below 3 active → AttributeLimitError."""
        row = self._row(key)
        if row.active and self._active_count() - 1 < schemas.MIN_ACTIVE_ATTRIBUTES:
            raise AttributeLimitError(
                f"at least {schemas.MIN_ACTIVE_ATTRIBUTES} attributes must stay active"
            )
        self.session.delete(row)
        self.session.commit()

    def take_snapshot(
        self,
        trigger: SnapshotTrigger = SnapshotTrigger.MANUAL,
        *,
        label: str | None = None,
        note: str | None = None,
    ) -> schemas.SnapshotOut:
        """Freeze `skill_radar()` into stat_snapshots + stat_snapshot_values (one row per active
        attribute, name copied). Manual snapshots are unlimited; the per-day rule for automatic
        ones lives in `auto_snapshot`."""
        return self._take(trigger, today_key(), label, note)

    def _take(
        self, trigger: SnapshotTrigger, day_key: DayKey, label: str | None, note: str | None
    ) -> schemas.SnapshotOut:
        axes = self.skill_radar()
        progress = TutorService(self.session).progress(include_archived=False)
        snap = StatSnapshot(
            taken_at=now_utc(),
            day_key=day_key,
            label=_clean(label),
            note=_clean(note),
            trigger=trigger,
            overall_progress=progress.overall,
        )
        snap.tracks = [
            StatSnapshotTrack(
                track_id=t.id,
                track_slug=t.slug,
                track_name=t.name,
                status=t.status.value,
                weight=t.weight,
                target_level=t.target_level,
                progress=t.progress,
                mean_level=t.mean_level,
                topics=t.topics,
                topics_seen=t.topics_seen,
                attempts=t.attempts,
                sort_order=i,
            )
            for i, t in enumerate(progress.tracks)
        ]
        snap.values = [
            StatSnapshotValue(
                attribute_key=a.attribute_key,
                attribute_name=a.name,
                score=a.score,
                confidence=a.confidence,
                basis=a.basis,
                sort_order=i,
            )
            for i, a in enumerate(axes)
        ]
        self.session.add(snap)
        self.session.commit()
        return _snapshot_out(snap)

    def auto_snapshot(
        self, trigger: SnapshotTrigger, day_key: DayKey
    ) -> schemas.SnapshotOut | None:
        """Apply the automatic-trigger rules (README) and take the snapshot, or return None."""
        if trigger == SnapshotTrigger.MANUAL:
            raise ValueError("auto_snapshot is for automatic triggers only")
        taken_today = self.session.scalar(
            select(StatSnapshot.id)
            .where(StatSnapshot.day_key == day_key, StatSnapshot.trigger != SnapshotTrigger.MANUAL)
            .limit(1)
        )
        if taken_today is not None:
            return None
        if trigger == SnapshotTrigger.WEEKLY:
            first, last = week_bounds(week_key_for(day_key))
            this_week = self.session.scalar(
                select(StatSnapshot.id)
                .where(
                    StatSnapshot.trigger == SnapshotTrigger.WEEKLY,
                    StatSnapshot.day_key >= first,
                    StatSnapshot.day_key <= last,
                )
                .limit(1)
            )
            if this_week is not None:
                return None
        elif not PrefsService(self.session).get("stats_snapshot_on_tutor_session", True):
            return None
        return self._take(trigger, day_key, None, None)

    def list_snapshots(self, limit: int = 200) -> list[schemas.SnapshotSummary]:
        """Newest first."""
        rows = self.session.scalars(
            select(StatSnapshot)
            .order_by(StatSnapshot.taken_at.desc(), StatSnapshot.id.desc())
            .limit(max(0, limit))
        ).all()
        out: list[schemas.SnapshotSummary] = []
        for r in rows:
            scores = [v.score for v in r.values if v.score is not None]
            out.append(
                schemas.SnapshotSummary(
                    id=r.id,
                    taken_at=r.taken_at,
                    day_key=r.day_key,
                    label=r.label,
                    note=r.note,
                    trigger=r.trigger,
                    attribute_count=len(r.values),
                    mean_score=round(sum(scores) / len(scores), 1) if scores else None,
                    overall_progress=r.overall_progress,
                    track_count=len(r.tracks),
                )
            )
        return out

    def get_snapshot(self, snapshot_id: int) -> schemas.SnapshotOut:
        row = self.session.get(StatSnapshot, snapshot_id)
        if row is None:
            raise SnapshotNotFoundError(f"snapshot {snapshot_id} not found")
        return _snapshot_out(row)

    def history(self, attribute_key: str) -> schemas.StatHistory:
        """Every snapshot value for the key, oldest first, plus the live value. Works for deleted
        attributes (name comes from the last snapshot); unknown key with no history → 404."""
        pairs = self.session.execute(
            select(StatSnapshot, StatSnapshotValue)
            .join(StatSnapshotValue, StatSnapshotValue.snapshot_id == StatSnapshot.id)
            .where(StatSnapshotValue.attribute_key == attribute_key)
            .order_by(StatSnapshot.taken_at, StatSnapshot.id)
        ).all()
        attr = self.session.scalar(select(StatAttribute).where(StatAttribute.key == attribute_key))
        if attr is None and not pairs:
            raise AttributeNotFoundError(f"attribute {attribute_key!r} not found")
        points = [
            schemas.HistoryPoint(
                snapshot_id=snap.id,
                taken_at=snap.taken_at,
                day_key=snap.day_key,
                label=snap.label,
                trigger=snap.trigger,
                attribute_name=val.attribute_name,
                score=val.score,
                confidence=val.confidence,
            )
            for snap, val in pairs
        ]
        current = None
        if attr is not None and attr.active:
            current = _Radar(self.session).axes([attr])[0]
        name = attr.name if attr is not None else pairs[-1][1].attribute_name
        return schemas.StatHistory(
            attribute_key=attribute_key, name=name, points=points, current=current
        )

    def track_history(self, track_slug: str) -> schemas.TrackHistory:
        """Every snapshot's figure for one learning track, oldest first, plus its live progress
        (archived tracks included). Unknown track with no history → 404."""
        pairs = self.session.execute(
            select(StatSnapshot, StatSnapshotTrack)
            .join(StatSnapshotTrack, StatSnapshotTrack.snapshot_id == StatSnapshot.id)
            .where(StatSnapshotTrack.track_slug == track_slug)
            .order_by(StatSnapshot.taken_at, StatSnapshot.id)
        ).all()
        live = TutorService(self.session).progress(include_archived=True)
        current = next((t for t in live.tracks if t.slug == track_slug), None)
        if current is None and not pairs:
            raise TrackHistoryNotFoundError(f"learning track {track_slug!r} not found")
        points = [
            schemas.TrackHistoryPoint(
                snapshot_id=snap.id,
                taken_at=snap.taken_at,
                day_key=snap.day_key,
                label=snap.label,
                trigger=snap.trigger,
                track_name=row.track_name,
                progress=row.progress,
                mean_level=row.mean_level,
                topics=row.topics,
                topics_seen=row.topics_seen,
                attempts=row.attempts,
            )
            for snap, row in pairs
        ]
        name = current.name if current is not None else pairs[-1][1].track_name
        return schemas.TrackHistory(
            track_slug=track_slug, name=name, points=points, current=current
        )

    # --- M3 ------------------------------------------------------------------------
    def daily_stats(self, start: DayKey, end: DayKey) -> list[schemas.DailyStat]:
        raise NotImplementedError("profile.daily_stats: M3")

    def focus_heatmap(self, weeks: int = 8) -> list[schemas.FocusHeatmapCell]:
        raise NotImplementedError("profile.focus_heatmap: M3")

    def planned_vs_actual(self, start: DayKey, end: DayKey) -> list[schemas.PlannedVsActual]:
        raise NotImplementedError("profile.planned_vs_actual: M3")

    def estimation_accuracy(self, weeks: int = 8) -> schemas.EstimationAccuracy:
        raise NotImplementedError("profile.estimation_accuracy: M3")

    def skip_triggers(self, weeks: int = 8) -> list[schemas.SkipTrigger]:
        raise NotImplementedError("profile.skip_triggers: M3")

    def avoided_tracks(self, weeks: int = 8) -> list[schemas.AvoidedTrack]:
        raise NotImplementedError("profile.avoided_tracks: M3")

    def accuracy_trends(self, weeks: int = 12) -> list[schemas.AccuracyTrendPoint]:
        raise NotImplementedError("profile.accuracy_trends: M3")

    def operating_manual(self) -> schemas.OperatingManual | None:
        raise NotImplementedError("profile.operating_manual: M3")

    def regenerate_manual(
        self, *, text_override: list[schemas.ManualSection] | None = None
    ) -> schemas.OperatingManual:
        """Rule-based by default; an accepted ProfilerAgent proposal (M4) lands here."""
        raise NotImplementedError("profile.regenerate_manual: M3")

    def overview(self, weeks: int = 8) -> schemas.ProfileOverview:
        raise NotImplementedError("profile.overview: M3")

    def rebuild(self) -> int:
        """Recompute materialised stats from source modules. Returns days rebuilt.
        Must never touch stat_snapshots / stat_snapshot_values (immutable history)."""
        raise NotImplementedError("profile.rebuild: M3")


def register_events(bus: EventBus) -> None:
    """Stats radar: `DayShutdown` → weekly auto-snapshot; `TutorSessionEnded` → tutor_session
    auto-snapshot (gated by pref `stats_snapshot_on_tutor_session`). Handlers live in events.py,
    open their own DB session and never raise. M3 analytics subscriptions come later."""
    from backend.modules.profile.events import register_events as _register_events

    _register_events(bus)


# --- helpers -------------------------------------------------------------------------------


def _snapshot_out(snap: StatSnapshot) -> schemas.SnapshotOut:
    return schemas.SnapshotOut(
        id=snap.id,
        taken_at=snap.taken_at,
        day_key=snap.day_key,
        label=snap.label,
        note=snap.note,
        trigger=snap.trigger,
        values=[schemas.SnapshotValueOut.model_validate(v) for v in snap.values],
        overall_progress=snap.overall_progress,
        tracks=[schemas.SnapshotTrackOut.model_validate(t) for t in snap.tracks],
    )


def _clean(text: str | None) -> str | None:
    text = (text or "").strip()
    return text or None


def _normalise_source(src: schemas.StatSourceIn) -> schemas.StatSourceIn:
    """Validate and canonicalise one source; fields that do not apply to its kind are dropped."""
    ref = _clean(src.ref)
    if src.kind == StatSourceKind.TUTOR_TRACK:
        if ref is None:
            raise ValueError("tutor_track needs a learning-track slug in `ref`")
        return src.model_copy(
            update={
                "ref": ref.lower(),
                "topic_prefix": _clean(src.topic_prefix),
                "exclude_prefix": _clean(src.exclude_prefix),
                "window_days": None,
                "value": None,
            }
        )
    if src.kind == StatSourceKind.SELF_RATING:
        return src.model_copy(
            update={
                "ref": None,
                "topic_prefix": None,
                "exclude_prefix": None,
                "window_days": None,
            }
        )
    if ref is None:
        raise ValueError(f"{src.kind.value} needs a track key in `ref`")
    return src.model_copy(
        update={
            "ref": ref,
            "topic_prefix": None,
            "exclude_prefix": None,
            "window_days": src.window_days if src.kind == StatSourceKind.TRACK_PRACTICE else None,
            "value": None,
        }
    )


def _build_sources(
    sources: list[schemas.StatSourceIn], old_self: list[StatAttributeSource]
) -> list[StatAttributeSource]:
    """ORM rows for `sources`; the n-th self_rating keeps the n-th old one's day if unchanged."""
    out: list[StatAttributeSource] = []
    self_index = 0
    for i, s in enumerate(sources):
        value_day: str | None = None
        if s.kind == StatSourceKind.SELF_RATING:
            prev = old_self[self_index] if self_index < len(old_self) else None
            self_index += 1
            if s.value is not None:
                same = prev is not None and prev.value == s.value and prev.value_day
                value_day = prev.value_day if same and prev else today_key()
        out.append(
            StatAttributeSource(
                kind=s.kind,
                ref=s.ref,
                topic_prefix=s.topic_prefix,
                exclude_prefix=s.exclude_prefix,
                window_days=s.window_days,
                weight=s.weight,
                fallback=s.fallback,
                value=s.value,
                value_day=value_day,
                sort_order=i,
            )
        )
    return out


class _Radar:
    """One radar computation: reads sibling services lazily and caches per kind/track."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self._topics: list[scoring.TopicStat] | None = None
        self._tracks: set[str] | None = None
        self._practice: dict[tuple[str, int], tuple[int, int]] = {}
        self._progress: dict[str, scoring.SourceResult] = {}

    def axes(self, attributes: list[StatAttribute]) -> list[schemas.SkillRadarAxis]:
        return [self._axis(a) for a in attributes]

    def _axis(self, attr: StatAttribute) -> schemas.SkillRadarAxis:
        results = [self._source(s) for s in attr.sources]
        combined = scoring.combine(
            [
                scoring.WeightedSource(weight=s.weight, fallback=s.fallback, result=r)
                for s, r in zip(attr.sources, results, strict=True)
            ]
        )
        details = [
            schemas.SourceScore(
                kind=s.kind,
                ref=s.ref,
                weight=s.weight,
                fallback=s.fallback,
                used=used,
                score=r.score,
                confidence=r.confidence,
                n=r.n,
                basis=r.basis,
            )
            for s, r, used in zip(attr.sources, results, combined.used, strict=True)
        ]
        return schemas.SkillRadarAxis(
            attribute_key=attr.key,
            name=attr.name,
            score=combined.score,
            confidence=combined.confidence,
            basis=combined.basis,
            sources=details,
        )

    def _source(self, src: StatAttributeSource) -> scoring.SourceResult:
        ref = src.ref or ""
        if src.kind == StatSourceKind.TUTOR_TRACK:
            return scoring.score_tutor_track(
                self._tutor_topics(), ref, src.topic_prefix, src.exclude_prefix
            )
        if src.kind == StatSourceKind.TRACK_PRACTICE:
            window = src.window_days or schemas.DEFAULT_PRACTICE_WINDOW_DAYS
            solved, attempts = self._practice_counts(ref, window)
            return scoring.score_track_practice(ref, solved, attempts, window)
        if src.kind == StatSourceKind.TRACK_PROGRESS:
            return self._track_progress(ref)
        return scoring.score_self_rating(src.value, src.value_day)

    def _tutor_topics(self) -> list[scoring.TopicStat]:
        if self._topics is None:
            self._topics = [
                scoring.TopicStat(
                    track=m.track,
                    topic=m.topic,
                    level=m.level,
                    last_seen=m.last_seen,
                    attempts=m.attempts,
                )
                for m in TutorService(self.session).mastery(include_archived=False)
            ]
        return self._topics

    def _practice_counts(self, ref: str, window: int) -> tuple[int, int]:
        kind = PRACTICE_KINDS.get(ref)
        if kind is None:
            return 0, 0
        cache_key = (ref, window)
        if cache_key not in self._practice:
            # Last `window` day keys including today, hence -(window - 1); aggregate, never capped.
            counts = PracticeService(self.session).outcome_counts(
                kind=kind, start=shift_day(today_key(), -(window - 1))
            )
            self._practice[cache_key] = (counts[QuestionOutcome.SOLVED], sum(counts.values()))
        return self._practice[cache_key]

    def _track_progress(self, ref: str) -> scoring.SourceResult:
        if ref not in self._progress:
            tracks = TracksService(self.session)
            if self._tracks is None:
                self._tracks = {t.key for t in tracks.list_tracks(include_inactive=True)}
            if ref not in self._tracks:
                self._progress[ref] = scoring.unknown_track(ref)
            else:
                items = tracks.list_items(ref)
                done = sum(1 for i in items if i.status.value == DONE_STATUS)
                pcts = [100 if i.status.value == DONE_STATUS else i.progress_pct for i in items]
                self._progress[ref] = scoring.score_track_progress(ref, pcts, done)
        return self._progress[ref]


def seed(session: Session, data: dict[str, Any]) -> int:
    """Insert the seed attributes only when `stat_attributes` is empty (never undoes edits)."""
    if session.scalar(select(func.count()).select_from(StatAttribute)):
        return 0
    now = now_utc()
    count = 0
    for i, raw in enumerate(data.get("attributes") or []):
        item = schemas.StatAttributeCreate.model_validate({**raw, "sort_order": i})
        row = StatAttribute(
            key=item.key,
            name=item.name,
            sort_order=i,
            active=item.active,
            created_at=now,
            updated_at=now,
        )
        row.sources = _build_sources([_normalise_source(s) for s in item.sources], [])
        session.add(row)
        count += 1
    session.commit()
    return count
