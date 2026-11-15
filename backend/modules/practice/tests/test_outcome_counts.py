from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from backend.core.clock import day_key_for
from backend.core.types import QuestionKind, QuestionOutcome
from backend.modules.practice.schemas import QuestionCreate
from backend.modules.practice.service import PracticeService

T0 = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


def test_outcome_counts_by_kind_and_range(db: Session) -> None:
    svc = PracticeService(db)
    rows = [
        (QuestionKind.LEETCODE, QuestionOutcome.SOLVED, 0),
        (QuestionKind.LEETCODE, QuestionOutcome.HINT, 1),
        (QuestionKind.LEETCODE, QuestionOutcome.SOLVED, 5),
        (QuestionKind.PROBABILITY, QuestionOutcome.FAILED, 0),
    ]
    for kind, outcome, days_ago in rows:
        svc.log_question(
            QuestionCreate(
                kind=kind, source="t", outcome=outcome, logged_at=T0 - timedelta(days=days_ago)
            )
        )
    every = svc.outcome_counts()
    assert every == {QuestionOutcome.SOLVED: 2, QuestionOutcome.HINT: 1, QuestionOutcome.FAILED: 1}
    lc = svc.outcome_counts(kind=QuestionKind.LEETCODE)
    assert lc[QuestionOutcome.SOLVED] == 2 and lc[QuestionOutcome.FAILED] == 0
    recent = svc.outcome_counts(
        kind=QuestionKind.LEETCODE, start=day_key_for(T0 - timedelta(days=1)), end=day_key_for(T0)
    )
    assert sum(recent.values()) == 2 and recent[QuestionOutcome.HINT] == 1
    assert sum(svc.outcome_counts(kind=QuestionKind.BRAINTEASER).values()) == 0
