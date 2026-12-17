# FeedbackIQ: master project file

Hackathon: Hack With Hyderabad 4.0 (AI agents that learn using Hindsight). Owner: Bruce.
Full plan: see FeedbackIQ_Masterplan_Mac.md (copy it into docs/ as PLAN.md). This file tracks decisions and status.

## What it is
Feedback synthesizer for product managers. Upload feedback CSV, classify (Groq), group into themes (embeddings), remember and recall theme history (Hindsight Cloud), show trends and evidence-backed recommendations.

## Locked decisions
- Mac only (M4 Pro). Run locally for the demo. No deployment.
- Base: fork of fastapi/full-stack-fastapi-template. Postgres 18 + pgvector, uv, Bun, Vite, Tailwind, shadcn/ui.
- Hindsight Cloud, one bank per team. Groq models: openai/gpt-oss-120b and qwen/qwen3-32b (fallback to each other).
- Themes via fastembed (bge-small) + pgvector; Groq only names new or borderline themes.
- Cut for today: playbook, Band AI desktop (known risk), deployment, field-level encryption. Team deletion only if time remains.

## Architecture (fill in as built)
- Backend routes / services:
- Tables:
- Frontend pages:

## Stages and model plan
(see table in the plan; update "Done" as you go)

| # | Stage | Model | Effort | Done |
|---|-------|-------|--------|------|
| 1 | Setup, template running, smoke tests | haiku | low | |
| 2 | Data models, migrations, CSV upload and cleaning | sonnet | medium | |
| 3 | Groq classification (batch, retry, fallback) | sonnet | medium | |
| 4 | Theme matching (embeddings, pgvector) | opus | high | |
| 5 | Trends in code | sonnet | medium | |
| 6 | Hindsight retain/recall and comparison logic | opus | high | |
| 7 | UI pages, memory page | sonnet | medium | |
| 8 | Demo data, rehearsal | haiku | low | |
| 9 | Eval script, isolation test | sonnet | medium | |
| 10 | README, submission text | haiku | low | |

## Status log (newest first)
- (empty)

## Known limitations (be honest in README)
- Feedback text goes to Groq and summaries to Hindsight Cloud (third parties).
- Band AI desktop not used.
