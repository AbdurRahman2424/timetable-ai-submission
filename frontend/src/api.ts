import type {
  ConvergenceResponse,
  DatasetConfig,
  DatasetDetail,
  DatasetSummary,
  EditRequest,
  EditResponse,
  ExplainResponse,
  HealthResponse,
  MutationResponse,
  RescheduleRequest,
  RescheduleResponse,
  RoomInput,
  RoomsResponse,
  RunCompareResponse,
  RunStatusResponse,
  StartRunRequest,
  StartRunResponse,
  TimetableResponse,
  ValidationReport,
} from "./types";

const BASE = "/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError(
      "Cannot reach the backend at /api (expected http://localhost:8000). Is the FastAPI server running?",
      0,
    );
  }

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object") {
        const record = body as Record<string, unknown>;
        const candidate = record.detail ?? record.error ?? record.message;
        if (typeof candidate === "string") detail = candidate;
        else if (candidate !== undefined) detail = JSON.stringify(candidate);
      }
    } catch {
      // Response had no JSON body - keep the status text.
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

// ---------------------------------------------------------------- health ----

export function health(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

// -------------------------------------------------------------- datasets ----

export function listDatasets(): Promise<DatasetSummary[]> {
  return request<DatasetSummary[]>("/datasets");
}

export function getDataset(name: string): Promise<DatasetDetail> {
  return request<DatasetDetail>(`/datasets/${encodeURIComponent(name)}`);
}

export function validateDataset(name: string): Promise<ValidationReport> {
  return request<ValidationReport>(`/datasets/${encodeURIComponent(name)}/validate`);
}

export function uploadDataset(file: File): Promise<ValidationReport> {
  const form = new FormData();
  form.append("file", file);
  return request<ValidationReport>("/datasets", { method: "POST", body: form });
}

// ----------------------------------------------------------------- rooms ----

export function listRooms(dataset: string): Promise<RoomsResponse> {
  return request<RoomsResponse>(`/datasets/${encodeURIComponent(dataset)}/rooms`);
}

export function createRoom(dataset: string, room: RoomInput): Promise<MutationResponse> {
  return request<MutationResponse>(
    `/datasets/${encodeURIComponent(dataset)}/rooms`,
    jsonInit("POST", room),
  );
}

export function updateRoom(
  dataset: string,
  roomId: string,
  patch: Partial<Omit<RoomInput, "id">>,
): Promise<MutationResponse> {
  return request<MutationResponse>(
    `/datasets/${encodeURIComponent(dataset)}/rooms/${encodeURIComponent(roomId)}`,
    jsonInit("PUT", patch),
  );
}

export function deleteRoom(dataset: string, roomId: string): Promise<MutationResponse> {
  return request<MutationResponse>(
    `/datasets/${encodeURIComponent(dataset)}/rooms/${encodeURIComponent(roomId)}`,
    { method: "DELETE" },
  );
}

export function getConfig(dataset: string): Promise<DatasetConfig> {
  return request<DatasetConfig>(`/datasets/${encodeURIComponent(dataset)}/config`);
}

export function updateConfig(
  dataset: string,
  patch: { max_daily_section_hours?: number; lab_policy?: DatasetConfig["lab_policy"] },
): Promise<MutationResponse> {
  return request<MutationResponse>(
    `/datasets/${encodeURIComponent(dataset)}/config`,
    jsonInit("PUT", patch),
  );
}

// ------------------------------------------------------------------ runs ----

export function startRun(body: StartRunRequest): Promise<StartRunResponse> {
  return request<StartRunResponse>("/runs", jsonInit("POST", body));
}

export function getRun(runId: string): Promise<RunStatusResponse> {
  return request<RunStatusResponse>(`/runs/${encodeURIComponent(runId)}`);
}

export function listRuns(): Promise<RunStatusResponse[]> {
  return request<RunStatusResponse[]>("/runs");
}

export function compareRuns(runIds: string[]): Promise<RunCompareResponse> {
  return request<RunCompareResponse>("/runs/compare", jsonInit("POST", { run_ids: runIds }));
}

export function getConvergence(runId: string): Promise<ConvergenceResponse> {
  return request<ConvergenceResponse>(`/runs/${encodeURIComponent(runId)}/convergence`);
}

export function getTimetable(runId: string): Promise<TimetableResponse> {
  return request<TimetableResponse>(`/runs/${encodeURIComponent(runId)}/timetable`);
}

export function exportCsvUrl(runId: string): string {
  return `${BASE}/runs/${encodeURIComponent(runId)}/export.csv`;
}

export function reschedule(runId: string, body: RescheduleRequest): Promise<RescheduleResponse> {
  return request<RescheduleResponse>(
    `/runs/${encodeURIComponent(runId)}/reschedule`,
    jsonInit("POST", body),
  );
}

export function editRun(runId: string, body: EditRequest): Promise<EditResponse> {
  return request<EditResponse>(`/runs/${encodeURIComponent(runId)}/edit`, jsonInit("POST", body));
}

export function explain(runId: string, sessionId: string): Promise<ExplainResponse> {
  return request<ExplainResponse>(
    `/runs/${encodeURIComponent(runId)}/explain/${encodeURIComponent(sessionId)}`,
  );
}
