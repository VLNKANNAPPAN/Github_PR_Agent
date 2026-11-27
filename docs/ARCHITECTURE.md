# PR Sentinel architecture

```mermaid
flowchart LR
    User[Saved unified Git diff] --> API[FastAPI / CLI]
    API --> Guards[Body / auth / rate / schema guards]
    Guards --> GitHub[Head-pinned GitHub REST integration]
    GitHub --> Parser
    Guards --> Parser[Strict diff parser]
    Parser --> Redact[Secret redactor]
    Redact --> Agent[Bounded custom agent loop]
    Agent <--> Provider[Groq / OpenAI / offline driver]
    Agent <--> Registry[Typed tool allowlist]
    Registry --> Context[Diff-backed / trusted-root context]
    Registry --> Static[Python AST / Ruff / Bandit]
    Registry --> Secrets[Optional Gitleaks / pattern fallback]
    Agent --> Validate[Changed-line / evidence / provenance / duplicate checks]
    Validate --> DB[(SQLAlchemy / PostgreSQL)]
    DB --> History[History / details / statistics API]
    History --> UI[React dashboard]
    Agent --> Publication[Validated GitHub review publisher]
```

The orchestrator does not import FastAPI or database code. The service owns request validation
and persistence. HTTP routes provide authentication and dependency injection. Providers cannot
select executables, pass shell commands, publish comments or access arbitrary files. Tools
operate on flat temporary snapshots, so PR configuration cannot alter analyzer execution.
Temporary files are removed after tool completion or cancellation.

The public API accepts a diff or authenticated GitHub metadata, never a local repository root.
Saved-diff context is partial unless a bounded `file_contents` map (or CLI `--context-json`) is provided. GitHub mode fetches bounded changed-file blobs
and checks them against diff line content at the expected head SHA. Raw blob access avoids
symlink dereferencing and never follows repository-provided download URLs. A trusted caller can
also inject a ContextRetriever with a root; only changed, allowed, bounded, resolved files inside
that root can be read. Source and full context are never persisted.

Each provider turn receives native function definitions generated from Pydantic input models.
The provider returns names plus JSON arguments; the registry validates inputs, invokes fixed
handlers, and sends results with matching tool-call IDs back to the provider. A later turn
returns strict JSON matching AgentOutput. Malformed final output gets bounded correction.
Provider failures, timeouts and budgets stop the run. Observed static findings are retained even
if omitted by the model; invented static claims are rejected. LLM evidence must quote the line.

The offline driver deterministically requests metadata and four cached scan tools and aggregates real
findings. It has no semantic AI reasoning, reports zero provider tokens, and is not an evaluation
oracle. Live reasoning uses `LLM_PROVIDER=groq` or `openai`. Offline completion means the configured
static scan finished; it is never equivalent to semantic AI review.

## Persistence

```mermaid
erDiagram
    REVIEWS ||--o{ FINDINGS : contains
    REVIEWS ||--o{ GITHUB_JOBS : tracks
    REVIEWS {
        string id PK
        string repository
        int pull_request_number
        string commit_sha
        string status
        string publication_status
        string analysis_mode
        text summary
        json warnings
        int execution_time_ms
        int token_usage
        datetime created_at
    }
    FINDINGS {
        string id PK
        string review_id FK
        string file_path
        int line_number
        boolean is_deletion_related
        string severity
        string category
        text title
        text description
        text evidence
        text suggested_fix
        float confidence
        string source
    }
    GITHUB_JOBS {
        string id PK
        string repository
        int pull_request_number
        string commit_sha
        string review_id FK
        string state
        string lease_token
        float lease_expires
    }
```

No raw diff or full source is stored. Evidence and summaries pass through the shared redactor.
Findings cascade with the review. Repository/PR/SHA, dates, severity and category are indexed.
The reviews repository/PR/SHA index is not unique because offline reruns are useful. GitHub jobs
have a unique repository/PR/SHA constraint and atomically claimed leases. The link to each attempt
is committed before the agent runs. Expired jobs can be reclaimed; concurrent workers cannot
claim the same job. The lease outlasts the bounded workflow timeout.

Publication is separately tracked as not_requested, pending, published, failed or uncertain.
Intent is committed before the network POST. The publisher checks remote markers and identity,
then verifies the current head again. Successful jobs return their existing review on retries.
Ambiguous writes are reconciled and never blindly reposted. A known 422 validation rejection can
fall back once to a summary-only review. Analysis is preserved if publication fails.

## Dashboard and evaluation

React routes cover overview, history, review detail, saved-diff submission and evaluation.
Axios uses same-origin /api URLs. The Vite and Nginx proxies attach service keys server-side;
keys never use VITE_ variables. Nginx excludes the GitHub integration route. Public deployment
requires TLS and dashboard authentication at a trusted gateway; local bindings are the default.

Three authored suites total 95 cases, including the unchanged original 15-case baseline and
two 40-case vulnerable/fixed suites. Labels are frozen independently of provider responses. Each case runs through the same
agent with a fresh per-review budget. The provider receives generic case IDs and paths, never
ground truth labels. Maximum bipartite matching uses exact category/path/severity and a two-line
tolerance. Failed cases contribute false negatives. Reports contain counts, aggregate and
severity metrics, harmless-control errors, source findings, expected labels and dataset hash.
Atomic JSON replacement prevents the API from reading a partially written report.

## Deployment and CI

Compose uses PostgreSQL, a one-shot migration job, backend and Nginx frontend, plus an optional
evaluation job sharing a results volume. No PR source is executed by the workflow or backend.
The GitHub workflow checks out the base commit, skips forks/Dependabot and uses minimal scopes.
CI separately runs tests, actual PostgreSQL migration/persistence checks, frontend build/tests,
offline evaluation and container health checks.

## Operational limits

- Python 3.12+; verified on the host's Python 3.13.
- Synchronous SQLAlchemy sessions, one per request. History/health handlers use FastAPI's worker
  pool. Analysis performs brief synchronous persistence after async tools.
- Rate limiting is in memory per process/client IP with bounded retained identities. Multiple
  replicas need shared gateway enforcement in a future deployment.
- A conservative UTF-8 byte estimate plus framing reserve admits each provider request within
  the cumulative token budget, and returned usage is checked. Billable usage on failed transport
  attempts cannot be known; provider retries are bounded to three attempts.
- Whole-review, provider and tool timeouts; diff/file/context/body sizes; file/tool/iteration
  counts; and token usage are bounded.
- AST checks require complete source; Ruff/Bandit use verified full context where available
  and otherwise redacted partial snapshots. Missing surrounding code reduces quality.
  Undefined-name checks are excluded; parse failures become warnings rather than confirmed bugs.
- Static finding titles carry rule identifiers. Gitleaks uses controlled rules; if unavailable,
  the response records a built-in pattern fallback warning.


## Version 1.1 analysis and release controls

Four deterministic scans run before model selection and their results are cached. Python checks
use a standard-library AST worker in a subprocess; no source imports or application execution.
Full-file snapshots must agree with visible diff lines. A proved SQL source/sink flow can replace
a duplicate generic Bandit string warning at its exact construction location. Import-only warnings
are excluded. Static proofs remain enforced when the model omits or contradicts them.

Large diffs are split into bounded batches without renumbering lines. Results from completed
batches and validated provisional findings survive later failures as partial reviews. Individual
invalid candidates do not erase valid siblings. A verification pass checks model candidates
against guards, contracts and context and can remove unsupported candidates or add missed ones.
It uses the same model, so independent human validation remains important.

Groq uses native tool calls separately from strict structured output; verification is another
strict-output request. Rate headers pace calls and transient failures retry within bounded time.
Actual usage is accumulated across all stages. A provider refusal, malformed output, exhausted
budget, failed tool or timeout cannot become a completed clean review. Partial GitHub reviews
are retained but not published; the dashboard displays incomplete coverage prominently.

Direct imported Python modules can be fetched from regular blobs in a head-pinned Git tree.
This is bounded one-hop retrieval, not a whole-repository index. Context is explicit data; models
cannot request arbitrary URLs or filesystem roots. Missing context limits conclusions.
Removed-check findings require evidence from both removed and surviving code, persist the
`is_deletion_related` flag, and publish only in the summary.

Per-process admission control limits concurrent expensive review requests, returning 429 with
Retry-After when full. Production requires a strong service key, PostgreSQL and a fresh passing
live regression report matching code, model, analyzer versions and configuration. Counts are
recomputed from committed ground truth. See [quality policy](QUALITY.md) for thresholds,
reproduction commands, non-overfitting methodology and remaining operational limits.

Groq requests share a per-process provider client and request lock. Daily TPD/RPD exhaustion
sets an expiring cooldown instead of consuming transient retries; safe reason codes reach
review/evaluation warnings without upstream bodies or account identifiers. Complete bounded
head source can be supplied before inference, avoiding redundant retrieval turns. Incomplete
or oversized context retains the retrieval path. If no AI evaluation cases complete, the
dashboard displays N/A for model precision/recall/F1 while raw retained counts remain in reports.

## Version 1.2 evaluation and provider routing

The default CLI benchmark now uses 200 Extended cases with 100 regression/fix scenario pairs
and grouped family splits. Ground truth witnesses and split metadata stay outside model inputs.
The original three suites remain unchanged. CLI checkpoints bind results to code, dataset and
configuration; all completed predictions, including errors, are reused on resume. Per-case
timestamps prevent stale resumed results from qualifying as a fresh production report.

Groq routes primary and backup credentials for the configured primary model, then the smaller
fallback model. Only quota exhaustion permits failover. Each route has its own pacing/cooldown;
the router serializes requests. Shared organization limits can still exhaust multiple keys.
Per-review ContextVar traces record actual successful/failed model stages, tokens, cache counts
and credential slots, never credential values. Migration 0004 persists traces. Reports separate
actual model combinations and language/family/split metrics. See BENCHMARK_V2.md.
