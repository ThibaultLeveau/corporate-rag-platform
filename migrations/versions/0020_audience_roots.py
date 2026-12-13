"""One stable, selectable folder per publication audience."""

from alembic import op

revision = "0020"
down_revision = "0019"

AUDIENCES = ("organizations", "branches", "teams")
CONTENTS = ("article_drafts", "import_batches", "documents")
NAMES = """CREATE UNIQUE INDEX folder_names ON folders(org_id,audience,parent_id,lower(name))
          NULLS NOT DISTINCT WHERE archive_root IS NULL"""


def upgrade() -> None:
    op.execute("""
    ALTER TABLE folders ADD COLUMN root boolean NOT NULL DEFAULT false;
    CREATE UNIQUE INDEX audience_root ON folders(org_id,audience) WHERE root;
    DROP INDEX folder_names;
    """)
    op.execute(NAMES + " AND NOT root")
    op.execute("""
    INSERT INTO folders(org_id,name,root) SELECT id,'Root',true FROM organizations;
    INSERT INTO folders(org_id,name,branch_id,root) SELECT org_id,'Root',id,true FROM branches;
    INSERT INTO folders(org_id,name,team_id,root) SELECT org_id,'Root',id,true FROM teams;

    CREATE FUNCTION maintain_root() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='DELETE' THEN
        IF TG_TABLE_NAME='organizations' THEN
          DELETE FROM folders WHERE root AND org_id=OLD.id AND audience='o';
        ELSIF TG_TABLE_NAME='branches' THEN
          DELETE FROM folders WHERE root AND org_id=OLD.org_id AND branch_id=OLD.id;
        ELSE
          DELETE FROM folders WHERE root AND org_id=OLD.org_id AND team_id=OLD.id;
        END IF;
        RETURN OLD;
      END IF;
      IF TG_TABLE_NAME='organizations' THEN
        INSERT INTO folders(org_id,name,root) VALUES(NEW.id,'Root',true);
      ELSIF TG_TABLE_NAME='branches' THEN
        INSERT INTO folders(org_id,name,branch_id,root) VALUES(NEW.org_id,'Root',NEW.id,true);
      ELSE
        INSERT INTO folders(org_id,name,team_id,root) VALUES(NEW.org_id,'Root',NEW.id,true);
      END IF;
      RETURN NEW;
    END $$;

    -- Null in an old client means the top of the selected audience. Generated
    -- columns are not available in BEFORE triggers. Use the actual FK values.
    CREATE FUNCTION place_at_root() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE target uuid;
    BEGIN
      SELECT id INTO STRICT target FROM folders WHERE root AND org_id=NEW.org_id
        AND audience=coalesce('t'||NEW.team_id::text,'b'||NEW.branch_id::text,'o');
      IF TG_TABLE_NAME='folders' THEN
        NEW.parent_id=target;
      ELSE
        NEW.folder_id=target;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER place_at_root BEFORE INSERT OR UPDATE OF parent_id ON folders
      FOR EACH ROW WHEN (NOT NEW.root AND NEW.parent_id IS NULL) EXECUTE FUNCTION place_at_root();
    UPDATE folders SET parent_id=NULL WHERE NOT root AND parent_id IS NULL;
    """)
    for audience in AUDIENCES:
        op.execute(f"""
        CREATE TRIGGER add_root AFTER INSERT ON {audience}
          FOR EACH ROW EXECUTE FUNCTION maintain_root();
        CREATE TRIGGER remove_root BEFORE DELETE ON {audience}
          FOR EACH ROW EXECUTE FUNCTION maintain_root();
        """)
    for table in CONTENTS:
        op.execute(f"""
        CREATE TRIGGER place_at_root BEFORE INSERT OR UPDATE OF folder_id ON {table}
          FOR EACH ROW WHEN (NEW.folder_id IS NULL) EXECUTE FUNCTION place_at_root();
        UPDATE {table} SET folder_id=NULL WHERE folder_id IS NULL;
        """)
    op.execute("""
    SET CONSTRAINTS ALL IMMEDIATE;
    ALTER TABLE folders ADD CONSTRAINT root_shape CHECK (
      root=(parent_id IS NULL) AND (NOT root OR archive_root IS NULL));
    """)
    for table in CONTENTS:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN folder_id SET NOT NULL")


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM folders r JOIN conversations c ON (r.org_id,r.id)=(c.org_id,c.folder_id) WHERE r.root)
        OR EXISTS(SELECT FROM folders r JOIN search_checks c ON (r.org_id,r.id)=(c.org_id,c.folder_id) WHERE r.root)
      THEN RAISE EXCEPTION 'Restore the backup to preserve root restrictions';
      END IF;
    END $$;
    ALTER TABLE folders DROP CONSTRAINT root_shape;
    DROP TRIGGER place_at_root ON folders;
    """)
    for audience in AUDIENCES:
        op.execute(f"DROP TRIGGER add_root ON {audience}")
        op.execute(f"DROP TRIGGER remove_root ON {audience}")
    for table in CONTENTS:
        op.execute(f"""
        DROP TRIGGER place_at_root ON {table};
        ALTER TABLE {table} ALTER COLUMN folder_id DROP NOT NULL;
        UPDATE {table} c SET folder_id=NULL FROM folders r
          WHERE r.root AND (c.org_id,c.folder_id)=(r.org_id,r.id);
        """)
    op.execute("""
    DROP FUNCTION place_at_root();
    DROP FUNCTION maintain_root();
    UPDATE folders c SET parent_id=NULL FROM folders r
      WHERE r.root AND (c.org_id,c.parent_id)=(r.org_id,r.id);
    DELETE FROM folders WHERE root;
    SET CONSTRAINTS ALL IMMEDIATE;
    DROP INDEX folder_names;
    ALTER TABLE folders DROP COLUMN root;
    """)
    op.execute(NAMES)
