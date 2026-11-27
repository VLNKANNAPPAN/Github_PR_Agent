import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { FileCode2, LoaderCircle, Play, Upload } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { PageHeader } from "../components/ui";

export function Analyze() {
  const navigate = useNavigate();
  const [diff, setDiff] = useState("");
  const [repository, setRepository] = useState("");
  const [pr, setPr] = useState(1);
  const [sha, setSha] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const review = await api.analyze({
        diff,
        repository,
        pull_request_number: pr,
        commit_sha: sha,
      });
      navigate(`/reviews/${review.id}`);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }
  async function upload(file?: File) {
    if (!file) return;
    if (file.size > 200_000) {
      setError("Choose a diff smaller than 200 KB.");
      return;
    }
    setDiff(await file.text());
    setError("");
  }
  return (
    <>
      <PageHeader
        eyebrow="NEW ANALYSIS"
        title="Put your changes under review"
        description="Provide a saved Git diff. The backend selects the configured reviewer and runs its tools."
      />
      <form className="panel analyze-form" onSubmit={submit}>
        <div className="panel-heading">
          <h2>
            <FileCode2 size={18} />
            Review a saved diff
          </h2>
          <span className="subtle">No GitHub connection required</span>
        </div>
        <div className="form-content">
          <div className="form-row">
            <label>
              <span>Repository</span>
              <input
                required
                placeholder="owner/repository"
                pattern="[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
                maxLength={200}
                value={repository}
                onChange={(event) => setRepository(event.target.value)}
              />
            </label>
            <label>
              <span>Pull request number</span>
              <input
                required
                type="number"
                min={1}
                step={1}
                value={pr}
                onChange={(event) => setPr(Number(event.target.value))}
              />
            </label>
          </div>
          <label>
            <span>Commit SHA</span>
            <input
              required
              className="monospace"
              pattern="[a-fA-F0-9]{40}"
              placeholder="Full 40-character commit SHA"
              maxLength={40}
              value={sha}
              onChange={(event) => setSha(event.target.value)}
            />
          </label>
          <div className="diff-label">
            <label htmlFor="diff">Unified Git diff</label>
            <label className="upload-label">
              <Upload size={15} />
              Import .diff
              <input
                className="sr-only"
                type="file"
                accept=".diff,.patch,text/plain"
                onChange={(event) => void upload(event.target.files?.[0])}
              />
            </label>
          </div>
          <textarea
            id="diff"
            className="diff-input"
            required
            spellCheck={false}
            value={diff}
            onChange={(event) => setDiff(event.target.value)}
            placeholder={
              "diff --git a/src/example.py b/src/example.py\n--- a/src/example.py\n+++ b/src/example.py\n@@ ..."
            }
          />
          <p className="form-help">
            Generate a diff with <code>git diff BASE...HEAD</code>. Source code
            is treated as untrusted data; detected secrets are redacted before
            AI analysis.
          </p>
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
          <div className="form-footer">
            <span>Reviews may take up to a few minutes.</span>
            <button className="button primary" disabled={busy} type="submit">
              {busy ? (
                <LoaderCircle size={17} className="spin" />
              ) : (
                <Play size={17} />
              )}
              {busy ? "Analyzing changes…" : "Run review"}
            </button>
          </div>
        </div>
      </form>
    </>
  );
}
