import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import * as api from "../api";
import type { DatasetSummary, ValidationReport } from "../types";
import { Card } from "../components/Card";
import { ErrorBox } from "../components/ErrorBox";
import { Loading } from "../components/Loading";
import { ValidationReportView } from "../components/ValidationReportView";
import { errorMessage, formatCount, humanizeKey } from "../lib/format";

type ListState = "loading" | "ready" | "error";

export function DatasetPage() {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [listState, setListState] = useState<ListState>("loading");
  const [listError, setListError] = useState("");
  const [selected, setSelected] = useState("");

  const [report, setReport] = useState<ValidationReport | null>(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportError, setReportError] = useState("");

  const [uploadReport, setUploadReport] = useState<ValidationReport | null>(null);
  const [uploadName, setUploadName] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const loadDatasets = useCallback(async () => {
    setListState("loading");
    setListError("");
    try {
      const list = await api.listDatasets();
      setDatasets(list);
      setListState("ready");
      setSelected((current) => current || list[0]?.name || "");
    } catch (err) {
      setListState("error");
      setListError(errorMessage(err));
    }
  }, []);

  const loadReport = useCallback(async (name: string) => {
    setReportLoading(true);
    setReportError("");
    try {
      setReport(await api.validateDataset(name));
    } catch (err) {
      setReport(null);
      setReportError(errorMessage(err));
    } finally {
      setReportLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets]);

  useEffect(() => {
    if (!selected) {
      setReport(null);
      return;
    }
    void loadReport(selected);
  }, [selected, loadReport]);

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setUploadError("Choose a JSON file first.");
      return;
    }
    setUploading(true);
    setUploadError("");
    setUploadReport(null);
    try {
      const result = await api.uploadDataset(file);
      setUploadReport(result);
      setUploadName(file.name);
      if (fileRef.current) fileRef.current.value = "";
      void loadDatasets();
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  }

  const selectedDataset = datasets.find((dataset) => dataset.name === selected);
  const counts =
    report && Object.keys(report.counts ?? {}).length > 0
      ? report.counts
      : (selectedDataset?.counts ?? {});

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Dataset</h2>
          <p>Inspect the loaded dataset, read its validation report, or upload a JSON dataset.</p>
        </div>
        <button
          type="button"
          className="button secondary"
          onClick={() => void loadDatasets()}
          disabled={listState === "loading"}
        >
          Refresh
        </button>
      </div>

      <Card title="Dataset" subtitle="Select a dataset registered with the backend.">
        {listState === "loading" && <Loading label="Loading datasets…" />}
        {listState === "error" && (
          <ErrorBox message={listError} onRetry={() => void loadDatasets()} />
        )}
        {listState === "ready" &&
          (datasets.length === 0 ? (
            <p className="muted">No datasets are registered on the backend.</p>
          ) : (
            <div className="form-row">
              <label className="field grow">
                <span>Dataset</span>
                <select value={selected} onChange={(event) => setSelected(event.target.value)}>
                  {datasets.map((dataset) => (
                    <option key={dataset.name} value={dataset.name}>
                      {dataset.name}
                    </option>
                  ))}
                </select>
              </label>
              {selectedDataset?.path && <p className="path-hint">{selectedDataset.path}</p>}
            </div>
          ))}
      </Card>

      {selected && (
        <div className="grid-2">
          <Card title="Counts" subtitle="Entities loaded from the dataset.">
            {Object.keys(counts).length === 0 ? (
              <p className="muted">No counts reported.</p>
            ) : (
              <div className="stat-grid">
                {Object.entries(counts).map(([key, value]) => (
                  <div className="stat" key={key}>
                    <span>{humanizeKey(key)}</span>
                    <strong>{formatCount(value)}</strong>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card title="Validation" subtitle="Errors block loading; warnings are normalized.">
            {reportLoading ? (
              <Loading label="Validating…" />
            ) : reportError ? (
              <ErrorBox message={reportError} onRetry={() => void loadReport(selected)} />
            ) : report ? (
              <ValidationReportView report={report} />
            ) : (
              <p className="muted">No report yet.</p>
            )}
          </Card>
        </div>
      )}

      <Card title="Upload dataset" subtitle="POST /api/datasets · multipart JSON file">
        <form className="form-row" onSubmit={handleUpload}>
          <label className="field grow">
            <span>JSON dataset file</span>
            <input ref={fileRef} type="file" accept=".json,application/json" disabled={uploading} />
          </label>
          <button className="button" type="submit" disabled={uploading}>
            {uploading ? "Uploading…" : "Validate upload"}
          </button>
        </form>

        {uploadError && <ErrorBox message={uploadError} />}
        {uploadReport && (
          <div className="upload-report">
            <h3 className="subhead">
              Report for <code>{uploadName}</code>
            </h3>
            <ValidationReportView report={uploadReport} />
          </div>
        )}
      </Card>
    </div>
  );
}
