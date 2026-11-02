"""Correct legacy automatic publication without changing reviewed studio work."""
from sqlalchemy import text


def protect_legacy_summaries(connection) -> int:
    result = connection.execute(text("""
        UPDATE output_documents SET status = 'draft'
        WHERE agent_id = 'system_summary' AND status = 'reviewed'
          AND NOT EXISTS (
            SELECT 1 FROM approval_records
            WHERE output_document_id = output_documents.id
              AND action IN ('submitted', 'approved')
          )
    """))
    return result.rowcount
