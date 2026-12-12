// Typed mirror of the API surface defined in docs/CONTRACT.md, section 3.
// Shapes that the contract leaves open (dataset entity rows, timetable entity
// lists) are modelled defensively with optional fields.

export type Solver = "ga" | "sa";
export type RunStatus = "queued" | "running" | "done" | "error";

// ---------------------------------------------------------------- health ----

export interface HealthResponse {
  status: string;
}

// -------------------------------------------------------------- datasets ----

export interface ValidationReport {
  errors: string[];
  warnings: string[];
  infos: string[];
  counts: Record<string, number>;
}

export interface DatasetSummary {
  name: string;
  path: string;
  counts: Record<string, number>;
}

export interface DatasetSlot {
  id: string;
  day?: string;
  period?: string;
  start?: string;
  end?: string;
  evening?: boolean;
  blocked?: boolean;
}

export interface DatasetEntity {
  id: string;
  name?: string;
  [key: string]: unknown;
}

export interface DatasetDetail {
  name: string;
  counts: Record<string, number>;
  sections: DatasetEntity[];
  teachers: DatasetEntity[];
  rooms: DatasetEntity[];
  courses: DatasetEntity[];
  slots: DatasetSlot[];
}

// ------------------------------------------------------------------ runs ----

export interface RunParams {
  time_limit_s?: number;
  // GA
  population_size?: number;
  generations?: number;
  crossover_rate?: number;
  mutation_rate?: number;
  elite_size?: number;
  tournament_size?: number;
  // SA
  iterations?: number;
  initial_temp?: number;
  cooling_rate?: number;
  min_temp?: number;
}

export interface StartRunRequest {
  dataset_name: string;
  solver: Solver;
  seed: number;
  params: RunParams;
  weights: Record<string, number>;
}

export interface StartRunResponse {
  run_id: string;
}

export interface RunStatusResponse {
  run_id: string;
  status: RunStatus;
  progress: number;
  best_hard: number | null;
  best_soft: number | null;
  elapsed_s: number;
  error: string | null;
  solver?: Solver | string;
  seed?: number;
  dataset_name?: string;
  params?: RunParams;
  created_at?: string;
  has_result?: boolean;
}

export interface RunComparison {
  run_id: string;
  status: RunStatus;
  solver: Solver | string;
  seed: number;
  dataset_name: string;
  created_at: string;
  params: RunParams;
  has_result: boolean;
  sessions: number | null;
  hard: number | null;
  soft: number | null;
  total: number | null;
  runtime_s: number | null;
  hard_by_type: Record<string, number>;
  soft_by_type: Record<string, number>;
  error: string | null;
}

export interface RunCompareResponse {
  runs: RunComparison[];
  best_run_id: string | null;
}

export interface ConvergencePoint {
  iteration: number;
  hard: number;
  best_soft: number;
  current_total: number;
}

export interface ConvergenceResponse {
  history: ConvergencePoint[];
}

// ------------------------------------------------------------- timetable ----

export interface Placement {
  slot_id: string;
  room_id: string;
  teacher_id: string;
}

export interface TimetableEntry {
  session_id: string;
  start_slot_id: string;
  slots: string[];
  day: string;
  period: string;
  length: number;
  room_id: string;
  room_name: string;
  teacher_id: string;
  teacher_name: string;
  section_id: string | null;
  section_name: string | null;
  elective_group_id: string | null;
  course_code: string;
  course_name: string;
  course_type: string;
  enrolled: number;
}

export interface TimetableEntity {
  id?: string;
  name?: string;
  [key: string]: unknown;
}

export interface TimetableResponse {
  entries: TimetableEntry[];
  sections: TimetableEntity[];
  teachers: TimetableEntity[];
  rooms: TimetableEntity[];
}

// ------------------------------------------------------------ reschedule ----

export interface RescheduleRequest {
  unavailable: Record<string, string[]>;
  closed_rooms: Record<string, string[]>;
  time_limit_s: number;
}

export interface ScheduleChange {
  session_id: string;
  old: Placement;
  new: Placement;
}

export interface RescheduleDiff {
  changed: ScheduleChange[];
  kept: number;
  total: number;
}

export interface RescheduleResponse {
  run_id: string;
  diff: RescheduleDiff;
}

// ------------------------------------------------------------------ edit ----

export interface EditRequest {
  session_id: string;
  slot_id: string;
  room_id: string;
  teacher_id: string;
}

export interface EditResponse {
  ok: boolean;
  hard: number;
  soft: number;
  violations: string[];
}

// ---------------------------------------------------------------- rooms ----

export type RoomType = "classroom" | "lab" | "physics_lab" | "auditorium" | "library";

export interface RoomRecord {
  id: string;
  name: string;
  type: RoomType;
  floor: string;
  capacity: number;
  building: string;
  capabilities: string[];
  equipment: string[];
}

export interface RoomStats {
  total: number;
  classrooms: number;
  laboratories: number;
  gpu_labs: number;
  auditoriums: number;
  libraries: number;
  floors: number;
}

export interface RoomsResponse {
  rooms: RoomRecord[];
  stats: RoomStats;
  floors: string[];
  room_types: string[];
  capabilities: string[];
  equipment: string[];
}

export interface RoomInput {
  id: string;
  name: string;
  type: RoomType;
  floor: string;
  capacity: number;
  building: string;
  capabilities: string[];
  equipment: string[];
}

export interface MutationResponse {
  ok: boolean;
  warnings: string[];
  infos: string[];
  counts: Record<string, number>;
}

export interface DatasetConfig {
  max_daily_section_hours: number;
  lab_policy: {
    course_requirements: Record<string, string[]>;
    default_requirements: string[];
  };
  soft_weights: Record<string, number>;
}

// ----------------------------------------------------------------- explain ----

export interface ExplainResponse {
  session_id: string;
  reasons: string[];
  current: {
    slot_id: string;
    room_id: string;
    teacher_id: string;
    hard_by_type: Record<string, number>;
  };
}
