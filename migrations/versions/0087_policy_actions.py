"""Remember accepted scheduling and retirement decisions."""

from alembic import op

revision = "0087"
down_revision = "0086"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE document_requests DROP CONSTRAINT document_requests_operation_check,
      ADD CONSTRAINT document_requests_operation_check CHECK(operation IN
        ('upload','replace','restore','retry','review','confirm','schedule','expire'));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM document_requests WHERE operation IN ('schedule','expire')) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping policy receipts';
      END IF;
    END $$;
    ALTER TABLE document_requests DROP CONSTRAINT document_requests_operation_check,
      ADD CONSTRAINT document_requests_operation_check CHECK(operation IN
        ('upload','replace','restore','retry','review','confirm'));
    """)
