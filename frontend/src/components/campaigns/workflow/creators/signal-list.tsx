import {
  EvidenceDisclosure,
  EvidenceList,
  viewsFromEvidenceItems,
} from "@/components/campaigns/workflow/creators/evidence-list";
import {
  RATING_LABELS,
  SIGNAL_ORDER,
  signalLabel,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import type {
  CreatorSignal,
  EvidenceItem,
} from "@/lib/api/generated/types.gen";

function ratingClass(signal: CreatorSignal): string {
  if (signal.key === "brand_safety" && signal.rating === "negative") {
    return "font-semibold text-danger";
  }
  return "font-medium text-ink";
}

function SignalRow({
  signal,
  countryName,
  evidence,
}: {
  signal: CreatorSignal;
  countryName: string;
  evidence: Map<string, EvidenceItem>;
}) {
  const label = signalLabel(signal.key, countryName);
  const cited = (signal.evidence_ids ?? [])
    .map((id) => evidence.get(id))
    .filter((item): item is EvidenceItem => item !== undefined);

  const isFollowers = signal.key === "followers";
  const missingFollowerValue = isFollowers && !signal.value;

  if (signal.status !== "evidenced" || missingFollowerValue) {
    return (
      <div className="grid gap-1 sm:grid-cols-[11rem_1fr] sm:gap-4">
        <dt className="text-sm font-medium text-ink-secondary">{label}</dt>
        <dd className="min-w-0 space-y-1 text-sm">
          <Tag>Unknown</Tag>
          <p className="text-ink-muted">
            {signal.unknown_reason ?? "No public evidence was found."}
          </p>
        </dd>
      </div>
    );
  }

  const ratingText = signal.rating
    ? RATING_LABELS[signal.key][signal.rating]
    : null;

  return (
    <div className="grid gap-1 sm:grid-cols-[11rem_1fr] sm:gap-4">
      <dt className="text-sm font-medium text-ink-secondary">{label}</dt>
      <dd className="min-w-0 space-y-1.5 text-sm">
        <p className="flex flex-wrap items-baseline gap-x-2">
          {isFollowers && signal.value && (
            <span
              className="font-mono font-semibold text-ink"
              data-numeric
            >
              {signal.value}
            </span>
          )}
          {!isFollowers && ratingText && (
            <span className={ratingClass(signal)}>
              {signal.key === "brand_safety" && signal.rating === "negative"
                ? `Warning: ${ratingText}`
                : ratingText}
            </span>
          )}
        </p>
        {signal.summary && (
          <p className="break-words text-ink-secondary">{signal.summary}</p>
        )}
        <EvidenceDisclosure
          count={cited.length}
          label="Evidence for this signal"
        >
          <EvidenceList items={viewsFromEvidenceItems(cited)} />
        </EvidenceDisclosure>
      </dd>
    </div>
  );
}

/** Exactly five signals, in a fixed order, each evidenced or Unknown. */
export function SignalList({
  signals,
  countryName,
  evidence,
}: {
  signals: CreatorSignal[];
  countryName: string;
  evidence: Map<string, EvidenceItem>;
}) {
  const byKey = new Map(signals.map((signal) => [signal.key, signal]));

  return (
    <dl className="space-y-3">
      {SIGNAL_ORDER.map((key) => {
        const signal: CreatorSignal = byKey.get(key) ?? {
          key,
          status: "unknown",
          unknown_reason: "No public evidence was found.",
        };
        return (
          <SignalRow
            key={key}
            signal={signal}
            countryName={countryName}
            evidence={evidence}
          />
        );
      })}
    </dl>
  );
}
