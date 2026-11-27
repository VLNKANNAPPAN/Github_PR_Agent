Current policy: see [Benchmark v2](BENCHMARK_V2.md). Version 1.2 defaults to 200 Extended cases
and quota-aware model/key fallback; the version 1.1 measurements below are historical evidence.

# Review quality and release policy

PR Sentinel 1.1 combines independent deterministic checks, model analysis and a second model
verification pass. The verifier tries to disprove candidates using guards and contracts, removes
unsupported candidates, then checks for missed defects. It uses the same model and is not an
independent human oracle. Self-reported confidence is not a calibrated probability.

## Changes that improve useful coverage

- Seven general Python AST/data-flow rules supplement Ruff, Bandit and secret detection. They
  inspect nullability, bounds, empty inputs, SQL execution, password storage and handle lifetime.
  Source is parsed in an isolated subprocess and never imported or executed.
- Deterministic checks run before model selection and are cached. Model failures retain evidence
  and earlier batches as a `partial` review. Partial reviews cannot be published to GitHub.
- Bounded file batches preserve original line numbers. Verified head source is supplied up front
  when it fits the batch budget; incomplete or oversized context uses the tool retrieval path. Actual provider token usage is counted
  across batches. Time, output, context, tool calls and concurrency are bounded.
- API `file_contents` and CLI `--context-json` accept bounded path-to-source maps. GitHub fetches
  head-pinned changed blobs and direct imported Python modules, excluding symlinks and sensitive
  files. Missing context is not proof of safety. Provide context from the reviewed head commit.
- Removed guards can produce summary-only findings anchored to surviving hunk lines. Evidence
  must quote both removed and surviving code; unrelated pre-existing issues are out of scope.
- Import-only Bandit warnings are suppressed. Proven SQL construction/sink locations consolidate
  duplicate SQL alerts. Other static findings are retained; generic analyzer warnings can still
  produce false positives and cannot be silently dismissed by the model.
- Groq uses native tool calls, then strict JSON generation, then verification. These are separate
  requests because strict structured output and tool calling cannot be combined in one request.
  Transient errors use bounded retries and rate-limit headers pace subsequent requests.
  Daily-quota errors stop retrying immediately. A shared provider client serializes Groq calls,
  preserves a per-process cooldown across reviews and permits recovery after its reset deadline.

## Evaluation sets and protection against overfitting

| Set | Purpose | Cases |
| --- | --- | --- |
| Original | Unchanged historical smoke benchmark and before/after comparison | 15 |
| Challenge | Paired rule regressions with variable/guard variations | 40: 20 vulnerable, 20 safe |
| Realistic | Existing-file edits, deletion regressions, contracts and related modules | 40: 20 vulnerable, 20 safe |

All sets are authored synthetic data. Challenge cases exercise implemented rules and their high
scores must not be described as independent generalization. Realistic cases were frozen before
the first live evaluation of that suite; they are broader regression evidence, not customer production data.
The original dataset hash remains
`cfd35433c84b263f163cadb803339de8ce193d15df41ea67fd94bddb019091d0`.

The historical smoke set is development data. Its first complete live run revealed unsupported
requirements, leading to stricter general contract/trigger criteria before the broader live run.
Both complete runs are retained. This is an engineering iteration, not an independent blind trial.

No labels, case names, expected findings or vulnerable/fixed filenames are sent to the model.
The review path has no dataset imports, label lookups, case-specific rules or benchmark modes.
Ground truth is consumed only by the evaluator after inference. Do not revise labels, prompts
or rules repeatedly against a held-out score. When fixing a general failure, preserve the old
report and evaluate on a newly adjudicated holdout as well. Do not select only successful cases
or the best random run. Repeated runs and model/provider changes should be recorded separately.

Strict matching requires category, path, severity and line distance at most two, using maximum
one-to-one matching. A severity mismatch counts as both FP and FN. This location-based matching
does not establish semantic equivalence; human adjudication remains necessary. Failed cases stay
in denominators. Reports also expose detection without severity, severity agreement, fully
correct cases, safe cases with findings, TP/FP/FN, status, usage and warnings.

## Reproduce and inspect

Run from `backend/`, after installing dependencies. Offline needs no model credential. Groq
requires `LLM_PROVIDER=groq` and `GROQ_API_KEY` in ignored `backend/.env`. The template stays blank.

```powershell
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider offline --output ../docs/evaluation/offline-v1.1.json
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider groq --output ../docs/evaluation/groq-v1.1.json
..\.venv\Scripts\python.exe -m evaluation.run_evaluation --provider groq --dataset evaluation/realistic --output evaluation-results/latest.json
..\.venv\Scripts\python.exe -m evaluation.check_release --report evaluation-results/latest.json
```

Each case has a fresh review budget. Live requests consume provider quota and can be slow on
an 8,000-token/minute account. The CLI writes per-case checkpoints for diagnostics, then atomic
final reports. Checkpoints are not passing reports. Changes to analysis code, configuration or
dataset during an evaluation invalidate the run. Raw fixtures are never executed.

## Production gate

`ENVIRONMENT=production` requires PostgreSQL, an API key of at least 32 characters, a live provider
and `PRODUCTION_EVALUATION_REPORT` pointing to a passing report. Startup and the review CLI fail
closed if the gate fails. The report must use the frozen Extended dataset, the deployed model,
analysis configuration, code and analyzer versions, be at most seven days old, complete all
200 cases, reach strict precision >=0.90 and recall >=0.80, and flag no more than 5% of safe cases.
The gate recomputes counts and metrics from predictions against committed labels, checking case
identities and summary consistency. It is an operational regression gate, not cryptographic
attestation of inference or proof of production accuracy. Keep reports in trusted storage and
run evaluations in the deployment environment; dependency/platform differences invalidate them.
Container builds constrain runtime dependencies to `backend/requirements.lock.txt`, captured
from the verified Linux image. CI also applies the development constraints. Upgrade deliberately
and rerun validation and live evaluation rather than silently changing analyzer versions.

For Compose, generate the report in the shared evaluation volume with the same provider/settings,
then set `PRODUCTION_EVALUATION_REPORT=/app/evaluation-results/latest.json` and enable production.
Do not lower gates to make a report pass. Expose the service only behind TLS and an authenticated
gateway. Admission control and rate limiting are per process; multiple replicas need shared
gateway enforcement. Synchronous requests have bounded duration rather than a durable job queue.

## Data needed to establish real-world accuracy

Use sanitized PR diffs, head-commit changed files, relevant callers/policies, intended behavior,
and human-confirmed issue locations, severity and fixes. Include representative clean PRs,
rejected reviewer comments, large changes and multiple repositories/languages. Split by repository
and time into development, validation and a locked holdout; keep related bug/fix pairs together.
Have two reviewers adjudicate disagreements and audit sampled false negatives. Report per-language,
repository, issue-family and size slices with uncertainty intervals once sample sizes support it.
Collect feedback without automatically training on it or altering locked labels. New languages
currently rely on model reasoning; the deterministic semantic worker supports Python only.

The delivered regression reports quantify this implementation. A deployment still needs real
GitHub permissions/publication verification, workload/load validation and independent PR data
before making broad accuracy or unattended-review claims.

## Delivered validation limit

The complete original Groq smoke run measured precision 0.80, recall 0.8571 and F1 0.8276.
It preceded context-prefetch and quota-handling hardening; its original fingerprint is preserved.
The broader live run was blocked by the account’s daily quota (0/40 completed AI cases). Its
retained static findings must not be described as model accuracy. The final release gate fails. The dashboard shows N/A for AI metrics when no AI case completes;
raw retained counts and failure denominators remain in the saved report.
No cases or labels were removed, no thresholds were lowered and no passing report was fabricated.
Context-prefetch behavior and quota recovery are tested, but broader model effectiveness still
requires a completed live run and independent human-labeled PRs.
