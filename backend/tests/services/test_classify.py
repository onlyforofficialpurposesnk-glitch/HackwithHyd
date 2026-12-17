import json

from sqlmodel import Session, select

from app.models import Feedback, Team
from app.services import classify as c


def _answer(items, category="performance"):
    return json.dumps(
        {
            "results": [
                {
                    "id": i["id"],
                    "category": category,
                    "sentiment": "negative",
                    "issue": "Slow Login On Mobile Devices Every Single Morning Again",
                }
                for i in items
            ]
        }
    )


def test_parse_rejects_bad_labels_and_unknown_ids() -> None:
    raw = json.dumps(
        {
            "results": [
                {"id": "a", "category": "bug", "sentiment": "negative", "issue": "x"},
                {"id": "b", "category": "angry", "sentiment": "negative"},
                {"id": "zzz", "category": "bug", "sentiment": "negative"},
            ]
        }
    )
    out = c.parse_labels(raw, {"a", "b"})
    assert set(out) == {"a"}
    assert c.parse_labels("not json", {"a"}) == {}


def test_issue_is_trimmed_to_eight_words() -> None:
    labels = c.classify_items(
        [("1", "login slow")], call=lambda m, items: _answer(items)
    )
    assert labels["1"].issue == "slow login on mobile devices every single morning"


def test_rate_limit_retries_then_falls_back() -> None:
    calls = []

    def flaky(model, items):
        calls.append(model)
        if model == c.settings.GROQ_MODEL_PRIMARY:
            raise c.GroqError("retryable 429|0")
        return _answer(items, "bug")

    labels = c.classify_items([("1", "it crashes")], call=flaky, sleep=lambda s: None)
    assert labels["1"].category == "bug"
    assert calls.count(c.settings.GROQ_MODEL_PRIMARY) == c.MAX_ATTEMPTS_PER_MODEL
    assert calls[-1] == c.settings.GROQ_MODEL_FALLBACK


def test_no_key_fails_without_guessing() -> None:
    assert c.classify_items([("1", "anything")], sleep=lambda s: None) == {}


def test_analyse_team_marks_done_and_failed(db: Session) -> None:
    team = Team(name="t-classify", hindsight_bank_id="test-classify")
    db.add(team)
    db.commit()
    for i, txt in enumerate(
        ["Login is slow every morning", "Crash when exporting PDF"]
    ):
        db.add(Feedback(team_id=team.id, text=txt, text_hash=f"h{i}-classify"))
    db.commit()

    def fake(items):  # labels only the first item, even on retry
        return {
            i: c.Label("performance", "negative", "slow login")
            for i, t in items
            if "Login" in t
        }

    assert c.analyse_team(db, team.id, classify=fake) == {"done": 1, "failed": 1}
    rows = db.exec(select(Feedback).where(Feedback.team_id == team.id)).all()
    statuses = sorted(r.analysis_status for r in rows)
    assert statuses == ["done", "failed"]
    done = next(r for r in rows if r.analysis_status == "done")
    assert done.category == "performance" and done.analysed_at is not None
    for r in rows:
        db.delete(r)
    db.delete(team)
    db.commit()
