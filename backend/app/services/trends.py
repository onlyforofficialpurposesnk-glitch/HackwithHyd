"""Trend maths. Pure functions over (theme_id, received_at, sentiment) rows.

All numbers shown in the product come from here, never from the LLM.
The rules are deliberately simple and conservative so they can be explained:

Theme status, comparing two equal-length periods (previous vs current):
  new            - no reports before, some now
  worsening      - at least 1.5x as many reports and at least 2 more,
                   or negative share up by 20+ points with 3+ reports now
  improving      - at most half as many reports and at least 2 fewer
  quiet          - reports before, none now
  recurring      - reported in both periods without a big change
  too_little_data- fewer than 4 reports across both periods
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_REPORTS = 4


@dataclass(frozen=True)
class Row:
    theme_id: uuid.UUID | None
    received_at: datetime
    sentiment: str | None


@dataclass
class Window:
    count: int = 0
    negative: int = 0

    @property
    def negative_share(self) -> float:
        return self.negative / self.count if self.count else 0.0


def window(rows: list[Row], start: datetime, end: datetime) -> Window:
    w = Window()
    for r in rows:
        if start <= r.received_at < end:
            w.count += 1
            w.negative += r.sentiment == "negative"
    return w


def classify_change(prev: Window, cur: Window) -> str:
    if prev.count + cur.count < MIN_REPORTS:
        if prev.count == 0 and cur.count > 0:
            return "new"
        return "too_little_data"
    if prev.count == 0:
        return "new"
    if cur.count == 0:
        return "quiet"
    if (cur.count >= 1.5 * prev.count and cur.count - prev.count >= 2) or (
        cur.count >= 3 and cur.negative_share - prev.negative_share >= 0.2
    ):
        return "worsening"
    if cur.count <= 0.5 * prev.count and prev.count - cur.count >= 2:
        return "improving"
    return "recurring"


def buckets(rows: list[Row], start: datetime, end: datetime, days: int) -> list[dict]:
    """Equal-length buckets from start to end (last one may be shorter)."""
    out = []
    step = timedelta(days=days)
    t = start
    while t < end:
        w = window(rows, t, min(t + step, end))
        out.append({"start": t, "count": w.count, "negative": w.negative})
        t += step
    return out


@dataclass
class Impact:
    before: Window
    after: Window
    before_days: float
    after_days: float
    verdict: str
    note: str

    @property
    def before_per_day(self) -> float:
        return self.before.count / self.before_days if self.before_days else 0.0

    @property
    def after_per_day(self) -> float:
        return self.after.count / self.after_days if self.after_days else 0.0


def impact(
    rows: list[Row],
    released_at: datetime,
    window_days: int,
    data_start: datetime | None,
    data_end: datetime | None,
) -> Impact:
    """Compare report rates before and after a product update.

    Windows are clipped to the period the data actually covers, and rates are
    per day so a short "after" window is not mistaken for an improvement.
    """
    w = timedelta(days=window_days)
    b_start = max(released_at - w, data_start or released_at - w)
    a_end = min(released_at + w, (data_end or released_at) + timedelta(seconds=1))
    before = window(rows, b_start, released_at)
    after = window(rows, released_at, a_end)
    b_days = max((released_at - b_start).total_seconds() / 86400, 0)
    a_days = max((a_end - released_at).total_seconds() / 86400, 0)
    caveat = (
        "This shows what changed after the update, not proof that it caused the change."
    )

    if a_days < 1:
        return Impact(
            before,
            after,
            b_days,
            a_days,
            "no_data_after",
            "There is no feedback dated after this update yet.",
        )
    if before.count + after.count < MIN_REPORTS:
        return Impact(
            before,
            after,
            b_days,
            a_days,
            "too_little_data",
            f"Fewer than {MIN_REPORTS} reports around this update. " + caveat,
        )
    rb = before.count / b_days if b_days else 0.0
    ra = after.count / a_days
    if rb and ra <= 0.5 * rb:
        verdict = "fewer_reports_after"
    elif ra >= 1.5 * rb and after.count - before.count * (a_days / max(b_days, 1)) >= 2:
        verdict = "more_reports_after"
    else:
        verdict = "no_clear_change"
    partial = (
        " The after-window is shorter than requested." if a_days < window_days else ""
    )
    return Impact(before, after, b_days, a_days, verdict, caveat + partial)
