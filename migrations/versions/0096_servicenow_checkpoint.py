"""Save bounded incremental scans independently from the live reader proof."""

from alembic import op

revision = "0096"
down_revision = "0095"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE sn_connections ADD COLUMN checkpoint jsonb;
    UPDATE sn_connections SET importing=false, searching=false,
        read_checked=NULL, return_checked=NULL, sync_lease=NULL, poll_lease=NULL,
        cursor_id='', cycle=gen_random_uuid(), revision=revision+1;
    """)


def downgrade() -> None:
    # Old releases cannot understand restricted publication policies. Never
    # downgrade them into ordinary Knowledge selection.
    op.execute("""
    LOCK TABLE sn_connections IN ACCESS EXCLUSIVE MODE;
    DO $$ BEGIN
      IF EXISTS(SELECT FROM sn_connections WHERE importing OR searching
                 OR coalesce(policy->>'publication','knowledge') <> 'knowledge'
                 OR coalesce(policy->>'descendants','false') <> 'false') THEN
        RAISE EXCEPTION 'Disable connections and remove restricted policies before downgrading';
      END IF;
    END $$;
    UPDATE sn_connections SET
        policy=policy-ARRAY['publication','descendants','advanced_answers','incremental','events']::text[],
        read_checked=NULL, return_checked=NULL, sync_lease=NULL, poll_lease=NULL,
        cursor_id='', cycle=gen_random_uuid(), revision=revision+1;
    ALTER TABLE sn_connections DROP COLUMN checkpoint;
    """)
