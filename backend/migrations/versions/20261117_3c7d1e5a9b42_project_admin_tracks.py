"""project and admin tracks

Chat-written day plans derived every work block's track from `area`, so a `project` block with
area Code was filed under `leetcode` and `admin` blocks ("Buffer", "Log & wrap") under
`applications`, inflating those tracks' time. The rule is now kind first: project → `projects`
(a catch-all track the seed loader adds on startup), admin → no track. This re-files the blocks
the old rule mis-filed. Only chat-sourced plans are touched: draft and manual plans chose their
tracks explicitly (the draft generator's applications admin block is meant to be there).

Revision ID: 3c7d1e5a9b42
Revises: f9a28c4b6a93
Create Date: 2026-11-17 14:05:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op


revision: str = "3c7d1e5a9b42"
down_revision: str | None = "f9a28c4b6a93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHAT_PLANS = "SELECT id FROM plans WHERE source = 'chat'"
AREA_DERIVED = "('leetcode', 'probability', 'brainteasers', 'ml_pipelines')"


def upgrade() -> None:
    op.execute(
        "UPDATE plan_blocks SET track_key = 'projects' "
        f"WHERE kind = 'project' AND track_key IN {AREA_DERIVED} AND plan_id IN ({CHAT_PLANS})"
    )
    op.execute(
        "UPDATE plan_blocks SET track_key = NULL "
        f"WHERE kind = 'admin' AND track_key = 'applications' AND plan_id IN ({CHAT_PLANS})"
    )


def downgrade() -> None:
    # Back to the area rule: project blocks by their area, admin blocks on applications.
    op.execute(
        "UPDATE plan_blocks SET track_key = CASE area "
        "WHEN 'Code' THEN 'leetcode' WHEN 'Prob' THEN 'probability' "
        "WHEN 'Stats' THEN 'probability' WHEN 'Fin' THEN 'brainteasers' ELSE track_key END "
        f"WHERE kind = 'project' AND track_key = 'projects' AND plan_id IN ({CHAT_PLANS})"
    )
    op.execute(
        "UPDATE plan_blocks SET track_key = 'applications' "
        f"WHERE kind = 'admin' AND track_key IS NULL AND plan_id IN ({CHAT_PLANS})"
    )
