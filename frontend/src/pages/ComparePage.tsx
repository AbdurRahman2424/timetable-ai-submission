import { useEffect, useMemo, useState } from "react";
import * as api from "../api";
import type { RunCompareResponse, RunComparison, RunStatusResponse } from "../types";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, Loading } from "../components/Loading";
import { ErrorBox } from "../components/ErrorBox";
import { StatusPill } from "../components/StatusPill";
import { errorMessage, humanizeKey, shortRunId } from "../lib/format";

export function ComparePage() {
  const [runs, setRuns] = useState<RunStatusResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [comparison, setComparison] = useState<RunCompareResponse | null>(null);
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState("");

  async function loadRuns() {
    setLoading(true);
    setLoadError("");
    try {
      const list = await api.listRuns();
      setRuns(list.slice(0, 12));
      setSelected((current) => {
        if (current.length >= 2) return current.filter((id) => list.some((r) => r.run_id === id));
        const done = list.filter((r) => r.status === "done").map((r) => r.run_id);
        return done.slice(0, 2);
      });
    } catch (err) {
      setLoadError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadRuns();
  }, []);

  function toggle(runId: string, checked: boolean) {
    setSelected((current) =>
      checked ? [...new Set([...current, runId])].slice(0, 10) : current.filter((id) => id !== runId),
    );
  }

  async function handleCompare() {
    if (selected.length < 2) return;
    setComparing(true);
    setCompareError("");
    try {
      setComparison(await api.compareRuns(selected));
    } catch (err) {
      setCompareError(errorMessage(err));
      setComparison(null);
    } finally {
      setComparing(false);
    }
  }

  const selectedRuns = useMemo(
    () => runs.filter((r) => selected.includes(r.run_id)),
    [runs, selected],
  );

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Compare Results</h2>
          <p>Compare solver runs side by side, including hard violations and soft (“minor”) penalty breakdowns.</p>
        </div>
        <button type="button" className="button secondary" onClick={() => void loadRuns()} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh runs"}
        </button>
      </div>

      <Card title="Select runs" subtitle="Choose 2–10 runs. Finished runs are preselected when available.">
        {loading ? (
          <Loading label="Loading runs…" />
        ) : loadError ? (
          <ErrorBox message={loadError} onRetry={() => void loadRuns()} />
        ) : runs.length === 0 ? (
          <EmptyState title="No runs found" hint="Start a run on the Run tab, then come back here to compare it." />
        ) : (
          <>
            <div className="run-select-list">
              {runs.map((run) => {
                const checked = selected.includes(run.run_id);
                return (
                  <label key={run.run_id} className={`run-select-row${checked ? " selected" : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(event) => toggle(run.run_id, event.target.checked)}
                    />
                    <span className="run-select-main">
                      <strong>{(run.solver ?? "RUN").toUpperCase()} · seed {run.seed ?? "–"}</strong>
                      <span>{run.dataset_name ?? "dataset"} · {run.created_at ? new Date(run.created_at).toLocaleString() : "recent run"}</span>
                    </span>
                    <span className="run-select-metrics">
                      Hard <strong>{run.best_hard ?? "–"}</strong> · Soft{" "}
                      <strong>{run.best_soft == null ? "–" : run.best_soft.toFixed(1)}</strong>
                    </span>
                    <code>{shortRunId(run.run_id)}</code>
                    <StatusPill status={run.status} />
                  </label>
                );
              })}
            </div>
            {compareError && <ErrorBox message={compareError} />}
            <div className="form-actions">
              <button type="button" className="button" disabled={comparing || selected.length < 2} onClick={() => void handleCompare()}>
                {comparing ? "Comparing…" : "Compare selected runs"}
              </button>
              <span className="muted">{selectedRuns.length} selected — best means lowest hard, then lowest soft</span>
            </div>
          </>
        )}
      </Card>

      {comparison && (
        <>
          <Card title="Summary" subtitle="Overall hard violations, soft penalty and runtime">
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Run</th>
                    <th>Status</th>
                    <th>Solver</th>
                    <th>Seed</th>
                    <th>Dataset</th>
                    <th>Hard</th>
                    <th>Soft</th>
                    <th>Runtime</th>
                    <th>Sessions</th>
                    <th>Params</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.runs.map((run) => (
                    <tr key={run.run_id}>
                      <td>
                        <code>{run.run_id}</code>{" "}
                        {run.run_id === comparison.best_run_id && <Badge tone="success">Best</Badge>}
                      </td>
                      <td><StatusPill status={run.status} /></td>
                      <td>{run.solver.toUpperCase()}</td>
                      <td>{run.seed}</td>
                      <td>{run.dataset_name}</td>
                      <td>{run.hard ?? "–"}</td>
                      <td>{run.soft == null ? "–" : run.soft.toFixed(1)}</td>
                      <td>{run.runtime_s == null ? "–" : `${run.runtime_s.toFixed(1)}s`}</td>
                      <td>{run.sessions ?? "–"}</td>
                      <td>{formatParams(run.params)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card title="Soft violations — minor penalties" subtitle="Weighted soft penalty by constraint. Lower is better; bold cell is the lowest in that row.">
            <BreakdownTable runs={comparison.runs} field="soft_by_type" emptyText="No soft breakdown available for these runs yet." />
          </Card>

          <Card title="Hard violations by type" subtitle="Unweighted hard-violation counts by constraint. Lower is better; bold cell is the lowest in that row.">
            <BreakdownTable runs={comparison.runs} field="hard_by_type" emptyText="No hard-violation breakdown available for these runs yet." />
          </Card>
        </>
      )}
    </div>
  );
}

function BreakdownTable({
  runs,
  field,
  emptyText,
}: {
  runs: RunComparison[];
  field: "soft_by_type" | "hard_by_type";
  emptyText: string;
}) {
  const keys = useMemo(() => {
    const totals = new Map<string, number>();
    for (const run of runs) {
      for (const [key, value] of Object.entries(run[field] ?? {})) {
        totals.set(key, (totals.get(key) ?? 0) + value);
      }
    }
    return [...totals.entries()].sort((a, b) => b[1] - a[1]).map(([key]) => key);
  }, [runs, field]);

  if (keys.length === 0) return <EmptyState title={emptyText} />;

  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            <th>Constraint</th>
            {runs.map((run) => (
              <th key={run.run_id}>
                {run.solver.toUpperCase()} · seed {run.seed}
                <br />
                <code>{shortRunId(run.run_id)}</code>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {keys.map((key) => {
            const values = runs.map((run) => run[field]?.[key] ?? 0);
            const min = Math.min(...values);
            return (
              <tr key={key}>
                <td>{humanizeKey(key)}</td>
                {values.map((value, index) => (
                  <td key={runs[index].run_id}>
                    {value === min && value !== 0 ? <strong>{formatValue(value)}</strong> : formatValue(value)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function formatValue(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

function formatParams(params: RunComparison["params"]): string {
  if (!params || Object.keys(params).length === 0) return "–";
  const parts = [
    params.iterations != null ? `iter ${params.iterations}` : null,
    params.generations != null ? `gen ${params.generations}` : null,
    params.population_size != null ? `pop ${params.population_size}` : null,
    params.cooling_rate != null ? `α ${params.cooling_rate}` : null,
    params.mutation_rate != null ? `mut ${params.mutation_rate}` : null,
    params.time_limit_s != null ? `limit ${params.time_limit_s}s` : null,
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : "–";
}
