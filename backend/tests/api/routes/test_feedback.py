from fastapi.testclient import TestClient

from app.core.config import settings

API = settings.API_V1_STR
CSV = (
    b"feedback,date,source\n"
    b"Login is slow after the update,2026-02-01,app\n"
    b"Login is SLOW after the update!,2026-02-02,app\n"
    b"Please add CSV export for reports,2026-02-03,web\n"
    b"test,2026-02-03,web\n"
)


def test_upload_clean_dedupe_and_list(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    files = {"file": ("feedback.csv", CSV, "text/csv")}
    r = client.post(
        f"{API}/feedback/upload", headers=superuser_token_headers, files=files
    )
    assert r.status_code == 201, r.text
    batch = r.json()["batch"]
    assert (batch["rows_total"], batch["rows_kept"]) == (4, 2)
    assert batch["rows_duplicate"] == 1 and batch["rows_junk"] == 1

    # Same file again: nothing new is stored.
    r = client.post(
        f"{API}/feedback/upload", headers=superuser_token_headers, files=files
    )
    assert r.json()["batch"]["rows_kept"] == 0

    r = client.get(f"{API}/feedback/?q=login", headers=superuser_token_headers)
    assert r.json()["count"] == 1
    assert r.json()["data"][0]["analysis_status"] == "pending"


def test_manual_feedback_and_errors(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    h = superuser_token_headers
    body = {"text": "Notifications arrive twice on Android"}
    assert client.post(f"{API}/feedback/", headers=h, json=body).status_code == 201
    assert client.post(f"{API}/feedback/", headers=h, json=body).status_code == 409
    assert (
        client.post(f"{API}/feedback/", headers=h, json={"text": "ok"}).status_code
        == 422
    )
    bad = {"file": ("notes.pdf", b"x", "application/pdf")}
    assert (
        client.post(f"{API}/feedback/upload", headers=h, files=bad).status_code == 422
    )
    assert client.get(f"{API}/feedback/?category=nope", headers=h).status_code == 422


def test_teams_cannot_see_each_other(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    secret = {"text": "Only the admin team should see this complaint"}
    client.post(f"{API}/feedback/", headers=superuser_token_headers, json=secret)
    r = client.get(f"{API}/feedback/?q=admin team", headers=normal_user_token_headers)
    assert r.status_code == 200 and r.json()["count"] == 0
    r = client.get(f"{API}/feedback/batches", headers=normal_user_token_headers)
    assert r.json() == []


def test_product_updates(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    h = superuser_token_headers
    body = {"title": "Faster login", "released_at": "2026-02-10T00:00:00Z"}
    assert (
        client.post(f"{API}/product-updates/", headers=h, json=body).status_code == 201
    )
    r = client.get(f"{API}/product-updates/", headers=h)
    assert r.json()["count"] >= 1 and r.json()["data"][0]["title"] == "Faster login"


def test_analysis_status_endpoint(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    h = superuser_token_headers
    r = client.get(f"{API}/feedback/analysis", headers=h)
    assert r.status_code == 200 and r.json()["pending"] >= 1
    r = client.post(f"{API}/feedback/analysis", headers=h)
    assert r.status_code == 202 and set(r.json()) >= {"pending", "done", "failed"}


def test_themes_endpoint_is_team_scoped(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    r = client.get(f"{API}/themes/", headers=normal_user_token_headers)
    assert r.status_code == 200 and r.json()["count"] == 0


def test_insight_endpoints(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    h = superuser_token_headers
    r = client.get(f"{API}/analytics", headers=h)
    assert r.status_code == 200 and r.json()["total"] >= 1
    # Nothing analysed in tests (Groq is mocked off), so trends say so clearly.
    assert client.get(f"{API}/trends", headers=h).status_code == 404
    upd = client.get(f"{API}/product-updates/", headers=h).json()["data"][0]
    r = client.get(f"{API}/product-updates/{upd['id']}/impact", headers=h)
    assert r.status_code == 200 and r.json()["overall"]["verdict"] == "no_data_after"


def test_memory_endpoints_without_key(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    h = superuser_token_headers
    r = client.get(f"{API}/memory/status", headers=h)
    assert r.status_code == 200 and r.json()["configured"] is False
    assert client.get(f"{API}/memory/recall?q=login", headers=h).status_code == 503
    assert client.get(f"{API}/memory/insights", headers=h).json()["count"] == 0
    assert client.get(f"{API}/recommendations", headers=h).json() == []


def test_eval_results_endpoint(
    client: TestClient, normal_user_token_headers: dict[str, str], tmp_path, monkeypatch
) -> None:
    from app.api.routes import memory as memory_routes

    monkeypatch.setattr(memory_routes, "EVAL_FILE", tmp_path / "missing.json")
    r = client.get(f"{settings.API_V1_STR}/eval", headers=normal_user_token_headers)
    assert r.status_code == 404
    assert client.get(f"{settings.API_V1_STR}/eval").status_code == 401
