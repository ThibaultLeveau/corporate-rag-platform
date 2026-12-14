"""Keep a scoped receipt when a confirmed archive no longer exists."""

from alembic import op

revision = "0086"
down_revision = "0085"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE archive_actions(
      org_id uuid,user_id uuid,operation text CHECK(operation IN ('archive','purge')),request_id uuid,
      fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
      audiences jsonb NOT NULL CHECK(jsonb_typeof(audiences)='array' AND jsonb_array_length(audiences) BETWEEN 1 AND 50),
      PRIMARY KEY(org_id,user_id,operation,request_id),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE
    );
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM archive_actions) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping archive actions';
      END IF;
    END $$;
    DROP TABLE archive_actions;
    """)
