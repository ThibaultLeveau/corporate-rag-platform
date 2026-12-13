"""Bind private notes to an edition, never transfer authoring metadata."""

from alembic import op

revision = "0048"
down_revision = "0047"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions
      ADD COLUMN note_revision uuid,
      ADD COLUMN change_note text,
      ADD CONSTRAINT version_note_length CHECK (
        change_note IS NULL OR (note_revision IS NOT NULL AND
          char_length(change_note) BETWEEN 1 AND 1000 AND btrim(change_note)<>'')
      );
    CREATE INDEX version_notes_by_document ON versions(org_id,document_id,number)
        WHERE change_note IS NOT NULL;

    CREATE FUNCTION clear_moved_notes() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        -- Rotate even a blank note on the edition that crosses audiences.
        -- An old open form must not write through the new audience boundary.
        UPDATE versions SET change_note=NULL, note_revision=gen_random_uuid()
        WHERE org_id=NEW.org_id AND document_id=NEW.id
          AND (change_note IS NOT NULL OR number=NEW.published);
        RETURN NEW;
    END $$;
    CREATE TRIGGER clear_moved_notes AFTER UPDATE OF branch_id,team_id ON documents
      FOR EACH ROW WHEN ((OLD.branch_id,OLD.team_id) IS DISTINCT FROM (NEW.branch_id,NEW.team_id))
      EXECUTE FUNCTION clear_moved_notes();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE note_revision IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove version notes or invalidate open forms. Restore a paired backup.';
      END IF;
    END $$;
    DROP TRIGGER clear_moved_notes ON documents;
    DROP FUNCTION clear_moved_notes();
    DROP INDEX version_notes_by_document;
    ALTER TABLE versions DROP COLUMN change_note, DROP COLUMN note_revision;
    """)
