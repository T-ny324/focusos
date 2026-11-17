"""Pure allocation tests for draft.py: no DB, no fixtures. 2026-10-26 is a Monday (7 days left)."""

from __future__ import annotations

import itertools
from datetime import date, time
from typing import Any

import pytest

from backend.core.types import BlockKind, PresetKind
from backend.modules.planner.draft import (
    Deadline,
    DraftInput,
    DraftResult,
    ReviewGroup,
    TrackInfo,
    build_draft,
)
from backend.modules.planner.schemas import BlockIn

DAY = "2026-10-26"


def track(
    key: str,
    tier: int = 1,
    *,
    target: int = 360,
    done: int = 0,
    weight: float = 1.0,
    preset: PresetKind = PresetKind.POMODORO,
    name: str | None = None,
) -> TrackInfo:
    return TrackInfo(key, name or key.title(), tier, weight, target, preset, done)


def draft_result(tracks: list[TrackInfo], **overrides: Any) -> DraftResult:
    params: dict[str, Any] = {
        "day_key": DAY,
        "budget": 480,
        "window_start": time(9, 0),
        "window_end": time(23, 0),
        "tracks": tracks,
    }
    params.update(overrides)
    return build_draft(DraftInput(**params))


def draft(tracks: list[TrackInfo], **overrides: Any) -> list[BlockIn]:
    return draft_result(tracks, **overrides).blocks


def minutes(block: BlockIn) -> int:
    return (block.end_time.hour * 60 + block.end_time.minute) - (
        block.start_time.hour * 60 + block.start_time.minute
    )


def total(blocks: list[BlockIn]) -> int:
    return sum(minutes(b) for b in blocks)


def test_no_tracks_gives_an_empty_plan() -> None:
    assert (
        draft([], reviews=[ReviewGroup("probability", (1,))], mvd_questions={"leetcode": 1}) == []
    )


def test_bad_window_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="window_end"):
        draft([track("probability")], window_start=time(10), window_end=time(10))


def test_review_blocks_clamp_and_cover_the_mvd_track() -> None:
    tracks = [track("probability"), track("brainteasers"), track("leetcode")]
    blocks = draft(
        tracks,
        reviews=[
            ReviewGroup("probability", (1, 2, 3)),  # 12
            ReviewGroup("brainteaser", (4,)),  # 4 -> 10
            ReviewGroup("leetcode", tuple(range(10, 30))),  # 80 -> 45
        ],
        mvd_questions={"probability": 3, "leetcode": 1},
        budget=67,
    )
    reviews = [b for b in blocks if b.kind == BlockKind.REVIEW]
    assert [(b.track_key, minutes(b)) for b in reviews] == [
        ("probability", 12),
        ("brainteasers", 10),
        ("leetcode", 45),
    ]
    assert reviews[0].action == "Review 3 due probability questions"
    assert reviews[0].review_item_ids == [1, 2, 3] and reviews[0].preset == PresetKind.POMODORO
    # reviews count as the MVD for probability and leetcode: no extra focus blocks
    assert [b for b in blocks if b.kind == BlockKind.FOCUS] == []


def test_review_for_a_missing_track_is_skipped() -> None:
    assert draft([track("leetcode")], reviews=[ReviewGroup("probability", (1,))], budget=0) == []


def test_minimum_viable_day_blocks_use_the_preset_work_length() -> None:
    tracks = [
        track("probability"),
        track("leetcode", preset=PresetKind.DEEPWORK),
        track("brainteasers", preset=PresetKind.FREE),
    ]
    blocks = draft(
        tracks,
        mvd_questions={"probability": 3, "leetcode": 1, "brainteaser": 0},
        budget=75,
    )
    got = {b.track_key: (minutes(b), b.action) for b in blocks}
    assert got == {
        "probability": (25, "3 probability questions"),
        "leetcode": (50, "1 leetcode question"),
    }


def test_applications_block_with_nearest_deadlines() -> None:
    deadlines = [Deadline(f"Co{i}", "Quant", date(2026, 10, 27 + i)) for i in (4, 0, 2, 1, 3)]
    blocks = draft(
        [track("applications")],
        sent_today=0,
        applications_per_day=2,
        deadlines=deadlines,
        budget=45,
    )
    (apps,) = blocks
    assert apps.kind == BlockKind.ADMIN and minutes(apps) == 45
    assert apps.action == (
        "Send 2 applications · due: Co0 (2026-10-27), Co1 (2026-10-28), Co2 (2026-10-29)"
    )


def test_applications_skipped_when_quota_met_and_no_deadline_or_track() -> None:
    assert draft([track("applications")], sent_today=1, applications_per_day=1, budget=0) == []
    assert draft([track("fpga", 2)], sent_today=0, budget=0) == []
    far = [Deadline("Far", "Quant", date(2026, 12, 1))]
    assert draft([track("applications")], sent_today=1, deadlines=far, budget=0) == []


def test_tier3_protected_goes_to_the_largest_weekly_deficit() -> None:
    tracks = [
        track("cube", 3, target=90, done=10, preset=PresetKind.FREE, name="Cube"),
        track("chess", 3, target=60, done=0, preset=PresetKind.FREE, name="Chess"),
    ]
    blocks = draft(tracks, tier3_protected_minutes=20, budget=20)
    (block,) = blocks
    assert block.track_key == "cube" and minutes(block) == 20 and block.preset == PresetKind.FREE
    assert block.action == "Cube — protected brain-gym time"
    assert draft(tracks, tier3_protected_minutes=0, budget=0) == []


def test_highest_deficit_score_goes_first() -> None:
    tracks = [
        track("alpha", target=700, done=350),  # score 0.5
        track("beta", target=700, done=0),  # score 1.0
        track("gamma", 2, target=700, done=0),  # tier 2 -> 0.5 * 0.5 -> 0.25
    ]
    (block,) = draft(tracks, budget=25)
    assert block.track_key == "beta"
    assert block.action == "Beta: continue weekly target (0/700 min done)"


def test_tie_breaks_on_lower_tier_then_track_order() -> None:
    tracks = [
        track("t2", 2, target=100, weight=1.0),
        track("first", 1, target=100, weight=0.5),
        track("second", 1, target=100, weight=0.5),
    ]
    weights = {1: 1.0, 2: 0.5, 3: 1.0}
    (block,) = draft(tracks, budget=25, tier_weights=weights)
    assert block.track_key == "first"


def test_per_day_allowance_caps_a_track() -> None:
    # 105 min left over 7 days -> 15 min today, even with a huge budget
    (block,) = draft([track("alpha", target=105)], budget=480)
    assert minutes(block) == 15


def test_per_day_allowance_rises_late_in_the_week() -> None:
    # Sunday: all 90 remaining minutes are due today; 25-minute pomodoro blocks until exhausted
    blocks = draft([track("a", target=90)], day_key="2026-11-01", budget=480)
    assert [minutes(b) for b in blocks] == [25, 25, 25, 15]


def test_budget_exhaustion_stops_at_the_budget() -> None:
    tracks = [track("a", target=2100), track("b", target=2100)]
    blocks = draft(tracks, budget=70)
    assert total(blocks) == 70
    assert min(minutes(b) for b in blocks) >= 15
    assert draft(tracks, budget=14) == []


def test_fixed_blocks_use_the_budget_first() -> None:
    blocks = draft(
        [track("probability", target=2100)],
        mvd_questions={"probability": 3},
        budget=60,
    )
    assert [minutes(b) for b in blocks] == [25, 25]  # 25 fixed + 35 -> 25 then 10 < 15 stops
    assert blocks[0].action == "3 probability questions"
    assert (
        draft([track("leetcode")], mvd_questions={"leetcode": 1}, budget=25, top3=[])[0].action
        == "1 leetcode question"
    )


def test_pomodoros_are_separated_by_the_preset_break() -> None:
    blocks = draft([track("a", target=2100)], budget=75)
    assert [minutes(b) for b in blocks] == [25, 25, 25]
    assert [b.start_time for b in blocks] == [time(9, 0), time(9, 30), time(10, 0)]


def test_blocks_crossing_the_window_end_are_truncated_or_dropped() -> None:
    kwargs: dict[str, Any] = {"budget": 480, "window_start": time(9), "window_end": time(10, 5)}
    blocks = draft([track("a", target=2100)], **kwargs)
    # 09:00-09:25, 09:30-09:55, then 10:00 has only 5 minutes left -> dropped
    assert [(b.start_time, b.end_time) for b in blocks] == [
        (time(9, 0), time(9, 25)),
        (time(9, 30), time(9, 55)),
    ]
    blocks = draft(
        [track("a", target=2100)], budget=480, window_start=time(9), window_end=time(9, 40)
    )
    assert [minutes(b) for b in blocks] == [25]  # 15 minutes left after the break? 9:30 -> 10 left


def test_lunch_gap_after_13h() -> None:
    blocks = draft(
        [track("a", 1, target=4200, preset=PresetKind.DEEPWORK)],
        budget=480,
        window_start=time(11, 0),
        window_end=time(18, 0),
    )
    starts = [b.start_time for b in blocks]
    ends = [b.end_time for b in blocks]
    # 11:00-11:50, 12:00-12:50, 13:00-13:50 would start at the boundary >= 13:00: lunch first
    assert starts[:3] == [time(11, 0), time(12, 0), time(13, 45)]
    assert ends[2] == time(14, 35)


def test_no_lunch_when_window_does_not_span_13h() -> None:
    blocks = draft(
        [track("a", target=4200, preset=PresetKind.DEEPWORK)],
        window_start=time(13, 0),
        window_end=time(16, 0),
    )
    assert blocks[0].start_time == time(13, 0)


def test_order_review_tier1_admin_tier2_tier3() -> None:
    tracks = [
        track("probability"),
        track("applications"),
        track("fpga", 2, target=240, preset=PresetKind.DEEPWORK),
        track("cube", 3, target=90, preset=PresetKind.FREE, name="Cube"),
    ]
    blocks = draft(
        tracks,
        reviews=[ReviewGroup("probability", (1,))],
        tier3_protected_minutes=20,
        applications_per_day=1,
        budget=480,
    )
    kinds = [(b.kind, b.track_key) for b in blocks]
    assert kinds[0] == (BlockKind.REVIEW, "probability")
    assert kinds.index((BlockKind.ADMIN, "applications")) < min(
        i for i, (_, k) in enumerate(kinds) if k == "fpga"
    )
    assert kinds[-1][1] == "cube"
    assert all(b.est_minutes == minutes(b) for b in blocks)


def test_top3_matches_tracks_case_insensitively() -> None:
    tracks = [track("probability", name="Probability"), track("fpga", 2, name="FPGA", target=240)]
    blocks = draft(tracks, top3=["Finish FPGA UART TX", "PROBABILITY set 3 Q1-5"], budget=480)
    by_track = {b.track_key: b.action for b in blocks}
    first: dict[str, str] = {}
    for b in blocks:
        first.setdefault(b.track_key or "", b.action)
    assert first["fpga"] == "Finish FPGA UART TX"
    assert first["probability"] == "PROBABILITY set 3 Q1-5"
    assert by_track  # every track present


def test_top3_only_rewrites_the_first_block_of_a_track() -> None:
    blocks = draft([track("probability", target=2100)], top3=["probability set 3"], budget=75)
    assert blocks[0].action == "probability set 3"
    assert blocks[1].action.startswith("Probability: continue weekly target")


def test_top3_matched_track_without_allocation_gets_a_block_if_budget_allows() -> None:
    tracks = [
        track("alpha", target=105),
        track("fpga", 2, name="FPGA", target=0, preset=PresetKind.DEEPWORK),
    ]
    blocks = draft(tracks, top3=["fpga: wire up the clock"], budget=480)
    fpga = [b for b in blocks if b.track_key == "fpga"]
    assert len(fpga) == 1 and minutes(fpga[0]) == 50 and fpga[0].action == "fpga: wire up the clock"
    tight = draft(tracks, top3=["fpga: wire up the clock"], budget=15)
    assert [b.track_key for b in tight] == ["alpha"]  # no budget left for a new block


def test_unmatched_top3_is_never_pinned_to_a_track() -> None:
    tracks = [track("alpha", target=2100), track("beta", target=2100, done=1000)]
    result = draft_result(tracks, top3=["call the bank", "buy milk", "walk"], budget=75)
    assert result.unplaced_top3 == ["call the bank", "buy milk", "walk"]
    assert all(b.action.startswith("Alpha: continue") for b in result.blocks)


def test_two_entries_for_one_track_take_its_first_and_second_blocks() -> None:
    result = draft_result(
        [track("probability", target=2100)],
        top3=["probability set 3", "probability set 4"],
        budget=75,
    )
    assert [b.action for b in result.blocks[:2]] == ["probability set 3", "probability set 4"]
    assert result.blocks[2].action.startswith("Probability: continue")
    assert result.unplaced_top3 == []


def test_second_entry_creates_a_block_when_budget_remains_else_is_reported() -> None:
    tracks = [
        track("alpha", target=105),
        track("fpga", 2, name="FPGA", target=0),
    ]
    roomy = draft_result(tracks, top3=["fpga one", "fpga two"], budget=480)
    assert [b.action for b in roomy.blocks if b.track_key == "fpga"] == ["fpga one", "fpga two"]
    assert roomy.unplaced_top3 == []
    tight = draft_result(tracks, top3=["fpga one", "fpga two"], budget=40)
    assert tight.unplaced_top3 == ["fpga two"]  # 15 minutes left after alpha, one new block max
    assert [b.action for b in tight.blocks if b.track_key == "fpga"] == ["fpga one"]


def test_entry_naming_the_track_is_the_action_verbatim() -> None:
    result = draft_result(
        [track("fpga", name="FPGA", target=360)], top3=["finish fpga UART"], budget=25
    )
    assert [b.action for b in result.blocks] == ["finish fpga UART"]


def test_zero_budget_drops_every_fixed_block() -> None:
    result = draft_result(
        [track("probability"), track("applications"), track("cube", 3)],
        reviews=[ReviewGroup("probability", (1, 2, 3))],
        mvd_questions={"leetcode": 1},
        tier3_protected_minutes=20,
        budget=0,
    )
    assert result.blocks == []
    assert result.dropped_minutes == 12 + 45 + 20


def test_fixed_blocks_are_dropped_in_priority_order_when_they_do_not_fit() -> None:
    tracks = [track("probability"), track("leetcode"), track("applications")]
    result = draft_result(
        tracks,
        reviews=[ReviewGroup("probability", (1, 2, 3))],  # 12
        mvd_questions={"leetcode": 1},  # 25
        budget=40,  # review + MVD fit (37); applications (45) dropped
    )
    assert [b.track_key for b in result.blocks] == ["probability", "leetcode"]
    assert result.dropped_minutes == 45


def test_window_dropped_fixed_minutes_are_counted() -> None:
    result = draft_result(
        [track("applications", target=0)],
        budget=480,
        window_start=time(9, 0),
        window_end=time(9, 30),  # 45-minute admin block is shortened to 30
    )
    assert minutes(result.blocks[0]) == 30
    assert result.dropped_minutes == 15


def test_sent_applications_do_not_force_the_admin_block() -> None:
    # The service passes only unsent deadlines; with the quota met there is no admin block.
    result = draft_result(
        [track("applications")], sent_today=1, applications_per_day=1, deadlines=[], budget=480
    )
    assert all(b.kind != BlockKind.ADMIN for b in result.blocks)


def test_best_hours_move_tier1_blocks_when_confident() -> None:
    tracks = [track("a", target=2100)]
    blocks = draft(tracks, budget=25, best_hours=[15, 10], best_hours_confidence=0.6)
    assert blocks[0].start_time == time(15, 0)
    blocks = draft(tracks, budget=25, best_hours=[15, 10], best_hours_confidence=0.0)
    assert blocks[0].start_time == time(9, 0)
    # a best hour outside the window is ignored
    blocks = draft(tracks, budget=25, best_hours=[3, 10], best_hours_confidence=0.6)
    assert blocks[0].start_time == time(10, 0)


def test_best_hours_keep_blocks_clear_of_lunch_and_each_other() -> None:
    tracks = [track("a", target=2100), track("fpga", 2, target=240, preset=PresetKind.DEEPWORK)]
    blocks = draft(tracks, budget=240, best_hours=[13, 14], best_hours_confidence=0.9)
    spans = sorted((b.start_time, b.end_time) for b in blocks)
    assert all(a_end <= b_start for (_, a_end), (b_start, _) in itertools.pairwise(spans))
    assert all(not (s < time(13, 45) and e > time(13, 0)) for s, e in spans)
