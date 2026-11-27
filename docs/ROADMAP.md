# Delivery status and future work

All six requested implementation phases are present. Verification evidence is in PROGRESS.md.

| Phase | Delivered |
| --- | --- |
| 1 | FastAPI, configuration, typed schemas, SQLAlchemy, Alembic, health, Compose |
| 2 | Diff parsing/mapping, restricted context, Ruff, Bandit, secret redaction, optional Gitleaks |
| 3 | Native function calling, strict registry/output, bounded loop, mocks, offline persistence |
| 4 | GitHub PR diff/context, inline publication, summary fallback, atomic claims, Actions |
| 5 | React/TypeScript dashboard, charts, filters, details, saved-diff form, API proxy, Docker |
| 6 | Fifteen cases, ground truth, evaluation runner/metrics, reports, tests, CI and documentation |

## Live configuration outside the local build

- Groq is configured locally in the ignored backend environment. Use a live passing regression
  report for deployment; do not substitute offline or synthetic scores for real-world accuracy.
- Deploy a private backend behind HTTPS and configure PR_SENTINEL_API_URL/API_KEY Actions secrets.
- Check hosted CI in GitHub Actions. After deploying the HTTPS backend, verify real token
  permissions and PR publication with the configured repository secrets.
- Protect any remotely hosted dashboard with gateway authentication. Default localhost binding
  and trusted proxy are intended for local/private use.

## Future improvements beyond the requested MVP

- A larger human-adjudicated benchmark with issue identities and semantic matching, multiple
  harmless controls, additional languages and realistic multi-file changes.
- Empirically calibrated confidence/severity from independent human review; analyzer triage
  beyond the delivered import-warning suppression and proven SQL-flow consolidation.
- Broader dependency/caller context and type-aware analysis beyond delivered head-pinned
  changed files, direct imported Python modules and conservative intraprocedural AST checks.
- Durable review queue, worker recovery, shared rate limiting and provider spend accounting.
- Per-user sessions, repository-scoped authorization, secret-manager integration and audit logs.
- Broader GitHub Enterprise/GitHub App identity support and safe maintainer-owned fork workflows.
- Interactive operational recovery UI for uncertain publication (currently requires inspection).
- Dependency/image digest pinning and repeatable upgrade automation.

These are deployment and generalization work beyond the delivered local hardening. Passing
unit tests or authored regressions alone does not certify unattended production review quality.
See QUALITY.md for the release gate and required independent PR data.
