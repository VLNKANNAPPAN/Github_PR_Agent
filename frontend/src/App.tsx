import { useCallback } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  BookOpen,
  FlaskConical,
  GitPullRequest,
  LayoutDashboard,
  Plus,
  ShieldCheck,
} from "lucide-react";
import { http } from "./services/api";
import { useResource } from "./hooks/useResource";
import { Dashboard } from "./pages/Dashboard";
import { History } from "./pages/History";
import { ReviewDetails } from "./pages/ReviewDetails";
import { Analyze } from "./pages/Analyze";
import { Evaluations } from "./pages/Evaluations";
import { EmptyState } from "./components/ui";

export default function App() {
  const loader = useCallback(
    async (signal: AbortSignal) =>
      (
        await http.get<{ status: string; version: string }>("/health", {
          signal,
        })
      ).data,
    [],
  );
  const health = useResource(loader);
  const location = useLocation();
  const section = location.pathname.startsWith("/evaluations")
    ? "Evaluations"
    : location.pathname === "/analyze"
      ? "New analysis"
      : location.pathname.startsWith("/reviews")
        ? "Reviews"
        : "Overview";
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <Link className="brand" to="/">
          <span className="brand-mark">
            <ShieldCheck size={25} />
          </span>
          <span>
            PR Sentinel<small>REVIEW INTELLIGENCE</small>
          </span>
        </Link>
        <div className="workspace-label">YOUR WORKSPACE</div>
        <nav aria-label="Main navigation">
          <NavLink to="/" end>
            <LayoutDashboard size={18} />
            Overview
          </NavLink>
          <NavLink to="/reviews">
            <GitPullRequest size={18} />
            Review history
          </NavLink>
          <NavLink to="/evaluations">
            <FlaskConical size={18} />
            Evaluations
          </NavLink>
        </nav>
        <div className="sidebar-note">
          <ShieldCheck size={22} />
          <strong>Evidence before everything.</strong>
          <p>Structured findings. Real tools. A review you can inspect.</p>
        </div>
        <div className="sidebar-bottom">
          <a
            href="/api/v1/health"
            target="_blank"
            rel="noreferrer"
            className={`connection ${health.error ? "disconnected" : ""}`}
          >
            <span className="connection-dot" />
            {health.loading
              ? "Checking connection"
              : health.error
                ? "API unavailable"
                : "Backend connected"}
          </a>
          <span className="version">
            {health.data
              ? `PR Sentinel v${health.data.version}`
              : "PR Sentinel"}
          </span>
        </div>
      </aside>
      <div className="workspace">
        <div className="topbar">
          <div className="breadcrumbs">
            <span>Workspace</span>
            <span>/</span>
            <strong>{section}</strong>
          </div>
          <div className="topbar-actions">
            <a
              className="docs-link"
              href="/docs"
              target="_blank"
              rel="noreferrer"
            >
              <BookOpen size={16} />
              API docs
            </a>
            <Link className="button primary" to="/analyze">
              <Plus size={17} />
              New review
            </Link>
          </div>
        </div>
        <main id="main">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/reviews" element={<History />} />
            <Route path="/reviews/:id" element={<ReviewDetails />} />
            <Route path="/analyze" element={<Analyze />} />
            <Route path="/evaluations" element={<Evaluations />} />
            <Route
              path="*"
              element={
                <EmptyState
                  title="Page not found"
                  description="This page does not exist."
                >
                  <Link className="button primary" to="/">
                    Back to overview
                  </Link>
                </EmptyState>
              }
            />
          </Routes>
          <footer className="page-footer">
            <span>PR Sentinel</span>
            <span>Tool-driven review. Human judgment.</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
