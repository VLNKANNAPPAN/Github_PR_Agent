import { useCallback } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Check,
  Clock3,
  Code2,
  GitCommitHorizontal,
  GitPullRequest,
  Info,
  ShieldAlert,
} from "lucide-react";
import { api } from "../services/api";
import { useResource } from "../hooks/useResource";
import {
  Badge,
  EmptyState,
  ErrorState,
  Loading,
  PageHeader,
  date,
  duration,
  humanize,
  number,
} from "../components/ui";
import { severities } from "../types/api";

export function ReviewDetails() {
  const { id = "" } = useParams();
  const loader = useCallback(
    (signal: AbortSignal) => api.review(id, signal),
    [id],
  );
  const { data: review, loading, error, refresh } = useResource(loader);
  if (loading) return <Loading />;
  if (error || !review) return <ErrorState message={error} retry={refresh} />;
  const models = [
    ...new Set(
      (review.model_usage || [])
        .filter((event) => event.status === "succeeded")
        .map((event) => event.model),
    ),
  ];
  return (
    <>
      <Link className="back-link" to="/reviews">
        Review history
      </Link>
      <PageHeader
        eyebrow={`PULL REQUEST #${review.pull_request_number}`}
        title={review.repository}
        description={`Reviewed ${date(review.created_at)}`}
      >
        <Badge value={review.status} />
      </PageHeader>
      <div className="review-meta">
        <span>
          <GitCommitHorizontal size={16} />
          <code>{review.commit_sha.slice(0, 12)}</code>
        </span>
        <span>
          <Clock3 size={16} />
          {duration(review.execution_time_ms)}
        </span>
        <span>
          <Code2 size={16} />
          {number(review.token_usage)} tokens
        </span>
        <span>
          <GitPullRequest size={16} />
          {humanize(review.publication_status)}
        </span>
        <span className="mode-tag">
          {review.analysis_mode === "offline"
            ? "Deterministic scan"
            : "AI + tools"}
        </span>
      </div>
      {review.status === "partial" && (
        <aside className="notice" role="alert">
          <Info size={18} />
          <p>
            Incomplete review. Findings below are retained, but remaining AI
            coverage and verification did not finish. Retry before relying on
            this review.
          </p>
        </aside>
      )}
      <section className="panel summary-panel">
        <h2>
          <ShieldAlert size={18} />
          Review summary
        </h2>
        <p>{review.summary}</p>
        {models.length > 0 && (
          <p className="subtle">Models used: {models.join(", ")}</p>
        )}
      </section>
      {review.warnings.length > 0 && (
        <aside className="notice">
          <Info size={18} />
          <div>
            <strong>Review limitations</strong>
            <ul>
              {review.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </div>
        </aside>
      )}
      <div className="findings-heading">
        <h2>
          Findings <span className="count-chip">{review.total_findings}</span>
        </h2>
        <span className="subtle">Grouped by severity</span>
      </div>
      {!review.findings.length && (
        <section className="panel">
          <EmptyState
            title={
              review.status !== "completed"
                ? "Analysis did not complete"
                : "No findings reported"
            }
            description={
              review.status !== "completed"
                ? "Check the review limitations and retry with the appropriate configuration."
                : "No validated issues were found within this review’s available context."
            }
          />
        </section>
      )}
      {severities.map((severity) => {
        const findings = review.findings.filter(
          (finding) => finding.severity === severity,
        );
        if (!findings.length) return null;
        return (
          <section className="severity-group" key={severity}>
            <div className="severity-group-label">
              <Badge value={severity} severity={severity} />
              <span>
                {findings.length} finding{findings.length === 1 ? "" : "s"}
              </span>
            </div>
            {findings.map((finding) => (
              <article className="panel finding-card" key={finding.id}>
                <div className="finding-top">
                  <span className="file-location">
                    <Code2 size={16} />
                    {finding.file_path}
                    <span className="line-location">
                      :{finding.line_number}
                    </span>
                  </span>
                  <span className="category-tag">
                    {humanize(finding.category)}
                  </span>
                </div>
                <h3>{finding.title}</h3>
                <p className="subtle">
                  {finding.verification_label === "source_backed"
                    ? "Source-backed hypothesis"
                    : finding.verification_label === "analyzer_reported"
                      ? "Analyzer-reported diagnostic"
                      : "Unverified finding"}
                  {finding.structural_validated
                    ? " · Structural checks passed"
                    : " · Structural checks not recorded"}
                  {" · Semantic correctness unverified · Not reproduced"}
                </p>
                <p className="finding-description">{finding.description}</p>
                {finding.hypothesis && (
                  <details>
                    <summary>Inspect hypothesis and source citations</summary>
                    <p>Symbol: {finding.hypothesis.symbol}</p>
                    <p>
                      Causal mechanism: {finding.hypothesis.causal_mechanism}
                    </p>
                    {finding.hypothesis.alternatives_considered.map(
                      (alternative, index) => (
                        <p key={index}>
                          Alternative considered by model: {alternative}
                        </p>
                      ),
                    )}
                    {[
                      ...finding.hypothesis.contract_provenance,
                      finding.hypothesis.changed_statement,
                      ...finding.hypothesis.supporting_evidence,
                    ].map((ref, index) => (
                      <div className="code-block" key={index}>
                        <div>
                          {ref.artifact_id} · {ref.side} · {ref.start_line}–
                          {ref.end_line}
                        </div>
                        <pre>
                          <code>{ref.quote}</code>
                        </pre>
                      </div>
                    ))}
                  </details>
                )}
                <div className="code-block">
                  <div>
                    Evidence · line {finding.line_number}
                    {finding.is_deletion_related
                      ? " · removed check, summary only"
                      : ""}
                  </div>
                  <pre>
                    <code>{finding.evidence}</code>
                  </pre>
                </div>
                <div className="suggested-fix">
                  <Check size={17} />
                  <div>
                    <strong>Suggested fix</strong>
                    <p>{finding.suggested_fix}</p>
                  </div>
                </div>
                <footer className="finding-footer">
                  <span>
                    {finding.source === "LLM"
                      ? "AI analysis"
                      : "Static analysis"}
                  </span>
                  <span>
                    {Math.round(finding.confidence * 100)}%{" "}
                    {finding.source === "LLM"
                      ? "model self-assessment"
                      : "analyzer confidence"}
                  </span>
                </footer>
              </article>
            ))}
          </section>
        );
      })}
      {review.evidence_ledger && "artifacts" in review.evidence_ledger && (
        <section className="panel">
          <h2>Evidence ledger</h2>
          <p className="subtle">
            Acquired source and tool observations do not confirm a defect.
          </p>
          {review.evidence_ledger.truncated && (
            <p>Evidence budget reached; coverage is incomplete.</p>
          )}
          <details>
            <summary>Inspect source artifacts and investigation events</summary>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(review.evidence_ledger, null, 2)}
            </pre>
          </details>
        </section>
      )}
    </>
  );
}
