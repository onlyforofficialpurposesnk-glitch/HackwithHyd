# ruff: noqa: T201  (command-line script: printing is its output)
"""Smoke test for the two external AI services. Never prints keys.

Run from backend/:  uv run python scripts/smoke_ai.py
"""

import os
import sys
import uuid
from pathlib import Path

import httpx
from dotenv import dotenv_values

env = {**dotenv_values(Path(__file__).resolve().parents[2] / ".env"), **os.environ}
ok = True


def check(name: str, fn) -> None:
    global ok
    try:
        print(f"{name}: OK - {fn()}")
    except Exception as e:  # report the type and status only, never headers
        ok = False
        status = getattr(getattr(e, "response", None), "status_code", "")
        print(
            f"{name}: FAILED - {type(e).__name__} {status} {getattr(e, 'body', None) or str(e)[:200]}"
        )


def groq() -> str:
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {env['GROQ_API_KEY']}"},
        json={
            "model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
            "max_tokens": 300,
            "reasoning_effort": "low",
        },
        timeout=60,
    )
    r.raise_for_status()
    return f"model replied {r.json()['choices'][0]['message']['content'].strip()!r}"


def hindsight() -> str:
    from hindsight_client import Hindsight

    client = Hindsight(
        base_url=env.get("HINDSIGHT_BASE_URL") or "https://api.hindsight.ai",
        api_key=env["HINDSIGHT_API_KEY"],
    )
    bank = f"smoke-{uuid.uuid4().hex[:8]}"
    client.retain(
        bank_id=bank,
        content="Smoke test: customers reported slow login in week 1.",
    )
    res = client.recall(bank_id=bank, query="What did customers report about login?")
    n = len(getattr(res, "results", None) or [])
    client.delete_bank(bank)  # clean up the throwaway test bank
    return f"retained and recalled from bank {bank} ({n} memories returned), then deleted it"


check("Groq", groq)
check("Hindsight", hindsight)
sys.exit(0 if ok else 1)
