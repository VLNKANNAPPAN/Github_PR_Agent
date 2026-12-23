# PR Sentinel: implementation plan

**Purpose:** identify actionable regressions introduced by a PR, investigate the required code context, and publish findings with explicit evidence and verification status.

**Initial scope:** Python repositories with a known test command, reproducible pinned environment and bounded PR size. Keep existing JS/TS static/saved-diff support labelled separately. Extend dynamic reproduction to additional languages only after the Python path is reliable.

The central experiment is whether adaptive investigation improves review usefulness relative to static tools and one context-rich model pass. Native tool calling and the existing custom loop are sufficient; no orchestration-framework migration is required.

## 1. Architecture decisions

Keep FastAPI, PostgreSQL, SQLAlchemy/Alembic, the typed tool registry and existing publication reconciliation. Separate four responsibilities: trusted orchestration, model investigation, untrusted test execution and privileged publication. They can be separate modules/processes before becoming separate services.

```mermaid
flowchart TD
    GH[PR event with pinned base and head] --> API[Authenticate and enqueue durable review]
    API --> W[Review worker and evidence ledger]
    W --> S[Deterministic analyzers]
    W --> A[Bounded model investigation]
    A --> C[Read symbols, callers and tests at pinned revisions]
    A --> H[Structured regression hypothesis]
    H --> R[Optional isolated base/head witness runner]
    S --> V[Structural validation and evidence assessment]
    R --> V
    H --> V
    V --> P[Publication policy]
    P --> PUB[Trusted publisher with current-head check]
    PUB --> GHOUT[Advisory review and execution status]
```

An agent can select evidence-gathering actions. It cannot select arbitrary commands, credentials, repository roots or publication destinations. Model confidence remains a self-assessment unless calibrated against independent labels.

## 2. Evidence and state contracts

| Record | Fields/behavior |
|---|---|
| Review identity | Repository, PR, comparison-base revision, head revision, analysis/configuration fingerprint and explicit rerun generation |
| Context item | Revision, path, symbol/line range, content digest, retrieval reason, completeness and source locator |
| Regression hypothesis | Contract with provenance, triggering input/interleaving, predicted harmful result, changed statement, explanation of introduction and supporting context |
| Finding evidence | Analyzer diagnostic, source excerpts, witness/test artifacts, alternative explanations investigated and verification outcome |
| Witness result | Identical test digest, base/head revisions, environment identities, commands selected from an allowlist, exit classification, bounded logs, repeated-run results and resource usage |
| Review state | `queued`, `running`, `completed`, `partial`, `failed`, `superseded`, `cancelled`; publication state remains separate |
| Feedback | Accepted/rejected/uncertain, reviewer reason, linked fix where available; append-only evaluation feedback rather than silent label editing |

Use verification labels such as `source_backed`, `analyzer_reported`, `reproduced_regression`, `reproduced_preexisting`, `not_reproduced`, `invalid_witness` and `environment_unavailable`. Structural validation is recorded independently of semantic correctness.

A base/head failure difference is a regression witness only when it expresses an evidenced intended contract. A deliberately changed API may invalidate an old behavior expectation. PR descriptions and comments are untrusted evidence of intent, not sufficient authorization for tools or publication.

## 3. Work packages

### P0. Freeze baselines and define review usefulness

Preserve the existing 15-, 40- and 200-case reports and their revisions. Reproduce clean environment checks; identify mocks, real analyzers, real provider runs and actual GitHub publication separately. Reconcile the resume's 28-case percentages with a committed report or remove the unsupported figures.

Implement configuration modes: `static_only`, `single_pass`, `agent`, `agent_with_verifier`. Keep the input corpus, model policy and publication rules consistent. For the primary comparison, give the single-pass mode a well-designed deterministic context bundle, not just a raw diff. Give the agent access to the same permitted information with its adaptive tools. Compare both under fixed practical limits; add a matched-token sensitivity run to understand the role of extra spending.

**Acceptance:** baseline reports contain all attempted cases, static findings, additional model findings, false comments, completion, timings and token usage. No current model-performance claim is inferred from an offline run.

### P1. Turn findings into inspectable hypotheses

Extend `schemas/finding.py`, the model prompt/output schema, `agent/validators.py` and database migrations. Require the contract, trigger, impact and introduced-by-change explanation as separate fields. Validate evidence locations and static provenance as today. Do not claim that schema validation proves the narrative.

Add an evidence ledger: tool calls, requested revision/path/range, returned artifact identity, exclusions, hypothesis revisions and verification outcomes. A candidate must point to evidence already obtained; the model cannot invent an analyzer result or witness outcome. The final description is rendered from accepted structured fields and preserves qualifiers.

Consolidate duplicate roots using path/symbol, trigger and causal mechanism, not only normalized titles. Retain all underlying analyzer observations, but use a measured publication policy to avoid posting generic or redundant tool warnings. Distinguish observed tool output from confirmed defect; deterministic tools can produce false positives.

**Acceptance:** the prior false division-by-zero probe remains a structural-validity test, and the UI makes clear it has no semantic/reproduction evidence. Invalid candidates are withheld; valid independent candidates remain usable. Missing evidence yields a limitation, not fabricated certainty.

### P2. Build bounded, revision-aware code investigation

The current changed-file and direct-import context is a useful start. Add a Python AST symbol index over the pinned snapshots: definitions, imports, simple call sites and nearby tests. Supply `read_symbol`, `find_references`, `read_test_contract` and `read_revision_diff` tools with validated arguments. Represent ambiguous dynamic dispatch and unresolved imports explicitly; an AST index is not a complete call graph.

Use the resolved comparison base and head consistently. Store the merge base used to obtain a PR-style diff; check related contracts at both revisions. Support renames, deleted guards and changed callees with unchanged callers. Keep line anchors separate from the logical location of the root cause so removed-line findings are not lost.

Set explicit per-review budgets for files, bytes, symbols, tool calls, tokens and elapsed time. Give each additional read a recorded hypothesis/evidence gap. Cache using revision, tool, validated arguments and relevant configuration. Do not cache distinct context requests only by tool name. Do not repeatedly reread an unchanged excerpt to create the appearance of investigation.

**Acceptance:** known cross-file fixtures require and receive caller/contract context; unavailable context is surfaced; no tool reads another revision by accident; negative examples show valid guards suppress speculative findings. Agent traces reveal useful actions rather than private chain-of-thought.

### P3. Add a constrained regression witness runner

Start with pure-function and small module-level Python defects in an approved fixture harness. The model proposes test code and a fixture reference; trusted orchestration chooses the runner, revision mounts, working directory, limits and command. Support one witness attempt plus one bounded repair initially. Every attempt remains recorded; no best-of-many cherry-picking.

Execute the identical witness against base and head using the same approved environment when dependencies permit. Record lockfile changes. If different dependency environments are necessary, expose that confound and use a small revision/environment matrix where practical; do not attribute every failure to the code change. Run each promising pair three times initially to expose obvious nondeterminism, while documenting that this is not proof of absence of flakiness.

| Base result | Head result | Interpretation |
|---|---|---|
| Pass | Assertion failure expressing evidenced contract | Candidate reproduced regression; inspect whether the contract remains intended. |
| Same functional failure | Same functional failure | Likely pre-existing behavior; withhold as an introduced defect. |
| Pass | Pass | Not reproduced; source-backed findings may remain qualified. |
| Failure | Pass | Possible fix or incompatible witness; not a new head regression. |
| Import/setup error, collection error, timeout, killed process or inconsistent runs | Any | Inconclusive/invalid/environment failure; not an automatically confirmed bug. |

The runner must distinguish assertion failures from setup/collection/environment errors. Avoid tests that contain the alleged bug in the test itself, trivially assert `False`, branch on revision identity, use elapsed-time guesses or use expected labels. Inspect the witness's connection to a source-backed contract. Keep the generated test unchanged between revisions and record it for review. Generated tests remain fallible evidence.

**Execution boundary:** never run PR code or dependency installation hooks in a process with model, GitHub, database or deployment credentials. Use an ephemeral isolated worker with an unprivileged user, no Docker socket/host mounts, read-only source, bounded scratch space, disabled network during execution, dropped capabilities, CPU/memory/PID/time/output limits and cleanup on cancellation. Set up allowlisted pinned dependencies in a separate controlled preparation stage. Repository build/test hooks are untrusted too.

A standard container is not a complete boundary for arbitrary hostile code. The first reproduction release supports trusted demonstration repositories or an appropriately isolated disposable VM/stronger sandbox. Do not enable unrestricted public-fork execution until the isolation model is reviewed and demonstrated. Publication and orchestration retain separate credentials and treat runner artifacts as untrusted bounded input.

**Acceptance:** demonstrate base-pass/head-fail, pre-existing defect, invalid test, missing dependency, timeout, flaky outcome and budget exhaustion. The publisher cannot infer `reproduced_regression` from a model-written claim or an arbitrary nonzero exit code.

### P4. Make CI execution recoverable

Replace the long synchronous GitHub request with durable submission: return `202` and a review/job ID; a worker leases work from PostgreSQL. Extend or separate the existing `github_jobs` state rather than adding a second unrelated identity system. Use atomic claims, lease heartbeats and recovery; terminate or supersede stale work when the head changes. A request cancellation and a lost HTTP response must not duplicate analysis/publication.

Store retries, provider fallback provenance, per-review spending limits and checkpointed stages. Preserve completed deterministic evidence after provider failure. Make coverage explicit: files eligible, files reviewed, files skipped, incomplete context and languages without supported analysis. `completed` means the declared analysis procedure finished; it never means the PR has no bugs.

**Acceptance:** worker crash/restart, duplicate event, lease expiry, new head, quota exhaustion and cancellation all have defined states. Stage recovery does not silently reuse evidence from a different revision or configuration.

### P5. Deploy an advisory integration with a measured publication policy

Use the current GitHub Actions integration for the first hosted demonstration. Submit metadata, poll status with bounded waits and expose a job summary/artifact. Retain stale-head checks and ambiguous-publication reconciliation. Recheck head before publishing and reconcile afterwards: GitHub may accept a review tied to an older SHA during a race, so label it stale and prevent it from being represented as coverage of the new head.

Use finding fingerprints to update/consolidate bot feedback and avoid duplicate comments. Keep the existing durable marker approach for uncertain writes; do not blindly repost after a timeout. Publish concise contract/trigger/impact, exact code evidence, verification label and witness link. Surface incomplete coverage even when useful findings exist.

Initially use advisory comments and separate execution status. An execution-success indicator must not be called a clean-code verdict. A failure of the AI service is an incomplete analysis outcome, separate from the project's mandatory deterministic build/test checks.

For a later GitHub App deployment, use narrowly scoped installation permissions, event handling and the Checks API for queued/in-progress/completed reporting. Decide this integration before choosing token permissions; writing Checks requires GitHub App-based authentication according to GitHub's current API documentation. This is a later integration milestone, not a prerequisite to the first Actions demo.

Only introduce a merge-blocking policy after independent evidence supports a narrowly defined finding class. Preserve existing regression release thresholds; a new advisory demo must not be used to relabel a failing production gate as passed. Add production and advisory configuration deliberately and document the distinction rather than quietly weakening the gate.

**Acceptance:** a real hosted PR demonstrates publication, a subsequent commit, stale handling, a safe retry without duplicate comments, service failure and an unsupported/skipped PR. Do not claim live CI integration from mocked HTTP tests alone.

## 4. Evaluation protocol

Retain the existing 200-case authored suite and grouped splits. Freeze prompts/policy before holdout inference. It is regression coverage, not evidence of performance on arbitrary repositories. Complete a budgeted live run and retain mixed-model fallback provenance; evaluate model-specific profiles separately if comparing model quality.

Build a staged real-change set: first 10 development PRs, then a target of 50 real PRs across at least five repositories (approximately 25 bug-introducing changes and 25 clean or corrective changes). Find the introducing commit as well as the eventual bug fix; reviewing a fix as if it introduced the bug invalidates labels. Pin base/head, relevant contracts, linked tests and human-adjudicated issue identity. Check repository licenses and data handling before redistribution. Keep related history in the same repository/time split. A known fix identifies a positive defect but does not automatically establish that every other comment is false or that a PR is otherwise clean.

Where practical, use two human reviewers for proposed findings and disputed labels; audit false negatives against known defects. If only self-labels exist, state that and defer independent-accuracy claims. Keep a future-time/repository holdout, and avoid a nominal holdout with too few independent repositories to support broad claims. Fifty PRs is an exploratory target, not production certification.

| Metric | Why it matters |
|---|---|
| Human-adjudicated finding precision | Fraction of posted findings that describe a real introduced defect. |
| Incremental true findings beyond static tools | Direct measure of the AI component's contribution. |
| False comments per clean PR and fraction of clean PRs flagged | Measures review noise at product level. |
| Recall on known introduced defects | Measures misses on the labelled positive set; do not claim exhaustive recall without exhaustive labels. |
| Contract/trigger validity | Measures invented assumptions even when path/line/category match. |
| Reproduction yield and invalid-witness rate | Measures how often attempted tests establish the intended base/head difference. |
| Completion and scope | Failures, partial reviews, unsupported files/languages and unavailable environments. |
| Latency and cost | p50/p95 by PR size, tool calls, tokens, retry usage and cost per valid additional finding. |
| Severity/location agreement | Report separately from semantic defect detection; preserve historical strict matching too. |

Compare the four modes on the same cases. Report static versus additional model findings separately, plus the union. Add the reproduction-enabled mode after the first four-mode comparison. Blind adjudicators to system mode when possible. Use paired case-level comparisons and repository/group-aware uncertainty estimates; a bug/fix pair is not two independent production PRs.

Initial advisory policy goals: at least 90% adjudicated precision on published model findings, at most 5% clean PRs receiving a false comment, plus useful incremental true findings beyond static analysis. Freeze practical cost/latency ceilings after measuring the first development run. Report counts and uncertainty; with 25 clean PRs, even zero false comments cannot establish a population false-positive rate below 5%. Do not convert these exploratory targets into an unattended-production guarantee. Preserve the existing authored-suite production gate as a separate necessary condition.

Agent decision gate: retain adaptive investigation if it improves incremental valid findings or materially reduces cost at comparable quality. Verifier decision gate: retain the extra pass if it measurably reduces false comments without unacceptable misses/cost. Reproduction decision gate: publish its yield and invalid-test rate even when disappointing; avoid hiding inconclusive attempts.

## 5. Pull request-sized backlog

| Order | Change | Depends on | Evidence required |
|---|---|---|---|
| P-01 | Reproducible baseline modes and report schema | None | Static/single-pass/agent/verifier comparison |
| P-02 | Structured hypothesis and evidence ledger migrations | P-01 | Inspectable contract, trigger and provenance |
| P-03 | Pinned base/head context and Python symbol/test index | P-02 | Cross-file and deleted-guard fixtures |
| P-04 | Typed investigation tools and budgets | P-03 | Useful bounded tool traces |
| P-05 | Fixed-runner isolated Python harness | P-02 | Execution-boundary and resource-limit tests |
| P-06 | Witness proposal, base/head comparison and result classes | P-04, P-05 | Reproduced/inconclusive/pre-existing cases |
| P-07 | Durable job submission, leasing and supersession | P-02 | Crash/retry/new-head recovery |
| P-08 | Evidence-aware publication and feedback | P-06, P-07 | Stale/duplicate/uncertain-write handling |
| P-09 | Real-change labels and frozen live evaluation | P-01 onward | Independent findings and full denominators |
| P-10 | Hosted advisory CI release and portfolio evidence | P-08, P-09 | Real Actions/publication walkthrough |

## 6. Defer and reconsider

Defer autonomous patch merging, arbitrary shell tools, executing public-fork code without reviewed isolation, unrestricted dependency installation, a multi-agent team, broad language reproduction, Kubernetes, a graph database and treating numeric model confidence as calibrated risk. Use AST/source indexing before considering embedding search for code; precise symbols and references are a better first tool for the narrow supported scope.

Later additions can include GitHub App installation identity, a durable external queue if PostgreSQL leasing becomes inadequate, support for dependency-change matrices, generated regression-test PRs and empirically calibrated publication ranking. Each requires a demonstrated need and a measured benefit.

## References

- [Reviewed Sentinel source](https://github.com/VLNKANNAPPAN/Github_PR_Agent/tree/28ba56a3a55c97a443fe6a8d1c670d19e10e3a82)
- [Existing benchmark splits and release gate](https://github.com/VLNKANNAPPAN/Github_PR_Agent/blob/28ba56a3a55c97a443fe6a8d1c670d19e10e3a82/docs/BENCHMARK_V2.md)
- [Existing quality policy](https://github.com/VLNKANNAPPAN/Github_PR_Agent/blob/28ba56a3a55c97a443fe6a8d1c670d19e10e3a82/docs/QUALITY.md)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitHub Checks API](https://docs.github.com/en/rest/checks/runs)
- [GitHub Apps and repository-scoped permissions](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/about-creating-github-apps)
- [Docker Engine security and daemon attack surface](https://docs.docker.com/engine/security/)
