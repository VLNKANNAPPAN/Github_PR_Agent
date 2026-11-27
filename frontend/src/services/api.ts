import axios from "axios";
import type {
  AnalysisInput,
  EvaluationStatus,
  Review,
  ReviewFilters,
  ReviewPage,
  Statistics,
} from "../types/api";

export const http = axios.create({ baseURL: "/api/v1", timeout: 300_000 });
export const api = {
  statistics: async (signal?: AbortSignal) =>
    (await http.get<Statistics>("/reviews/statistics", { signal })).data,
  reviews: async (params: ReviewFilters = {}, signal?: AbortSignal) =>
    (await http.get<ReviewPage>("/reviews", { params, signal })).data,
  review: async (id: string, signal?: AbortSignal) =>
    (await http.get<Review>(`/reviews/${encodeURIComponent(id)}`, { signal }))
      .data,
  analyze: async (body: AnalysisInput) =>
    (await http.post<Review>("/reviews/analyze", body)).data,
  evaluation: async (signal?: AbortSignal) =>
    (await http.get<EvaluationStatus>("/evaluations/summary", { signal })).data,
};
export function errorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 401)
      return "Access denied. Configure the server’s API proxy key.";
    if (!error.response)
      return "The API could not be reached. Check that the backend is running.";
    return (
      error.response.data?.error?.message ||
      `The request failed (${error.response.status}).`
    );
  }
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}
