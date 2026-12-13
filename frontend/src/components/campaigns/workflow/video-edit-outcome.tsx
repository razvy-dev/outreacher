"use client";

import { AlertCircle } from "lucide-react";
import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import {
  asBool,
  asRecord,
  asRecordList,
  asText,
  formatMs,
  humanizeKey,
  type JsonRecord,
} from "@/components/campaigns/workflow/workflow-utils";

/**
 * Reviewer-facing summary of the minimal-change outcome. Every field is read
 * defensively: node_outputs payloads are schemaless and old runs lack the
 * newer keys, in which case the matching block is simply not rendered.
 */

function timeRange(item: JsonRecord): string | null {
  const start = formatMs(item.start_ms);
  const end = formatMs(item.end_ms);
  if (start && end) return `${start} - ${end}`;
  return start ?? end;
}

function itemText(item: unknown): string | null {
  const text = asText(item);
  if (text) return text;
  const record = asRecord(item);
  if (!record) return null;
  return (
    asText(record.description) ??
    asText(record.reason) ??
    asText(record.message) ??
    asText(record.source_text) ??
    asText(record.text)
  );
}

function SectionTitle({ children }: { children: string }) {
  return <h5 className="text-xs font-semibold text-ink-muted">{children}</h5>;
}

function Warning({ children }: { children: string }) {
  return (
    <li className="flex items-start gap-2 text-sm text-brand">
      <AlertCircle
        size={15}
        aria-hidden="true"
        className="mt-0.5 shrink-0"
      />
      <span className="min-w-0 break-words">{children}</span>
    </li>
  );
}

function AudioDecision({ plan }: { plan: JsonRecord }) {
  const required = asBool(plan.voiceover_required);
  const reason = asText(plan.reason);
  const kinds = Array.isArray(plan.speech_kinds)
    ? plan.speech_kinds.filter(
        (kind): kind is string => typeof kind === "string",
      )
    : [];
  if (required === null && !reason && kinds.length === 0) return null;
  return (
    <div className="space-y-1">
      <SectionTitle>Audio</SectionTitle>
      <p className="flex flex-wrap items-center gap-2 text-sm text-ink">
        <Tag tone={required ? "brand" : "neutral"}>
          {required ? "Voiceover needed" : "Original audio kept"}
        </Tag>
        {kinds.map((kind) => (
          <Tag key={kind}>{humanizeKey(kind)}</Tag>
        ))}
      </p>
      {reason && <p className="text-sm text-ink-secondary">{reason}</p>}
    </div>
  );
}

function ChangesTable({ changes }: { changes: JsonRecord[] }) {
  return (
    <div className="space-y-1.5">
      <SectionTitle>{`Text replaced on screen (${changes.length})`}</SectionTitle>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[32rem] text-left text-sm">
          <thead className="text-xs text-ink-muted">
            <tr>
              <th className="py-1 pr-3 font-medium">Source text</th>
              <th className="py-1 pr-3 font-medium">Localized text</th>
              <th className="py-1 pr-3 font-medium">Why</th>
              <th className="py-1 font-medium">When</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle align-top">
            {changes.map((change, index) => (
              <tr key={`${asText(change.evidence_id) ?? "change"}-${index}`}>
                <td className="py-1.5 pr-3 break-words text-ink-secondary">
                  {asText(change.source_text) ?? "—"}
                </td>
                <td className="py-1.5 pr-3 break-words font-medium text-ink">
                  {asText(change.localized_text) ??
                    asText(change.text) ??
                    "—"}
                </td>
                <td className="py-1.5 pr-3 break-words text-ink-secondary">
                  {asText(change.reason) ?? "—"}
                </td>
                <td
                  className="py-1.5 whitespace-nowrap text-ink-muted"
                  data-numeric
                >
                  {timeRange(change) ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function KeptItems({ kept }: { kept: JsonRecord[] }) {
  return (
    <div className="space-y-1.5">
      <SectionTitle>{`Kept as in the original (${kept.length})`}</SectionTitle>
      <details>
        <summary className="cursor-pointer text-xs font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
          Show what was kept and why
        </summary>
        <ul className="mt-1.5 space-y-1.5">
          {kept.map((item, index) => (
            <li
              key={`${asText(item.evidence_id) ?? "kept"}-${index}`}
              className="text-sm"
            >
              <span className="font-medium text-ink">
                {asText(item.source_text) ?? "Untitled element"}
              </span>
              {asText(item.reason) && (
                <span className="ml-2 text-ink-secondary">
                  {asText(item.reason)}
                </span>
              )}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function EndCardDecision({ card }: { card: JsonRecord }) {
  const decision = asText(card.decision);
  if (!decision) return null;
  const added = decision === "add";
  const benefit = asText(card.benefit);
  const reason = asText(card.reason);
  const text = asText(card.text);
  return (
    <div className="space-y-1">
      <SectionTitle>End card</SectionTitle>
      <p className="flex flex-wrap items-center gap-2 text-sm">
        <Tag tone={added ? "brand" : "neutral"}>
          {added ? "End card added" : "No end card"}
        </Tag>
        {benefit && <Tag>{humanizeKey(benefit)}</Tag>}
      </p>
      {text && <p className="text-sm font-medium text-ink">{text}</p>}
      {reason && <p className="text-sm text-ink-secondary">{reason}</p>}
    </div>
  );
}

function EditPlanOutcome({ payload }: { payload: JsonRecord }) {
  const rules = asRecord(payload.edit_rules);
  if (!rules) return null;
  const decisions = asRecordList(rules.on_screen_decisions);
  const changed = decisions.filter((item) => item.action === "change");
  // Older payloads only carry text_replacements; show those when no decisions.
  const changes =
    changed.length > 0 ? changed : asRecordList(rules.text_replacements);
  const kept = decisions.filter((item) => item.action === "keep");
  const flagged = decisions.filter(
    (item) => item.action === "kept_flagged_for_review",
  );
  const conflicts = Array.isArray(rules.strategy_conflicts)
    ? rules.strategy_conflicts
        .map(itemText)
        .filter((text): text is string => text !== null)
    : [];
  const flaggedTexts = flagged.map((item) => {
    const source = asText(item.source_text) ?? "On-screen text";
    const reason = asText(item.reason);
    return reason
      ? `${source}: kept, flagged for review. ${reason}`
      : `${source}: kept, flagged for review.`;
  });
  const noChange = payload.status === "no_change" || rules.no_change === true;
  const plan = asRecord(rules.audio_plan);
  const card = asRecord(rules.end_card);
  const warnings = [...conflicts, ...flaggedTexts];

  return (
    <section
      aria-label="Changes to the video"
      className="space-y-3 rounded-xl border border-border-subtle p-4"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-sm font-semibold text-ink">Changes to the video</h4>
        {noChange && <Tag>No changes to the video</Tag>}
      </div>
      {noChange && (
        <p className="text-sm text-ink-secondary">
          The localized video is the original; only the ad copy is localized.
        </p>
      )}
      {plan && <AudioDecision plan={plan} />}
      {changes.length > 0 && <ChangesTable changes={changes} />}
      {kept.length > 0 && <KeptItems kept={kept} />}
      {warnings.length > 0 && (
        <div className="space-y-1.5">
          <SectionTitle>Needs a human look</SectionTitle>
          <ul className="space-y-1.5">
            {warnings.map((warning, index) => (
              <Warning key={`${index}-${warning}`}>{warning}</Warning>
            ))}
          </ul>
        </div>
      )}
      {card && <EndCardDecision card={card} />}
    </section>
  );
}

function VoiceoverCopy({ payload }: { payload: JsonRecord }) {
  const required = asBool(payload.voiceover_required);
  if (required === null) return null;
  const script = asText(payload.voiceover_text);
  return (
    <section
      aria-label="Voiceover decision"
      className="space-y-1.5 rounded-xl border border-border-subtle p-4"
    >
      <h4 className="text-sm font-semibold text-ink">Voiceover</h4>
      <Tag tone={required ? "brand" : "neutral"}>
        {required ? "Voiceover script written" : "No voiceover needed"}
      </Tag>
      {required && script && (
        <p className="text-sm text-ink-secondary">{script}</p>
      )}
    </section>
  );
}

function VoiceoverRun({ payload }: { payload: JsonRecord }) {
  if (payload.status !== "skipped") return null;
  const reason = asText(payload.reason) ?? asText(payload.message);
  return (
    <section
      aria-label="Voiceover skipped"
      className="space-y-1.5 rounded-xl border border-border-subtle p-4"
    >
      <h4 className="text-sm font-semibold text-ink">Voiceover</h4>
      <Tag>Voiceover not required</Tag>
      {reason && (
        <p className="text-sm text-ink-secondary">{humanizeKey(reason)}</p>
      )}
    </section>
  );
}

function RenderOutcome({ payload }: { payload: JsonRecord }) {
  const render = asRecord(payload.render);
  if (!render) return null;
  const passthrough = asBool(render.passthrough);
  const audioCopied = asBool(render.audio_copied);
  const replacements = asRecordList(render.text_replacements);
  if (passthrough === null && audioCopied === null && !replacements.length) {
    return null;
  }
  return (
    <section
      aria-label="Rendered changes"
      className="space-y-2 rounded-xl border border-border-subtle p-4"
    >
      <h4 className="text-sm font-semibold text-ink">Rendered video</h4>
      <p className="flex flex-wrap items-center gap-2">
        {passthrough === true && <Tag>Original video (untouched)</Tag>}
        {audioCopied === true && <Tag>Original audio kept</Tag>}
        {passthrough !== true && replacements.length > 0 && (
          <Tag tone="brand">
            {replacements.length} text replacement
            {replacements.length === 1 ? "" : "s"}
          </Tag>
        )}
      </p>
      {passthrough === true && (
        <p className="text-sm text-ink-secondary">
          No changes to the video. The file was copied without re-encoding.
        </p>
      )}
      {replacements.length > 0 && <ChangesTable changes={replacements} />}
    </section>
  );
}

export function VideoEditOutcome({
  nodeId,
  payload: payloadValue,
}: {
  nodeId: string;
  payload: unknown;
}) {
  const payload = asRecord(payloadValue);
  if (!payload) return null;
  if (nodeId === "N15") return <EditPlanOutcome payload={payload} />;
  if (nodeId === "N14") return <VoiceoverCopy payload={payload} />;
  if (nodeId === "N19") return <VoiceoverRun payload={payload} />;
  if (nodeId === "N21" || nodeId === "N24") {
    return <RenderOutcome payload={payload} />;
  }
  return null;
}
