# FeedbackIQ: rules for Claude Code

Read `docs/MASTER.md` first. It is the single source of truth for scope, architecture, decisions and stage status.

## Working rules
- Follow the stage order in MASTER.md section "Stages and model plan". Do one stage at a time.
- Build on the forked full-stack-fastapi-template. Do not rewrite its auth or app shell.
- Tools: uv for Python, Bun for the frontend. No pip, conda, npm or pnpm.
- Never read, print or commit `.env` or any key. Keys live only in `.env` (gitignored). Use `.env.example` for names.
- Every query is scoped by `team_id` from the authenticated user. One Hindsight bank per team. Never mix teams' data.
- Hindsight: at most one retained summary per theme per run. No faked memory, no hardcoded results.
- Trends are computed in code from the database. The LLM explains numbers; it does not produce them.
- Every recommendation must cite feedback IDs that exist; verify them in code.
- Keep replies short. Read only the files you need. Do not paste large files back.

## After each stage
1. Run the relevant tests.
2. Update the "Status log" in docs/MASTER.md: what changed, what is verified, what is open.
3. Stop. (A hook commits and pushes automatically.)
