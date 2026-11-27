import { useCallback } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  Clock3,
  GitPullRequest,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../services/api";
import { useResource } from "../hooks/useResource";
import {
  EmptyState,
  ErrorState,
  Loading,
  Metric,
  PageHeader,
  duration,
  humanize,
  number,
} from "../components/ui";
import { ReviewTable } from "../components/ReviewTable";
import { severities } from "../types/api";

const colors = ["#fb7185", "#fb923c", "#facc15", "#6ee7b7"];
const tooltip = {
  background: "#141c29",
  border: "1px solid #334155",
  borderRadius: 8,
  color: "#e2e8f0",
};

export function Dashboard() {
  const loader = useCallback(async (signal: AbortSignal) => {
    const [stats, recent] = await Promise.all([
      api.statistics(signal),
      api.reviews({ page_size: 6 }, signal),
    ]);
    return { stats, recent };
  }, []);
  const { data, loading, error, refresh } = useResource(loader);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error} retry={refresh} />;
  const { stats, recent } = data;
  const severity = severities.map((name, index) => ({
    name,
    value: stats.findings_by_severity[name],
    color: colors[index],
  }));
  const categories = Object.entries(stats.findings_by_category).map(
    ([key, value]) => ({ name: humanize(key), value }),
  );
  const byDate = new Map(
    stats.reviews_over_time.map((item) => [item.date, item.count]),
  );
  const activity = Array.from({ length: 14 }, (_, i) => {
    const day = new Date();
    day.setUTCDate(day.getUTCDate() - 13 + i);
    const key = day.toISOString().slice(0, 10);
    return {
      day: day.toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
        timeZone: "UTC",
      }),
      reviews: byDate.get(key) || 0,
    };
  });
  return (
    <>
      <PageHeader
        eyebrow="WORKSPACE OVERVIEW"
        title="Review intelligence"
        description="A clear view of your code quality. Every finding backed by evidence."
      >
        <button className="button secondary" onClick={refresh}>
          <RefreshCw size={16} />
          Refresh
        </button>
      </PageHeader>
      <div className="metrics-grid">
        <Metric
          label="Pull requests reviewed"
          value={number(stats.total_pull_requests)}
          detail={`${number(stats.completed_reviews)} completed review runs`}
          icon={<GitPullRequest size={19} />}
        />
        <Metric
          label="Issues identified"
          value={number(stats.total_findings)}
          detail="Validated findings across your reviews"
          icon={<ShieldCheck size={19} />}
        />
        <Metric
          label="Critical & high"
          value={number(
            stats.findings_by_severity.CRITICAL +
              stats.findings_by_severity.HIGH,
          )}
          detail="Prioritize these findings for inspection"
          icon={<ShieldAlert size={19} />}
          accent="risk"
        />
        <Metric
          label="Average review time"
          value={duration(stats.average_execution_time_ms)}
          detail={`${number(Math.round(stats.average_token_usage))} average provider tokens`}
          icon={<Clock3 size={19} />}
        />
      </div>
      {stats.total_reviews === 0 ? (
        <section className="panel">
          <EmptyState
            title="Your first review starts here"
            description="Analyze a saved Git diff to see findings, review activity and execution metrics."
          >
            <Link className="button primary" to="/analyze">
              Analyze a diff
            </Link>
          </EmptyState>
        </section>
      ) : (
        <>
          <div className="charts-grid">
            <section className="panel severity-panel">
              <div className="panel-heading">
                <h2>Findings by severity</h2>
                <span className="subtle">All reviews</span>
              </div>
              <div className="severity-layout">
                <div className="donut">
                  <ResponsiveContainer width="100%" height={200}>
                    <PieChart>
                      <Pie
                        data={severity.filter((item) => item.value)}
                        dataKey="value"
                        innerRadius={64}
                        outerRadius={85}
                        stroke="none"
                        paddingAngle={4}
                        isAnimationActive={false}
                      >
                        {severity
                          .filter((item) => item.value)
                          .map((item) => (
                            <Cell key={item.name} fill={item.color} />
                          ))}
                      </Pie>
                      <Tooltip contentStyle={tooltip} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="donut-label">
                    <strong>{stats.total_findings}</strong>
                    <span>findings</span>
                  </div>
                </div>
                <div className="chart-legend">
                  {severity.map((item) => (
                    <div key={item.name}>
                      <span
                        className="legend-dot"
                        style={{ background: item.color }}
                      />
                      <span>{humanize(item.name)}</span>
                      <strong>{item.value}</strong>
                    </div>
                  ))}
                </div>
              </div>
            </section>
            <section className="panel">
              <div className="panel-heading">
                <h2>Review activity</h2>
                <span className="subtle">Last 14 days · UTC</span>
              </div>
              <div className="chart-area">
                <ResponsiveContainer width="100%" height={210}>
                  <AreaChart
                    data={activity}
                    margin={{ top: 12, right: 12, left: -26, bottom: 0 }}
                  >
                    <defs>
                      <linearGradient
                        id="activity-fill"
                        x1="0"
                        y1="0"
                        x2="0"
                        y2="1"
                      >
                        <stop
                          offset="0%"
                          stopColor="#6ee7b7"
                          stopOpacity={0.25}
                        />
                        <stop
                          offset="100%"
                          stopColor="#6ee7b7"
                          stopOpacity={0}
                        />
                      </linearGradient>
                    </defs>
                    <CartesianGrid
                      stroke="#243042"
                      vertical={false}
                      strokeDasharray="3 6"
                    />
                    <XAxis
                      dataKey="day"
                      tick={{ fill: "#94a3b8", fontSize: 12 }}
                      axisLine={false}
                      tickLine={false}
                      minTickGap={26}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fill: "#94a3b8", fontSize: 12 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip contentStyle={tooltip} />
                    <Area
                      type="monotone"
                      dataKey="reviews"
                      stroke="#6ee7b7"
                      strokeWidth={2}
                      fill="url(#activity-fill)"
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>
          <div className="bottom-grid">
            <section className="panel recent-panel">
              <div className="panel-heading">
                <div>
                  <h2>Recent reviews</h2>
                  <p>Your latest analysis runs</p>
                </div>
                <Link className="text-link" to="/reviews">
                  View all reviews
                </Link>
              </div>
              <ReviewTable reviews={recent.items} />
            </section>
            <section className="panel categories-panel">
              <div className="panel-heading">
                <h2>Issue categories</h2>
                <Activity size={17} className="muted" />
              </div>
              {categories.length ? (
                <div className="category-chart">
                  <ResponsiveContainer width="100%" height={230}>
                    <BarChart
                      layout="vertical"
                      data={categories}
                      margin={{ left: 0, right: 25, top: 10 }}
                    >
                      <XAxis type="number" hide />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={100}
                        tick={{ fill: "#a8b6c8", fontSize: 13 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        contentStyle={tooltip}
                        cursor={{ fill: "#1c293a" }}
                      />
                      <Bar
                        dataKey="value"
                        fill="#8b9cf6"
                        radius={[0, 4, 4, 0]}
                        barSize={18}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="inline-empty">No findings to categorize.</p>
              )}
              <p className="panel-footnote">
                Findings from static analysis and AI review.
              </p>
            </section>
          </div>
        </>
      )}
    </>
  );
}
