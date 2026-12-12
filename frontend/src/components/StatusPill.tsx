import type { RunStatus } from "../types";
import { Badge, type Tone } from "./Badge";

const TONES: Record<RunStatus, Tone> = {
  queued: "neutral",
  running: "accent",
  done: "success",
  error: "danger",
};

export function StatusPill({ status }: { status: RunStatus }) {
  return <Badge tone={TONES[status]}>{status}</Badge>;
}
