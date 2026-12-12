import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import * as api from "../api";
import type { ConvergencePoint, DatasetSummary, RunCompareResponse, RunStatusResponse, Solver } from "../types";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, Loading } from "../components/Loading";
import { ErrorBox } from "../components/ErrorBox";
import { StatusPill } from "../components/StatusPill";
import { errorMessage, humanizeKey, progressPercent } from "../lib/format";
import { rememberRun } from "../lib/recentRuns";

const GA_DEFAULTS = {
  population_size: 40,
  generations: 150,
  crossover_rate: 0.9,
  mutation_rate: 0.15,
  elite_size: 2,
  tournament_size: 3,
};

const SA_DEFAULTS = {
  iterations: 100000,
  initial_temp: 50,
  cooling_rate: 0.995,
  min_temp: 0.01,
};

const WEIGHT_DEFAULTS: Record<string, number> = {
  section_gap: 3,
  teacher_consecutive: 4,
  section_consecutive: 4,
  teacher_preference: 5,
  course_day_spread: 2,
  room_compactness: 2,
  teacher_daily_balance: 3,
  last_slot_theory: 1,
  teacher_overload: 10,
  friday: 1,
};

export function RunPage() {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetsError, setDatasetsError] = useState("");
  const [datasetName, setDatasetName] = useState("");

  const [solver, setSolver] = useState<Solver>("sa");
  const [seed, setSeed] = useState(0);
  const [timeLimit, setTimeLimit] = useState(60);
  const [ga, setGa] = useState(GA_DEFAULTS);
  const [sa, setSa] = useState(SA_DEFAULTS);
  const [weights, setWeights] = useState<Record<string, number>>(WEIGHT_DEFAULTS);

  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const [runId, setRunId] = useState("");
  const [run, setRun] = useState<RunStatusResponse | null>(null);
  const [history, setHistory] = useState<ConvergencePoint[]>([]);
  const [pollError, setPollError] = useState("");
  const [availableRuns, setAvailableRuns] = useState<RunStatusResponse[]>([]);
  const [selectedCompareIds, setSelectedCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<RunCompareResponse | null>(null);
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState("");

  useEffect(() => {
    let cancelled = false;
    api
      .listDatasets()
      .then((list) => {
        if (cancelled) return;
        setDatasets(list);
        setDatasetName((current) => current || list[0]?.name || "");
        setDatasetsError("");
      })
      .catch((err) => {
        if (!cancelled) setDatasetsError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Poll the run status + convergence every second until the run finishes.
  useEffect(() => {
    if (!runId) return;
    let cancelled = false;
    let timer: number | undefined;

    const tick = async () => {
      try {
        const [status, convergence] = await Promise.all([
          api.getRun(runId),
          api.getConvergence(runId),
        ]);
        if (cancelled) return;
        setRun(status);
        setHistory(convergence.history ?? []);
        setPollError("");
        if (status.status === "done" || status.status === "error") {
          if (timer !== undefined) window.clearInterval(timer);
          timer = undefined;
        }
      } catch (err) {
        if (!cancelled) setPollError(errorMessage(err));
      }
    };

    void tick();
    timer = window.setInterval(() => void tick(), 1000);

    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearInterval(timer);
    };
  }, [runId]);

  useEffect(() => {
    let cancelled = false;
    api
      .listRuns()
      .then((list) => {
        if (!cancelled) setAvailableRuns(list.slice(0, 12));
      })
      .catch(() => {
        if (!cancelled) setAvailableRuns([]);
      });
    return () => {
      cancelled = true;
    };
  }, [run?.status]);

  async function handleStart(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!datasetName) {
      setStartError("Choose a dataset first.");
      return;
    }
    setStarting(true);
    setStartError("");
    setRun(null);
    setHistory([]);
    setPollError("");
    setRunId("");
    try {
      const params =
        solver === "sa"
          ? { ...sa, time_limit_s: timeLimit > 0 ? timeLimit : undefined }
          : { ...ga, time_limit_s: timeLimit > 0 ? timeLimit : undefined };
      const { run_id } = await api.startRun({
        dataset_name: datasetName,
        solver,
        seed,
        params,
        weights,
      });
      rememberRun({ run_id, solver, dataset: datasetName });
      setRunId(run_id);
    } catch (err) {
      setStartError(errorMessage(err));
    } finally {
      setStarting(false);
    }
  }

  function toggleCompareRun(runId: string, checked: boolean) {
    setSelectedCompareIds((current) =>
      checked ? [...new Set([...current, runId])].slice(0, 10) : current.filter((id) => id !== runId),
    );
  }

  async function handleCompare() {
    if (selectedCompareIds.length < 2) return;
    setComparing(true);
    setCompareError("");
    try {
      setComparison(await api.compareRuns(selectedCompareIds));
    } catch (err) {
      setCompareError(errorMessage(err));
      setComparison(null);
    } finally {
      setComparing(false);
    }
  }

  const chartData = useMemo(() => {
    if (history.length <= 1500) return history;
    const step = Math.ceil(history.length / 1500);
    return history.filter((_, index) => index % step === 0 || index === history.length - 1);
  }, [history]);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Run</h2>
          <p>Configure a solver, launch it, and watch the search converge.</p>
        </div>
      </div>

      <Card title="Start a run" subtitle="POST /api/runs · executed in the background">
        {datasetsError ? (
          <ErrorBox
            title="Backend unavailable"
            message={datasetsError}
            onRetry={() => {
              setDatasetsError("");
              api
                .listDatasets()
                .then((list) => {
                  setDatasets(list);
                  setDatasetName((current) => current || list[0]?.name || "");
                })
                .catch((err) => setDatasetsError(errorMessage(err)));
            }}
          />
        ) : (
          <form className="stack" onSubmit={handleStart}>
            <div className="form-grid">
              <label className="field">
                <span>Dataset</span>
                <select
                  value={datasetName}
                  onChange={(event) => setDatasetName(event.target.value)}
                >
                  {datasets.length === 0 && <option value="">No datasets available</option>}
                  {datasets.map((dataset) => (
                    <option key={dataset.name} value={dataset.name}>
                      {dataset.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span>Seed</span>
                <input
                  type="number"
                  value={seed}
                  onChange={(event) => setSeed(Number(event.target.value))}
                />
              </label>

              <label className="field">
                <span>
                  Time limit <em>seconds, 0 = none</em>
                </span>
                <input
                  type="number"
                  min={0}
                  value={timeLimit}
                  onChange={(event) => setTimeLimit(Number(event.target.value))}
                />
              </label>
            </div>

            <div className="field">
              <span>Solver</span>
              <div className="segmented">
                <button
                  type="button"
                  className={solver === "sa" ? "active" : ""}
                  onClick={() => setSolver("sa")}
                >
                  Simulated Annealing
                </button>
                <button
                  type="button"
                  className={solver === "ga" ? "active" : ""}
                  onClick={() => setSolver("ga")}
                >
                  Genetic Algorithm
                </button>
              </div>
            </div>

            <div className="form-grid">
              {solver === "sa" ? (
                <>
                  <ParamField
                    label="Iterations"
                    value={sa.iterations}
                    step={1000}
                    min={0}
                    onChange={(value) => setSa({ ...sa, iterations: value })}
                  />
                  <ParamField
                    label="Initial temperature"
                    value={sa.initial_temp}
                    step={1}
                    min={0}
                    onChange={(value) => setSa({ ...sa, initial_temp: value })}
                  />
                  <ParamField
                    label="Cooling rate"
                    value={sa.cooling_rate}
                    step={0.001}
                    min={0}
                    onChange={(value) => setSa({ ...sa, cooling_rate: value })}
                  />
                  <ParamField
                    label="Minimum temperature"
                    value={sa.min_temp}
                    step={0.01}
                    min={0}
                    onChange={(value) => setSa({ ...sa, min_temp: value })}
                  />
                </>
              ) : (
                <>
                  <ParamField
                    label="Population size"
                    value={ga.population_size}
                    min={2}
                    onChange={(value) => setGa({ ...ga, population_size: value })}
                  />
                  <ParamField
                    label="Generations"
                    value={ga.generations}
                    min={1}
                    onChange={(value) => setGa({ ...ga, generations: value })}
                  />
                  <ParamField
                    label="Crossover rate"
                    value={ga.crossover_rate}
                    step={0.05}
                    min={0}
                    onChange={(value) => setGa({ ...ga, crossover_rate: value })}
                  />
                  <ParamField
                    label="Mutation rate"
                    value={ga.mutation_rate}
                    step={0.01}
                    min={0}
                    onChange={(value) => setGa({ ...ga, mutation_rate: value })}
                  />
                  <ParamField
                    label="Elite size"
                    value={ga.elite_size}
                    min={0}
                    onChange={(value) => setGa({ ...ga, elite_size: value })}
                  />
                  <ParamField
                    label="Tournament size"
                    value={ga.tournament_size}
                    min={2}
                    onChange={(value) => setGa({ ...ga, tournament_size: value })}
                  />
                </>
              )}
            </div>

            <details className="weights">
              <summary>Soft-constraint weights</summary>
              <div className="form-grid">
                {Object.entries(weights).map(([key, value]) => (
                  <ParamField
                    key={key}
                    label={humanizeKey(key)}
                    value={value}
                    min={0}
                    onChange={(next) => setWeights({ ...weights, [key]: next })}
                  />
                ))}
              </div>
            </details>

            {startError && <ErrorBox message={startError} />}

            <div className="form-actions">
              <button className="button" type="submit" disabled={starting}>
                {starting ? "Starting…" : "Start run"}
              </button>
              <span className="muted">
                {solver === "sa" ? "Simulated annealing" : "Genetic algorithm"} · seed {seed}
              </span>
            </div>
          </form>
        )}
      </Card>

      {runId && (
        <Card title="Run status" actions={<StatusPill status={run?.status ?? "queued"} />}>
          {pollError && (
            <ErrorBox
              title="Lost contact with the backend"
              message={pollError}
              onRetry={() => setPollError("")}
            />
          )}
          {!run && !pollError && <Loading label="Waiting for the first status update…" />}
          {run && (
            <>
              <div className="run-meta">
                <div>
                  <span>Run ID</span>
                  <code>{run.run_id}</code>
                </div>
                <div>
                  <span>Elapsed</span>
                  <strong>{(run.elapsed_s ?? 0).toFixed(1)}s</strong>
                </div>
                <div>
                  <span>Progress</span>
                  <strong>{Math.round(progressPercent(run.progress))}%</strong>
                </div>
              </div>

              <div className="progress-track">
                <div
                  className="progress-fill"
                  style={{ width: `${progressPercent(run.progress)}%` }}
                />
              </div>

              <div className="badge-row">
                <Badge
                  tone={run.best_hard === 0 ? "success" : run.best_hard == null ? "neutral" : "danger"}
                >
                  Hard {run.best_hard ?? "–"}
                </Badge>
                <Badge tone="accent">
                  Soft {run.best_soft == null ? "–" : run.best_soft.toFixed(1)}
                </Badge>
              </div>

              {run.error && <ErrorBox title="Run failed" message={run.error} />}
            </>
          )}
        </Card>
      )}

      <Card
        title="Convergence"
        subtitle="Best soft penalty per iteration"
        actions={history.length > 0 ? <Badge tone="neutral">{history.length} points</Badge> : undefined}
      >
        {chartData.length === 0 ? (
          <EmptyState
            title="No convergence data yet"
            hint="Start a run above to watch the search converge."
          />
        ) : (
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height={320}>
              <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="iteration"
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  tickFormatter={(value: number) =>
                    value >= 1000 ? `${Math.round(value / 1000)}k` : String(value)
                  }
                />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} width={56} />
                <Tooltip
                  contentStyle={{
                    borderRadius: 10,
                    border: "1px solid #e2e8f0",
                    fontSize: 12,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line
                  type="monotone"
                  dataKey="best_soft"
                  name="Best soft"
                  stroke="#1d4ed8"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="current_total"
                  name="Current total"
                  stroke="#94a3b8"
                  strokeWidth={1}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card title="Compare runs" subtitle="Select 2–10 recent runs, then compare hard, soft, runtime and params">
        {availableRuns.length === 0 ? (
          <EmptyState title="No runs yet" hint="Start a run above, then refresh this page to compare it with another." />
        ) : (
          <>
            <div className="run-select-list">
              {availableRuns.map((item) => {
                const checked = selectedCompareIds.includes(item.run_id);
                return (
                  <label key={item.run_id} className={`run-select-row${checked ? " selected" : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(event) => toggleCompareRun(item.run_id, event.target.checked)}
                    />
                    <span className="run-select-main">
                      <strong>{(item.solver ?? "RUN").toUpperCase()} · seed {item.seed ?? "–"}</strong>
                      <span>{item.dataset_name ?? "dataset"} · {item.created_at ? new Date(item.created_at).toLocaleString() : "recent run"}</span>
                    </span>
                    <span className="run-select-metrics">
                      Hard <strong>{item.best_hard ?? "–"}</strong> · Soft{" "}
                      <strong>{item.best_soft == null ? "–" : item.best_soft.toFixed(1)}</strong>
                    </span>
                    <StatusPill status={item.status} />
                  </label>
                );
              })}
            </div>
            {compareError && <ErrorBox message={compareError} />}
            <div className="form-actions">
              <button
                type="button"
                className="button"
                disabled={comparing || selectedCompareIds.length < 2}
                onClick={() => void handleCompare()}
              >
                {comparing ? "Comparing…" : "Compare selected runs"}
              </button>
              <span className="muted">{selectedCompareIds.length} selected</span>
            </div>
          </>
        )}

        {comparison && (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Solver</th>
                  <th>Seed</th>
                  <th>Hard</th>
                  <th>Soft</th>
                  <th>Runtime</th>
                  <th>Sessions</th>
                  <th>Params</th>
                </tr>
              </thead>
              <tbody>
                {comparison.runs.map((item) => (
                  <tr key={item.run_id}>
                    <td>
                      <code>{item.run_id}</code>{" "}
                      {item.run_id === comparison.best_run_id && <Badge tone="success">Best</Badge>}
                    </td>
                    <td>{item.solver.toUpperCase()}</td>
                    <td>{item.seed}</td>
                    <td>{item.hard ?? "–"}</td>
                    <td>{item.soft == null ? "–" : item.soft.toFixed(1)}</td>
                    <td>{item.runtime_s == null ? "–" : `${item.runtime_s.toFixed(1)}s`}</td>
                    <td>{item.sessions ?? "–"}</td>
                    <td>{formatParams(item.params)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

function formatParams(params: RunCompareResponse["runs"][number]["params"]): string {
  if (!params || Object.keys(params).length === 0) return "–";
  const parts = [
    params.iterations != null ? `iter ${params.iterations}` : null,
    params.generations != null ? `gen ${params.generations}` : null,
    params.population_size != null ? `pop ${params.population_size}` : null,
    params.cooling_rate != null ? `α ${params.cooling_rate}` : null,
    params.mutation_rate != null ? `mut ${params.mutation_rate}` : null,
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : "–";
}

function ParamField({
  label,
  value,
  onChange,
  step,
  min,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  step?: number;
  min?: number;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type="number"
        value={Number.isFinite(value) ? value : ""}
        step={step}
        min={min}
        onChange={(event) => onChange(event.target.value === "" ? 0 : Number(event.target.value))}
      />
    </label>
  );
}
