# P-02: structured hypotheses and evidence ledger

New model findings require separate contract, trigger, impact and introduction fields.
They also carry a changed-statement citation, contract provenance, supporting source,
the declared symbol, causal mechanism and brief alternative explanations considered.
The provider JSON schema requires a non-null hypothesis and permits only `LLM` findings.
The runtime independently checks every candidate, including scripted/injected clients.

A citation identifies an acquired source artifact, head/base side, line range and exact
quote. Unknown artifacts, missing ranges, mismatched quotes and changed statements that
do not include the finding's diff anchor are withheld. A model cannot assign verification
labels, structural validation, observation IDs or witness outcomes. Invalid candidates
remain visible as withheld events; independent valid candidates remain usable. Rejected
candidates make the procedure partial rather than turning missing evidence into certainty.

Descriptions are rendered from accepted contract/trigger/impact/introduction fields.
Qualifiers remain in those fields. The model's free-form description is retained only in
its untrusted proposal event, never used as the accepted finding narrative.

## What each assessment means

| Field/value | Meaning | Does not establish |
| --- | --- | --- |
| `structural_validated=true` | Schema, diff location and required provenance checks passed | Semantic correctness |
| `verification_label=source_backed` | A structured model hypothesis cites acquired, matching source | A true introduced defect or a reproduced failure |
| `verification_label=analyzer_reported` | An actual observed analyzer diagnostic is retained with its artifact ID | An independently confirmed defect |
| `verification_label=unverified` | Legacy result or structural probe without recorded provenance | Source support, semantic correctness or reproduction |

There is no witness runner in P-02. The dashboard and GitHub finding renderer explicitly
say semantic correctness is unverified and reproduction was not performed. Numeric model
confidence is labelled a model self-assessment. The false division-by-zero probe against
`3 / 1` remains a structural-validity test and is rejected at the runtime model boundary
when it lacks a hypothesis. A structurally complete but incorrect hypothesis can still pass;
these checks do not prove its contract interpretation or causal explanation.

## Inspectable acquisition history

Each review stores a versioned JSON ledger alongside its findings. It contains redacted
source excerpts, SHA-256 artifact identities, source locators, completeness, retrieval
reasons, validated tool arguments, cache use, timings, tool outcomes, exclusions, proposal
revisions, withheld candidates and final structural/source assessments. A second model
pass is recorded as model verification, never as independent or execution evidence.
No private reasoning transcript is requested or stored.

Raw analyzer observations remain in the ledger even when the existing SQL-flow policy
suppresses a redundant Bandit warning. Structured model duplicates are consolidated by
path, declared symbol, trigger and causal mechanism rather than title alone. Distinct
triggers remain separate, and source observation IDs are combined. Symbol identity is
still model-declared; AST-backed indexing is P-03. No new unmeasured static-warning
suppression or merge-blocking policy is introduced.

`MAX_EVIDENCE_BYTES` defaults to 600,000 bytes per review and is part of the evaluation
configuration fingerprint. Artifacts/events are bounded and redacted before retention.
Exhaustion is explicit (`truncated=true`), makes the procedure partial and prevents absent
artifacts from supporting findings. Malformed tool argument text and malformed final
envelopes are not echoed into logs or prompts. The API returns full evidence on analysis
and review detail responses; history pages omit the large ledger payload.

Declared revision metadata and source digests identify supplied snapshots. They do not
prove Git ancestry or establish a resolved comparison base. Null/unknown base identity is
preserved. P-03 will provide pinned base/head context; P-02 does not claim it already exists.

## Persistence and deployment

Migration `0005` adds the review ledger plus nullable hypothesis, verification label,
structural-validation flag and observation IDs on findings. Existing rows retain null
hypotheses, `unverified`, false structural validation and empty observation IDs. No old
record is silently promoted to source-backed or reproduced. Upgrade, downgrade and
re-upgrade preserve old reviews/findings. Apply migrations before starting the new backend:

```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m alembic check
```

Health checks reject databases missing the new columns. Review history avoids loading
ledger bodies; detail requests load the stored snapshot. Crash-durable stage checkpoints,
leases, supersession and cancellation persistence remain P-07 work.

P-01's committed reports/manifests remain immutable. The pipeline fingerprint changes
deliberately, so historical live reports cannot satisfy the existing production gate.
Precision/recall thresholds and the production/advisory distinction are unchanged. Local
provider tests use scripted clients or mocked HTTP; they are not live-model evaluation.

The shared report/checkpoint reader now permits at most 32,000,000 bytes and bounds the
read itself. The previous 2 MB report/5 MB checkpoint transport limits could reject
otherwise valid 200-case reports after adding evidence ledgers. This changes the artifact
transport capacity, not release-quality thresholds. Oversized input still fails closed.
An initial local static run was stopped when this incompatibility was identified; its
completed reports and partial checkpoint remain under `backend/evaluation-results/p02/`.
Final verification uses the separate `backend/evaluation-results/p02-final/` reports.

## Verification artifacts

- [Scripted contract demonstration](evaluation/evidence-p02-example.json): a documented
  empty-input contract, removed guard, accepted structured hypothesis and a forged
  reproduction claim that is withheld. The partial result is intentional. This uses no
  model provider or witness runner and is not a precision/recall measurement. Reproduce
  from `backend/` with `python -m evaluation.evidence_demo --output evaluation-results/demo.json`.
- [Regression/integrity record](evaluation/evidence-p02-verification.json): all 295 static
  cases completed with zero provider tokens. Accepted static findings are identical to
  P-01 after excluding generated IDs and the new assessment fields. Every artifact digest
  was recomputed and every diagnostic observation ID resolved. No ledger was truncated.
- Backend: 200 passed, one Windows symlink privilege skip. Frontend: 11 passed, production
  build passed. Ruff, format and dependency checks passed. SQLite migration upgrade,
  downgrade, re-upgrade, legacy-row defaults, Alembic drift and API/database roundtrip
  checks passed. Docker was unavailable locally; PostgreSQL checks run in hosted CI.

The final Extended report is 2,222,541 bytes, exceeding the previous 2 MB transport limit.
All case statuses and local raw-report hashes are retained in the verification record;
complete local raw reports remain in the ignored output directory. Hosted CI uploads its
full reports as artifacts. Production release requirements are still unmet; these offline
runs do not establish current model performance or a clean-code verdict.
