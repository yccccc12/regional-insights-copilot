# CLAUDE.md

## Project Overview
A web app where regional sales managers at Brightwave Beverages ask questions in plain language and get short, evidence-based performance summaries with suggested next steps to investigate, powered by generative AI.

Goal: reduce the time managers spend searching dashboards and spreadsheets.

Optimize for:
- clean, responsive UI
- clean, readable code
- easy handoff to engineering
- speed of iteration

Avoid over-engineering. Prefer clarity over cleverness.

## Tech Stack
- Frontend: Next.js 16 (App Router), TypeScript, Tailwind CSS + shadcn/ui
- Backend API: FastAPI (login/JWT, RBAC, hosts the agent)
- Agent: LangChain (tool-calling agent)
- LLM: Qwen
- Database: Supabase (PostgreSQL, auth, row-level security), read-only role for the agent
- Validation: Pydantic (FastAPI)
- Frontend tests: Vitest

Request flow: Manager -> Next.js UI -> FastAPI (JWT) -> RBAC -> LangChain agent (Qwen) -> SQL guardrail -> Supabase (read-only). See `docs/ARCHITECTURE.excalidraw`.

Do not introduce Redux, styled-components or Material UI unless explicitly requested.

## Architecture
- Keep page-level composition in route files
- Move repeated UI into reusable components
- Keep side effects out of UI components when possible
- Next.js is UI only: it calls FastAPI and never queries Supabase or the LLM directly
- Keep LLM calls, DB queries and secrets in FastAPI only, never in Next.js or the browser

## Chatbot Rules
- The LLM never calculates numbers; all figures come from validated queries or metrics code
- The LLM may only call approved, Pydantic-validated query tools
- Never invent drivers (prices, stock, promotions, outlets) that are not in the data
- Every answer separates **Observations** (from data) from **Possible explanations** (hypotheses)
- Every answer cites its data source and period
- State uncertainty when data is missing or limited
- Enforce region access on the server; a manager only sees their own region
- Region comes from the verified JWT, never from the user's prompt
- Generated SQL must pass the SQL guardrail: SELECT/WITH only, single statement, region filter present; block UPDATE, DELETE, INSERT, DROP and similar
- The agent's database role has SELECT-only grants (no write privileges)

## Coding Conventions
- Use TypeScript strictly
- Prefer functional components
- Prefer named exports for shared modules
- Use async/await instead of chained promises
- Keep components focused and composable
- Extract repeated logic into hooks or helpers
- Prefer descriptive variable names over abbreviations
- Add comments only when intent is non-obvious, and keep them short
- Do not leave dead code or commented-out blocks

## Hard Rules
- NEVER commit or push unless I ask
- NEVER delete files or run destructive commands (rm -rf, git reset --hard, DROP TABLE) without asking
- NEVER read, edit or print `.env` files or secrets
- NEVER add new dependencies without asking
- NEVER modify files outside the task scope
- NEVER skip or disable tests, lint or type checks to make something pass
- NEVER use `any` or `@ts-ignore` to silence errors
- ALWAYS run lint, type check and tests before saying a task is done
- ALWAYS ask before big changes (refactors, renames, schema changes)

## UI and Design Rules
- Use shadcn/ui primitives as the default foundation
- Mobile responsive by default
- Include loading, empty and error states for every async view

## Commands
- Install: `npm install`
- Dev: `npm run dev`
- Lint: `npm run lint`
- Type check: `npx tsc --noEmit`
- Test: `npm test`
- Lint: `npm run lint`
- Type check: `npx tsc --noEmit`
- Test: `npm test`