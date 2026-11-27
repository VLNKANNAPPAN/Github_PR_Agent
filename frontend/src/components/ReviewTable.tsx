import { Link } from "react-router-dom";
import { GitPullRequest, Search } from "lucide-react";
import type { Review } from "../types/api";
import { Badge, date, duration } from "./ui";

export function ReviewTable({ reviews }: { reviews: Review[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Pull request</th>
            <th>Commit</th>
            <th>Findings</th>
            <th>Status</th>
            <th>Execution</th>
            <th>Reviewed</th>
            <th>
              <span className="sr-only">Details</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {reviews.map((review) => (
            <tr key={review.id}>
              <td>
                <Link className="repository-link" to={`/reviews/${review.id}`}>
                  <GitPullRequest size={18} />
                  <div>
                    <strong>{review.repository}</strong>
                    <span>Pull request #{review.pull_request_number}</span>
                  </div>
                </Link>
              </td>
              <td>
                <code>{review.commit_sha.slice(0, 7)}</code>
              </td>
              <td>
                <div className="finding-count">
                  <strong>{review.total_findings}</strong>
                  {review.critical_count + review.high_count > 0 && (
                    <span className="risk-count">
                      {review.critical_count + review.high_count} high risk
                    </span>
                  )}
                </div>
              </td>
              <td>
                <Badge value={review.status} />
              </td>
              <td>{duration(review.execution_time_ms)}</td>
              <td className="muted nowrap">{date(review.created_at)}</td>
              <td>
                <Link
                  className="icon-button"
                  to={`/reviews/${review.id}`}
                  aria-label={`View review for ${review.repository} PR ${review.pull_request_number}`}
                >
                  <Search size={17} />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
