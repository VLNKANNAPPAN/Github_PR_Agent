import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Analyze } from "../pages/Analyze";
import { History } from "../pages/History";
import { Dashboard } from "../pages/Dashboard";
import { ReviewDetails } from "../pages/ReviewDetails";
import { Evaluations } from "../pages/Evaluations";
import { api } from "../services/api";

vi.mock("../services/api", () => ({
  api: {
    reviews: vi.fn(),
    analyze: vi.fn(),
    review: vi.fn(),
    statistics: vi.fn(),
    evaluation: vi.fn(),
  },
  errorMessage: (error: Error) => error.message,
}));
const review = {
  id: "review-1",
  repository: "example/repo",
  pull_request_number: 12,
  commit_sha: "a".repeat(40),
  status: "completed",
  publication_status: "not_requested",
  analysis_mode: "offline",
  summary: "A real review summary",
  findings: [
    {
      id: "finding-1",
      file_path: "auth.py",
      line_number: 3,
      severity: "HIGH",
      category: "SECURITY",
      title: "Unsafe input",
      description: "Untrusted code is evaluated.",
      evidence: "eval(input)",
      suggested_fix: "Parse input safely.",
      confidence: 0.9,
      source: "STATIC_ANALYSIS",
    },
  ],
  warnings: ["Partial context"],
  execution_time_ms: 1200,
  token_usage: 0,
  total_findings: 1,
  critical_count: 0,
  high_count: 1,
  medium_count: 0,
  low_count: 0,
  created_at: "2026-11-26T10:00:00Z",
};

describe("API-connected dashboard pages", () => {
  beforeEach(() => vi.resetAllMocks());
  it("shows an honest empty dashboard", async () => {
    vi.mocked(api.statistics).mockResolvedValue({
      total_reviews: 0,
      completed_reviews: 0,
      total_pull_requests: 0,
      total_findings: 0,
      findings_by_severity: { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 },
      findings_by_category: {},
      reviews_over_time: [],
      average_execution_time_ms: 0,
      average_token_usage: 0,
    });
    vi.mocked(api.reviews).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 6,
    });
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>,
    );
    expect(
      await screen.findByText("Your first review starts here"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Analyze a diff" }),
    ).toHaveAttribute("href", "/analyze");
  });
  it("applies history filters and exposes stored reviews", async () => {
    vi.mocked(api.reviews).mockResolvedValue({
      items: [review],
      total: 1,
      page: 1,
      page_size: 10,
    } as never);
    render(
      <MemoryRouter>
        <History />
      </MemoryRouter>,
    );
    expect(await screen.findByText("example/repo")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Repository"), {
      target: { value: "example/repo" },
    });
    fireEvent.change(screen.getByLabelText("Severity"), {
      target: { value: "HIGH" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() =>
      expect(api.reviews).toHaveBeenLastCalledWith(
        expect.objectContaining({
          repository: "example/repo",
          severity: "HIGH",
        }),
        expect.any(AbortSignal),
      ),
    );
  });
  it("shows errors with a working retry", async () => {
    vi.mocked(api.reviews)
      .mockRejectedValueOnce(new Error("Backend unavailable"))
      .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 10 });
    render(
      <MemoryRouter>
        <History />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Backend unavailable",
    );
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No matching reviews")).toBeInTheDocument();
  });
  it("shows findings, evidence and confidence without rendering source HTML", async () => {
    vi.mocked(api.review).mockResolvedValue(review as never);
    render(
      <MemoryRouter initialEntries={["/reviews/review-1"]}>
        <Routes>
          <Route path="/reviews/:id" element={<ReviewDetails />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Unsafe input")).toBeInTheDocument();
    expect(screen.getByText("eval(input)")).toBeInTheDocument();
    expect(screen.getByText("90% analyzer confidence")).toBeInTheDocument();
    expect(screen.getByText("Partial context")).toBeInTheDocument();
  });
  it("labels a false division probe as structural evidence without semantic or reproduction proof", async () => {
    vi.mocked(api.review).mockResolvedValue({
      ...review,
      findings: [
        {
          ...review.findings[0],
          title: "Division by zero probe",
          evidence: "value = 3 / 1",
          source: "LLM",
          structural_validated: true,
          verification_label: "unverified",
          hypothesis: null,
        },
      ],
    } as never);
    render(
      <MemoryRouter initialEntries={["/reviews/review-1"]}>
        <Routes>
          <Route path="/reviews/:id" element={<ReviewDetails />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(
      await screen.findByText("Division by zero probe"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Unverified finding · Structural checks passed/),
    ).toHaveTextContent("Semantic correctness unverified · Not reproduced");
    expect(screen.getByText("90% model self-assessment")).toBeInTheDocument();
  });
  it("exposes source citations and the investigation ledger without claiming reproduction", async () => {
    const ref = {
      artifact_id: "diff:auth.py",
      side: "head",
      start_line: 3,
      end_line: 3,
      quote: "eval(input)",
    };
    vi.mocked(api.review).mockResolvedValue({
      ...review,
      findings: [
        {
          ...review.findings[0],
          source: "LLM",
          structural_validated: true,
          verification_label: "source_backed",
          hypothesis: {
            contract: "Keep input as data",
            contract_provenance: [ref],
            trigger: "External expression",
            impact: "May execute",
            introduced_by_change: "Added eval",
            changed_statement: ref,
            supporting_evidence: [],
            symbol: "module",
            causal_mechanism: "Input reaches eval",
            alternatives_considered: ["No sanitizer supplied"],
          },
        },
      ],
      evidence_ledger: {
        schema_version: 1,
        artifacts: [],
        events: [{ kind: "tool_call" }],
        head_revision: "a".repeat(40),
        base_revision: null,
        truncated: false,
        limitations: [],
      },
    } as never);
    render(
      <MemoryRouter initialEntries={["/reviews/review-1"]}>
        <Routes>
          <Route path="/reviews/:id" element={<ReviewDetails />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(
      await screen.findByText(/Source-backed hypothesis/),
    ).toHaveTextContent("Not reproduced");
    expect(
      screen.getByText("Inspect hypothesis and source citations"),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/diff:auth.py/).length).toBeGreaterThan(0);
    expect(screen.getByText("Evidence ledger")).toBeInTheDocument();
    expect(screen.getByText(/"tool_call"/)).toBeInTheDocument();
  });
  it("submits a diff and navigates to its persisted review", async () => {
    vi.mocked(api.analyze).mockResolvedValue(review as never);
    render(
      <MemoryRouter initialEntries={["/analyze"]}>
        <Routes>
          <Route path="/analyze" element={<Analyze />} />
          <Route path="/reviews/:id" element={<p>Review saved</p>} />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByPlaceholderText("owner/repository"), {
      target: { value: "example/repo" },
    });
    fireEvent.change(
      screen.getByPlaceholderText("Full 40-character commit SHA"),
      { target: { value: "a".repeat(40) } },
    );
    fireEvent.change(screen.getByLabelText("Unified Git diff"), {
      target: { value: "diff --git a/x b/x\n" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run review" }));
    expect(await screen.findByText("Review saved")).toBeInTheDocument();
    expect(api.analyze).toHaveBeenCalledWith(
      expect.objectContaining({ repository: "example/repo" }),
    );
  });
  it("does not fabricate evaluation numbers before a run", async () => {
    vi.mocked(api.evaluation).mockResolvedValue({
      available: false,
      result: null,
    });
    render(
      <MemoryRouter>
        <Evaluations />
      </MemoryRouter>,
    );
    expect(
      await screen.findByText("No evaluation has been run"),
    ).toBeInTheDocument();
  });
  it("does not present an empty partial review as a clean review", async () => {
    vi.mocked(api.review).mockResolvedValue({
      ...review,
      status: "partial",
      findings: [],
    } as never);
    render(
      <MemoryRouter initialEntries={["/reviews/review-1"]}>
        <Routes>
          <Route path="/reviews/:id" element={<ReviewDetails />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Incomplete review",
    );
    expect(screen.getByText("Analysis did not complete")).toBeInTheDocument();
    expect(screen.queryByText("No findings reported")).not.toBeInTheDocument();
  });
  it("does not present retained tool counts as AI accuracy when no AI case completes", async () => {
    const metric = {
      true_positives: 5,
      false_positives: 2,
      false_negatives: 15,
      precision: 5 / 7,
      recall: 0.25,
      f1: 10 / 27,
    };
    vi.mocked(api.evaluation).mockResolvedValue({
      available: true,
      result: {
        ...metric,
        total_cases: 40,
        completed_cases: 0,
        failed_cases: 40,
        provider: "groq",
        model: "openai/gpt-oss-120b",
        generated_at: "2026-11-27T00:00:00Z",
        harmless_change_false_positives: 2,
        severity_performance: {
          CRITICAL: metric,
          HIGH: metric,
          MEDIUM: metric,
          LOW: metric,
        },
      },
    });
    render(
      <MemoryRouter>
        <Evaluations />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No AI cases completed",
    );
    expect(screen.getAllByText("N/A")).toHaveLength(3);
    expect(screen.getByText("Retained findings")).toBeInTheDocument();
  });
  it("shows successful model provenance without presenting failed routes as used models", async () => {
    vi.mocked(api.review).mockResolvedValue({
      ...review,
      model_usage: [
        {
          model: "used-model-a",
          status: "succeeded",
          token_usage: 10,
          phase: "tools",
        },
        {
          model: "unused-model",
          status: "failed",
          token_usage: 0,
          phase: "output",
        },
        {
          model: "used-model-b",
          status: "succeeded",
          token_usage: 20,
          phase: "output",
        },
      ],
    } as never);
    render(
      <MemoryRouter initialEntries={["/reviews/review-1"]}>
        <Routes>
          <Route path="/reviews/:id" element={<ReviewDetails />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(
      await screen.findByText("Models used: used-model-a, used-model-b"),
    ).toBeInTheDocument();
    expect(screen.queryByText("unused-model")).not.toBeInTheDocument();
  });
});
