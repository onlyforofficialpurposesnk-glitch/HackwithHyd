import uuid
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import col, func, select

from app.api.deps import CurrentTeam, SessionDep
from app.models import Feedback, ProductUpdate, Theme
from app.services import trends as tr

router = APIRouter(tags=["insights"])


class Analytics(BaseModel):
    total: int
    by_category: dict[str, int]
    by_sentiment: dict[str, int]
    by_status: dict[str, int]
    themes: int
    first_date: datetime | None
    last_date: datetime | None


class ThemeTrend(BaseModel):
    theme_id: uuid.UUID
    name: str
    previous: int
    current: int
    previous_negative_share: float
    current_negative_share: float
    status: str


class Bucket(BaseModel):
    start: datetime
    count: int
    negative: int


class Trends(BaseModel):
    period_days: int
    current_start: datetime
    current_end: datetime
    previous_start: datetime
    themes: list[ThemeTrend]
    series: list[Bucket]
    theme_series: dict[str, list[Bucket]]
    rules: str


class ImpactRow(BaseModel):
    theme_id: uuid.UUID | None
    name: str
    before: int
    after: int
    before_per_day: float
    after_per_day: float
    before_negative_share: float
    after_negative_share: float
    verdict: str


class ImpactReport(BaseModel):
    update_id: uuid.UUID
    title: str
    released_at: datetime
    window_days: int
    before_days: float
    after_days: float
    overall: ImpactRow
    themes: list[ImpactRow]
    note: str


def _rows(session: SessionDep, team_id: uuid.UUID) -> list[tr.Row]:
    data = session.exec(
        select(Feedback.theme_id, Feedback.received_at, Feedback.sentiment).where(
            Feedback.team_id == team_id, Feedback.analysis_status == "done"
        )
    ).all()
    return [tr.Row(t, d, s) for t, d, s in data]


def _counts(session: SessionDep, team_id: uuid.UUID, column: Any) -> dict[str, int]:
    rows = session.exec(
        select(column, func.count()).where(Feedback.team_id == team_id).group_by(column)
    ).all()
    return {str(k): n for k, n in rows if k is not None}


@router.get("/analytics", response_model=Analytics)
def analytics(session: SessionDep, team: CurrentTeam) -> Any:
    """Totals for the dashboard, straight from the database."""
    first, last, total = session.exec(
        select(
            func.min(Feedback.received_at),
            func.max(Feedback.received_at),
            func.count(),
        ).where(Feedback.team_id == team.id)
    ).one()
    themes = session.exec(
        select(func.count()).select_from(Theme).where(Theme.team_id == team.id)
    ).one()
    return Analytics(
        total=total,
        by_category=_counts(session, team.id, Feedback.category),
        by_sentiment=_counts(session, team.id, Feedback.sentiment),
        by_status=_counts(session, team.id, Feedback.analysis_status),
        themes=themes,
        first_date=first,
        last_date=last,
    )


@router.get("/trends", response_model=Trends)
def trends(
    session: SessionDep,
    team: CurrentTeam,
    period_days: int = Query(default=7, ge=1, le=90),
    until: datetime | None = None,
) -> Any:
    """Compare the latest period with the one before it, per theme.

    By default the current period ends at the newest feedback, so older demo
    data still gives a meaningful comparison."""
    rows = _rows(session, team.id)
    if not rows:
        raise HTTPException(status_code=404, detail="No analysed feedback yet.")
    end = until or max(r.received_at for r in rows) + timedelta(seconds=1)
    step = timedelta(days=period_days)
    cur_start, prev_start = end - step, end - 2 * step
    themes = session.exec(select(Theme).where(Theme.team_id == team.id)).all()
    out = []
    for t in themes:
        trs = [r for r in rows if r.theme_id == t.id]
        prev, cur = (
            tr.window(trs, prev_start, cur_start),
            tr.window(trs, cur_start, end),
        )
        if prev.count + cur.count == 0:
            continue
        out.append(
            ThemeTrend(
                theme_id=t.id,
                name=t.name,
                previous=prev.count,
                current=cur.count,
                previous_negative_share=round(prev.negative_share, 2),
                current_negative_share=round(cur.negative_share, 2),
                status=tr.classify_change(prev, cur),
            )
        )
    order = {"worsening": 0, "new": 1, "recurring": 2, "improving": 3}
    out.sort(key=lambda x: (order.get(x.status, 4), -x.current))
    first = min(r.received_at for r in rows)
    series_start = end - step * min(12, -(-(end - first) // step))
    top = sorted(themes, key=lambda t: -t.size)[:5]
    return Trends(
        period_days=period_days,
        current_start=cur_start,
        current_end=end,
        previous_start=prev_start,
        themes=out,
        series=tr.buckets(rows, series_start, end, period_days),
        theme_series={
            t.name: tr.buckets(
                [r for r in rows if r.theme_id == t.id], series_start, end, period_days
            )
            for t in top
        },
        rules=tr.__doc__ or "",
    )


@router.get("/product-updates/{update_id}/impact", response_model=ImpactReport)
def update_impact(
    session: SessionDep,
    team: CurrentTeam,
    update_id: uuid.UUID,
    window_days: int = Query(default=14, ge=1, le=90),
) -> Any:
    """Report rates before vs after a product update, overall and per theme.
    Describes what changed after the update; it does not claim causation."""
    upd = session.get(ProductUpdate, update_id)
    if not upd or upd.team_id != team.id:
        raise HTTPException(status_code=404, detail="Product update not found")
    rows = _rows(session, team.id)
    start = min((r.received_at for r in rows), default=None)
    end = max((r.received_at for r in rows), default=None)

    def row(name: str, tid: uuid.UUID | None, subset: list[tr.Row]) -> tuple:
        im = tr.impact(subset, upd.released_at, window_days, start, end)
        return im, ImpactRow(
            theme_id=tid,
            name=name,
            before=im.before.count,
            after=im.after.count,
            before_per_day=round(im.before_per_day, 2),
            after_per_day=round(im.after_per_day, 2),
            before_negative_share=round(im.before.negative_share, 2),
            after_negative_share=round(im.after.negative_share, 2),
            verdict=im.verdict,
        )

    overall_im, overall = row("All feedback", None, rows)
    per_theme = []
    for t in session.exec(
        select(Theme).where(Theme.team_id == team.id).order_by(col(Theme.size).desc())
    ).all():
        _, r = row(t.name, t.id, [x for x in rows if x.theme_id == t.id])
        if r.before or r.after:
            per_theme.append(r)
    return ImpactReport(
        update_id=upd.id,
        title=upd.title,
        released_at=upd.released_at,
        window_days=window_days,
        before_days=round(overall_im.before_days, 1),
        after_days=round(overall_im.after_days, 1),
        overall=overall,
        themes=per_theme,
        note=overall_im.note,
    )
