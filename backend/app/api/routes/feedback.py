import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, UploadFile
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, func, select, update

from app.api.deps import CurrentTeam, SessionDep
from app.models import (
    CATEGORIES,
    SENTIMENTS,
    AnalysisStatus,
    Feedback,
    FeedbackCreate,
    FeedbackPublic,
    FeedbacksPublic,
    UploadBatch,
    UploadBatchPublic,
    UploadResult,
)
from app.services.classify import is_running, run_analysis_job
from app.services.cleaning import CsvError, clean_csv, clean_single

router = APIRouter(prefix="/feedback", tags=["feedback"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_ROWS = 5000


@router.post("/", response_model=FeedbackPublic, status_code=201)
def create_feedback(
    session: SessionDep,
    team: CurrentTeam,
    feedback_in: FeedbackCreate,
    background: BackgroundTasks,
    analyse: bool = True,
) -> Any:
    """Add one feedback item by hand."""
    row, reason = clean_single(feedback_in.text)
    if row is None:
        raise HTTPException(status_code=422, detail=reason)
    exists = session.exec(
        select(Feedback.id).where(
            Feedback.team_id == team.id, Feedback.text_hash == row.text_hash
        )
    ).first()
    if exists:
        raise HTTPException(status_code=409, detail="This feedback already exists.")
    fb = Feedback(
        team_id=team.id,
        text=row.text,
        text_hash=row.text_hash,
        source=(feedback_in.source or "manual").strip()[:100],
        pii_redacted=row.pii_redacted,
    )
    if feedback_in.received_at:
        fb.received_at = feedback_in.received_at
    session.add(fb)
    session.commit()
    session.refresh(fb)
    if analyse:
        background.add_task(run_analysis_job, team.id)
    return fb


@router.post("/upload", response_model=UploadResult, status_code=201)
async def upload_feedback(
    session: SessionDep,
    team: CurrentTeam,
    file: UploadFile,
    background: BackgroundTasks,
    analyse: bool = True,
) -> Any:
    """Upload a CSV of feedback. Messy files are cleaned; the response says
    exactly what was kept and what was dropped, and why."""
    name = (file.filename or "upload.csv")[:255]
    if not name.lower().endswith((".csv", ".tsv", ".txt")):
        raise HTTPException(status_code=422, detail="Please upload a .csv file.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 5 MB.")
    try:
        report = clean_csv(data, max_rows=MAX_UPLOAD_ROWS)
    except CsvError as e:
        raise HTTPException(status_code=422, detail=str(e))

    batch = UploadBatch(
        team_id=team.id,
        filename=name,
        rows_total=report.rows_total,
        rows_empty=report.rows_empty,
        rows_junk=report.rows_junk,
        rows_bad_date=report.rows_bad_date,
        rows_pii_redacted=report.rows_pii_redacted,
        text_column=report.text_column,
        date_column=report.date_column,
    )
    session.add(batch)
    session.flush()

    kept = 0
    if report.rows:
        values = [
            {
                "id": uuid.uuid4(),
                "team_id": team.id,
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
        # Rows already stored for this team are skipped, not duplicated.
        stmt = (
            insert(Feedback)
            .values(values)
            .on_conflict_do_nothing(constraint="uq_feedback_team_text")
            .returning(Feedback.id)
        )
        kept = len(session.execute(stmt).all())
    already = len(report.rows) - kept
    batch.rows_kept = kept
    batch.rows_duplicate = report.rows_duplicate + already
    if already:
        report.warnings.append(f"{already} rows were already uploaded before; skipped.")
    if kept == 0:
        report.warnings.append("No new feedback was found in this file.")
    session.add(batch)
    session.commit()
    session.refresh(batch)
    if analyse and kept:
        background.add_task(run_analysis_job, team.id)
    return UploadResult(
        batch=UploadBatchPublic.model_validate(batch), warnings=report.warnings
    )


@router.get("/", response_model=FeedbacksPublic)
def list_feedback(
    session: SessionDep,
    team: CurrentTeam,
    category: str | None = None,
    sentiment: str | None = None,
    batch_id: uuid.UUID | None = None,
    theme_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = None,
    until: datetime | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
) -> Any:
    """List this team's feedback, newest first, with optional filters."""
    if category and category not in CATEGORIES:
        raise HTTPException(
            status_code=422, detail=f"category must be one of {CATEGORIES}"
        )
    if sentiment and sentiment not in SENTIMENTS:
        raise HTTPException(
            status_code=422, detail=f"sentiment must be one of {SENTIMENTS}"
        )
    conds = [Feedback.team_id == team.id]
    if category:
        conds.append(Feedback.category == category)
    if sentiment:
        conds.append(Feedback.sentiment == sentiment)
    if batch_id:
        conds.append(Feedback.batch_id == batch_id)
    if theme_id:
        conds.append(Feedback.theme_id == theme_id)
    if q:
        conds.append(col(Feedback.text).ilike(f"%{q}%"))
    if since:
        conds.append(Feedback.received_at >= since)
    if until:
        conds.append(Feedback.received_at < until)
    count = session.exec(select(func.count()).select_from(Feedback).where(*conds)).one()
    rows = session.exec(
        select(Feedback)
        .where(*conds)
        .order_by(col(Feedback.received_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return FeedbacksPublic(
        data=[FeedbackPublic.model_validate(r) for r in rows], count=count
    )


@router.get("/batches", response_model=list[UploadBatchPublic])
def list_batches(session: SessionDep, team: CurrentTeam) -> Any:
    """This team's uploads, newest first, with their cleaning report."""
    return session.exec(
        select(UploadBatch)
        .where(UploadBatch.team_id == team.id)
        .order_by(col(UploadBatch.created_at).desc())
    ).all()


def _status(session: SessionDep, team_id: uuid.UUID) -> AnalysisStatus:
    rows = session.exec(
        select(Feedback.analysis_status, func.count())
        .where(Feedback.team_id == team_id)
        .group_by(Feedback.analysis_status)
    ).all()
    counts = dict(rows)
    return AnalysisStatus(
        pending=counts.get("pending", 0),
        processing=counts.get("processing", 0),
        done=counts.get("done", 0),
        failed=counts.get("failed", 0),
        running=is_running(team_id),
    )


@router.get("/analysis", response_model=AnalysisStatus)
def analysis_status(session: SessionDep, team: CurrentTeam) -> Any:
    """How much of this team's feedback has been classified."""
    return _status(session, team.id)


@router.post("/analysis", response_model=AnalysisStatus, status_code=202)
def start_analysis(
    session: SessionDep,
    team: CurrentTeam,
    background: BackgroundTasks,
    retry_failed: bool = True,
) -> Any:
    """Classify everything still pending. Also re-queues failed rows, and rows
    left in "processing" by a server restart, when no job is running."""
    if not is_running(team.id):
        stuck = ["processing"] + (["failed"] if retry_failed else [])
        session.exec(
            update(Feedback)
            .where(Feedback.team_id == team.id)
            .where(col(Feedback.analysis_status).in_(stuck))
            .values(analysis_status="pending")
        )
        session.commit()
        background.add_task(run_analysis_job, team.id)
    return _status(session, team.id)
