"""Students on an old goal start onboarding again (docs/roadmap/domain-roadmaps.md).

The old goals (sde_entry_level, sde_backend, chemical_core_graduate_trainee), their topics and the question bank
were replaced by four domains with tracks. A goal id without ':' is an old one: the engine no longer knows it,
its modules or its questions. For those students only:
- their roadmaps, previews, engine events (started, finished, claim, score, interest), answers, weekly checks,
  timed sets and Today's saved state are deleted;
- their goal, other goals, added tests, skill ratings and the onboarding check are cleared, and they are sent
  back to the goal screen of onboarding. Their week, preferences, consents, college record, course self-study
  blocks, chat and memory are kept.

Removes data: the downgrade can't bring it back.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0030"
down_revision: str | Sequence[str] | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "SELECT user_id FROM learner_settings WHERE goal_variant_id IS NOT NULL AND position(':' in goal_variant_id) = 0"


def upgrade() -> None:
    op.execute(f"CREATE TEMP TABLE old_goal_users ON COMMIT DROP AS {OLD}")
    for table in ("proposals", "plans", "attempts", "weekly_checks", "assessment_sets", "dashboard_state"):
        op.execute(f"DELETE FROM {table} WHERE user_id IN (SELECT user_id FROM old_goal_users)")
    op.execute(
        "DELETE FROM learner_events WHERE type IN ('score', 'started', 'finished', 'claim', 'interest') "
        "AND user_id IN (SELECT user_id FROM old_goal_users)"
    )
    op.execute(
        """
        UPDATE learner_settings SET
            goal_variant_id = NULL,
            goals = '[]',
            extra_tasks = '[]',
            self_rating = '{}',
            skill_confidence = '{}',
            onboarding_draft = (COALESCE(onboarding_draft, '{}') - 'diagnostic') || '{"screen": "goals"}',
            updated_at = now()
        WHERE user_id IN (SELECT user_id FROM old_goal_users)
        """
    )
    op.execute("UPDATE users SET onboarded_at = NULL WHERE id IN (SELECT user_id FROM old_goal_users)")


def downgrade() -> None:
    pass  # the deleted roadmaps and answers can't be brought back; restore a database backup instead
