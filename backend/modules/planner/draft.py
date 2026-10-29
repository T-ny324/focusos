"""Rule-based day-plan allocation (M2). Pure: no DB, no clock, no other modules' services.

`build_draft(DraftInput) -> list[BlockIn]`. The service gathers the inputs and saves the result.
See the README section "Draft generation (M2)" for the rules this implements.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, time

from backend.core.clock import parse_day_key
from backend.core.types import BlockKind, PresetKind
from backend.modules.planner.schemas import BlockIn

MIN_BLOCK = 15
REVIEW_MIN, REVIEW_MAX, REVIEW_PER_ITEM = 10, 45, 4
APPLICATIONS_MINUTES = 45
DEADLINE_HORIZON_DAYS = 7
MAX_DEADLINES_SHOWN = 3
LUNCH_AT = 13 * 60
LUNCH_MINUTES = 45
FREE_WORK, FREE_BREAK = 30, 5
ACTION_MAX = 300

KIND_TRACK = {"probability": "probability", "brainteaser": "brainteasers", "leetcode": "leetcode"}

# Scheduling groups, in placement order.
G_REVIEW, G_TIER1, G_ADMIN, G_TIER2, G_TIER3 = 0, 1, 2, 3, 4


@dataclass(frozen=True)
class TrackInfo:
    key: str
    name: str
    tier: int
    weight: float
    weekly_target: int
    preset: PresetKind
    done_minutes: int  # focus minutes this ISO week so far


@dataclass(frozen=True)
class ReviewGroup:
    kind: str  # question kind value: probability / brainteaser / leetcode
    item_ids: tuple[int, ...]


@dataclass(frozen=True)
class Deadline:
    company: str
    role: str
    deadline: date


@dataclass(frozen=True)
class PresetLength:
    work: int
    rest: int


DEFAULT_PRESETS: dict[PresetKind, PresetLength] = {
    PresetKind.POMODORO: PresetLength(25, 5),
    PresetKind.DEEPWORK: PresetLength(50, 10),
    PresetKind.FREE: PresetLength(FREE_WORK, FREE_BREAK),
}


@dataclass
class DraftInput:
    day_key: str
    budget: int
    window_start: time
    window_end: time
    tracks: list[TrackInfo]  # active tracks in display order
    presets: dict[PresetKind, PresetLength] = field(default_factory=lambda: dict(DEFAULT_PRESETS))
    reviews: list[ReviewGroup] = field(default_factory=list)
    mvd_questions: dict[str, int] = field(default_factory=dict)
    sent_today: int = 0
    applications_per_day: int = 1
    deadlines: list[Deadline] = field(default_factory=list)
    tier_weights: dict[int, float] = field(default_factory=lambda: {1: 1.0, 2: 0.5, 3: 0.2})
    tier3_protected_minutes: int = 0
    top3: list[str] = field(default_factory=list)
    best_hours: list[int] = field(default_factory=list)
    best_hours_confidence: float = 0.0


@dataclass
class DraftResult:
    blocks: list[BlockIn]
    unplaced_top3: list[str]  # top3 entries that got no block, verbatim and in order
    dropped_minutes: int  # fixed-block minutes that did not fit the budget or the window


@dataclass
class _Item:
    track_key: str
    minutes: int
    action: str
    kind: BlockKind
    preset: PresetKind | None
    group: int
    review_item_ids: list[int] = field(default_factory=list)
    allocated: bool = False  # produced by the deficit loop (top3 may rewrite its action)
    tier: int = 0
    custom_action: bool = False
    fixed: bool = False


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _clip(text: str) -> str:
    return text if len(text) <= ACTION_MAX else text[: ACTION_MAX - 1] + "…"


def _group_for_tier(tier: int) -> int:
    return {1: G_TIER1, 2: G_TIER2}.get(tier, G_TIER3)


def _rest(inp: DraftInput, preset: PresetKind | None, track: TrackInfo | None) -> int:
    kind = preset or (track.preset if track else PresetKind.FREE)
    return inp.presets.get(kind, DEFAULT_PRESETS[kind]).rest


def _work(inp: DraftInput, kind: PresetKind) -> int:
    return inp.presets.get(kind, DEFAULT_PRESETS[kind]).work


def _minutes_to_time(minutes: int) -> time:
    return time(minutes // 60, minutes % 60)


def _to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


# --- step 3: fixed blocks ------------------------------------------------------------


def _fixed_items(inp: DraftInput, by_key: dict[str, TrackInfo]) -> list[_Item]:
    items: list[_Item] = []
    reviewed: set[str] = set()
    for group in inp.reviews:
        track_key = KIND_TRACK.get(group.kind)
        if track_key is None or track_key not in by_key or not group.item_ids:
            continue
        count = len(group.item_ids)
        items.append(
            _Item(
                track_key=track_key,
                minutes=max(REVIEW_MIN, min(REVIEW_MAX, REVIEW_PER_ITEM * count)),
                action="Review " + _plural(count, f"due {group.kind} question"),
                kind=BlockKind.REVIEW,
                preset=PresetKind.POMODORO,
                group=G_REVIEW,
                fixed=True,
                review_item_ids=list(group.item_ids),
            )
        )
        reviewed.add(track_key)

    for kind, target in inp.mvd_questions.items():
        track_key = KIND_TRACK.get(kind)
        if target <= 0 or track_key is None or track_key not in by_key or track_key in reviewed:
            continue
        track = by_key[track_key]
        items.append(
            _Item(
                track_key=track_key,
                minutes=_work(inp, track.preset),
                action=_plural(target, f"{kind} question"),
                kind=BlockKind.FOCUS,
                preset=track.preset,
                group=_group_for_tier(track.tier),
                tier=track.tier,
                custom_action=True,
                fixed=True,
            )
        )

    if "applications" in by_key:
        near = sorted(
            (d for d in inp.deadlines if _days_between(inp.day_key, d.deadline) <= 7),
            key=lambda d: d.deadline,
        )
        if inp.sent_today < inp.applications_per_day or near:
            count = max(1, inp.applications_per_day - inp.sent_today)
            action = f"Send {_plural(count, 'application')}"
            if near:
                due = ", ".join(
                    f"{d.company} ({d.deadline.isoformat()})" for d in near[:MAX_DEADLINES_SHOWN]
                )
                action += f" · due: {due}"
            items.append(
                _Item(
                    track_key="applications",
                    minutes=APPLICATIONS_MINUTES,
                    action=_clip(action),
                    kind=BlockKind.ADMIN,
                    preset=None,
                    group=G_ADMIN,
                    tier=by_key["applications"].tier,
                    custom_action=True,
                    fixed=True,
                )
            )

    tier3 = [t for t in by_key.values() if t.tier == 3]
    if inp.tier3_protected_minutes > 0 and tier3:
        order = {t.key: i for i, t in enumerate(inp.tracks)}
        pick = max(tier3, key=lambda t: (_deficit(t), -order[t.key]))
        items.append(
            _Item(
                track_key=pick.key,
                minutes=inp.tier3_protected_minutes,
                action=_clip(f"{pick.name} — protected brain-gym time"),
                kind=BlockKind.FOCUS,
                preset=PresetKind.FREE,
                group=G_TIER3,
                tier=3,
                custom_action=True,
                fixed=True,
            )
        )
    return items


def _days_between(day_key: str, other: date) -> int:
    return (other - parse_day_key(day_key)).days


def _deficit(track: TrackInfo) -> int:
    return max(0, track.weekly_target - track.done_minutes)


# --- step 4: deficit allocation ------------------------------------------------------


def _allocate(inp: DraftInput, fixed: list[_Item], remaining: int) -> list[_Item]:
    given: dict[str, int] = {}
    for item in fixed:
        given[item.track_key] = given.get(item.track_key, 0) + item.minutes
    days_left = 7 - parse_day_key(inp.day_key).weekday()
    left: dict[str, int] = {}
    allowance: dict[str, int] = {}
    for t in inp.tracks:
        left[t.key] = max(0, t.weekly_target - t.done_minutes - given.get(t.key, 0))
        allowance[t.key] = math.ceil(left[t.key] / days_left)
    order = {t.key: i for i, t in enumerate(inp.tracks)}

    def score(t: TrackInfo) -> float:
        if t.weekly_target <= 0:
            return 0.0
        return inp.tier_weights.get(t.tier, 0.0) * t.weight * (left[t.key] / t.weekly_target)

    out: list[_Item] = []
    while remaining >= MIN_BLOCK:
        cands = [t for t in inp.tracks if allowance[t.key] > 0 and score(t) > 0]
        if not cands:
            break
        best = min(cands, key=lambda t: (-score(t), t.tier, order[t.key]))
        minutes = min(_work(inp, best.preset), allowance[best.key], remaining)
        if minutes < MIN_BLOCK:
            allowance[best.key] = 0
            continue
        out.append(
            _Item(
                track_key=best.key,
                minutes=minutes,
                action=f"{best.name}: continue weekly target "
                f"({best.done_minutes}/{best.weekly_target} min done)",
                kind=BlockKind.FOCUS,
                preset=best.preset,
                group=_group_for_tier(best.tier),
                allocated=True,
                tier=best.tier,
            )
        )
        allowance[best.key] -= minutes
        left[best.key] -= minutes
        remaining -= minutes
    return out


# --- step 5: top3 --------------------------------------------------------------------


def _match_track(entry: str, tracks: list[TrackInfo]) -> TrackInfo | None:
    """Case-insensitive: a track whose key or name appears in the entry. Longest match wins."""
    text = entry.lower()
    best: tuple[int, int, TrackInfo] | None = None
    for index, t in enumerate(tracks):
        length = max(
            (len(c) for c in (t.key.lower(), t.name.lower()) if c and c in text), default=0
        )
        if length and (best is None or (length, -index) > (best[0], -best[1])):
            best = (length, index, t)
    return best[2] if best else None


def _apply_top3(
    inp: DraftInput, allocated: list[_Item], remaining: int
) -> tuple[list[_Item], list[tuple[str, _Item | None]]]:
    """Returns (extra items created for matched entries, [(entry, item or None)] in input order).

    A matched entry becomes the action verbatim of the track's next unused allocated block (first
    entry -> first block, second -> second); if the track has none left a preset-length block is
    created when >= MIN_BLOCK budget minutes remain. Everything else is unplaced (None)."""
    extra: list[_Item] = []
    result: list[tuple[str, _Item | None]] = []
    for raw in inp.top3:
        entry = raw.strip()
        if not entry:
            continue
        track = _match_track(entry, inp.tracks)
        if track is None:
            result.append((entry, None))
            continue
        target = next(
            (
                i
                for i in allocated + extra
                if i.track_key == track.key and i.allocated and not i.custom_action
            ),
            None,
        )
        if target is None:
            minutes = min(_work(inp, track.preset), remaining)
            if minutes < MIN_BLOCK:
                result.append((entry, None))
                continue
            remaining -= minutes
            target = _Item(
                track_key=track.key,
                minutes=minutes,
                action="",
                kind=BlockKind.FOCUS,
                preset=track.preset,
                group=_group_for_tier(track.tier),
                allocated=True,
                tier=track.tier,
            )
            extra.append(target)
        # The match means the entry already names the track, so it is the action verbatim.
        target.action = _clip(entry)
        target.custom_action = True
        result.append((entry, target))
    return extra, result


# --- step 6: scheduling --------------------------------------------------------------


def _schedule(
    inp: DraftInput, items: list[_Item], by_key: dict[str, TrackInfo]
) -> tuple[list[BlockIn], dict[int, int]]:
    """Returns the blocks and {id(item): minutes placed}."""
    ws, we = _to_minutes(inp.window_start), _to_minutes(inp.window_end)
    ordered = sorted(items, key=lambda i: i.group)  # stable
    lunch = ws < LUNCH_AT < we
    placed: list[tuple[int, int, _Item]] = []

    def rest_of(item: _Item) -> int:
        return _rest(inp, item.preset, by_key.get(item.track_key))

    if inp.best_hours_confidence > 0 and inp.best_hours:
        occupied: list[tuple[int, int]] = [(LUNCH_AT, LUNCH_AT + LUNCH_MINUTES)] if lunch else []

        def fits(start: int, item: _Item) -> int | None:
            minutes = min(item.minutes, we - start)
            if minutes < min(item.minutes, MIN_BLOCK):
                return None
            end = start + minutes
            if start < ws:
                return None
            if any(start < o_end and end + rest_of(item) > o_start for o_start, o_end in occupied):
                return None
            return minutes

        def put(start: int, minutes: int, item: _Item) -> None:
            placed.append((start, start + minutes, item))
            occupied.append((start, start + minutes + rest_of(item)))

        def earliest(item: _Item) -> bool:
            starts = sorted({ws, *(o_end for _, o_end in occupied)})
            for start in starts:
                minutes = fits(start, item)
                if minutes is not None:
                    put(start, minutes, item)
                    return True
            return False

        for item in ordered:
            if item.group != G_TIER1 or item.kind != BlockKind.FOCUS:
                continue
            done = False
            for hour in inp.best_hours:
                hour_start, hour_end = hour * 60, hour * 60 + 60
                if hour_end <= ws or hour_start >= we:
                    continue
                starts = sorted(
                    {max(hour_start, ws), *(o_end for _, o_end in occupied if hour_start <= o_end)}
                )
                for start in starts:
                    if start >= hour_end:
                        continue
                    minutes = fits(start, item)
                    if minutes is not None:
                        put(start, minutes, item)
                        done = True
                        break
                if done:
                    break
            if not done:
                earliest(item)
        for item in ordered:
            if not (item.group == G_TIER1 and item.kind == BlockKind.FOCUS):
                earliest(item)
    else:
        cursor = ws
        lunch_done = not lunch
        previous: _Item | None = None
        for item in ordered:
            if previous is not None:
                cursor += rest_of(previous)
            if not lunch_done and cursor >= LUNCH_AT:
                cursor += LUNCH_MINUTES
                lunch_done = True
            minutes = min(item.minutes, we - cursor)
            if minutes < min(item.minutes, MIN_BLOCK):
                continue
            placed.append((cursor, cursor + minutes, item))
            cursor += minutes
            previous = item

    placed.sort(key=lambda p: p[0])
    minutes_placed = {id(item): end - start for start, end, item in placed}
    blocks = [
        BlockIn(
            start_time=_minutes_to_time(start),
            end_time=_minutes_to_time(end),
            track_key=item.track_key,
            action=item.action,
            kind=item.kind,
            preset=item.preset,
            review_item_ids=item.review_item_ids,
            est_minutes=end - start,
        )
        for start, end, item in placed
    ]
    return blocks, minutes_placed


# --- entry point ---------------------------------------------------------------------


def build_draft(inp: DraftInput) -> DraftResult:
    ws, we = _to_minutes(inp.window_start), _to_minutes(inp.window_end)
    if we <= ws:
        raise ValueError("window_end must be after window_start")
    by_key = {t.key: t for t in inp.tracks}
    # Fixed blocks are charged against the budget in priority order and dropped if they don't fit.
    remaining = max(0, inp.budget)
    fixed: list[_Item] = []
    dropped = 0
    for item in _fixed_items(inp, by_key):
        if item.minutes <= remaining:
            fixed.append(item)
            remaining -= item.minutes
        else:
            dropped += item.minutes
    allocated = _allocate(inp, fixed, remaining)
    remaining = max(0, remaining - sum(i.minutes for i in allocated))
    extra, top3 = _apply_top3(inp, allocated, remaining)
    blocks, minutes_placed = _schedule(inp, fixed + allocated + extra, by_key)
    dropped += sum(i.minutes - minutes_placed.get(id(i), 0) for i in fixed)
    unplaced = [e for e, item in top3 if item is None or id(item) not in minutes_placed]
    return DraftResult(blocks, unplaced, dropped)
