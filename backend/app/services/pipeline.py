"""Run the whole pipeline in-process (used by the demo and eval scripts)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session

from app.models import Feedback, UploadBatch
from app.services.classify import analyse_team
from app.services.cleaning import clean_csv
from app.services.memory import MemoryClient, process_run
from app.services.themes import assign_themes


def load_csv(session: Session, team_id: uuid.UUID, path: Path) -> int:
    report = clean_csv(path.read_bytes(), max_rows=5000)
    batch = UploadBatch(
        team_id=team_id, filename=path.name, rows_total=report.rows_total
    )
    session.add(batch)
    session.flush()
    kept = 0
    if report.rows:
        stmt = (
            insert(Feedback)
            .values(
                [
                    {
                        "id": uuid.uuid4(),
                        "team_id": team_id,
                        "batch_id": batch.id,
                        "text": r.text,
                        "text_hash": r.text_hash,
                        "source": r.source,
                        "received_at": r.received_at or batch.created_at,
                        "created_at": batch.created_at,
                        "pii_redacted": r.pii_redacted,
                        "analysis_status": "pending",
                    }
                    for r in report.rows
                ]
            )
            .on_conflict_do_nothing(constraint="uq_feedback_team_text")
            .returning(Feedback.id)
        )
        kept = len(session.execute(stmt).all())
    batch.rows_kept = kept
    session.add(batch)
    session.commit()
    return kept


def analyse(
    session: Session, team_id: uuid.UUID, client: MemoryClient | None = None
) -> dict[str, int]:
    since = datetime.now(UTC)
    result = analyse_team(session, team_id)
    result.update(assign_themes(session, team_id))
    result.update(process_run(session, team_id, since, client=client))
    return result
