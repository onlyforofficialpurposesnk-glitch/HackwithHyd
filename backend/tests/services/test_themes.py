import numpy as np
from sqlmodel import Session, select

from app.models import Feedback, Team, Theme
from app.services import themes as th

AXES = {"login": 0, "export": 1, "dark": 2, "pay": 3}


def fake_embed(texts):
    out = []
    for t in texts:
        v = np.full(384, 0.01, dtype=np.float32)
        for word, ax in AXES.items():
            if word in t:
                v[ax] = 1.0
        if "otp" in t:  # borderline: mostly login, partly something else
            v[0], v[4] = 0.75, 0.66
        out.append(v / np.linalg.norm(v))
    return np.array(out)


def _add(db, team, issue, n):
    f = Feedback(
        team_id=team.id,
        text=issue,
        text_hash=f"{issue}-{n}",
        issue=issue,
        analysis_status="done",
        category="bug",
        sentiment="negative",
    )
    db.add(f)
    return f


def test_grouping_naming_and_borderline(db: Session) -> None:
    team = Team(name="t-themes", hindsight_bank_id="test-themes")
    db.add(team)
    db.commit()
    for n, issue in enumerate(["slow login", "login takes ages", "export crash"]):
        _add(db, team, issue, n)
    db.commit()

    def named(groups):
        return {g["id"]: f"Theme {g['issues'][0]}" for g in groups}

    r = th.assign_themes(
        db, team.id, embed_fn=fake_embed, judge=lambda p: {}, namer=named
    )
    assert r == {"themed": 3, "new_themes": 2}
    login = db.exec(
        select(Theme).where(Theme.team_id == team.id, Theme.size == 2)
    ).one()
    assert login.name == "Theme slow login"

    # Second run: an exact match joins; a borderline one is judged by "Groq".
    _add(db, team, "login broken again", 10)
    _add(db, team, "login otp loop", 11)
    _add(db, team, "dark mode please", 12)
    db.commit()
    asked = []

    def judge(pairs):
        asked.extend(pairs)
        return {p["id"]: True for p in pairs}

    r = th.assign_themes(
        db, team.id, embed_fn=fake_embed, judge=judge, namer=lambda g: {}
    )  # namer down -> fallback name
    assert r == {"themed": 3, "new_themes": 1}
    assert len(asked) == 1 and asked[0]["theme"] == "Theme slow login"
    db.refresh(login)
    assert login.size == 4
    dark = db.exec(
        select(Theme).where(
            Theme.team_id == team.id, Theme.size == 1, Theme.name == "Dark Mode Please"
        )
    ).one()
    assert dark is not None

    for f in db.exec(select(Feedback).where(Feedback.team_id == team.id)).all():
        db.delete(f)
    for t in db.exec(select(Theme).where(Theme.team_id == team.id)).all():
        db.delete(t)
    db.delete(team)
    db.commit()
