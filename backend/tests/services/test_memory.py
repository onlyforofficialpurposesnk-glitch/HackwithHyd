import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from app.models import Feedback, Insight, Team, Theme
from app.services import memory as mem


class FakeHindsight:
    def __init__(self):
        self.store: list[dict] = []
        self.recalls = 0

    def retain(self, bank_id, content, **kw):
        self.store.append({"bank": bank_id, "text": content, **kw})

    def recall(self, bank_id, query, **kw):
        self.recalls += 1
        hits = [
            SimpleNamespace(
                text=m["text"],
                occurred_start=None,
                mentioned_at="",
                document_id=m.get("document_id"),
            )
            for m in self.store
            if m["bank"] == bank_id
        ]
        return SimpleNamespace(results=hits)

    def reflect(self, bank_id, query, **kw):
        return SimpleNamespace(text="ok")


@pytest.fixture()
def team_with_theme(db: Session):
    team = Team(name="t-mem", hindsight_bank_id=f"test-{uuid.uuid4().hex[:8]}")
    db.add(team)
    db.commit()
    theme = Theme(team_id=team.id, name="Slow Login", centroid=[0.1] * 384, size=0)
    db.add(theme)
    db.commit()
    yield team, theme
    for m in (Insight, Feedback, Theme):
        for r in db.exec(select(m).where(m.team_id == team.id)).all():
            db.delete(r)
    db.delete(team)
    db.commit()


def _add(db, team, theme, n, day, tag):
    now = datetime.now(UTC)
    rows = []
    for i in range(n):
        f = Feedback(
            team_id=team.id,
            text=f"login slow {tag}{i}",
            text_hash=f"{tag}{i}{team.id}",
            issue="slow login",
            category="performance",
            sentiment="negative",
            analysis_status="done",
            analysed_at=now,
            theme_id=theme.id,
            received_at=datetime(2026, 2, 1, tzinfo=UTC) + timedelta(days=day, hours=i),
        )
        db.add(f)
        rows.append(f)
    theme.size += n
    theme.first_seen = theme.first_seen or rows[0].received_at
    theme.last_seen = rows[-1].received_at
    db.add(theme)
    db.commit()
    return rows


def test_recall_compare_retain_and_cited_ids(
    db: Session, team_with_theme, monkeypatch
) -> None:
    team, theme = team_with_theme
    monkeypatch.setattr(mem.settings, "USE_MEMORY", True)
    hs = FakeHindsight()
    seen_payloads = []

    def compare(payload):
        seen_payloads.append(payload)
        ids = [e["id"] for e in payload["evidence"]]
        return {
            "what_changed": "x",
            "recommendation": "Fix login",
            "evidence_ids": ids[:1] + ["not-a-real-id"],
            "confidence": "medium",
        }

    t1 = datetime.now(UTC) - timedelta(seconds=1)
    _add(db, team, theme, 2, 0, "a")
    r = mem.process_run(db, team.id, t1, client=hs, compare=compare)
    assert r == {"insights": 1, "retained": 1}
    assert seen_payloads[0]["remembered"] == []  # nothing to recall yet
    assert len(hs.store) == 1 and "Slow Login" in hs.store[0]["text"]

    t2 = datetime.now(UTC)
    _add(db, team, theme, 5, 8, "b")
    mem.process_run(db, team.id, t2, client=hs, compare=compare)
    assert len(seen_payloads[1]["remembered"]) == 1  # recalled the first summary
    latest = db.exec(
        select(Insight)
        .where(Insight.team_id == team.id)
        .order_by(Insight.created_at.desc())
    ).first()
    assert latest.memory_used and latest.recalled
    assert latest.status == "worsening" and latest.new_reports == 5
    assert latest.evidence_ids and "not-a-real-id" not in latest.evidence_ids


def test_memory_off_skips_recall_only(
    db: Session, team_with_theme, monkeypatch
) -> None:
    team, theme = team_with_theme
    monkeypatch.setattr(mem.settings, "USE_MEMORY", False)
    hs = FakeHindsight()
    t = datetime.now(UTC) - timedelta(seconds=1)
    _add(db, team, theme, 3, 0, "c")
    r = mem.process_run(db, team.id, t, client=hs, compare=lambda p: None)
    assert hs.recalls == 0 and r["insights"] == 1
    ins = db.exec(select(Insight).where(Insight.team_id == team.id)).one()
    assert not ins.memory_used and ins.recommendation is None
    assert "First time" in ins.what_changed  # code fallback when Groq is down


def test_uncited_recommendation_dropped(db: Session, team_with_theme) -> None:
    team, theme = team_with_theme
    t = datetime.now(UTC) - timedelta(seconds=1)
    _add(db, team, theme, 2, 0, "d")
    mem.process_run(
        db,
        team.id,
        t,
        client=FakeHindsight(),
        compare=lambda p: {
            "what_changed": "y",
            "recommendation": "Do X",
            "evidence_ids": [],
        },
    )
    ins = db.exec(select(Insight).where(Insight.team_id == team.id)).one()
    assert ins.recommendation is None
