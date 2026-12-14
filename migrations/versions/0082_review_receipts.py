"""Bind review and maintenance decisions to the accepted version."""

from alembic import op

revision = "0082"
down_revision = "0081"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE document_requests DROP CONSTRAINT document_requests_operation_check,
      ADD CONSTRAINT document_requests_operation_check CHECK(operation IN
        ('upload','replace','restore','retry','review','confirm'));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM document_requests WHERE operation IN ('review','confirm')) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping review receipts';
      END IF;
    END $$;
    ALTER TABLE document_requests DROP CONSTRAINT document_requests_operation_check,
      ADD CONSTRAINT document_requests_operation_check CHECK(operation IN
        ('upload','replace','restore','retry'));
    """)
