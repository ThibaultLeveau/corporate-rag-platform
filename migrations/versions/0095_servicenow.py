"""Private, tenant-bound ServiceNow connections, proofs and leased work."""

from alembic import op

revision = "0095"
down_revision = "0094"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE sn_connections (
        org_id uuid REFERENCES organizations NOT NULL, id uuid NOT NULL UNIQUE,
        owner_id uuid NOT NULL, name text NOT NULL, origin text NOT NULL,
        environment text NOT NULL CHECK(environment IN ('dev','test','production')),
        revision integer NOT NULL DEFAULT 1, generation integer NOT NULL DEFAULT 1,
        policy jsonb NOT NULL, credentials bytea, configured text[] NOT NULL DEFAULT '{}',
        importing boolean NOT NULL DEFAULT false, searching boolean NOT NULL DEFAULT false,
        suspended boolean NOT NULL DEFAULT false,
        read_checked timestamptz, return_checked timestamptz,
        next_sync timestamptz, last_sync timestamptz, last_poll timestamptz,
        next_poll timestamptz, cursor_id text NOT NULL DEFAULT '', cycle uuid DEFAULT gen_random_uuid(),
        sync_error text, poll_error text, failures integer NOT NULL DEFAULT 0,
        sync_lease uuid, poll_lease uuid, idle integer NOT NULL DEFAULT 0,
        PRIMARY KEY(org_id,id), UNIQUE(org_id,name), UNIQUE(org_id,origin),
        FOREIGN KEY(org_id,owner_id) REFERENCES memberships
    );
    CREATE INDEX sn_sync ON sn_connections(next_sync) WHERE importing AND NOT suspended;
    CREATE INDEX sn_poll ON sn_connections(next_poll) WHERE searching;
    CREATE TABLE sn_links (
        org_id uuid, connection_id uuid, user_id uuid, subject text NOT NULL,
        token bytea NOT NULL, expires timestamptz NOT NULL,
        PRIMARY KEY(org_id,connection_id,user_id), UNIQUE(org_id,connection_id,subject),
        FOREIGN KEY(org_id,connection_id) REFERENCES sn_connections ON DELETE CASCADE,
        FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE
    );
    CREATE TABLE sn_states (
        state text PRIMARY KEY, org_id uuid NOT NULL, connection_id uuid NOT NULL, user_id uuid NOT NULL,
        session_hash text NOT NULL, verifier bytea NOT NULL, expires timestamptz NOT NULL,
        FOREIGN KEY(org_id,connection_id) REFERENCES sn_connections ON DELETE CASCADE,
        FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE
    );
    CREATE TABLE sn_receipts (
        org_id uuid, connection_id uuid, request_id text, user_id uuid NOT NULL,
        subject text NOT NULL, binding text NOT NULL, revision integer NOT NULL,
        token uuid NOT NULL DEFAULT gen_random_uuid(), expires timestamptz NOT NULL,
        evidence jsonb, consumed boolean NOT NULL DEFAULT false,
        PRIMARY KEY(org_id,connection_id,request_id),
        FOREIGN KEY(org_id,connection_id,user_id) REFERENCES sn_links ON DELETE CASCADE
    );
    CREATE INDEX sn_expiry ON sn_receipts(expires);
    CREATE TABLE sn_activity (
        org_id uuid NOT NULL, connection_id uuid NOT NULL, id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        created timestamptz NOT NULL DEFAULT clock_timestamp(), action text NOT NULL, outcome text NOT NULL,
        amount integer NOT NULL DEFAULT 0, milliseconds integer NOT NULL DEFAULT 0,
        FOREIGN KEY(org_id,connection_id) REFERENCES sn_connections ON DELETE CASCADE
    );
    CREATE INDEX sn_recent ON sn_activity(org_id,connection_id,created DESC);
    ALTER TABLE documents ADD COLUMN sn_connection uuid, ADD COLUMN sn_source jsonb,
        ADD COLUMN sn_seen uuid, ADD COLUMN sn_generation integer,
        ADD CONSTRAINT sn_parent FOREIGN KEY(org_id,sn_connection) REFERENCES sn_connections ON DELETE CASCADE,
        ADD CONSTRAINT sn_provenance CHECK(num_nonnulls(sn_connection,sn_source,sn_generation) IN (0,3));
    CREATE UNIQUE INDEX sn_external_record ON documents(org_id,sn_connection,(sn_source->>'key'))
        WHERE sn_connection IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    LOCK TABLE sn_connections IN ACCESS EXCLUSIVE MODE;
    DO $$ BEGIN
      IF EXISTS(SELECT FROM sn_connections) THEN
        RAISE EXCEPTION 'Disconnect and purge ServiceNow before downgrading';
      END IF;
    END $$;
    ALTER TABLE documents DROP COLUMN sn_connection, DROP COLUMN sn_source,
        DROP COLUMN sn_generation, DROP COLUMN sn_seen;
    DROP TABLE sn_activity,sn_receipts,sn_states,sn_links,sn_connections;
    """)
