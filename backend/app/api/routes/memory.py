import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import col, func, select

from app.api.deps import CurrentTeam, CurrentUser, SessionDep
from app.core.config import settings
from app.models import Feedback, Insight, InsightPublic, InsightsPublic
from app.services.memory import hindsight_client, recall_memories

router = APIRouter(tags=["memory"])


class MemoryStatus(BaseModel):
    configured: bool
    use_memory: bool
    bank_id: str
    insights: int
    summaries_retained: int


class Recalled(BaseModel):
    query: str
    results: list[dict]


class ReflectIn(BaseModel):
    query: str


class Reflection(BaseModel):
    query: str
    answer: str


class EvidenceItem(BaseModel):
    id: uuid.UUID
    text: str
    sentiment: str | None


class Recommendation(BaseModel):
    insight_id: uuid.UUID
    theme_id: uuid.UUID | None
    theme_name: str
    status: str
    recommendation: str
    confidence: str | None
    what_changed: str
    memory_used: bool
    evidence: list[EvidenceItem]
    created_at: Any


def _client():
    client = hindsight_client()
    if client is None:
        raise HTTPException(status_code=503, detail="Hindsight is not configured.")
    return client


@router.get("/memory/status", response_model=MemoryStatus)
def memory_status(session: SessionDep, team: CurrentTeam) -> Any:
    count = lambda *c: session.exec(  # noqa: E731
        select(func.count()).select_from(Insight).where(Insight.team_id == team.id, *c)
    ).one()
    return MemoryStatus(
        configured=bool(settings.HINDSIGHT_API_KEY),
        use_memory=settings.USE_MEMORY,
        bank_id=team.hindsight_bank_id,
        insights=count(),
        summaries_retained=count(col(Insight.retained).is_(True)),
    )


@router.get("/memory/recall", response_model=Recalled)
def memory_recall(
    team: CurrentTeam, q: str = Query(min_length=2, max_length=300)
) -> Any:
    """Ask the team's Hindsight bank directly what it remembers."""
    client = _client()
    try:
        return Recalled(
            query=q, results=recall_memories(client, team.hindsight_bank_id, q)
        )
    finally:
        client.close()


@router.post("/memory/reflect", response_model=Reflection)
def memory_reflect(team: CurrentTeam, body: ReflectIn) -> Any:
    """Hindsight reflect: the agent's overall understanding, from its memory."""
    q = body.query.strip()[:500]
    if len(q) < 3:
        raise HTTPException(status_code=422, detail="Ask a longer question.")
    client = _client()
    try:
        res = client.reflect(bank_id=team.hindsight_bank_id, query=q, budget="low")
        return Reflection(query=q, answer=str(getattr(res, "text", "") or ""))
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Hindsight error: {type(e).__name__}"
        )
    finally:
        client.close()


@router.get("/memory/insights", response_model=InsightsPublic)
def list_insights(
    session: SessionDep,
    team: CurrentTeam,
    theme_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> Any:
    """What the agent recalled, compared and concluded, newest first."""
    conds = [Insight.team_id == team.id]
    if theme_id:
        conds.append(Insight.theme_id == theme_id)
    rows = session.exec(
        select(Insight)
        .where(*conds)
        .order_by(col(Insight.created_at).desc())
        .limit(limit)
    ).all()
    return InsightsPublic(
        data=[InsightPublic.model_validate(r) for r in rows], count=len(rows)
    )


@router.get("/recommendations", response_model=list[Recommendation])
def recommendations(session: SessionDep, team: CurrentTeam) -> Any:
    """Latest recommendation per theme, each with the feedback that supports it.
    Evidence is re-read from the database, so only real, current rows appear."""
    rows = session.exec(
        select(Insight)
        .where(Insight.team_id == team.id, col(Insight.recommendation).is_not(None))
        .order_by(col(Insight.created_at).desc())
    ).all()
    seen: set = set()
    out = []
    order = {"worsening": 0, "new": 1, "recurring": 2}
    for ins in rows:
        key = ins.theme_id or ins.theme_name
        if key in seen:
            continue
        seen.add(key)
        ids = [uuid.UUID(i) for i in ins.evidence_ids]
        ev = session.exec(
            select(Feedback).where(
                Feedback.team_id == team.id, col(Feedback.id).in_(ids)
            )
        ).all()
        if not ev:
            continue
        out.append(
            Recommendation(
                insight_id=ins.id,
                theme_id=ins.theme_id,
                theme_name=ins.theme_name,
                status=ins.status,
                recommendation=ins.recommendation or "",
                confidence=ins.confidence,
                what_changed=ins.what_changed,
                memory_used=ins.memory_used,
                evidence=[
                    EvidenceItem(id=f.id, text=f.text, sentiment=f.sentiment)
                    for f in ev
                ],
                created_at=ins.created_at,
            )
        )
    out.sort(key=lambda r: order.get(r.status, 3))
    return out


EVAL_FILE = Path(__file__).resolve().parents[4] / "docs" / "eval.json"


class EvalSide(BaseModel):
    insights: int
    recurring_themes: int
    recognised: int
    new_themes: int
    new_called_seen: int
    with_recommendation: int
    recalled_avg: float


class EvalPair(BaseModel):
    theme: str
    status: str
    recalled: int
    on: str
    off: str | None = None


class EvalResult(BaseModel):
    run: str
    ran_at: str
    on: EvalSide
    off: EvalSide
    hindsight_leaks: int
    db_leak: bool
    pairs: list[EvalPair]


@router.get("/eval", response_model=EvalResult)
def eval_results(_: CurrentUser) -> Any:
    """Latest memory ON vs OFF eval (written by scripts/eval_memory.py)."""
    if not EVAL_FILE.exists():
        raise HTTPException(404, "No eval yet. Run backend/scripts/eval_memory.py")
    return json.loads(EVAL_FILE.read_text())
