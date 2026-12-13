"""Private review threads belong to one live draft revision and one pair."""

from alembic import op

revision = "0045"
down_revision = "0044"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE article_drafts ADD CONSTRAINT draft_revision UNIQUE(org_id,user_id,id,revision);
    CREATE TABLE article_reviews (
        org_id uuid, id uuid DEFAULT gen_random_uuid(), author_id uuid NOT NULL,
        reviewer_id uuid NOT NULL, draft_id uuid NOT NULL, revision integer NOT NULL,
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        CHECK(author_id<>reviewer_id), PRIMARY KEY(org_id,id),
        UNIQUE(org_id,draft_id,reviewer_id),
        FOREIGN KEY(org_id,author_id,draft_id,revision)
            REFERENCES article_drafts(org_id,user_id,id,revision) ON DELETE CASCADE,
        FOREIGN KEY(org_id,reviewer_id) REFERENCES memberships ON DELETE CASCADE
    );
    CREATE INDEX reviews_received ON article_reviews(org_id,reviewer_id,created DESC,id);
    CREATE INDEX reviews_sent ON article_reviews(org_id,author_id,created DESC,id);
    CREATE TABLE article_comments (
        org_id uuid, review_id uuid, position smallint CHECK(position BETWEEN 1 AND 100),
        by_author boolean NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp(),
        block_id uuid, body text NOT NULL CHECK(length(btrim(body)) BETWEEN 1 AND 1600),
        PRIMARY KEY(org_id,review_id,position),
        FOREIGN KEY(org_id,review_id) REFERENCES article_reviews ON DELETE CASCADE
    );
    -- Retain only a consumed key after the discussion disappears. A delayed
    -- retry must not reopen an invitation that the author has withdrawn.
    CREATE TABLE review_actions (
        org_id uuid,user_id uuid,action text CHECK(action IN ('review','comment')),
        request_id uuid,review_id uuid,position smallint,
        PRIMARY KEY(org_id,user_id,action,request_id),
        CHECK((action='comment')=(position IS NOT NULL)),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
        FOREIGN KEY(org_id,review_id) REFERENCES article_reviews ON DELETE SET NULL (review_id),
        FOREIGN KEY(org_id,review_id,position) REFERENCES article_comments DEFERRABLE INITIALLY DEFERRED
    );
    CREATE INDEX review_keys ON review_actions(org_id,review_id,position) WHERE review_id IS NOT NULL;
    CREATE FUNCTION close_article_reviews() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        DELETE FROM article_reviews WHERE org_id=OLD.org_id AND draft_id=OLD.id;
        RETURN NEW;
    END $$;
    CREATE TRIGGER close_draft_reviews BEFORE UPDATE OF revision ON article_drafts
        FOR EACH ROW WHEN (OLD.revision IS DISTINCT FROM NEW.revision) EXECUTE FUNCTION close_article_reviews();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM review_actions) OR EXISTS(SELECT FROM article_reviews) THEN
          RAISE EXCEPTION 'Cannot remove private reviews. Restore a paired backup.';
      END IF;
    END $$;
    DROP TRIGGER close_draft_reviews ON article_drafts;
    DROP FUNCTION close_article_reviews();
    DROP TABLE review_actions,article_comments,article_reviews;
    ALTER TABLE article_drafts DROP CONSTRAINT draft_revision;
    """)
