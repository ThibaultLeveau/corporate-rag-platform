"""Store per-version processing measurements and retry independent file purges."""

from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE file_purges
      ADD COLUMN available timestamptz NOT NULL DEFAULT now(),
      ADD COLUMN failures integer NOT NULL DEFAULT 0 CHECK(failures>=0);
    CREATE INDEX retry_purge ON file_purges(available,created);

    ALTER TABLE versions
      ADD COLUMN phase text CHECK(phase IN ('integrity','extraction','embedding','publication')),
      ADD COLUMN phase_started timestamptz,
      ADD COLUMN runs integer CHECK(runs>0),
      ADD COLUMN timings jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(timings)='object'),
      ADD COLUMN quality jsonb CHECK(jsonb_typeof(quality)='object'),
      ADD COLUMN window_count integer CHECK(window_count>0);
    -- End each measurement under the same row lock as the transition, including
    -- failures. Never count the human review interval as processing time.
    CREATE FUNCTION measure_ingestion() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE
      instant timestamptz := clock_timestamp();
    BEGIN
      IF NEW.lease IS NOT NULL AND NEW.lease IS DISTINCT FROM OLD.lease THEN
        NEW.runs=COALESCE(OLD.runs,0)+1;
        NEW.phase='integrity';
        NEW.phase_started=instant;
        NEW.window_count=NULL;
        NEW.timings='{}';
        IF NEW.working_copy IS NULL THEN
          NEW.quality=NULL;
        ELSIF OLD.timings ? 'extraction' THEN
          NEW.timings=jsonb_build_object('extraction',OLD.timings->'extraction');
        END IF;
      ELSIF OLD.phase_started IS NOT NULL AND
        (OLD.phase IS DISTINCT FROM NEW.phase OR NEW.state<>'indexing') THEN
        NEW.timings=OLD.timings || jsonb_build_object(OLD.phase,
          greatest(0,round(extract(epoch from instant-OLD.phase_started)*1000)::bigint));
        NEW.phase_started=CASE WHEN NEW.state='indexing' THEN instant END;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER measure_version BEFORE UPDATE OF state,phase,lease ON versions
      FOR EACH ROW EXECUTE FUNCTION measure_ingestion();
    """)


def downgrade() -> None:
    op.execute("""
    DROP TRIGGER measure_version ON versions;
    DROP FUNCTION measure_ingestion();
    ALTER TABLE versions DROP COLUMN phase, DROP COLUMN phase_started, DROP COLUMN runs,
        DROP COLUMN timings, DROP COLUMN quality, DROP COLUMN window_count;
    DROP INDEX retry_purge;
    ALTER TABLE file_purges DROP COLUMN failures, DROP COLUMN available;
    """)
