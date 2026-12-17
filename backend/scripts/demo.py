# ruff: noqa: T201  (command-line script: printing is its output)
"""Prepare the demo. Acts on the admin user's team only.

  uv run python scripts/demo.py reset          # delete this team's data + its Hindsight bank
  uv run python scripts/demo.py load p1        # load and analyse a period (p1, p2, p3)
  uv run python scripts/demo.py update         # record the synthetic 'Faster login' update (2 Feb)

Typical rehearsal: reset, load p1, then upload period2 and period3 in the UI.
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, delete, select

from app.api.deps import get_current_team
from app.core.config import settings
from app.core.db import engine
from app.models import Feedback, Insight, ProductUpdate, Theme, UploadBatch, User
from app.services.memory import hindsight_client
from app.services.pipeline import analyse, load_csv

DATA = Path(__file__).resolve().parents[2] / "data" / "demo"
FILES = {
    "p1": "period1_jan.csv",
    "p2": "period2_late_jan.csv",
    "p3": "period3_feb_after_update.csv",
}


def main() -> None:
    cmd = sys.argv[1:] or ["help"]
    with Session(engine) as s:
        admin = s.exec(select(User).where(User.email == settings.FIRST_SUPERUSER)).one()
        team = get_current_team(s, admin)
        if cmd[0] == "reset":
            for m in (Insight, Feedback, Theme, UploadBatch, ProductUpdate):
                s.exec(delete(m).where(m.team_id == team.id))
            s.commit()
            c = hindsight_client()
            if c:
                try:
                    c.delete_bank(team.hindsight_bank_id)
                except Exception:
                    pass  # bank did not exist yet
                c.close()
            print(f"Reset team data and memory bank {team.hindsight_bank_id}")
        elif cmd[0] == "load" and len(cmd) > 1 and cmd[1] in FILES:
            kept = load_csv(s, team.id, DATA / FILES[cmd[1]])
            print(f"Loaded {kept} rows from {FILES[cmd[1]]}; analysing...")
            print(analyse(s, team.id))
        elif cmd[0] == "update":
            s.add(
                ProductUpdate(
                    team_id=team.id,
                    title="Faster login service (synthetic demo)",
                    description="Login backend moved to a faster auth service.",
                    released_at=datetime(2026, 2, 2, tzinfo=UTC),
                )
            )
            s.commit()
            print("Recorded product update on 2026-02-02")
        else:
            print(__doc__)


if __name__ == "__main__":
    main()
