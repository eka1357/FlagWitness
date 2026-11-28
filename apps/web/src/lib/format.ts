import type { FlagOperation, RunState } from "./types";

export function shortDigest(digest: string | null | undefined, chars = 12): string {
  if (!digest) return "—";
  return digest.slice(0, chars);
}

export function formatLocalTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatLocalDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDuration(ms: number | null | undefined): string {
  if (!ms || ms <= 0) return "—";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

export function formatOperation(op: FlagOperation): string {
  if (op.action === "set_default") {
    return `SET DEFAULT  ${op.feature_name} = ${String(op.enabled)}`;
  }
  if (op.action === "upsert_segment_override") {
    const prio = op.priority !== null && op.priority !== undefined ? ` [priority ${op.priority}]` : "";
    return `OVERRIDE  ${op.feature_name} for segment:${op.segment_name} = ${String(op.enabled)}${prio}`;
  }
  if (op.action === "delete_segment_override") {
    return `REMOVE OVERRIDE  ${op.feature_name} for segment:${op.segment_name}`;
  }
  return `${op.action} ${op.feature_name}`;
}

export function isActiveRunState(state: RunState): boolean {
  return (
    state === "DRAFT" ||
    state === "BASELINING" ||
    state === "PROBING" ||
    state === "COMPARING" ||
    state === "APPLYING" ||
    state === "VERIFYING" ||
    state === "ROLLING_BACK"
  );
}

export function makeIdempotencyKey(prefix: string): string {
  const rand =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID().slice(0, 12)
      : Math.random().toString(36).slice(2, 14);
  return `${prefix}-${rand}`;
}
