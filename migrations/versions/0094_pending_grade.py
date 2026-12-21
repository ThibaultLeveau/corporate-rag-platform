"""Keep a private answer across evaluation grading retries."""

from alembic import op

revision = "0094"
down_revision = "0093"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE evaluation_jobs ADD COLUMN pending_grade jsonb
      CONSTRAINT evaluation_pending_grade_object
      CHECK (pending_grade IS NULL OR jsonb_typeof(pending_grade) = 'object');
    """)


def downgrade() -> None:
    op.execute("""
    LOCK TABLE evaluation_jobs IN ACCESS EXCLUSIVE MODE;
    DO $$ BEGIN
      IF EXISTS (SELECT FROM evaluation_jobs WHERE pending_grade IS NOT NULL) THEN
        RAISE EXCEPTION 'Finish or stop pending grading before downgrading evaluations';
      END IF;
    END $$;
    ALTER TABLE evaluation_jobs DROP COLUMN pending_grade;
    """)
