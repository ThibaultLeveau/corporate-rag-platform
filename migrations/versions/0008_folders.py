"""Private folders with a single audience, archives and restricted threads."""

from alembic import op

revision = "0008"
down_revision = "0007"

# A composite FK with nullable branch/team columns would allow PostgreSQL
# to skip the whole constraint. Include the kind even for matching UUIDs.
AUDIENCE = """text GENERATED ALWAYS AS (
    CASE WHEN team_id IS NOT NULL THEN 't' || team_id::text
         WHEN branch_id IS NOT NULL THEN 'b' || branch_id::text
         ELSE 'o' END) STORED NOT NULL"""


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE folders (
      org_id uuid REFERENCES organizations NOT NULL, id uuid DEFAULT gen_random_uuid(),
      name text NOT NULL CHECK(length(btrim(name)) BETWEEN 1 AND 96),
      parent_id uuid, branch_id uuid, team_id uuid,
      archive_root uuid, audience {AUDIENCE},
      PRIMARY KEY(org_id,id), UNIQUE(org_id,id,audience),
      CHECK(num_nonnulls(branch_id,team_id)<=1), CHECK(id<>parent_id),
      FOREIGN KEY(org_id,branch_id) REFERENCES branches,
      FOREIGN KEY(org_id,team_id) REFERENCES teams,
      FOREIGN KEY(org_id,parent_id,audience) REFERENCES folders(org_id,id,audience)
         DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(org_id,archive_root) REFERENCES folders(org_id,id)
    );
    CREATE UNIQUE INDEX folder_names ON folders(org_id,audience,parent_id,lower(name))
      NULLS NOT DISTINCT WHERE archive_root IS NULL;
    CREATE INDEX folder_children ON folders(org_id,parent_id);
    ALTER TABLE documents
      ADD COLUMN folder_id uuid,
      ADD COLUMN audience {AUDIENCE},
      ADD COLUMN first_visible integer NOT NULL DEFAULT 1 CHECK(first_visible BETWEEN 1 AND latest),
      ADD COLUMN tags text[] NOT NULL DEFAULT '{{}}' CHECK(cardinality(tags)<=20),
      ADD COLUMN archived boolean NOT NULL DEFAULT false,
      ADD COLUMN archive_root uuid,
      ADD COLUMN archived_version integer,
      ADD CHECK((NOT archived AND archived_version IS NULL AND archive_root IS NULL)
                 OR (archived AND published IS NULL)),
      ADD CHECK(coalesce(published,archived_version) BETWEEN first_visible AND latest),
      ADD FOREIGN KEY(org_id,folder_id,audience) REFERENCES folders(org_id,id,audience)
         DEFERRABLE INITIALLY DEFERRED,
      ADD FOREIGN KEY(org_id,archive_root) REFERENCES folders(org_id,id),
      ADD FOREIGN KEY(org_id,id,archived_version) REFERENCES versions;
    CREATE INDEX documents_by_folder ON documents(org_id,folder_id,archived,updated DESC);
    CREATE INDEX document_tags ON documents USING gin(tags);
    ALTER TABLE conversations
      ADD COLUMN folder_id uuid,
      ADD COLUMN include_subfolders boolean NOT NULL DEFAULT false,
      ADD CHECK(folder_id IS NOT NULL OR NOT include_subfolders),
      ADD FOREIGN KEY(org_id,folder_id) REFERENCES folders(org_id,id) ON DELETE CASCADE;
    CREATE INDEX conversations_by_folder ON conversations(org_id,folder_id);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM folders) OR EXISTS(SELECT FROM versions WHERE pending IS NULL AND restored_from IS NOT NULL AND state IN ('pending','indexing','failed'))
         OR EXISTS(SELECT FROM documents WHERE first_visible>1 OR archived OR cardinality(tags)>0)
      THEN RAISE EXCEPTION 'Restore the backup to preserve library restrictions';
      END IF;
    END $$;
    ALTER TABLE conversations DROP COLUMN folder_id, DROP COLUMN include_subfolders;
    ALTER TABLE documents DROP COLUMN folder_id, DROP COLUMN audience, DROP COLUMN first_visible,
      DROP COLUMN tags, DROP COLUMN archived, DROP COLUMN archive_root, DROP COLUMN archived_version;
    DROP TABLE folders;
    """)
