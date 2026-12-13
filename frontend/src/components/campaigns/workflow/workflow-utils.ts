import { ApiError } from "@/lib/api/api-error";
import type {
  CampaignWorkflowApprovalPublic,
  CampaignWorkflowArtifactPublic,
  CampaignWorkflowAttemptPublic,
} from "@/lib/api/generated/types.gen";

export type WorkflowGate = "strategy" | "final_output";

export const GATE_LABELS: Record<WorkflowGate, string> = {
  strategy: "Strategy approval",
  final_output: "Final output approval",
};

/** Human names for the roadmap nodes; unknown ids fall back to the id. */
export const NODE_LABELS: Record<string, string> = {
  N01: "Validate and snapshot",
  N02: "Inspect source media",
  N03: "Transcribe and OCR",
  N04: "Analyze source strategy",
  N05: "Retrieve organization knowledge",
  N06: "Plan research",
  N07: "Research market evidence",
  N08: "Map audience and interests",
  N09: "Assess competitors and conventions",
  N10: "Assess consumer and offer fit",
  N11: "Verify placement constraints",
  N12: "Synthesize strategy",
  N13: "Legacy strategy gate",
  N14: "Draft localized copy",
  N15: "Plan video edit",
  N16: "Preflight render",
  N17: "Evaluate draft",
  N18: "Revise draft once",
  N19: "Generate voiceover",
  N20: "Align audio and captions",
  N21: "Compile video",
  N22: "Validate render technically",
  N23: "Review render semantically",
  N24: "Resolve render issues",
  N25: "Legacy final review gate",
  N26: "Package and export",
  CA01: "Source creator role",
  CA02: "Comparable creator candidates",
  CA03: "Creator outreach drafts",
};

export function nodeLabel(nodeId: string): string {
  return NODE_LABELS[nodeId] ?? nodeId;
}

/** Orders node ids as N01…N26 first, then other prefixes (e.g. O-nodes). */
export function compareNodeIds(a: string, b: string): number {
  const parse = (id: string) => {
    const match = /^([A-Za-z]+)(\d+)$/.exec(id);
    return match
      ? { prefix: match[1].toUpperCase(), number: Number(match[2]) }
      : { prefix: id, number: Number.POSITIVE_INFINITY };
  };
  const left = parse(a);
  const right = parse(b);
  if (left.prefix !== right.prefix) {
    if (left.prefix === "N") return -1;
    if (right.prefix === "N") return 1;
    return left.prefix.localeCompare(right.prefix);
  }
  return left.number - right.number;
}

export type NodeStage = {
  nodeId: string;
  attempts: Array<CampaignWorkflowAttemptPublic & { reused: boolean }>;
};

/**
 * Groups attempts by node, ordered by node id then attempt number. An attempt
 * is "reused" when its output artifact was already produced by an earlier
 * attempt of the same node (the persistence layer dedupes identical outputs).
 */
export function buildStages(
  attempts: CampaignWorkflowAttemptPublic[],
): NodeStage[] {
  const byNode = new Map<string, CampaignWorkflowAttemptPublic[]>();
  for (const attempt of attempts) {
    const list = byNode.get(attempt.node_id) ?? [];
    list.push(attempt);
    byNode.set(attempt.node_id, list);
  }
  return [...byNode.entries()]
    .sort(([a], [b]) => compareNodeIds(a, b))
    .map(([nodeId, list]) => {
      const seen = new Set<string>();
      const ordered = list.toSorted((a, b) => a.attempt - b.attempt);
      return {
        nodeId,
        attempts: ordered.map((attempt) => {
          const reused =
            attempt.output_artifact_ids.length > 0 &&
            attempt.output_artifact_ids.every((id) => seen.has(id));
          for (const id of attempt.output_artifact_ids) seen.add(id);
          return { ...attempt, reused };
        }),
      };
    });
}

/** Artifacts ordered by node id, newest version last within each node. */
export function sortArtifacts(
  artifacts: CampaignWorkflowArtifactPublic[],
): CampaignWorkflowArtifactPublic[] {
  return artifacts.toSorted(
    (a, b) =>
      compareNodeIds(a.node_id, b.node_id) ||
      a.created_at.localeCompare(b.created_at),
  );
}

/** 1-based version of an artifact among the stored outputs of its node. */
export function artifactVersion(
  artifact: CampaignWorkflowArtifactPublic,
  artifacts: CampaignWorkflowArtifactPublic[],
): { version: number; total: number } {
  const sameNode = sortArtifacts(
    artifacts.filter((item) => item.node_id === artifact.node_id),
  );
  return {
    version: sameNode.findIndex((item) => item.id === artifact.id) + 1,
    total: sameNode.length,
  };
}

export function approvalsForGate(
  approvals: CampaignWorkflowApprovalPublic[],
  gate: WorkflowGate,
): CampaignWorkflowApprovalPublic[] {
  return approvals
    .filter((item) => item.gate === gate)
    .toSorted((a, b) => b.created_at.localeCompare(a.created_at));
}

export function shortHash(hash: string | null | undefined): string {
  if (!hash) return "—";
  return hash.length > 12 ? `${hash.slice(0, 12)}…` : hash;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value.endsWith("Z") || value.includes("+") ? value : `${value}Z`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function formatElapsed(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${ms} ms`;
  const seconds = ms / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes} min ${Math.round(seconds % 60)} s`;
}

/*
 * The API passes `payload` and `usage` through as stored. Nothing secret or
 * chain-of-thought should be persisted, but the UI still refuses to render
 * keys that look like credentials or hidden reasoning.
 */
const REDACTED_KEY =
  /(^|_)(api_?key|secret|password|passwd|authorization|auth_header|cookie|access_token|refresh_token|bearer|private_key|reasoning|chain_of_thought|thinking|scratchpad)($|_)/i;

export function isRedactedKey(key: string): boolean {
  return REDACTED_KEY.test(key);
}

/** Deep copy with redacted keys replaced by a marker (for the raw JSON view). */
export function redactValue(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(redactValue);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([key, item]) => [
        key,
        isRedactedKey(key) ? "[hidden]" : redactValue(item),
      ]),
    );
  }
  return value;
}

export function humanizeKey(key: string): string {
  const spaced = key.replace(/_/g, " ").trim();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export type ApprovalErrorView = {
  title: string;
  message: string;
  /** True when the user is looking at outdated content and must reload. */
  stale: boolean;
};

/** Maps approval API errors to messages that tell the reviewer what to do. */
export function describeApprovalError(error: unknown): ApprovalErrorView {
  const code = error instanceof ApiError ? error.payload?.code : undefined;
  switch (code) {
    case "stale_artifact_version":
      return {
        title: "A newer version exists",
        message:
          "This output was replaced by a newer version while you were reviewing. The latest version has been loaded — review it before deciding.",
        stale: true,
      };
    case "stale_artifact_hash":
      return {
        title: "The content changed",
        message:
          "The stored content no longer matches the version you reviewed. It has been reloaded — review it again before deciding.",
        stale: true,
      };
    case "approval_artifact_mismatch":
      return {
        title: "Wrong output for this gate",
        message:
          "This output does not belong to the gate you tried to decide. The run has been reloaded.",
        stale: true,
      };
    case "workflow_artifact_not_found":
      return {
        title: "Output not found",
        message: "The output you reviewed is no longer available. The run has been reloaded.",
        stale: true,
      };
    case "approval_already_decided":
      return {
        title: "Already approved",
        message: "This exact version was already approved. The run has been reloaded.",
        stale: true,
      };
    case "approval_rationale_required":
      return {
        title: "Rationale required",
        message: "Explain why you are rejecting this output.",
        stale: false,
      };
    case "workflow_run_not_found":
      return {
        title: "Run not found",
        message: "This run is no longer available to your organization.",
        stale: true,
      };
    default:
      return {
        title: "Decision not recorded",
        message: "The decision could not be saved. Check your connection and try again.",
        stale: false,
      };
  }
}

export function apiErrorCode(error: unknown): string | undefined {
  return error instanceof ApiError ? error.payload?.code : undefined;
}

export function apiErrorStatus(error: unknown): number | undefined {
  return error instanceof ApiError ? error.status : undefined;
}

/* ---------------------------------------------------------------------------
 * Loose JSON readers. node_outputs payloads are schemaless and old runs lack
 * newer fields, so everything below reads defensively and never throws.
 * ------------------------------------------------------------------------ */

export type JsonRecord = Record<string, unknown>;

export function asRecord(value: unknown): JsonRecord | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonRecord)
    : null;
}

export function asRecordList(value: unknown): JsonRecord[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is JsonRecord => asRecord(item) !== null);
}

export function asText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

export function asBool(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

export function asMs(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** "12.4s" for a millisecond timestamp, or null when absent. */
export function formatMs(value: unknown): string | null {
  const ms = asMs(value);
  return ms === null ? null : `${(ms / 1000).toFixed(1)}s`;
}

export type OutcomeTone = "neutral" | "brand" | "success" | "danger" | "info";

export type OutcomeTag = { label: string; tone: OutcomeTone };

/**
 * Minimal-change chips for a node's latest output payload. Only the nodes that
 * carry an outcome decision produce chips; everything else returns [].
 */
export function stageOutcomeTags(
  nodeId: string,
  payloadValue: unknown,
): OutcomeTag[] {
  const payload = asRecord(payloadValue);
  if (!payload) return [];
  const tags: OutcomeTag[] = [];
  if (nodeId === "N15") {
    const rules = asRecord(payload.edit_rules);
    if (payload.status === "no_change" || rules?.no_change === true) {
      tags.push({ label: "No change needed", tone: "neutral" });
    }
    if (payload.status === "review_required") {
      tags.push({ label: "Needs review", tone: "brand" });
    }
  } else if (nodeId === "N19") {
    if (payload.status === "skipped") {
      tags.push({ label: "Voiceover not required", tone: "neutral" });
    }
  } else if (nodeId === "N21" || nodeId === "N24") {
    if (asRecord(payload.render)?.passthrough === true) {
      tags.push({ label: "Original video (untouched)", tone: "neutral" });
    }
  } else if (nodeId === "N03") {
    if (payload.lyrics_present === true) {
      tags.push({ label: "Music / singing: kept", tone: "info" });
    }
  }
  return tags;
}
