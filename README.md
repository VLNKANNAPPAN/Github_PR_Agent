# PR Sentinel

An AI-powered pull request reviewer with a custom tool-calling agent, deterministic analyzers,
validated findings, GitHub inline reviews, PostgreSQL persistence, and a React dashboard.

**Version 1.2 adds credential/model fallback, per-review model provenance and a 200-case expanded benchmark.**
Measured results and limits are recorded in [quality policy](docs/QUALITY.md) and [progress](docs/PROGRESS.md).
Implementation of the reviewed roadmap has started with explicit comparison modes and
baseline provenance; see the [execution log](docs/PLAN_EXECUTION.md).

![PR Sentinel dashboard](docs/screenshots/dashboard.jpg)

## What it does

PR review often misses context-dependent bugs or produces noisy, ungrounded feedback. PR Sentinel
combines native LLM tool calling with isolated Python AST checks, Ruff, Bandit and optional Gitleaks, then checks
evidence, changed-line positions, static provenance, confidence and duplicates before storing or
publishing a review. Repository content is treated as untrusted data throughout.

- **Offline:** analyze saved unified Git diffs without GitHub credentials. The default offline
  driver calls real tools deterministically and clearly states that no LLM reasoning occurred.
- **Groq:** native tool calling with `openai/gpt-oss-120b`, separate strict JSON output and a
  verification pass. Rate-limit pacing and safe failure codes preserve incomplete coverage.
- **OpenAI:** a configurable model chooses tools through a bounded custom orchestration loop,
  requests changed-file context, then produces strict, Pydantic-validated findings.
- **GitHub:** fetch an open PR at the supplied head SHA, retrieve changed blobs and direct imported Python context, review it,
  persist findings and publish valid RIGHT-side inline comments. Unsupported positions fall back
  to the summary. Publication failures preserve analysis results.
- **Dashboard:** live counts, severity/category/activity charts, filtered/paginated history,
  finding details, diff submission, evaluation summaries, loading/empty/error states.
- **Evaluation:** 295 frozen authored cases across four suites, strict one-to-one matching,
  precision/recall/F1, safe-case errors and separate severity diagnostics. Production startup
  requires a fresh passing live regression report; synthetic scores are not real-world accuracy.

## Architecture and stack

```mermaid
flowchart LR
    Saved[Saved diff / GitHub Actions] --> API[FastAPI guards]
    API --> GitHub[GitHub REST client]
    API --> Agent[Custom bounded agent]
    GitHub --> Agent
    Agent <--> LLM[Groq / OpenAI / offline client]
    Agent <--> Tools[Typed tool registry]
    Tools --> Context[Restricted context]
    Tools --> Static[Python AST / Ruff / Bandit / Gitleaks]
    Agent --> Validate[Pydantic + evidence + changed-line validation]
    Validate --> DB[(PostgreSQL)]
    Validate --> Publish[Validated GitHub review]
    DB --> UI[React dashboard]
    Eval[Seeded evaluation runner] --> Agent
```

Python 3.12+, FastAPI and Pydantic v2 provide typed API contracts. SQLAlchemy 2.0 and Alembic
manage relational persistence and migrations; PostgreSQL is the deployment database and SQLite
is the local test/development option. httpx handles injectable external HTTP clients. Native
OpenAI function calls and JSON Schema keep agent decisions inspectable without an orchestration
framework. The frontend uses React, TypeScript, Vite, Tailwind CSS, Recharts and Axios. Docker
Compose coordinates health checks and controlled migrations. Pytest, Vitest and GitHub Actions
cover backend, frontend and container checks. No Redis, queues or vector databases are required.

More detail, including database schema: [architecture](docs/ARCHITECTURE.md).

## Directory structure

```text
backend/
  app/
    api/routes/                 # health, reviews, evaluations
    core/                       # settings, DB, logging, auth, request limits
    schemas/                    # reviews, findings, evaluation contracts
    models/                     # reviews, findings, atomic GitHub workflow claims
    services/                   # review, GitHub, evaluation
    agent/                      # client, loop, prompts, registry, validators
      tools/                    # parser, context, Ruff/Bandit, secret scanner
    utils/redaction.py
    cli.py
  alembic/versions/             # reversible schema migrations
  evaluation/
    seeded_diffs/               # 15 committed synthetic cases
    ground_truth.json
    run_evaluation.py
  tests/{unit,integration,fixtures}/
  requirements*.txt
  Dockerfile
frontend/
  src/{components,pages,hooks,services,types,test}/
  package.json
  package-lock.json
  Dockerfile
  nginx.conf.template
.github/workflows/{ci,pr-review}.yml
docs/{ARCHITECTURE,PROGRESS,ROADMAP}.md
docs/screenshots/
docker-compose.yml
Makefile
```

## Quick start with Docker

Copy root `.env.example` to `.env`, set a strong URL-safe `POSTGRES_PASSWORD`, and set `API_KEY`
to a strong random value. These two values stay on the server. Offline mode needs no external
credentials. Do not use the CI example credentials for deployment.

```powershell
Copy-Item .env.example .env
# Edit .env before continuing.
docker compose up --build
```

Open [dashboard](http://127.0.0.1:8080), [API docs](http://127.0.0.1:8000/docs) or
[health](http://127.0.0.1:8000/api/v1/health). Compose starts PostgreSQL, waits for its health
check, runs Alembic in a one-shot migration service, then starts the backend and Nginx frontend.
Database and evaluation volumes persist. Services use restart policies; application containers
run as non-root users. PostgreSQL has no public port and published app ports bind to localhost.

Separate migration command:

```powershell
docker compose run --rm migrate
```

Generate a baseline in the shared evaluation volume:

```powershell
docker compose --profile evaluation run --rm evaluate
# Real-model evaluation after configuring GROQ_API_KEY:
docker compose --profile evaluation run --rm evaluate python -m evaluation.run_evaluation --provider groq
```

`docker compose down` stops the stack while preserving data. Use `--volumes` only when you intend
to erase the database and evaluation data.

## Local development (PowerShell)

Prerequisites: Python 3.12+, Node 22.12+, npm. Use `.venv/bin/python` on Linux/macOS.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
Copy-Item backend/.env.example backend/.env
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

Open [local dashboard](http://127.0.0.1:5173). If the backend has an API key, set the same
`API_KEY` in `frontend/.env` so the development proxy can authenticate. Never prefix it with
`VITE_`: client bundles must not contain service credentials. The Nginx production proxy follows
the same server-side pattern. Local development defaults to SQLite; set `DATABASE_URL` for
PostgreSQL and apply the same migrations. No tables are implicitly created during app startup.

To reproduce the tested Python versions, install with `-c backend/requirements-dev.lock.txt`
and `-c backend/requirements.lock.txt` alongside the development requirements. The Docker build
uses the runtime constraint file; platform extras may differ. Deliberate upgrades require
fresh validation and evaluation.

## Saved-diff review and agent workflow

From `backend/`, after migrations:

```powershell
..\.venv\Scripts\python.exe -m app.cli --diff tests/fixtures/security.diff
```

Generate your own diff using `git diff BASE...HEAD > changes.diff`. CLI options also include
`--repository`, `--pr`, and the full 40-character `--sha`. The API and dashboard use the same
review service and persistence path.

The agent parses the diff, excludes sensitive content, redacts detected credentials, and gives
the model structured changes plus seven allowlisted functions: `get_changed_files`,
`retrieve_file_context`, `analyze_code_context`, `run_python_analysis`, `run_ruff`, `run_bandit`, `scan_secrets`. Each
function call validates JSON arguments; timed results return with matching call IDs. The model
may request another turn, then emits strict `AgentOutput` JSON. Validation rejects invented
static findings, wrong paths/lines, missing evidence and invalid confidences; removes duplicates;
and retains observed static findings. The service persists completed, partial or failed attempts. Partial reviews retain findings and cannot
be published to GitHub. The CLI exits nonzero when coverage is incomplete.

Configure `backend/.env` or root Docker `.env` for real AI reasoning:

```dotenv
LLM_PROVIDER=groq
GROQ_API_KEY=<your-key>
GROQ_MODEL=openai/gpt-oss-120b
```

`LLM_PROVIDER=openai` remains supported with `OPENAI_API_KEY` and `OPENAI_MODEL`.
`OPENAI_BASE_URL` supports compatible providers in local backend configuration. Select a model
with native function calls and strict structured output. Optional `GROQ_API_KEY_FALLBACK`
and `GROQ_FALLBACK_MODEL=openai/gpt-oss-20b` enable quota-only fallback; quotas may be shared
within an organization. Actual model provenance is persisted, without credentials. Provider retries, iterations, calls,
context, request sizes, timeouts and cumulative token budgets are bounded. Offline scans always
report zero provider tokens and explicitly identify their limited deterministic scope.

## API

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/api/v1/health` | DB connectivity and version; 503 if unavailable |
| POST | `/api/v1/reviews/analyze` | Saved diff + repository + PR number + commit SHA |
| POST | `/api/v1/reviews/github` | Authenticated repository + PR number + expected head SHA |
| GET | `/api/v1/reviews` | Paginated history: repository, severity, since, until filters |
| GET | `/api/v1/reviews/statistics` | Distinct PRs, review counts, severity/category/activity, averages |
| GET | `/api/v1/reviews/{id}` | Full structured review and findings |
| GET | `/api/v1/evaluations/summary` | Latest validated saved report, or available=false before any run |

All review/evaluation routes require `X-API-Key` when configured. The GitHub route is disabled
until `API_KEY` is configured, and additionally needs `X-GitHub-Token` or server `GITHUB_TOKEN`.
The dashboard proxy does not expose the GitHub route. Health remains public.

Example from the project root, with the local backend running:

```powershell
$body = @{
  diff = Get-Content backend/tests/fixtures/security.diff -Raw
  repository = "example/repository"
  pull_request_number = 1
  commit_sha = "a" * 40
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/reviews/analyze `
  -ContentType application/json -Body $body
# Add -Headers @{ "X-API-Key" = $env:PR_SENTINEL_API_KEY } when authentication is enabled.
```

Response shape (IDs and timings are generated; this is a shortened schema illustration):

```json
{"id":"<uuid>","repository":"example/repository","status":"completed",
 "publication_status":"not_requested","analysis_mode":"offline","summary":"...",
 "findings":[{"id":"<uuid>","file_path":"demo.py","line_number":3,"severity":"MEDIUM",
 "category":"SECURITY","title":"bandit:B301 ...","description":"...","evidence":"...",
 "suggested_fix":"...","confidence":0.95,"source":"STATIC_ANALYSIS"}],
 "total_findings":2,"token_usage":0,"execution_time_ms":720,"warnings":["..."]}
```

Findings include CRITICAL/HIGH/MEDIUM/LOW severity and BUG/SECURITY/PERFORMANCE/CODE_QUALITY
category. Reviews also contain commit SHA, severity counts and UTC creation time. The optional `file_contents` request map supplies
bounded source context; CLI users can pass `--context-json head-context.json`. Removed-check
findings carry `is_deletion_related=true` and appear in the review summary. Errors use
`{"error":{"code":"...","message":"..."}}` plus optional safe details. Statuses include 401
authentication, 404 missing review, 409 concurrent/stale/unreconciled GitHub job, 413 size limit,
422 validation, 429 rate limit, and 502 integration failure. Failed saved-diff analysis returns
`error.review_id`; failed GitHub analysis/publication remains visible in review history.

## GitHub Actions integration

Deploy the backend at a stable HTTPS endpoint reachable by GitHub-hosted runners. A localhost
URL cannot serve a remote workflow. Configure repository Actions secrets:

1. `PR_SENTINEL_API_URL`: backend HTTPS origin, without `/api/v1`.
2. `PR_SENTINEL_API_KEY`: matches backend `API_KEY`.
3. Configure `GROQ_API_KEY` or `OPENAI_API_KEY` and the matching provider on the backend for AI reviews; no model key is needed in the workflow.

The included `pr-review.yml` runs on PR opened/synchronize/reopened. It checks out only the trusted
base commit without persisted credentials, executes inline trusted Python, and sends PR metadata
and its short-lived `GITHUB_TOKEN`. The backend fetches the diff/context itself. Permissions are
limited to `contents: read` and `pull-requests: write`. No PR scripts are executed. Fork and
Dependabot PRs are explicitly skipped; use the saved-diff flow or a separately authorized
maintainer-controlled integration. The workflow does not use `pull_request_target`.

Review identity is repository/PR/head SHA. An atomic unique DB claim plus lease prevents
concurrent submissions. A durable hidden marker and reviewer identity allow reconciliation. The
backend commits publication intent before posting. A lost response is `uncertain`; retries look
for the marker but do not blindly repost if absent. Inspect GitHub and backend records before any
manual recovery. Existing published commits return their saved review. A rejected 422 inline
payload gets one summary-only fallback. New commits receive new reviews.

## Evaluation methodology

From `backend/`:

```powershell
# Development baseline using actual deterministic tools:
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider offline
# Actual AI evaluation (requires GROQ_API_KEY):
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider groq
```

JSON and Markdown are saved under `evaluation-results/latest.*`; the dashboard reads that same
path. `--output` selects another result path. Reports include dataset SHA-256, provider/model,
timestamps, case statuses, validated findings, expected labels, match indices, usage and metrics.
Fixtures are never executed. Rebuild committed synthetic diffs using
`python -m evaluation.build_dataset` only when deliberately editing/versioning the dataset.

Fifteen cases cover SQL injection, exposed key, missing null check, off-by-one, loop boundary,
unhandled exception, unsafe deserialization, missing validation, resource leak, authentication,
plaintext password, conditional logic, authorization, empty input, and a harmless control.
Vulnerability labels and ground truth are not included in model metadata or source filenames.

A match requires exact category, safe file path and severity, with line distance <=2. Maximum
bipartite matching ensures one prediction and one expected issue count at most once. Incorrect
severity counts as both an FP and an FN. Failed cases contribute missed expected findings.
Undefined zero-denominator precision/recall/F1 use 0, and raw counts are always reported.
Severity-wise metrics and harmless-change false positives supplement aggregate scores.

The original offline baseline was precision 50.0%, recall 14.3%, F1 22.2%. Version 1.1 on the
**unchanged** original dataset measures precision 100%, recall 64.3%, F1 78.3%, with 15/15 cases
completed. The live Groq run completes 15/15 with precision **80.0%**, recall **85.7%**
and F1 **82.8%** (12 TP, 3 FP, 2 FN). See [live report](docs/evaluation/groq-v1.1.md) and
[current offline report](docs/evaluation/offline-v1.1.md) and
[historical baseline](docs/evaluation/offline-baseline.md). Live Groq and broader paired-suite
reports are preserved under `docs/evaluation/`; all cases, including failures, count.

The default benchmark now contains 200 paired diffs across 66 bug families in Python, JavaScript
and TypeScript. Read [expanded evaluation and fallback](docs/BENCHMARK_V2.md) for frozen splits,
provenance and resumability. The original 15-case model scores remain historical smoke results.

The Challenge suite exercises rule variants. The Realistic suite adds existing-file and
cross-file regressions with 20 safe controls. Neither is independently adjudicated production
data. Read [quality policy and production gate](docs/QUALITY.md) before interpreting scores.
**Broader live validation is blocked by the configured Groq account’s 200,000-token daily quota:**
0/40 AI cases completed. Retained static findings in that report are not an AI accuracy estimate.
The [production release gate](docs/evaluation/release-gate.json) correctly fails and has not been
relaxed. That historical 40-case result remains preserved. Version 1.2 supports the authorized fallback key
and smaller model; the new run is recorded separately before any production claim.

Use `--dataset evaluation/extended` (the CLI default) for the current 200-case deployment regression suite. Do not modify
labels or select cases to improve reported metrics.

## Tests and CI

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
cd frontend
npm test
npm run build
```

Backend tests inject mocked provider/GitHub HTTP responses, use temporary SQLite databases and
exercise real Ruff/Bandit subprocesses. They cover parser/path/redaction guards, agent budgets,
static provenance, malformed outputs, GitHub inline validation, concurrency/leases,
publication/reconciliation failures, API limits, persistence and evaluation math. Vitest covers
dashboard empty/error states, filters, details, diff submission and evaluation absence. Browser
QA verified a real localhost review submission through to persisted details and measured results.

`ci.yml` runs Python 3.12 tests/lint, real PostgreSQL migrations and CLI persistence, an offline
evaluation artifact, frontend tests/build, and Docker stack health smoke checks. Workflow
execution is available in the requested [GitHub repository](https://github.com/VLNKANNAPPAN/Github_PR_Agent/actions).
Live PR publication still requires the documented HTTPS backend and Actions secrets.

## Security, reliability and deployment limits

- Never commit credentials. Root `.env` is Docker configuration; `backend/.env` is local API
  configuration; `frontend/.env` configures only its server-side development proxy.
- Secret redaction happens before provider/context output and persistence. Sensitive files and
  credential directories are excluded. Pattern detection is heuristic and not a guarantee.
- GitHub uses a fixed API origin, bounded streamed responses and pagination, current-head checks,
  changed-file blob context and no repository-provided download URLs. Blobs do not dereference
  symlinks. Source context is bounded and never stored wholesale in the database.
- Tools invoke fixed executables without a shell, in clean temporary directories with isolated
  configuration and minimal environments. No untrusted source is imported or executed.
- Gitleaks is optional and uses controlled rules; absent binaries produce an explicit fallback
  warning. The built-in patterns and real Ruff/Bandit work in the default image.
- The model cannot publish comments, select arbitrary commands or choose repository roots.
  Prompt-injection instructions are resisted by enforced capabilities as well as prompts.
- Diff-only static scans are partial. Syntax failures are warnings; missing-definition checks
  are excluded to reduce fragment-induced false positives. Cross-file analysis remains limited.
- Rate limits are per process/client IP; multiple replicas need gateway enforcement. SQLAlchemy
  persistence is synchronous. The MVP has no durable analysis queue or user account system.
- Put TLS and access control in front of any remote dashboard. Its trusted proxy injects a
  service key, so all dashboard visitors must be authorized. Keep the direct backend private
  except for authenticated workflow access. Default Docker bindings are localhost only.
- Publication bodies/comments are bounded by GitHub limits; complete findings remain in the DB.
  Exactly-once delivery across a remote API cannot be guaranteed; ambiguous writes deliberately
  require reconciliation rather than duplicate submission.

Configuration limits and operational choices are detailed in [architecture](docs/ARCHITECTURE.md).
Live checks requiring credentials and future improvements are listed in [roadmap](docs/ROADMAP.md).

Primary references: [GitHub reviews API](https://docs.github.com/en/rest/pulls/reviews),
[fork workflow security](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows),
[OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling),
[structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
