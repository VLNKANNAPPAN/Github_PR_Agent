import { useCallback } from "react";
import { Target, Crosshair, Scale, RefreshCw } from "lucide-react";
import { api } from "../services/api";
import { useResource } from "../hooks/useResource";
import {
  EmptyState,
  ErrorState,
  Loading,
  Metric,
  PageHeader,
  Badge,
  date,
} from "../components/ui";
import { severities } from "../types/api";

const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
export function Evaluations() {
  const loader = useCallback(
    (signal: AbortSignal) => api.evaluation(signal),
    [],
  );
  const { data, loading, error, refresh } = useResource(loader);
  const noCompletedAI = Boolean(
    data?.result &&
    data.result.provider !== "offline" &&
    data.result.completed_cases === 0,
  );
  return (
    <>
      <PageHeader
        eyebrow="MEASURABLE QUALITY"
        title="Evaluation results"
        description="Evidence of reviewer performance against seeded, labelled changes."
      >
        <button className="button secondary" onClick={refresh}>
          <RefreshCw size={16} />
          Refresh
        </button>
      </PageHeader>
      {loading ? (
        <Loading />
      ) : error || !data ? (
        <ErrorState message={error} retry={refresh} />
      ) : !data.available || !data.result ? (
        <section className="panel">
          <EmptyState
            title="No evaluation has been run"
            description="Run the evaluation CLI to measure precision, recall, F1 and severity performance on the seeded dataset."
          />
          <div className="command-box">
            <code>python -m evaluation.run_evaluation --provider offline</code>
            <p>
              Run from backend/. Use --provider groq for a live AI evaluation.
            </p>
          </div>
        </section>
      ) : (
        <>
          <div className="evaluation-banner">
            <Badge value={data.result.provider} />
            <span>
              {data.result.models_used?.length
                ? data.result.models_used.join(", ")
                : data.result.model || "Deterministic static tools"}{" "}
              · {data.result.completed_cases}/{data.result.total_cases} cases
              completed · {date(data.result.generated_at)}
              {data.result.dataset_name && " · " + data.result.dataset_name}
            </span>
          </div>
          {data.result.failed_cases > 0 && (
            <aside className="notice" role="alert">
              <p>
                Incomplete evaluation: {data.result.failed_cases} cases failed.
                These scores include missed findings from failed cases and
                cannot pass the production release gate.
                {noCompletedAI &&
                  " No AI cases completed. Retained findings do not establish model accuracy."}
              </p>
            </aside>
          )}
          {data.result.detection_metrics && !noCompletedAI && (
            <section className="panel">
              <div className="panel-heading">
                <h2>Additional diagnostics</h2>
              </div>
              <p className="panel-footnote">
                Detection F1 without severity:{" "}
                {percent(data.result.detection_metrics.f1)}.
                {data.result.severity_agreement != null &&
                  ` Severity agreement: ${percent(data.result.severity_agreement)}.`}
                {data.result.exact_case_accuracy != null &&
                  ` Fully correct cases: ${percent(data.result.exact_case_accuracy)}.`}
                {data.result.negative_cases != null &&
                  ` Safe cases with findings: ${data.result.negative_cases_with_findings}/${data.result.negative_cases}.`}{" "}
                These are authored regression cases; production accuracy
                requires independent review of real pull requests.
              </p>
            </section>
          )}
          <div className="metrics-grid">
            <Metric
              label="Precision"
              value={noCompletedAI ? "N/A" : percent(data.result.precision)}
              detail={`${data.result.false_positives} false positives`}
              icon={<Crosshair size={19} />}
            />
            <Metric
              label="Recall"
              value={noCompletedAI ? "N/A" : percent(data.result.recall)}
              detail={`${data.result.false_negatives} missed findings`}
              icon={<Target size={19} />}
            />
            <Metric
              label="F1 score"
              value={noCompletedAI ? "N/A" : percent(data.result.f1)}
              detail="Harmonic mean of precision and recall"
              icon={<Scale size={19} />}
            />
            <Metric
              label={noCompletedAI ? "Retained findings" : "True positives"}
              value={String(
                data.result.true_positives +
                  (noCompletedAI ? data.result.false_positives : 0),
              )}
              detail={`${data.result.failed_cases} failed cases`}
              icon={<Target size={19} />}
            />
          </div>
          {data.result.provider === "offline" && (
            <aside className="notice">
              <p>
                This run measures deterministic tools only. It does not measure
                AI reasoning or predict real-model performance.
              </p>
            </aside>
          )}
          <section className="panel">
            <div className="panel-heading">
              <h2>Performance by severity</h2>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Severity</th>
                    <th>True positives</th>
                    <th>False positives</th>
                    <th>False negatives</th>
                    <th>Recall</th>
                  </tr>
                </thead>
                <tbody>
                  {severities.map((level) => {
                    const metric = data.result!.severity_performance[level];
                    return (
                      <tr key={level}>
                        <td>
                          <Badge value={level} severity={level} />
                        </td>
                        <td>{metric.true_positives}</td>
                        <td>{metric.false_positives}</td>
                        <td>{metric.false_negatives}</td>
                        <td>{percent(metric.recall)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="panel-footnote">
              Harmless-change false positives:{" "}
              {data.result.harmless_change_false_positives}. Matches require
              category, file path, severity and line proximity.
            </p>
          </section>
        </>
      )}
    </>
  );
}
