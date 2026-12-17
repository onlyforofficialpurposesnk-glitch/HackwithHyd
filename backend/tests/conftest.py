# ruff: noqa: E402  (DATABASE_URL must be set before app modules are imported)
import os
from pathlib import Path

from dotenv import dotenv_values

# Run tests against a separate "app_test" database so the template's teardown
# (which deletes all users) never touches the real dev data.
_url = os.environ.get("DATABASE_URL") or dotenv_values(
    Path(__file__).resolve().parents[2] / ".env"
).get("DATABASE_URL", "")
if _url.rstrip("/").endswith("/app"):
    os.environ["DATABASE_URL"] = _url.rstrip("/")[: -len("/app")] + "/app_test"

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
from app.models import Feedback, Item, ProductUpdate, Team, Theme, UploadBatch, User
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers


def _prepare_test_database() -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    url = engine.url
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        ).first()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[1] / "app" / "alembic")
    )
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    assert engine.url.database == "app_test", "tests must not run on the dev database"
    _prepare_test_database()
    with Session(engine) as session:
        init_db(session)
        yield session
        for model in (Feedback, Theme, UploadBatch, ProductUpdate, Item, User, Team):
            session.execute(delete(model))
        session.commit()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )


@pytest.fixture(autouse=True)
def no_live_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call Groq or Hindsight for real."""
    import app.api.routes.feedback as feedback_routes

    monkeypatch.setattr(feedback_routes, "run_analysis_job", lambda team_id: None)
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)
    monkeypatch.setattr(settings, "HINDSIGHT_API_KEY", None)
