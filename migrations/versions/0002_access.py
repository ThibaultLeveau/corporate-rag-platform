"""Store organization-scoped identities, assignments, invitations and credentials."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE users (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        email text UNIQUE NOT NULL CHECK (email = lower(email)),
        name text NOT NULL,
        password_hash text NOT NULL,
        operator boolean NOT NULL DEFAULT false
    );
    CREATE TABLE organizations (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        name text NOT NULL,
        language text NOT NULL DEFAULT 'fr' CHECK (language IN ('fr','en')),
        provider text, model text, sealed_key bytea,
        CHECK ((provider IS NULL) = (model IS NULL)),
        CHECK (sealed_key IS NULL OR provider IS NOT NULL)
    );
    CREATE TABLE memberships (
        org_id uuid REFERENCES organizations NOT NULL,
        user_id uuid REFERENCES users NOT NULL,
        role text NOT NULL CHECK (role IN ('owner','admin','member')),
        active boolean NOT NULL DEFAULT true,
        preference text CHECK(preference IN ('fr','en')),
        PRIMARY KEY(org_id,user_id)
    );
    CREATE UNIQUE INDEX single_owner ON memberships(org_id) WHERE role='owner';
    CREATE INDEX user_memberships ON memberships(user_id,active);
    CREATE TABLE sessions (
        digest text PRIMARY KEY, csrf text NOT NULL, user_id uuid REFERENCES users NOT NULL,
        selected uuid REFERENCES organizations, expires timestamptz NOT NULL
    );
    CREATE INDEX session_account ON sessions(user_id);
    CREATE INDEX session_expiry ON sessions(expires);
    CREATE TABLE attempts (
        bucket text PRIMARY KEY, hits integer NOT NULL, until_at timestamptz NOT NULL
    );
    CREATE INDEX attempts_expiry ON attempts(until_at);
    CREATE TABLE invitations (
        org_id uuid REFERENCES organizations NOT NULL,
        id uuid DEFAULT gen_random_uuid(), email text NOT NULL, digest text UNIQUE NOT NULL,
        role text NOT NULL CHECK(role IN ('owner','admin','member')),
        expires timestamptz NOT NULL, PRIMARY KEY(org_id,id), UNIQUE(org_id,email)
    );
    CREATE UNIQUE INDEX pending_owner ON invitations(org_id) WHERE role='owner';
    CREATE TABLE branches (
        org_id uuid REFERENCES organizations NOT NULL,
        id uuid DEFAULT gen_random_uuid(), name text NOT NULL, parent_id uuid,
        PRIMARY KEY(org_id,id),
        FOREIGN KEY(org_id,parent_id) REFERENCES branches(org_id,id),
        CHECK(parent_id <> id)
    );
    CREATE UNIQUE INDEX branch_names ON branches(org_id,parent_id,lower(name)) NULLS NOT DISTINCT;
    CREATE TABLE teams (
        org_id uuid NOT NULL, id uuid DEFAULT gen_random_uuid(), name text NOT NULL,
        parent_id uuid NOT NULL, PRIMARY KEY(org_id,id),
        FOREIGN KEY(org_id,parent_id) REFERENCES branches(org_id,id)
    );
    CREATE UNIQUE INDEX team_names ON teams(org_id,parent_id,lower(name));
    CREATE TABLE assignments (
        org_id uuid NOT NULL, user_id uuid NOT NULL, team_id uuid NOT NULL,
        PRIMARY KEY(org_id,user_id,team_id),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships,
        FOREIGN KEY(org_id,team_id) REFERENCES teams
    );
    CREATE INDEX team_members ON assignments(org_id,team_id);
    CREATE TABLE grants (
        org_id uuid NOT NULL, user_id uuid NOT NULL, branch_id uuid, team_id uuid,
        CHECK (num_nonnulls(branch_id,team_id)<=1),
        UNIQUE NULLS NOT DISTINCT(org_id,user_id,branch_id,team_id),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships,
        FOREIGN KEY(org_id,branch_id) REFERENCES branches,
        FOREIGN KEY(org_id,team_id) REFERENCES teams
    );
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE grants,assignments,teams,branches,invitations,attempts,
    sessions,memberships,organizations,users
    """)
