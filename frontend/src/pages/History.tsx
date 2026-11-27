import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { Filter, RefreshCw, Search } from "lucide-react";
import { api } from "../services/api";
import { useResource } from "../hooks/useResource";
import { ReviewTable } from "../components/ReviewTable";
import { EmptyState, ErrorState, Loading, PageHeader } from "../components/ui";
import { severities } from "../types/api";
import type { ReviewFilters } from "../types/api";

export function History() {
  const [repository, setRepository] = useState("");
  const [severity, setSeverity] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [filters, setFilters] = useState<ReviewFilters>({});
  const [page, setPage] = useState(1);
  const loader = useCallback(
    (signal: AbortSignal) =>
      api.reviews({ ...filters, page, page_size: 10 }, signal),
    [filters, page],
  );
  const { data, loading, error, refresh } = useResource(loader);
  function apply(event: FormEvent) {
    event.preventDefault();
    setPage(1);
    setFilters({
      repository: repository.trim() || undefined,
      severity: severity || undefined,
      since: since ? `${since}T00:00:00Z` : undefined,
      until: until ? `${until}T23:59:59.999Z` : undefined,
    });
  }
  function clear() {
    setRepository("");
    setSeverity("");
    setSince("");
    setUntil("");
    setFilters({});
    setPage(1);
  }
  return (
    <>
      <PageHeader
        eyebrow="REVIEW ARCHIVE"
        title="Review history"
        description="Explore every review, from the first tool call to the final finding."
      >
        <button className="button secondary" onClick={refresh}>
          <RefreshCw size={16} />
          Refresh
        </button>
      </PageHeader>
      <form className="filter-bar panel" onSubmit={apply}>
        <label className="repository-filter">
          <span>Repository</span>
          <div className="input-icon">
            <Search size={16} />
            <input
              aria-label="Repository"
              value={repository}
              onChange={(event) => setRepository(event.target.value)}
              placeholder="owner/repository"
              maxLength={200}
            />
          </div>
        </label>
        <label>
          <span>Severity</span>
          <select
            aria-label="Severity"
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
          >
            <option value="">All severities</option>
            {severities.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <label>
          <span>From</span>
          <input
            aria-label="From date"
            type="date"
            value={since}
            max={until || undefined}
            onChange={(event) => setSince(event.target.value)}
          />
        </label>
        <label>
          <span>Until</span>
          <input
            aria-label="Until date"
            type="date"
            value={until}
            min={since || undefined}
            onChange={(event) => setUntil(event.target.value)}
          />
        </label>
        <button className="button secondary" type="submit">
          <Filter size={16} />
          Apply
        </button>
        <button className="text-button" type="button" onClick={clear}>
          Reset
        </button>
      </form>
      {loading ? (
        <Loading />
      ) : error || !data ? (
        <ErrorState message={error} retry={refresh} />
      ) : (
        <section className="panel">
          <div className="panel-heading">
            <h2>
              All reviews <span className="count-chip">{data.total}</span>
            </h2>
            <span className="subtle">Newest first</span>
          </div>
          {data.items.length ? (
            <ReviewTable reviews={data.items} />
          ) : (
            <EmptyState
              title="No matching reviews"
              description="Adjust your filters or analyze a diff to create a review."
            />
          )}
          <div className="pagination">
            <span>
              Page {page} of {Math.max(1, Math.ceil(data.total / 10))}
            </span>
            <div>
              <button
                className="button secondary"
                disabled={page === 1}
                onClick={() => setPage((value) => value - 1)}
              >
                Previous
              </button>
              <button
                className="button secondary"
                disabled={page * 10 >= data.total}
                onClick={() => setPage((value) => value + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </section>
      )}
    </>
  );
}
