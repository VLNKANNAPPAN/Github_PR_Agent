# Expanded benchmark and quota fallback

Version 1.2 adds 200 diffs from 100 distinct authored mutation scenarios, covering 66 semantic
families. There are 100 regressions and 100 safe fixes: 160 Python, 20 JavaScript and 20 TypeScript
cases. The historical 15-case original, 40-case Challenge and 40-case Realistic suites remain
unchanged, for 295 committed diffs in total.

## Data quality and interpretation

Each new scenario has a supported source contract, one deliberate mutation, a concrete witness,
an expected path/line/category/severity and a matching safe fix. Cases include removed guards,
cross-file dependencies, async completion, cancellation, resource lifetime, boundary logic,
authorization, injection and numeric/time-unit errors. Full source is supplied as bounded context.
Python snapshots are AST-parsed; JavaScript/TypeScript snapshots are syntax-parsed without execution.

Opaque filenames and shuffled hash order avoid vulnerable/fixed filename or parity cues.
Expected labels, witnesses, family identifiers and split assignments never enter reviewer inputs.
The original dataset bytes and labels have not been changed. The generator is deterministic;
tests verify every diff/context mapping and reject duplicate scenario pairs.

Development (118 cases), validation (28) and reserved holdout (54) assignments are grouped by
semantic family, including its cross-language variants. Bug/fix pairs never cross splits.
These are authored regressions, not independent customer PRs or a blind external benchmark.
The 200 paired cases are correlated observations, not 200 independent real-world PRs.
Do not tune on the reserved holdout or replace historical 15-case metrics with a larger sample
count without a corresponding completed model run.

The Python-only deterministic semantic worker cannot reason about all families or JavaScript/
TypeScript. Offline scores measure that limited tool coverage. Live scores use the same review
pipeline as application requests. All cases, including infrastructure failures and false positives
on fixes, remain in the totals. Model, language, family and split metrics are saved separately.

## Authorized fallback policy

Configure secrets only in ignored backend/.env or server environment variables:

    GROQ_API_KEY=<primary credential>
    GROQ_API_KEY_FALLBACK=<backup credential>
    GROQ_MODEL=openai/gpt-oss-120b
    GROQ_FALLBACK_MODEL=openai/gpt-oss-20b
    GROQ_ENABLE_MODEL_FALLBACK=true

The route order is primary key/primary model, backup key/primary model, primary key/smaller model,
then backup key/smaller model. Identical credentials/models are deduplicated. Quota errors alone
permit fallback; authentication errors, rejected requests, invalid findings or unfavorable scores
do not select another key/model. Each route keeps bounded retries, token pacing and an expiring
quota cooldown. Requests are serialized within one application process.

Groq quotas apply at organization level; a second key in the same organization may share exhausted
capacity. Smaller models also have their own provider limits. No billing settings are changed.
GPT-OSS 20B supports the separate native-tool and strict-output stages used here; see
[structured outputs](https://console.groq.com/docs/structured-outputs) and
[rate limits](https://console.groq.com/docs/rate-limits).

Every model response records only model ID, credential slot (primary/fallback), phase, status,
observed tokens, cached tokens and safe error codes. Actual keys and account identifiers are never
recorded. Per-review task context prevents concurrent reviews from mixing provenance. Migration
0004 persists this metadata; the UI displays models that actually produced successful responses.

A case can involve both models if a quota is reached between analysis stages. Reports label
such results as mixed, list all actual models and group case metrics by model combination.
These groups describe execution and are not a controlled comparison of model quality.

## Run and resume

From backend/ after installing dependencies:

    python -m evaluation.run_evaluation --provider offline --output evaluation-results/extended-offline.json
    python -m evaluation.run_evaluation --provider groq --output evaluation-results/extended-live.json

The CLI now defaults to the 200-case Extended suite. Reproduce the original smoke benchmark with
--dataset evaluation; select historical suites with --dataset evaluation/challenge or
--dataset evaluation/realistic. Do not overwrite historical reports with expanded results.

To resume the same interrupted or incomplete run:

    python -m evaluation.run_evaluation --provider groq --output evaluation-results/extended-live.json --resume

Resume requires matching provider policy, code, configuration and dataset fingerprints. Every
completed case is reused, including incorrect predictions and misses. Only incomplete cases are
retried; per-case attempt counts and original timestamps remain visible. A resumed run is marked
in its summary. No failed case is excluded from a final report. Keep earlier incomplete reports
when retrying so infrastructure failures remain auditable.

Optional fixed profiles can set --groq-model, --reasoning-effort and --max-output-tokens. Profiles
are fingerprinted and cannot be mixed through resume. Choose the profile before looking at results.
The default run preserves verification and the normal review budgets.

## Release gate

The current production gate requires the entire Extended suite: at least 100 positive and
100 negative cases, all completed, strict precision at least 0.90, recall at least 0.80 and no
more than 5% of negative cases with findings. Reports must match current code/configuration,
the allowed routing policy and dataset, and have fresh per-case timestamps as well as a fresh
summary. Fallback changes cannot silently qualify an old single-model report.

    python -m evaluation.check_release --report evaluation-results/extended-live.json

Passing these authored regressions is necessary for the configured release gate. Independent,
human-adjudicated real PRs and deployment/load testing are still required for production claims.
