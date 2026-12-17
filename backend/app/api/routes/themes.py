from typing import Any

from fastapi import APIRouter
from sqlmodel import col, func, select

from app.api.deps import CurrentTeam, SessionDep
from app.models import Feedback, Theme, ThemePublic, ThemesPublic

router = APIRouter(prefix="/themes", tags=["themes"])


@router.get("/", response_model=ThemesPublic)
def list_themes(session: SessionDep, team: CurrentTeam) -> Any:
    """This team's themes, biggest first, with sentiment counts from the data."""
    themes = session.exec(
        select(Theme)
        .where(Theme.team_id == team.id)
        .order_by(col(Theme.size).desc(), col(Theme.last_seen).desc())
    ).all()
    sent = session.exec(
        select(Feedback.theme_id, Feedback.sentiment, func.count())
        .where(Feedback.team_id == team.id, col(Feedback.theme_id).is_not(None))
        .group_by(Feedback.theme_id, Feedback.sentiment)
    ).all()
    cats = session.exec(
        select(Feedback.theme_id, Feedback.category, func.count())
        .where(Feedback.team_id == team.id, col(Feedback.theme_id).is_not(None))
        .group_by(Feedback.theme_id, Feedback.category)
    ).all()
    s_map: dict = {}
    for tid, s, n in sent:
        s_map.setdefault(tid, {})[s] = n
    top: dict = {}
    for tid, c, n in cats:
        if n > top.get(tid, (None, 0))[1]:
            top[tid] = (c, n)
    data = [
        ThemePublic(
            id=t.id,
            name=t.name,
            size=t.size,
            first_seen=t.first_seen,
            last_seen=t.last_seen,
            created_at=t.created_at,
            negative=s_map.get(t.id, {}).get("negative", 0),
            positive=s_map.get(t.id, {}).get("positive", 0),
            neutral=s_map.get(t.id, {}).get("neutral", 0),
            top_category=top.get(t.id, (None, 0))[0],
        )
        for t in themes
    ]
    return ThemesPublic(data=data, count=len(data))
