# PR Sentinel plan execution

Implementation starts with P-01 from the [reviewed implementation plan](plans/PR_Sentinel_Action_Plan.md).
The repository matched the reviewed revision `28ba56a3a55c97a443fe6a8d1c670d19e10e3a82`.
The companion `START_HERE_Project_Roadmap.md` was also reviewed; this repository contains
Sentinel, so xRAG work remains in its own repository. This is the first implementation
increment, not completion of the multi-milestone roadmap.

Input SHA-256 identities:

- `PR_Sentinel_Action_Plan.md`: `031b88b490a29e5eeba1e3436b1ad24875e89fca94cb81eb8ec024791708d1cf`
- `START_HERE_Project_Roadmap.md`: `361e0580e6469042bf579d88c92cf098cf82e985310c5cae8daae52ae61222a9`

## Delivered in this increment

- An immutable manifest records the Git revision and SHA-256 identities of 26 existing
  evaluation artifacts, corpus identities/split counts, installed test/analyzer versions
  and dependency lockfile hashes. Historical reports and dataset labels remain intact.
- Four explicit modes share the deterministic preflight, source bundle, validation and
  configured practical budgets: `static_only`, `single_pass`, `agent`, `agent_with_verifier`.
- `static_only` calls no provider. `single_pass` requests one structured output per bounded
  diff batch, without tool selection, a verifier or validation retries. Its context bundle
  is built by the same procedure as the agent's initial context. Missing/oversized supporting
  context is exposed as a warning. This remains head-context support; pinned base/head
  investigation belongs to P-03.
- `agent` permits bounded adaptive tools without verification. `agent_with_verifier`
  requires a client with verification support and runs that pass. Explicit modes override
  the older preflight/verification switches; omitting the mode preserves legacy behavior.
- JSON reports retain every attempted case, raw accepted findings, failures, model routing,
  observed tokens, timings and tool-call counts. Static, additional-model and union metrics
  are separate. Incremental matched labels equal union TP minus static TP under the existing
  one-to-one strict matching policy. These are authored-label matches, not independent
  semantic judgments. Failed cases remain in all denominators.
- Mode selection enters the configuration fingerprint, so checkpoints cannot be resumed
  under a different comparison mode. Existing report files still load; newly introduced
  fields default to unknown/empty for old artifacts rather than inventing measurements.

## Reproduce

Use the existing pinned setup in the README. From `backend/` on Windows:

```powershell
..\.venv\Scripts\python.exe -m evaluation.freeze_baselines --output ../docs/evaluation/baselines-v1.2-manifest.json
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider offline --mode static_only --dataset evaluation/extended --output evaluation-results/static.json
```

For an authorized live comparison, use the same dataset, provider, model policy and budget
environment variables for all modes, and distinct output paths:

```powershell
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider groq --mode single_pass --dataset evaluation/extended --output evaluation-results/single-pass.json
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider groq --mode agent --dataset evaluation/extended --output evaluation-results/agent.json
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider groq --mode agent_with_verifier --dataset evaluation/extended --output evaluation-results/verifier.json
```

Live commands consume provider quota; none were run for this increment. Compare a static
report from the same code/dataset alongside them. For a matched-token sensitivity run,
freeze `MAX_TOKEN_BUDGET` to the same value and preserve the resulting configuration hashes.
The existing Extended splits are unchanged. Do development experiments with a separately
versioned development-only corpus; do not tune prompts or thresholds against the holdout.

## Remaining work

P-01's live comparison, matched-token sensitivity run and independent usefulness judgment
remain pending. No current model-quality claim follows from the new offline reports.
The local 28-case interim Groq report/progress edits predate this work and are preserved
outside this commit; they are not a completed 200-case comparison or a passing release gate.
No resume percentages were added.

P-02 is now implemented: typed contract/trigger/impact/introduction fields, an evidence
ledger, migration and inspectable dashboard assessments. See the [evidence contract](EVIDENCE_CONTRACT.md).
Next, P-03/P-04 add pinned revision context and typed investigation tools. The constrained
witness runner, durable workers, publication changes and hosted advisory demonstration
remain later work. Production release thresholds are unchanged.

## Verification

The existing local pinned environment passed `pip check`. Backend tests: 180 passed,
one Windows symlink privilege test skipped. Ruff lint and format checks passed.
Frontend: nine tests passed; TypeScript/Vite production build passed.
These are local checks, not a new clean-environment install or a Docker/deployment run.

All 295 cases completed with zero provider tokens. The new `static-*-p01` reports record
real analyzer runs. Historical reports are not overwritten; all four suites reproduce
their prior strict TP/FP/FN counts.

| Suite/report | Completed | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| [Original](evaluation/static-original-p01.md) | 15/15 | 9 | 0 | 5 |
| [Challenge](evaluation/static-challenge-p01.md) | 40/40 | 20 | 0 | 0 |
| [Realistic](evaluation/static-realistic-p01.md) | 40/40 | 5 | 2 | 15 |
| [Extended](evaluation/static-extended-p01.md) | 200/200 | 6 | 4 | 94 |

Each Markdown report has a matching JSON artifact containing per-case findings and identity
hashes. The Extended static baseline still misses 94/100 labelled defects and does not meet
the production release policy. Passing execution checks does not change that outcome.

## P-02 verification

P-02 adds structured hypotheses, acquired-source citations, a redacted bounded ledger,
server-assigned assessment labels, migration `0005`, cause-based consolidation and an
inspectable dashboard. [Implementation and evidence](EVIDENCE_CONTRACT.md) distinguish
schema/source checks from semantic correctness and reproduction.

The final local run passed 200 backend tests (one Windows skip), 11 frontend tests, builds,
lint, formatting, dependency checks and SQLite migration/reversibility checks. All 295
offline cases completed with identical static findings and zero provider tokens. The
initial run and final verification are recorded separately; no historical report was
overwritten. No new live model evaluation or GitHub review publication was performed.
