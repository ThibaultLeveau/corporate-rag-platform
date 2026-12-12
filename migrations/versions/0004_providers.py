"""Preserve existing active generation ciphertext and platform index in place."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE organizations ADD embedding_provider text, ADD embedding_model text,
      ADD CHECK ((embedding_provider IS NULL) = (embedding_model IS NULL));
    CREATE TABLE provider_keys (
      org_id uuid REFERENCES organizations ON DELETE CASCADE,
      purpose text CHECK(purpose IN ('generation','embedding')),
      provider text, sealed_key bytea NOT NULL,
      PRIMARY KEY (org_id,purpose,provider)
    );
    CREATE TABLE embedding_jobs (
      org_id uuid PRIMARY KEY REFERENCES organizations ON DELETE CASCADE,
      owner_id uuid NOT NULL, provider text, model text NOT NULL, profile text NOT NULL,
      state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','indexing','failed')),
      attempts integer NOT NULL DEFAULT 0, available timestamptz NOT NULL DEFAULT now(),
      lease uuid, error text, dimensions integer,
      CHECK((state='indexing')=(lease IS NOT NULL)),
      FOREIGN KEY (org_id,owner_id) REFERENCES memberships
    );
    CREATE INDEX embedding_jobs_available ON embedding_jobs(available) WHERE state <> 'failed';
    CREATE TABLE staged_vectors (
      org_id uuid REFERENCES embedding_jobs ON DELETE CASCADE,
      passage_id uuid, embedding vector NOT NULL,
      PRIMARY KEY(org_id,passage_id),
      FOREIGN KEY(org_id,passage_id) REFERENCES passages ON DELETE CASCADE
    );
    """)


def downgrade() -> None:
    # Never discard a saved connection or strand a tenant-specific vector space.
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM provider_keys) OR EXISTS(SELECT FROM embedding_jobs)
        OR EXISTS(SELECT FROM organizations WHERE embedding_provider IS NOT NULL)
      THEN RAISE EXCEPTION 'Restore the pre-upgrade backup to retain provider settings';
      END IF;
    END $$;
    DROP TABLE staged_vectors,embedding_jobs,provider_keys;
    ALTER TABLE organizations DROP COLUMN embedding_provider, DROP COLUMN embedding_model;
    """)
