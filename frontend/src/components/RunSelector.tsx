import { useEffect, useState } from "react";
import { shortRunId } from "../lib/format";
import { RECENT_RUNS_EVENT, loadRecentRuns } from "../lib/recentRuns";

interface RunSelectorProps {
  runId: string;
  onSelect: (runId: string) => void;
  disabled?: boolean;
}

/**
 * Recent runs live in localStorage (the API has no run-listing endpoint), with
 * a free-text field so any run id can still be opened.
 */
export function RunSelector({ runId, onSelect, disabled }: RunSelectorProps) {
  const [draft, setDraft] = useState(runId);
  const [runs, setRuns] = useState(() => loadRecentRuns());

  useEffect(() => {
    const refresh = () => setRuns(loadRecentRuns());
    window.addEventListener(RECENT_RUNS_EVENT, refresh);
    return () => window.removeEventListener(RECENT_RUNS_EVENT, refresh);
  }, []);

  useEffect(() => {
    setDraft(runId);
  }, [runId]);

  const known = runs.some((run) => run.run_id === runId);

  return (
    <div className="run-selector">
      <label className="field grow">
        <span>Recent runs</span>
        <select
          value={known ? runId : ""}
          disabled={disabled}
          onChange={(event) => {
            if (event.target.value) onSelect(event.target.value);
          }}
        >
          <option value="">Select a run…</option>
          {runs.map((run) => (
            <option key={run.run_id} value={run.run_id}>
              {shortRunId(run.run_id)}
              {run.solver ? ` · ${run.solver.toUpperCase()}` : ""}
              {run.label ? ` · ${run.label}` : ""}
              {run.dataset ? ` · ${run.dataset}` : ""}
            </option>
          ))}
        </select>
      </label>

      <label className="field grow">
        <span>Run ID</span>
        <input
          value={draft}
          disabled={disabled}
          placeholder="paste a run id"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && draft.trim()) onSelect(draft.trim());
          }}
        />
      </label>

      <button
        type="button"
        className="button"
        disabled={disabled || !draft.trim()}
        onClick={() => onSelect(draft.trim())}
      >
        Load
      </button>
    </div>
  );
}
