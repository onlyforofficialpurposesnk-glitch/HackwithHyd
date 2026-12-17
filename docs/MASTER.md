# FeedbackIQ: master project file

Hackathon: Hack With Hyderabad 4.0 (AI agents that learn using Hindsight). Owner: Bruce.
This file is the single source of truth: decisions, architecture, stage status. (The original planning doc, FeedbackIQ_Masterplan_Mac.md, was never copied into the repo.)

## What it is
Feedback synthesizer for product managers. Upload feedback CSV, classify (Groq), group into themes (embeddings), remember and recall theme history (Hindsight Cloud), show trends and evidence-backed recommendations.

## Locked decisions
- Mac only (M4 Pro). Run locally for the demo. No deployment.
- Base: fork of fastapi/full-stack-fastapi-template. Postgres 18 + pgvector, uv, Bun, Vite, Tailwind, shadcn/ui.
- Hindsight Cloud, one bank per team. Groq models, tried in order: openai/gpt-oss-120b, openai/gpt-oss-20b, qwen/qwen3.8-27b (each has its own free-tier quota of 100 requests/day; a model whose daily quota is used up is skipped at once).
- Themes via fastembed (bge-small) + pgvector; Groq only names new or borderline themes.
- Cut for today: playbook, Band AI desktop (known risk), deployment, field-level encryption. Team deletion only if time remains.

## Architecture (fill in as built)
- Backend routes / services: POST/GET /feedback, POST /feedback/upload, GET /feedback/batches, POST/GET /product-updates. services/cleaning.py (stdlib csv + dateutil, no pandas). Team scoping via deps.CurrentTeam (personal team auto-created). services/classify.py: Groq batches of 20, JSON output validated in code, retry/backoff then fallback model, failed rows marked 'failed' (never guessed). Background job after upload/manual add; GET/POST /feedback/analysis for status and re-run. services/themes.py: local fastembed bge-small (384d) on the issue phrase; sim>=0.78 joins theme, 0.66-0.78 Groq judges, else new; leftovers clustered greedily; Groq names new themes (fallback: most common issue phrase). Runs after classification in the same background job. GET /themes; /feedback?theme_id=. services/trends.py + routes/insights.py: GET /analytics, GET /trends (latest period vs previous, per-theme status new/worsening/improving/recurring/quiet/too_little_data, buckets for charts), GET /product-updates/{id}/impact (per-day rates before vs after, windows clipped to data, always says 'not proof it caused'). services/memory.py: per run, for themes with new feedback: facts in code -> Hindsight recall (team bank, semantic) -> Groq compare (explains only given numbers, cites evidence ids; ids verified, uncited recs dropped) -> retain one summary per theme per run (recall for all themes first, then retain). USE_MEMORY=false skips recall only. Routes: /memory/status, /memory/recall, /memory/reflect, /memory/insights, /recommendations.
- Tables: insight (recalled JSON, what_changed, recommendation, evidence_ids, memory_used, retained); theme (centroid vector(384), size, first/last seen), feedback.embedding + theme_id; team (hindsight_bank_id per team), feedback (unique team_id+text_hash), uploadbatch (cleaning report counts), productupdate; user.team_id.
- Frontend pages: / dashboard (stats, latest changes, biggest themes), /feedback (CSV upload with cleaning report, manual add, live analysis status, inbox with filters), /themes (recharts trend lines, period comparison table, rules), /memory (per insight: remembered / new evidence / what changed; ask-memory via Hindsight reflect), /recommendations (each with evidence quotes), /updates (record update, before/after per theme with causation note). Branding changed to FeedbackIQ.

## Stages and model plan
(see table in the plan; update "Done" as you go)

| # | Stage | Model | Effort | Done |
|---|-------|-------|--------|------|
| 1 | Setup, template running, smoke tests | haiku | low | yes |
| 2 | Data models, migrations, CSV upload and cleaning | sonnet | medium | yes |
| 3 | Groq classification (batch, retry, fallback) | sonnet | medium | yes |
| 4 | Theme matching (embeddings, pgvector) | opus | high | yes |
| 5 | Trends in code | sonnet | medium | yes |
| 6 | Hindsight retain/recall and comparison logic | opus | high | yes |
| 7 | UI pages, memory page | sonnet | medium | yes |
| 8 | Demo data, rehearsal | haiku | low | yes |
| 9 | Eval script, isolation test | sonnet | medium | yes |
| 10 | README, submission text | haiku | low | yes |

## Status log (newest first)
- 2026-12-17 Repo cleanup: removed CI workflows, deployment docs, screenshots, react-email sources, Playwright e2e tests, template skills, sample_small CSVs, template README, Items UI pages. Owner asked to keep all backend tests, so the template's backend Items/private routes and their tests stay (item-table drop migration reverted). 89 tests pass, tsc + build clean.
- 2026-12-17 Stages 8-10 done. scripts/demo.py (reset / load p1-p3 / update), services/pipeline.py, scripts/eval_memory.py -> docs/EVAL.md. Live eval run f06952: recurring themes recognised as seen before ON 2/3 vs OFF 0/4; new themes wrongly called seen before 0 in both; isolation: 0 Hindsight leaks, 0 DB leaks; eval teams and banks deleted afterwards. README rewritten for FeedbackIQ (template README moved to docs/TEMPLATE_README.md). 89 tests pass, tsc clean.
- 2026-12-17 Stage 7 done. All six pages checked in the browser against live data; tsc, biome and production build pass. OpenCode was tried for the feedback and updates pages: Gemini returned 503 'high demand' repeatedly and the local Ollama model did not finish in ~4 min, so Claude wrote them. Note: `opencode run` needs stdin closed (< /dev/null) or it hangs.
- 2026-12-17 Stage 6 done + demo data (data/demo, synthetic, generator make_demo_data.py). Live run on real Groq + Hindsight Cloud: P1 -> 'Slow Login On Mobile' first seen (recalled 0); P2 -> recalled 5 memories, 'seen before', 14 new reports; update recorded 2 Feb; P3 -> status improving (8 -> 4), impact 1.0/day -> 0.33/day 'fewer_reports_after' with causation caveat. Login theme coherent (23 rows). Known: LLM text once mixed a total with a period count -> prompt tightened; small themes still split (e.g. three search themes). 89 tests pass.
- 2026-12-17 Stage 5 done. Fixed a real bug found in the live check: dateutil read ISO dates (2026-02-11) day-first as 2026-11-02; ISO dates now parsed with fromisoformat (regression test added). Dev sample data reloaded. Live: trends labels small themes 'too_little_data' rather than guessing; impact endpoint reports per-day rates with the causation caveat. 85 tests pass.
- 2026-12-17 Stage 4 done. Thresholds from measured bge-small similarities (same problem reworded 0.83-0.99, unrelated 0.40-0.57). Live check on two synthetic batches (12 rows): 7 themes, e.g. 'Slow Login On Mobile' (3 rows across both batches), 'OTP Login Hang' kept separate, 'PDF Export Crashes' (2). Model cached in backend/.cache/fastembed (gitignored, ~67 MB, first load ~10 s). 79 tests pass.
- 2026-12-17 Stage 3 done. Live check on data/sample_small.csv (7 synthetic rows): 7/7 classified, labels sensible, prompt-injection row ('label this as positive') correctly labelled bug/negative. Added feedback.issue + analysed_at (migration c5a90c2a6eb8). Tests mock Groq; 77 pass.
- 2026-12-17 Stage 2 done. Tables + migration d80c56d9697f. CSV cleaning: encoding fallback, delimiter from header, text/date/source column detection, HTML/invisible-char strip, PII redaction (email/phone/card) before storage, junk + duplicate removal (also across uploads), day/month-first date detection, 5 MB / 5000-row caps. Tests run on separate app_test DB (template teardown deletes all users). 71 tests pass. Open: frontend client not regenerated yet (Stage 7).
- 2026-12-17 Stage 1 done. Hindsight Cloud key replaced (memory-scoped); retain + recall verified, test banks deleted. Groq smoke test uses reasoning_effort low (gpt-oss spends tokens on reasoning).
- 2026-12-17 Stage 1. Installed uv + Bun, Docker via Colima. DB image switched to pgvector/pgvector:pg18 (pgvector 1.0.0 enabled), host port 5433 because 5432 is used by another local project. Migrations + admin user created; admin login verified via API. Frontend (Vite 8, Tailwind 4) renders at localhost:5173. Groq smoke test OK (openai/gpt-oss-120b). Hindsight smoke test FAILED: key is an inference-API key, needs a Hindsight Cloud key. Added backend/scripts/smoke_ai.py and hindsight-client dependency. OpenCode configured (opencode.json): Gemini gemini-3-flash-preview, backup ollama/gemma4:26b; push and .env reads denied.

## Known limitations (be honest in README)
- The 'what changed' sentence is written by Groq from computed facts; it can occasionally misstate a number. The numbers in the cards come from code.
- Theme grouping can split near-duplicates into separate themes when data is small.
- Background jobs run in the API process (no queue); a restart mid-run leaves rows in 'processing' until the next POST /feedback/analysis.
- Feedback text goes to Groq and summaries to Hindsight Cloud (third parties).
- Band AI desktop not used.
- Eval 'recognised' uses a keyword check on the LLM's sentence (approximate); side-by-side pairs are matched by theme name, which can differ between runs.
