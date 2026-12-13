"""Reserve a required annex, then bind it to a single article version."""

from alembic import op

revision = "0046"
down_revision = "0045"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE article_drafts ADD COLUMN attachment_count smallint NOT NULL DEFAULT 0
        CHECK (attachment_count BETWEEN 0 AND 12);
    ALTER TABLE versions ADD COLUMN attachment_hash bytea
        CHECK (attachment_hash IS NULL OR (octet_length(attachment_hash)=32 AND format='md'));
    CREATE TABLE article_attachments(
        org_id uuid NOT NULL, draft_id uuid, document_id uuid, version integer,
        id uuid NOT NULL DEFAULT gen_random_uuid(), created timestamptz NOT NULL DEFAULT clock_timestamp(),
        filename text NOT NULL CHECK(length(filename) BETWEEN 3 AND 180),
        name_key text NOT NULL, size integer NOT NULL CHECK(size BETWEEN 1 AND 8388608),
        digest bytea NOT NULL CHECK(octet_length(digest)=32), downloadable boolean NOT NULL,
        state text NOT NULL DEFAULT 'waiting' CHECK(state IN ('waiting','pending','checking','failed','review','ready')),
        content bytea CHECK(octet_length(content)=size AND sha256(content)=digest),
        preview bytea, checksum bytea, error text,
        attempts smallint NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 4),
        lease uuid, available timestamptz NOT NULL DEFAULT now(),
        CHECK((draft_id IS NULL)=(document_id IS NOT NULL) AND (document_id IS NULL)=(version IS NULL)),
        CHECK(draft_id IS NOT NULL OR state='ready'),
        CHECK((state='checking')=(lease IS NOT NULL)),
        CHECK((state='failed')=(error IS NOT NULL)),
        CHECK((state IN ('ready','review'))=(preview IS NOT NULL)),
        CHECK((preview IS NULL)=(checksum IS NULL) AND sha256(preview)=checksum AND octet_length(preview)<=4194304),
        CHECK((content IS NOT NULL)=(state IN ('pending','checking') OR (downloadable AND state IN ('review','ready')))),
        FOREIGN KEY(org_id,draft_id) REFERENCES article_drafts ON DELETE CASCADE,
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
        UNIQUE(org_id,draft_id,id), UNIQUE(org_id,draft_id,name_key),
        UNIQUE(org_id,document_id,version,id), UNIQUE(org_id,document_id,version,name_key)
    );
    CREATE INDEX attachment_jobs ON article_attachments(available,org_id,id)
        WHERE state IN ('pending','checking');
    CREATE TABLE attachment_keys(
        org_id uuid, user_id uuid, action text CHECK(action IN ('reserve','approve')), request_id uuid, draft_id uuid, attachment_id uuid,
        creation_hash bytea CHECK(octet_length(creation_hash)=32),
        PRIMARY KEY(org_id,user_id,action,request_id),
        CHECK(num_nonnulls(draft_id,attachment_id,creation_hash) IN (0,3)),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
        FOREIGN KEY(org_id,user_id,draft_id) REFERENCES article_drafts(org_id,user_id,id)
            DEFERRABLE INITIALLY DEFERRED
    );
    CREATE INDEX keys_by_attachment ON attachment_keys(org_id,draft_id,attachment_id) WHERE draft_id IS NOT NULL;
    CREATE FUNCTION forget_attachment() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        UPDATE attachment_keys SET draft_id=NULL,attachment_id=NULL,creation_hash=NULL
        WHERE org_id=OLD.org_id AND draft_id=OLD.draft_id AND attachment_id=OLD.id;
        RETURN NULL;
    END $$;
    CREATE TRIGGER consume_attachment_key AFTER DELETE OR UPDATE OF draft_id ON article_attachments
        FOR EACH ROW WHEN (OLD.draft_id IS NOT NULL) EXECUTE FUNCTION forget_attachment();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM article_attachments) OR EXISTS(SELECT FROM attachment_keys)
        OR EXISTS(SELECT FROM versions WHERE attachment_hash IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove article attachments. Restore a paired backup.';
      END IF;
    END $$;
    DROP TABLE attachment_keys,article_attachments;
    DROP FUNCTION forget_attachment();
    ALTER TABLE versions DROP COLUMN attachment_hash;
    ALTER TABLE article_drafts DROP COLUMN attachment_count;
    """)
