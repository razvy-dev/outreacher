"use client";

import type { ReactNode } from "react";
import { ExternalLink, Mail } from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  describeActionError,
  hostnameOf,
  isHttpUrl,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import { CopyButton } from "@/components/campaigns/workflow/creators/copy-button";
import { SignalList } from "@/components/campaigns/workflow/creators/signal-list";
import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import { formatDateTime } from "@/components/campaigns/workflow/workflow-utils";
import {
  useLinkCandidateToLibrary,
  useUpdateCreatorCandidate,
} from "@/hooks/use-creator-analogs";
import type {
  CreatorCandidate,
  EvidenceItem,
} from "@/lib/api/generated/types.gen";

type CandidateCardProps = {
  runId: string;
  candidate: CreatorCandidate;
  candidatesArtifactId: string;
  categoryLabel: string;
  countryName: string;
  evidence: Map<string, EvidenceItem>;
  stale: boolean;
  jobRunning: boolean;
  selected: boolean;
  onSelectedChange: (candidateId: string, selected: boolean) => void;
};

function ExternalAnchor({
  href,
  children,
}: {
  href: string;
  children: ReactNode;
}) {
  if (!isHttpUrl(href)) return <span>{children}</span>;
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      className="inline-flex min-w-0 items-center gap-1 text-info underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-brand"
    >
      <span className="truncate">{children}</span>
      <ExternalLink
        size={12}
        aria-hidden="true"
        className="shrink-0"
      />
    </a>
  );
}

function BusinessEmail({ candidate }: { candidate: CreatorCandidate }) {
  const contact = candidate.contact;
  const relation =
    contact.source_relation === "own_page"
      ? "Creator's own page"
      : "Business page linked from the creator's page";

  return (
    <section
      aria-label={`Business email of ${candidate.name}`}
      className="min-w-0 space-y-2 border-t border-border-subtle pt-4"
    >
      <h5 className="text-sm font-semibold text-ink">Business email</h5>
      <div className="flex flex-wrap items-center gap-2">
        <Mail
          size={15}
          aria-hidden="true"
          className="shrink-0 text-ink-muted"
        />
        <span className="break-all font-mono text-sm text-ink select-all">
          {contact.email}
        </span>
        <CopyButton
          value={contact.email}
          label={`Copy business email of ${candidate.name}`}
        >
          Copy
        </CopyButton>
      </div>
      <p className="text-xs text-ink-muted">
        Found verbatim on a publicly fetched page.
      </p>
      <dl className="grid gap-x-4 gap-y-1 text-xs sm:grid-cols-[7rem_1fr]">
        <dt className="text-ink-muted">Published on</dt>
        <dd className="min-w-0">
          <ExternalAnchor href={contact.source_url}>
            {hostnameOf(contact.source_url)}
            {contact.source_title ? `: ${contact.source_title}` : ""}
          </ExternalAnchor>
        </dd>
        <dt className="text-ink-muted">Page type</dt>
        <dd className="min-w-0 text-ink-secondary">
          {relation}
          {contact.source_relation === "linked_business_page" &&
            contact.linked_from_url && (
              <>
                {" "}
                <span className="text-ink-muted">linked from</span>{" "}
                <ExternalAnchor href={contact.linked_from_url}>
                  {hostnameOf(contact.linked_from_url)}
                </ExternalAnchor>
              </>
            )}
        </dd>
        {contact.business_label && (
          <>
            <dt className="text-ink-muted">Label on page</dt>
            <dd className="min-w-0 text-ink-secondary">
              {contact.business_label}
            </dd>
          </>
        )}
        <dt className="text-ink-muted">Retrieved</dt>
        <dd
          className="font-mono text-ink-secondary"
          data-numeric
        >
          {formatDateTime(contact.retrieved_at)}
        </dd>
      </dl>
      <blockquote className="break-words rounded-lg border border-border-subtle px-3 py-2 text-sm text-ink-secondary">
        {contact.source_excerpt}
      </blockquote>
      {(contact.other_emails_on_page ?? []).length > 0 && (
        <p className="break-words text-xs text-ink-muted">
          Other addresses on the same page (not used):{" "}
          <span className="font-mono">
            {(contact.other_emails_on_page ?? []).join(", ")}
          </span>
        </p>
      )}
    </section>
  );
}

function Links({ candidate }: { candidate: CreatorCandidate }) {
  const profiles = (candidate.profile_urls ?? []).filter((link) =>
    isHttpUrl(link.url),
  );
  if (!isHttpUrl(candidate.official_url) && profiles.length === 0) return null;

  return (
    <ul
      aria-label={`Public links of ${candidate.name}`}
      className="flex flex-wrap gap-x-4 gap-y-1 text-sm"
    >
      {isHttpUrl(candidate.official_url) && (
        <li>
          <ExternalAnchor href={candidate.official_url}>
            Official site
          </ExternalAnchor>
        </li>
      )}
      {profiles.map((link) => (
        <li key={link.url}>
          <ExternalAnchor href={link.url}>
            {link.platform}
            {link.handle ? ` ${link.handle}` : ""}
          </ExternalAnchor>
        </li>
      ))}
    </ul>
  );
}

/** One verified, contactable candidate with its evidence and actions. */
export function CandidateCard({
  runId,
  candidate,
  candidatesArtifactId,
  categoryLabel,
  countryName,
  evidence,
  stale,
  jobRunning,
  selected,
  onSelectedChange,
}: CandidateCardProps) {
  const update = useUpdateCreatorCandidate(runId, candidate.candidate_id);
  const link = useLinkCandidateToLibrary(runId, candidate.candidate_id);
  const dismissed = candidate.dismissed === true;
  const evidencedCount = candidate.evidenced_signal_count;
  const inLibrary =
    Boolean(candidate.linked_creator_id) ||
    (candidate.library_match ?? "none") !== "none";
  const alreadyExisted = candidate.library_match === "existing";
  const actionsDisabled = jobRunning || stale;
  const error = update.error ?? link.error;

  function setDismissed(next: boolean) {
    link.reset();
    update.update({
      expected_artifact_id: candidatesArtifactId,
      dismissed: next,
    });
  }

  function saveToLibrary() {
    update.reset();
    link.link({ expected_artifact_id: candidatesArtifactId });
  }

  if (dismissed) {
    return (
      <li className="material-glass flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-3">
        <p className="min-w-0 text-sm text-ink-secondary">
          <span className="font-medium text-ink">{candidate.name}</span>{" "}
          <Tag>Dismissed</Tag>
        </p>
        <div className="flex items-center gap-3">
          {error !== null && (
            <p
              role="alert"
              className="text-sm text-danger"
            >
              {describeActionError(error, "Could not restore this candidate.")}
            </p>
          )}
          <Button
            variant="ghost"
            onClick={() => setDismissed(false)}
            disabled={update.isPending || jobRunning}
            aria-label={`Restore ${candidate.name}`}
          >
            {update.isPending ? "Restoring…" : "Restore"}
          </Button>
        </div>
      </li>
    );
  }

  return (
    <li className="material-glass min-w-0 space-y-4 rounded-2xl p-5">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h4 className="text-base font-semibold text-ink">
            {candidate.name}
          </h4>
          <Tag>{categoryLabel}</Tag>
          <span
            className="font-mono text-xs text-ink-muted"
            data-numeric
          >
            {evidencedCount} of {candidate.signals.length || 5} signals
            evidenced
          </span>
        </div>
        {candidate.summary && (
          <p className="break-words text-sm text-ink-secondary">
            {candidate.summary}
          </p>
        )}
        <Links candidate={candidate} />
      </header>

      <BusinessEmail candidate={candidate} />

      <section
        aria-label={`Fit signals of ${candidate.name}`}
        className="space-y-3 border-t border-border-subtle pt-4"
      >
        <h5 className="text-sm font-semibold text-ink">
          Fit with the source role
        </h5>
        <SignalList
          signals={candidate.signals}
          countryName={countryName}
          evidence={evidence}
        />
      </section>

      <footer className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-border-subtle pt-4">
        <label className="inline-flex min-h-8 cursor-pointer items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={selected}
            onChange={(event) =>
              onSelectedChange(candidate.candidate_id, event.target.checked)
            }
            disabled={actionsDisabled}
            className="size-4 accent-brand focus-visible:outline-2 focus-visible:outline-brand"
          />
          Select for outreach draft
          <span className="sr-only"> ({candidate.name})</span>
        </label>
        {inLibrary ? (
          <Tag tone="success">
            {alreadyExisted ? "Already in library" : "In creator library"}
          </Tag>
        ) : (
          <Button
            variant="secondary"
            onClick={saveToLibrary}
            disabled={link.isPending || actionsDisabled}
            aria-label={`Save ${candidate.name} to creator library`}
          >
            {link.isPending ? "Saving…" : "Save to creator library"}
          </Button>
        )}
        <Button
          variant="ghost"
          onClick={() => setDismissed(true)}
          disabled={update.isPending || jobRunning}
          aria-label={`Dismiss ${candidate.name}`}
        >
          {update.isPending ? "Dismissing…" : "Dismiss"}
        </Button>
      </footer>
      {error !== null && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {describeActionError(error, "This action could not be completed.")}
        </p>
      )}
    </li>
  );
}
