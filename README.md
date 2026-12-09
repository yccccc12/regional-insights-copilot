# Regional Insights Copilot

A web app where regional sales managers at Brightwave Beverages ask questions in plain
language and get short, evidence-based performance summaries with suggested next steps,
powered by generative AI. The goal is to cut the time managers spend searching dashboards
and spreadsheets.

> Example: *"Which product fell in September, and what should I look into next?"*

Every answer separates **Observations** (facts from the data) from **Possible
explanations** (hypotheses), cites the queries behind each figure, and says so when data
is missing. All figures in the sample data are fictional.

<!-- Add a screenshot or demo GIF here: docs/demo.gif -->

## How it works

```mermaid
flowchart LR
    Manager --> UI["Next.js UI"]
    UI -->|"JWT"| API["FastAPI"]
    API --> RBAC["RBAC: role + region from JWT"]
    RBAC --> Agent["LangChain agent (Qwen)"]
    Agent --> Guard["SQL guardrail"]
    Guard --> DB[("Supabase Postgres<br/>read-only role + RLS")]
    Agent --> Verify["Figure verifier"]
    Verify --> UI
```

The editable diagram is in [`docs/ARCHITECTURE.excalidraw`](docs/ARCHITECTURE.excalidraw).

1. The manager signs in with Supabase Auth. The browser sends the JWT to FastAPI.
2. FastAPI verifies the token and takes the manager's **region from the token**, never
   from the question.
3. A tool-calling agent (LangChain + Qwen) writes read-only SQL, using two tools:
   `run_sql` and `create_chart`.
4. Each query passes the **SQL guardrail**, then runs as a **read-only database role**
   with **row-level security** scoped to the manager's region.
5. The **figure verifier** checks that every number in the draft answer was returned by
   a query. If not, the agent is sent back to fix it. Figures that still cannot be
   verified are replaced with `[unverified]`.
6. The UI streams progress steps, then shows the answer, charts and numbered sources.
   Each answer line is tagged `[1]`, `[2]` with the query that produced its figures.

## Design decisions

| Decision | Why |
|---|---|
| The LLM never calculates numbers | Models are unreliable at arithmetic. Totals, differences and percentages are computed in SQL, and the model only quotes results. |
| Safety is layered, not prompt-only | A prompt can be talked around. Defence is: sqlglot guardrail (SELECT only, one statement, table and function allow-lists, row limit) → read-only database role → row-level security that fails closed without a region. |
| Region comes from the verified JWT | A manager can never ask their way into another region's data. |
| Figures are verified after the fact | Even a well-prompted model sometimes invents a number. The verifier plus a bounded correction loop catches it before the manager sees it. |
| Chart data is copied from query rows | The model only picks columns and a chart type, so a chart cannot contain an invented value. |
| Earlier turns are quoted as data | Conversation history comes from the browser, so it is wrapped as untrusted context rather than replayed as assistant messages the model might obey. |
| Hard time budget | One request is capped at 90 seconds, with shorter limits on each model call and database query. |
| Citations are computed, not generated | The backend matches each answer line's figures to the query results, so a citation cannot be made up by the model. |

## Tech stack

- **Frontend:** Next.js 16 (App Router), TypeScript, Tailwind CSS, shadcn/ui, Vitest
- **Backend:** FastAPI, Pydantic, LangChain, sqlglot, psycopg
- **LLM:** Qwen through the DashScope OpenAI-compatible API
- **Database and auth:** Supabase (PostgreSQL, Auth, row-level security)

## Repository layout

```
backend/    FastAPI app, agent, guardrail, verifier, tests
frontend/   Next.js UI (UI only: it never queries Supabase data or the LLM)
db/         Schema, seed data, roles and RLS
supabase/   Local Supabase config and migrations
docs/       Architecture diagram and the original project brief
scripts/    Secrets check used by the git hooks
```

## Getting started

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js, the
[Supabase CLI](https://supabase.com/docs/guides/cli) with Docker, and a DashScope API key.

### 1. Database

```bash
supabase start        # local Supabase on ports 58420-58429
```

The schema, roles and RLS live in `supabase/migrations`. Seed data is in `db/`.

### 2. Backend

```bash
cd backend
cp .env.example .env  # then fill in the values below
uv sync
uv run uvicorn app.main:app --reload
```

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Connection string for the **read-only** `copilot_readonly` role |
| `DASHSCOPE_API_KEY` | Qwen API key |
| `QWEN_BASE_URL` | OpenAI-compatible endpoint |
| `QWEN_MODEL` | Qwen model name |
| `SUPABASE_URL` | Where login tokens are issued (default `http://127.0.0.1:58421`) |
| `FRONTEND_ORIGINS` | Browser origins allowed by CORS (JSON list) |
| `MAX_CONCURRENT_RUNS` | Agent runs at once per process (default 8). Extra questions get a 503 "busy" |

### 3. Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev           # http://localhost:3000
```

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_URL` | FastAPI URL (default `http://127.0.0.1:8000`) |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase URL |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Supabase publishable key |

Never commit `.env` files. A git hook blocks commits and pushes that contain secrets:

```bash
git config core.hooksPath .githooks
```

## Testing

```bash
# Backend (from backend/)
uv run ruff check .
uv run pytest                 # offline tier: free and fast, no LLM calls

# Frontend (from frontend/)
npm run lint
npx tsc --noEmit
npm test
```

The backend has three kinds of tests:

- **Unit and offline eval tests** run on every `pytest` with no LLM. They cover the
  guardrail, an attack corpus of hostile SQL, the figure verifier, citations, auth, rate
  limiting and the agent loop with a scripted model.
- **Golden tests** send real questions to Qwen and check the answers against known seed
  data (figures, structure, refusals, prompt-injection attempts, chart rules). They cost
  tokens, so they are skipped by default:

  ```bash
  uv run pytest -m golden --durations=0
  ```

## Evaluation results

<!-- Fill in after a deliberate golden run. Suggested columns: pass rate over N runs,
     p50/p95 latency, tokens per answer, corrections per answer, figures removed. -->

Not measured yet.

## Known limitations

- The figure verifier is rule-based and errs towards staying quiet. It catches invented
  figures, figures that belong to a different product or channel than the sentence names,
  "grew" claims where the data fell, uncounted units/outlets/stores/days, and "14k"-style
  figures. It does not catch:
  - a product called by a different name than the data uses (for example "Coke")
  - spelled-out numbers ("twelve thousand")
  - "fell" claims about plain numbers where the data grew, because a "drop" column is
    legitimately positive (only percentages are checked)
- The model writes free-form SQL (within the guardrail) rather than calling a fixed set of
  metric tools.
- The rate limiter and the cap on concurrent agent runs are in memory, so they apply per
  process.
- Stopping a run when the browser disconnects is best effort: a model call or query already
  in flight finishes first.
- The prompt still hard-codes the channel list.
- Conversation history is kept in the browser and sent with each request.
- Tracing is optional (Langfuse, on when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`
  are set). Only the first 20 rows of each query result are sent to Langfuse. There is no
  user feedback capture yet.

## Project background

The original brief is in [`docs/BACKGROUND.md`](docs/BACKGROUND.md).
