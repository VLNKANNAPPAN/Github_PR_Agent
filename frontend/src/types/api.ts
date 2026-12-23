export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export const severities: Severity[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
export interface EvidenceReference {
  artifact_id: string;
  side: "head" | "base";
  start_line: number;
  end_line: number;
  quote: string;
}
export interface RegressionHypothesis {
  contract: string;
  contract_provenance: EvidenceReference[];
  trigger: string;
  impact: string;
  introduced_by_change: string;
  changed_statement: EvidenceReference;
  supporting_evidence: EvidenceReference[];
  symbol: string;
  causal_mechanism: string;
  alternatives_considered: string[];
}
export interface Finding {
  id: string;
  file_path: string;
  line_number: number;
  severity: Severity;
  category: "BUG" | "SECURITY" | "PERFORMANCE" | "CODE_QUALITY";
  title: string;
  description: string;
  evidence: string;
  suggested_fix: string;
  confidence: number;
  source: "LLM" | "STATIC_ANALYSIS";
  is_deletion_related?: boolean;
  hypothesis?: RegressionHypothesis | null;
  verification_label?: "unverified" | "source_backed" | "analyzer_reported";
  structural_validated?: boolean;
  observation_ids?: string[];
}
export interface Review {
  id: string;
  repository: string;
  pull_request_number: number;
  commit_sha: string;
  status: "completed" | "failed" | "partial";
  publication_status:
    "not_requested" | "pending" | "published" | "failed" | "uncertain";
  analysis_mode: "offline" | "openai" | "groq";
  summary: string;
  findings: Finding[];
  warnings: string[];
  evidence_ledger?:
    | {
        schema_version: number;
        head_revision: string | null;
        base_revision: string | null;
        artifacts: {
          id: string;
          kind: string;
          path: string | null;
          sha256: string;
          source_locator: string;
          complete: boolean;
          lines: { side: string; number: number; content: string }[];
          payload: Record<string, unknown>;
        }[];
        events: Record<string, unknown>[];
        truncated: boolean;
        limitations: string[];
      }
    | Record<string, never>;
  model_usage?: {
    model: string;
    status: string;
    token_usage: number;
    phase: string;
  }[];
  execution_time_ms: number;
  token_usage: number;
  created_at: string;
  total_findings: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  low_count: number;
}
export interface ReviewPage {
  items: Review[];
  total: number;
  page: number;
  page_size: number;
}
export interface Statistics {
  total_reviews: number;
  completed_reviews: number;
  total_pull_requests: number;
  total_findings: number;
  findings_by_severity: Record<Severity, number>;
  findings_by_category: Record<string, number>;
  reviews_over_time: { date: string; count: number }[];
  average_execution_time_ms: number;
  average_token_usage: number;
}
export interface AnalysisInput {
  diff: string;
  repository: string;
  pull_request_number: number;
  commit_sha: string;
}
export interface ReviewFilters {
  page?: number;
  page_size?: number;
  repository?: string;
  severity?: string;
  since?: string;
  until?: string;
}
export interface EvaluationMetric {
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  precision: number;
  recall: number;
  f1: number;
}
export interface EvaluationSummary extends EvaluationMetric {
  total_cases: number;
  completed_cases: number;
  failed_cases: number;
  provider: string;
  model: string | null;
  models_used?: string[];
  dataset_name?: string;
  generated_at: string;
  severity_performance: Record<Severity, EvaluationMetric>;
  harmless_change_false_positives: number;
  detection_metrics?: EvaluationMetric | null;
  severity_agreement?: number | null;
  exact_case_accuracy?: number | null;
  negative_cases?: number;
  negative_cases_with_findings?: number;
}
export interface EvaluationStatus {
  available: boolean;
  result: EvaluationSummary | null;
}
