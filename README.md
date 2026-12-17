# FeedbackIQ

**An AI feedback synthesizer that remembers.** Built for Hack With Hyderabad 4.0, "AI Agents That Learn Using Hindsight".

Product teams upload customer feedback as a CSV. FeedbackIQ cleans it, classifies each item, groups items into recurring themes and tracks how those themes change over time. After every upload it **recalls what it learned before** from Hindsight Cloud, compares that with the new evidence, explains what changed, and saves an updated summary for next time. Every recommendation links to the customer feedback behind it.

> All data in `data/demo/` is **synthetic**, written for the demo. It is not real customer feedback.

## What happens to an upload

```
CSV ─► clean ─► classify ─► group into themes ─► compute trends ─► recall ─► compare ─► retain
       (local)   (Groq)      (local embeddings)    (code)          (Hindsight) (Groq)   (Hindsight)
```

1. **Clean** (`backend/app/services/cleaning.py`, local). Detects the encoding, separator, feedback/date/source columns and date style (day-first or month-first). Strips HTML and invisible characters. **Removes emails, phone numbers and card numbers before anything is stored or sent anywhere.** Drops empty rows, junk rows and duplicates, including rows already uploaded before. The upload response says exactly what was kept, what was dropped and why.
2. **Classify** (`classify.py`, Groq `openai/gpt-oss-120b`, falling back to `openai/gpt-oss-20b` then `qwen/qwen3.8-27b`; each free-tier model has its own 100 requests/day). Sends 20 items per call. Labels each item with a category, a sentiment and a short issue phrase. Answers are validated in code, and items that fail are marked "failed", never given a guessed label. Feedback text is passed as data, with a guard against prompt injection.
3. **Themes** (`themes.py`). Embeddings come from `BAAI/bge-small-en-v1.5`, which runs **on the machine**, and are stored in pgvector. A clear match joins the existing theme and a weak match starts a new one. For borderline matches, Groq decides. Groq also names new themes.
4. **Trends** (`trends.py`). **All numbers are computed in code**: each period is compared with the one before (new / worsening / improving / recurring / too little data), and product updates get before/after rates per day.
5. **Memory** (`memory.py`, Hindsight Cloud, **one bank per team**). For each theme that got new feedback, the agent recalls earlier memories (recall is semantic, so it finds related issues even under a different theme name). Groq then explains what changed, using only the computed numbers, and suggests one action that must cite real feedback IDs. The IDs are checked against the database, and a recommendation with no valid ID is dropped. Finally the agent retains **one concise summary per theme per run**, never raw feedback rows.

## Pages

| Page | What it shows |
|---|---|
| Dashboard | Totals, what changed in the latest upload, biggest themes |
| Feedback | CSV upload with its cleaning report, add one item, live analysis status, filterable inbox |
| Themes & trends | Reports per period per theme (chart), the latest period compared with the one before, how status is decided |
| Memory | For each analysis: **what it remembered**, the new evidence (counted), **what changed**, whether the summary was saved. Includes an "ask the agent's memory" box (Hindsight reflect) |
| Recommendations | One next step per theme, with the quoted feedback behind it |
| Product updates | Record a change, then compare before and after, per theme, always marked "not proof that it caused the change" |

## Run it locally (macOS, Apple Silicon)

You need Homebrew, Docker via [Colima](https://github.com/abiosoft/colima), [uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh).

```bash
brew install colima docker uv bun
colima start
```

1. **Keys.** Copy `.env.example` to `.env`, then fill in `GROQ_API_KEY` and `HINDSIGHT_API_KEY`. The Hindsight key must be a **Hindsight Cloud (memory)** key; an inference-only key is rejected. Also change every `changethis` value. `.env` is gitignored, so never commit it.
2. **Database** (Postgres 18 + pgvector, on host port 5433):
   ```bash
   docker compose up -d db
   ```
3. **Backend:**
   ```bash
   cd backend
   uv sync
   uv run bash scripts/prestart.sh          # migrations + admin user
   uv run python scripts/smoke_ai.py        # checks Groq + Hindsight keys (prints no secrets)
   uv run fastapi dev app/main.py --port 8000
   ```
4. **Frontend** (in a second terminal):
   ```bash
   bun install
   cd frontend && bun run dev
   ```
5. Open http://localhost:5173 and log in with `FIRST_SUPERUSER` / `FIRST_SUPERUSER_PASSWORD` from `.env`.

The first analysis downloads the embedding model (about 67 MB) into `backend/.cache/fastembed`.

## Demo script

```bash
cd backend
uv run python scripts/demo.py reset     # clear the admin team's data and its memory bank
uv run python scripts/demo.py load p1   # January: some login-delay complaints
```

Then in the UI:
1. **Feedback**: upload `data/demo/period2_late_jan.csv`. Login delays jump.
2. **Memory**: the agent recalls the January summary and says the login issue was seen before, and is now more frequent.
3. **Product updates**: record "Faster login" on 2026-02-02. Then upload `period3_feb_after_update.csv` and click *Compare before / after*. Login reports per day fall; the page says this is not proof the update caused it.
4. **Recommendations**: each suggestion shows the quotes it is based on.

## Tests and eval

```bash
cd backend
FASTAPI_ENV=development uv run pytest          # 89 tests, separate app_test database
uv run python scripts/eval_memory.py           # memory ON vs OFF + isolation → docs/EVAL.md
```

The memory eval loads the same two periods into two fresh teams with separate new Hindsight banks. One team runs with recall on, the other with recall off; everything else is identical. It reports how often recurring themes are recognised, and checks that neither team's database rows nor memories leak into the other. Results are in [docs/EVAL.md](docs/EVAL.md).

## Security and privacy (what is actually implemented)

- Keys live only in `.env` (gitignored). gitleaks scans every commit.
- Passwords are hashed (template defaults). JWT auth. Every query is scoped to the user's team, and each team has its own Hindsight bank.
- Personal data (emails, phones, card-like numbers) is removed during cleaning, before storage and before any AI call.
- Feedback text **is** sent to Groq (classification) and theme summaries **are** sent to Hindsight Cloud. Both are third parties. This is **not** end-to-end encrypted.
- Uploads are capped (5 MB, 5,000 rows). Not production-hardened: no rate limiting, no encryption at rest beyond what Postgres and the disk provide.

## Known limitations

- The "what changed" sentence is written by an LLM from computed facts and can occasionally misstate a number. The numbers on the cards come from code.
- With small data, near-duplicate themes can stay separate.
- Analysis runs as a background task inside the API process (no job queue). After a restart mid-run, press *Retry* (or `POST /feedback/analysis`).
- Trends and before/after comparisons show correlation in time, not cause.

## Project docs

- [docs/MASTER.md](docs/MASTER.md): decisions, architecture, stage log
- [docs/EVAL.md](docs/EVAL.md): memory eval results
- Built on [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) (MIT, see LICENSE). Template-only parts (CI workflows, deployment docs, frontend e2e tests, email-template sources, the Items UI pages) were removed. The template's backend tests and the routes they cover (including Items) are kept.
