# ruff: noqa: T201  (command-line script: printing is its output)
"""Memory eval: what does Hindsight recall add? Also checks team isolation.

Two fresh teams get identical data (period 1, then period 2). Team ON analyses
with Hindsight recall; team OFF runs the exact same pipeline with recall
switched off. Each team has its own new memory bank, deleted at the end.

Ground truth comes from the database, not the LLM: a theme "existed before"
if it has feedback dated in period 1. For those themes we check whether the
agent's period-2 explanation recognises it as previously seen.

  uv run python scripts/eval_memory.py      # writes docs/EVAL.md
"""

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, select

from app.core.config import settings
from app.core.db import engine
from app.models import Feedback, Insight, Team, Theme, UploadBatch
from app.services.memory import hindsight_client, recall_memories
from app.services.pipeline import analyse, load_csv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "demo"
P2_START = datetime(2026, 1, 19, tzinfo=UTC)
SEEN = re.compile(
    r"\b(seen before|previously|earlier|again|recurr\w*|continues?|still|persist\w*|"
    r"rose|risen|up from|increase\w*|more than before|was reported)\b",
    re.I,
)
FIRST = re.compile(r"first time|not seen before|new issue|newly", re.I)


def run_team(s: Session, label: str, use_memory: bool, tag: str) -> Team:
    team = Team(name=f"eval {label}", hindsight_bank_id=f"eval-{tag}-{label}")
    s.add(team)
    s.commit()
    settings.USE_MEMORY = use_memory
    for f in ("period1_jan.csv", "period2_late_jan.csv"):
        load_csv(s, team.id, DATA / f)
        print(f"  [{label}] {f}: {analyse(s, team.id)}")
    return team


def period2_insights(s: Session, team: Team) -> list[Insight]:
    rows = s.exec(
        select(Insight).where(Insight.team_id == team.id).order_by(Insight.created_at)
    ).all()
    last_run = rows[-1].run_id
    return [i for i in rows if i.run_id == last_run]


def existed_before(s: Session, theme_id: uuid.UUID) -> bool:
    return (
        s.exec(
            select(Feedback.id).where(
                Feedback.theme_id == theme_id, Feedback.received_at < P2_START
            )
        ).first()
        is not None
    )


def score(s: Session, insights: list[Insight]) -> dict:
    old = [i for i in insights if i.theme_id and existed_before(s, i.theme_id)]
    new = [i for i in insights if i not in old]
    hit = [
        i
        for i in old
        if SEEN.search(i.what_changed) and not FIRST.search(i.what_changed)
    ]
    false_seen = [
        i
        for i in new
        if SEEN.search(i.what_changed) and not FIRST.search(i.what_changed)
    ]
    return {
        "insights": len(insights),
        "recurring_themes": len(old),
        "recognised": len(hit),
        "new_themes": len(new),
        "new_called_seen": len(false_seen),
        "with_recommendation": sum(1 for i in insights if i.recommendation),
        "recalled_avg": round(
            sum(len(i.recalled) for i in insights) / max(1, len(insights)), 1
        ),
        "rows": insights,
    }


def cleanup(s: Session, teams: list[Team]) -> None:
    c = hindsight_client()
    for t in teams:
        for m in (Insight, Feedback, Theme, UploadBatch):
            for r in s.exec(select(m).where(m.team_id == t.id)).all():
                s.delete(r)
        s.commit()
        s.delete(t)
        s.commit()
        if c:
            try:
                c.delete_bank(t.hindsight_bank_id)
            except Exception:
                pass
    if c:
        c.close()


def main() -> None:
    tag = uuid.uuid4().hex[:6]
    original = settings.USE_MEMORY
    with Session(engine) as s:
        teams: list[Team] = []
        try:
            print("Running memory ON")
            on = run_team(s, "on", True, tag)
            teams.append(on)
            print("Running memory OFF")
            off = run_team(s, "off", False, tag)
            teams.append(off)
            settings.USE_MEMORY = original
            a, b = score(s, period2_insights(s, on)), score(s, period2_insights(s, off))

            # Isolation: team OFF's bank must not return team ON's memories.
            c = hindsight_client()
            leak = recall_memories(c, off.hindsight_bank_id, "slow login") if c else []
            own = recall_memories(c, on.hindsight_bank_id, "slow login") if c else []
            if c:
                c.close()
            on_docs = {m.get("document_id") for m in own if m.get("document_id")}
            leaked = [m for m in leak if m.get("document_id") in on_docs]
            db_leak = s.exec(
                select(Feedback.id)
                .where(Feedback.team_id == off.id)
                .where(
                    Feedback.theme_id.in_(
                        select(Theme.id).where(Theme.team_id == on.id)
                    )  # type: ignore[union-attr]
                )
            ).first()

            report = render(a, b, len(leaked), db_leak is not None, tag)
            (ROOT / "docs" / "EVAL.md").write_text(report)
            (ROOT / "docs" / "eval.json").write_text(
                json.dumps(
                    as_json(a, b, len(leaked), db_leak is not None, tag), indent=2
                )
            )
            print(report)
        finally:
            settings.USE_MEMORY = original
            cleanup(s, teams)


def as_json(a: dict, b: dict, leaked: int, db_leak: bool, tag: str) -> dict:
    def side(x: dict) -> dict:
        return {k: v for k, v in x.items() if k != "rows"}

    off_by_name = {i.theme_name: i for i in b["rows"]}
    pairs = []
    for i in a["rows"]:
        o = off_by_name.get(i.theme_name)
        pairs.append(
            {
                "theme": i.theme_name,
                "status": i.status,
                "recalled": len(i.recalled),
                "on": i.what_changed,
                "off": o.what_changed if o else None,
            }
        )
    return {
        "run": tag,
        "ran_at": datetime.now(UTC).isoformat(),
        "on": side(a),
        "off": side(b),
        "hindsight_leaks": leaked,
        "db_leak": db_leak,
        "pairs": pairs,
    }


def pct(x: int, n: int) -> str:
    return f"{x}/{n} ({round(100 * x / n) if n else 0}%)"


def render(a: dict, b: dict, leaked: int, db_leak: bool, tag: str) -> str:
    lines = [
        "# Memory eval (generated by backend/scripts/eval_memory.py)",
        "",
        f"Run `{tag}` on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. Synthetic demo data: period 1 then period 2,",
        "loaded into two fresh teams with separate new Hindsight banks. Identical pipeline; only",
        "Hindsight recall differs. Ground truth for 'recurring theme' = theme has feedback dated",
        "in period 1 (from the database). 'Recognised' = the period-2 explanation says it was seen",
        "before (keyword check, so it is approximate).",
        "",
        "| Metric | Memory ON | Memory OFF |",
        "|---|---|---|",
        f"| Insights in period 2 | {a['insights']} | {b['insights']} |",
        f"| Recurring themes recognised as seen before | {pct(a['recognised'], a['recurring_themes'])} | {pct(b['recognised'], b['recurring_themes'])} |",
        f"| New themes wrongly called 'seen before' | {pct(a['new_called_seen'], a['new_themes'])} | {pct(b['new_called_seen'], b['new_themes'])} |",
        f"| Memories recalled per insight (avg) | {a['recalled_avg']} | {b['recalled_avg']} |",
        f"| Insights with an evidence-backed recommendation | {a['with_recommendation']} | {b['with_recommendation']} |",
        "",
        "Trend numbers (counts, periods, negative share) are computed in code and are identical",
        "in both runs; memory only changes what the agent can say about history.",
        "",
        "## Isolation",
        f"- Hindsight: memories from team ON returned by team OFF's bank: **{leaked}**",
        f"- Database: team OFF feedback linked to team ON themes: **{'yes' if db_leak else 'none'}**",
        "",
        "## Period-2 explanations, side by side (recurring themes)",
    ]
    off_by_name = {i.theme_name: i for i in b["rows"]}
    for i in a["rows"]:
        lines += [
            f"### {i.theme_name} ({i.status.replace('_', ' ')})",
            f"- **ON** (recalled {len(i.recalled)}): {i.what_changed}",
        ]
        o = off_by_name.get(i.theme_name)
        if o:
            lines.append(f"- **OFF**: {o.what_changed}")
        lines.append("")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
