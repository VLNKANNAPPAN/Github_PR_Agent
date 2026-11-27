# PR Sentinel delivery and verification

Updated 2026-11-27 (Asia/Calcutta). Version 1.1 extends all six delivered phases with review-quality
and operational controls. This records local implementation and verification, not certification
of production accuracy.

## Delivered improvements

- Groq `openai/gpt-oss-120b`: native tool calls, separate strict JSON generation, verification,
  safe provider errors, retry and token-rate pacing. OpenAI and credential-free offline remain supported.
- Deterministic preflight and caching; seven generic Python AST/data-flow checks; import-warning
  suppression; exact SQL source/sink deduplication; strict static provenance.
- Bounded diff batches with original positions; verified full-file context; direct imported
  Python context from head-pinned GitHub blobs; optional API/CLI source-context maps.
- Independent validation of finding candidates; earlier results retained on failure; explicit
  partial status, prominent dashboard warning and no GitHub publication of partial reviews.
- Removed-check findings with required removed/surviving evidence, persisted in migration 0003
  and published only in the summary.
- Admission control with retryable 429, schema-aware readiness, production configuration checks
  and a fresh live evaluation release gate that recomputes reported metrics.
- Two additional frozen paired suites, safe controls, severity-independent detection diagnostics,
  exact-case accuracy, source/configuration/dataset fingerprints and per-case diagnostic checkpoints.

## Verification

| Check | Observed result |
| --- | --- |
| Backend tests | 158 passed, 1 skipped |
| Ruff lint and format | Passed |
| Frontend Vitest | 8 passed |
| TypeScript + Vite build | Passed |
| Prettier | Passed |
| npm advisory check | 0 reported vulnerabilities |
| Python dependency check | No broken requirements; runtime versions pinned to verified Linux image |
| Docker | PostgreSQL, backend and frontend healthy; migration job succeeded |
| PostgreSQL | Proxy-submitted review persisted; finding deletion flag persisted |
| Migration 0003 | Downgrade/upgrade and Alembic drift checks passed |
| Authentication | Direct unauthenticated API request 401; trusted dashboard proxy succeeds |
| Container evaluation | Original 15/15 offline cases completed, no failures |
| Browser | Stored review, evidence and measured diagnostics displayed; honest no-report and quota-blocked N/A states; no console errors |

The Windows symlink privilege test is skipped; mocked path-escape tests pass. Host Python is 3.13;
Docker Python is 3.12. Async Windows tests require loopback access outside the restricted sandbox.
Provider/GitHub tests use mocked HTTP; analyzer subprocesses are real. The configured Groq key
is also used for live frozen evaluations. No key is present in templates or committed files.

The first complete Groq pass is preserved as `groq-initial.*`: 12 TP, 7 FP, 2 FN,
precision 63.2%, recall 85.7%, F1 72.7%, with 15/15 cases completed. Review of that
development run exposed invented requirements. The final policy requires a supported input
domain, an evidenced contract and a concrete harmful trigger; the broader live suite is run
without changing its labels or selecting successful cases.

## Measured regressions

| Suite / mode | TP | FP | FN | Precision | Recall | F1 | Completed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Historical original / offline | 2 | 2 | 12 | 50.0% | 14.3% | 22.2% | 15/15 |
| Original / offline 1.1 | 9 | 0 | 5 | 100.0% | 64.3% | 78.3% | 15/15 |
| Original / Groq 1.1 | 12 | 3 | 2 | 80.0% | 85.7% | 82.8% | 15/15 |
| Challenge / offline 1.1 | 20 | 0 | 0 | 100.0% | 100.0% | 100.0% | 40/40 |
| Realistic / offline 1.1 | 5 | 2 | 15 | 71.4% | 25.0% | 37.0% | 40/40 |
| Realistic / Groq, quota blocked | 5 | 2 | 15 | 71.4% | 25.0% | 37.0% | **0/40** |

The original live run preceded bounded head-context and quota-handling hardening. Its measured report
retains its original pipeline fingerprint. The first broader attempt timed out; its evidence
is preserved under `evaluation/diagnostics/context-timeout.json` and is not a complete benchmark.
Verified bounded context avoids redundant tool reads in control-flow tests; mismatched or oversized
context stays on the bounded retrieval path. Live performance of this optimization remains unverified.
The later provider diagnostic confirmed the daily quota blocker. The final broader run retained
static findings but completed **no AI cases**: its metrics are not an AI performance estimate.
All failures remain in the report. Groq reported a 200,000-token daily limit, 199,533 used and
2,212 requested. Quota errors now stop retrying immediately, share a per-process cooldown and
recover after the provider reset deadline. No billing or quota settings were changed.

The final [release gate](evaluation/release-gate.json) fails because cases are incomplete and
strict precision/recall thresholds are unmet. It does not certify production readiness. Higher
provider quota and independently adjudicated real PRs are needed to complete that validation.

Completed and incomplete runs are both preserved. Reports are versioned under
[evaluation/](evaluation/). No cases are excluded for failing or lowering the score. The original
labels/diffs are unchanged. Challenge exercises implemented rule families; Realistic is a broader
authored regression suite. Neither establishes accuracy on unseen production repositories.

## Deployment limits

Real GitHub publication and hosted Actions require a remote repository, HTTPS service, integration
secrets and verified token permissions; external interactions are mock-tested locally. Gitleaks
is optional and absent locally; the built-in credential fallback runs with a visible warning.
Independent human-labeled PRs are still needed to establish real-world recall and precision.
Synchronous review requests, per-process admission/rate limits, Python-only semantic static checks,
heuristic secret redaction and one-hop context retrieval remain explicit operational limits.

The isolated Docker verification stack uses disposable test data. Preview services are stopped
at teardown. The user's ignored backend environment retains the configured Groq key. See
[quality policy](QUALITY.md) for release thresholds, reproduction and the data needed next.

## Remaining production work

At the version 1.1 checkpoint, live Groq calls were paused at the user's request after the
provider quota was exhausted. Version 1.2 resumes live testing with the newly authorized
backup credential and smaller-model fallback. Independent human-labeled PR evaluation and
an HTTPS deployment with repository Actions secrets and real publication testing remain
external production work.

## Version 1.2 expanded validation

- Added 200 diffs: 100 regressions and 100 safe fixes, 100 scenarios and 66 semantic families.
- Added Python/JavaScript/TypeScript coverage and grouped development/validation/holdout splits.
- Original suites and historical live scores are unchanged; there are 295 committed diffs in total.
- Added the authorized backup credential, GPT-OSS 20B quota fallback, per-case model provenance
  and fingerprint-checked checkpoint resume. No key values enter reports or review records.
- Backend: 171 passed, 1 Windows symlink privilege skip. All 40 JS/TS snapshots syntax-parsed
  without execution. Generator reproduction, label isolation and completed-error resume verified.
- Frontend: 9 tests passed; TypeScript/Vite build and Prettier checks passed.
- Migration 0004 upgrade, PostgreSQL downgrade/upgrade and Alembic drift checks passed.
- Docker services healthy; a proxy-submitted offline review and provenance were persisted
  and read back from PostgreSQL. The isolated stack contains no actual provider credentials.
- Live 20B tool/strict-output/verification smoke completed, 5,451 observed tokens.
- Expanded live and offline evaluation reports are recorded separately after the frozen runs.

The original 15-case live percentages must not be presented as measured on the expanded corpus.
The current release gate requires all 200 Extended cases and model-routing provenance.

### Complete offline regression results (version 1.2)

| Suite | Completed | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 15/15 | 9 | 0 | 5 | 100.0% | 64.3% | 78.3% |
| Challenge | 40/40 | 20 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| Realistic | 40/40 | 5 | 2 | 15 | 71.4% | 25.0% | 37.0% |
| Extended | 200/200 | 6 | 4 | 94 | 60.0% | 6.0% | 10.9% |

All 295 offline cases completed. These scores measure static tools without LLM analysis.
The low Extended recall exposes broad semantic and multi-language gaps; it has not been
hidden by deleting difficult cases or changing labels. Reports are preserved as
`evaluation/offline-*-v1.2.json` and matching Markdown files.
