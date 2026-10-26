"""Profile service — public interface. M3, except `best_hours` (wake-time default since M0).

Consumes events to materialise daily/hourly stats; `rebuild()` recomputes everything from the other
modules' services so a bug here can never lose data.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.clock import DayKey
from backend.core.events import EventBus
from backend.core.prefs import PrefsService
from backend.modules.profile import schemas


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

    def skill_radar(self) -> list[schemas.SkillRadarAxis]:
        raise NotImplementedError("profile.skill_radar: M3")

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
        """Recompute materialised stats from source modules. Returns days rebuilt."""
        raise NotImplementedError("profile.rebuild: M3")


def register_events(bus: EventBus) -> None:
    """M3: subscribe to SessionCompleted, QuestionLogged, Habit*, Block*, DayShutdown."""
    return None
