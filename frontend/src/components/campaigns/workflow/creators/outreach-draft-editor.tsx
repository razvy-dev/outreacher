"use client";

import { useState } from "react";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input, Textarea } from "@/components/inputs/input";
import { CopyButton } from "@/components/campaigns/workflow/creators/copy-button";
import {
  describeActionError,
  hostnameOf,
  isHttpUrl,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import {
  StatusBadge,
  Tag,
} from "@/components/campaigns/workflow/workflow-ui";
import { formatDateTime } from "@/components/campaigns/workflow/workflow-utils";
import {
  useDecideOutreachDraft,
  useUpdateOutreachDraft,
} from "@/hooks/use-creator-analogs";
import type { OutreachDraft } from "@/lib/api/generated/types.gen";

const SUBJECT_MAX = 200;
const BODY_MAX = 3000;

type OutreachDraftEditorProps = {
  runId: string;
  draft: OutreachDraft;
  draftsArtifactId: string;
  /** True when the candidate or source role changed after this draft. */
  stale: boolean;
  /** True while the drafts job runs, so polling cannot clobber typing. */
  locked: boolean;
};

function DraftStatus({ status }: { status: string }) {
  if (status === "approved" || status === "rejected") {
    return <StatusBadge status={status} />;
  }
  return <Tag>Draft</Tag>;
}

/**
 * Edits one draft. The parent keys this component by draft id and version, so
 * local text resets whenever the server returns a new current version.
 */
export function OutreachDraftEditor({
  runId,
  draft,
  draftsArtifactId,
  stale,
  locked,
}: OutreachDraftEditorProps) {
  const save = useUpdateOutreachDraft(runId, draft.draft_id);
  const decide = useDecideOutreachDraft(runId, draft.draft_id);
  const current =
    draft.versions.find((item) => item.version === draft.current_version) ??
    draft.versions[draft.versions.length - 1];
  const savedSubject = current?.subject ?? "";
  const savedBody = current?.body ?? "";
  const [subject, setSubject] = useState(savedSubject);
  const [body, setBody] = useState(savedBody);
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");

  const status = draft.status ?? "draft";
  const dirty = subject !== savedSubject || body !== savedBody;
  const invalid = subject.trim() === "" || body.trim() === "";
  const busy = locked || save.isPending || decide.isPending;
  const idPrefix = `draft-${runId}-${draft.draft_id}`;
  const error = save.error ?? decide.error;

  function saveVersion() {
    decide.reset();
    save.save({
      expected_artifact_id: draftsArtifactId,
      subject: subject.trim(),
      body: body.trim(),
    });
  }

  function decideDraft(decision: "approved" | "rejected") {
    save.reset();
    decide.decide(
      {
        expected_artifact_id: draftsArtifactId,
        decision,
        note: note.trim() === "" ? null : note.trim(),
      },
      { onSuccess: () => setRejecting(false) },
    );
  }

  function reset() {
    setSubject(savedSubject);
    setBody(savedBody);
  }

  return (
    <li className="material-glass min-w-0 space-y-4 rounded-2xl p-5">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h5 className="text-base font-semibold text-ink">
            {draft.candidate_name}
          </h5>
          <DraftStatus status={status} />
          <span
            className="font-mono text-xs text-ink-muted"
            data-numeric
          >
            v{draft.current_version}
          </span>
          {stale && (
            <Tag tone="brand">
              Candidate or role changed: review before use
            </Tag>
          )}
          {dirty && <Tag tone="info">Unsaved changes</Tag>}
        </div>
        <p className="flex flex-wrap items-center gap-x-2 text-sm text-ink-secondary">
          <span className="text-ink-muted">To (not sent):</span>
          <span className="break-all font-mono text-ink select-all">
            {draft.recipient_email}
          </span>
          {isHttpUrl(draft.email_source_url) && (
            <a
              href={draft.email_source_url}
              target="_blank"
              rel="noreferrer noopener"
              className="text-info underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-brand"
            >
              Published on {hostnameOf(draft.email_source_url)}
            </a>
          )}
          {draft.language_code && (
            <span className="font-mono text-xs text-ink-muted">
              {draft.language_code}
            </span>
          )}
        </p>
      </header>

      <div className="space-y-3">
        <Field
          label="Subject"
          htmlFor={`${idPrefix}-subject`}
        >
          <Input
            id={`${idPrefix}-subject`}
            value={subject}
            maxLength={SUBJECT_MAX}
            disabled={busy}
            autoComplete="off"
            onChange={(event) => setSubject(event.target.value)}
          />
        </Field>
        <Field
          label="Message"
          htmlFor={`${idPrefix}-body`}
        >
          <Textarea
            id={`${idPrefix}-body`}
            value={body}
            rows={10}
            maxLength={BODY_MAX}
            disabled={busy}
            onChange={(event) => setBody(event.target.value)}
          />
        </Field>
        <p
          className="font-mono text-xs text-ink-muted"
          data-numeric
        >
          {body.length} / {BODY_MAX}
        </p>
      </div>

      {(draft.requested_deliverables || draft.usage_rights_terms) && (
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          {draft.requested_deliverables && (
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-muted">
                Deliverables to ask about
              </dt>
              <dd className="break-words text-ink-secondary">
                {draft.requested_deliverables}
              </dd>
            </div>
          )}
          {draft.usage_rights_terms && (
            <div className="min-w-0">
              <dt className="text-xs font-medium text-ink-muted">
                Usage-rights terms to discuss
              </dt>
              <dd className="break-words text-ink-secondary">
                {draft.usage_rights_terms}
              </dd>
            </div>
          )}
        </dl>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button
          variant="secondary"
          onClick={saveVersion}
          disabled={!dirty || invalid || busy}
        >
          {save.isPending ? "Saving…" : "Save new version"}
        </Button>
        <Button
          variant="ghost"
          onClick={reset}
          disabled={!dirty || busy}
        >
          Reset to saved
        </Button>
        <CopyButton
          value={`Subject: ${subject}\n\n${body}`}
          label={`Copy draft for ${draft.candidate_name}`}
        >
          Copy draft
        </CopyButton>
      </div>
      {status === "approved" && (
        <p className="text-xs text-ink-muted">
          Saving a new version returns an approved draft to Draft.
        </p>
      )}

      <div className="space-y-3 border-t border-border-subtle pt-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Button
            onClick={() => decideDraft("approved")}
            disabled={busy || dirty || stale || status === "approved"}
          >
            {decide.isPending ? "Saving…" : "Approve"}
          </Button>
          <Button
            variant="secondary"
            onClick={() => setRejecting(true)}
            disabled={busy || rejecting || status === "rejected"}
          >
            Reject
          </Button>
          <span className="text-xs text-ink-muted">
            Approval records your review only. Nothing is sent.
          </span>
        </div>
        {dirty && (
          <p className="text-xs text-ink-muted">
            Unsaved changes. Save your changes first.
          </p>
        )}
        {stale && (
          <p className="text-xs text-ink-muted">
            This draft cannot be approved until you search again and
            regenerate it.
          </p>
        )}
        {rejecting && (
          <div className="space-y-2">
            <Field
              label="Reason for rejecting (optional)"
              htmlFor={`${idPrefix}-note`}
            >
              <Textarea
                id={`${idPrefix}-note`}
                value={note}
                rows={2}
                maxLength={2000}
                disabled={busy}
                onChange={(event) => setNote(event.target.value)}
              />
            </Field>
            <div className="flex items-center gap-3">
              <Button
                variant="secondary"
                onClick={() => decideDraft("rejected")}
                disabled={busy}
              >
                {decide.isPending ? "Saving…" : "Confirm reject"}
              </Button>
              <Button
                variant="ghost"
                onClick={() => setRejecting(false)}
                disabled={busy}
              >
                Cancel
              </Button>
            </div>
          </div>
        )}
      </div>

      {error !== null && (
        <p
          role="alert"
          className="text-sm text-danger"
        >
          {describeActionError(error, "This draft could not be updated.")}
        </p>
      )}

      <details className="min-w-0">
        <summary className="cursor-pointer text-sm font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
          Version history (
          <span data-numeric>{draft.versions.length}</span>)
        </summary>
        <ul className="mt-2 space-y-2">
          {draft.versions
            .toSorted((a, b) => b.version - a.version)
            .map((item) => (
              <li
                key={item.version}
                className="flex flex-wrap items-center justify-between gap-2 text-sm"
              >
                <span className="text-ink-secondary">
                  <span
                    className="font-mono"
                    data-numeric
                  >
                    v{item.version}
                  </span>{" "}
                  {item.origin === "edited" ? "Edited" : "Generated"}{" "}
                  <span
                    className="font-mono text-xs text-ink-muted"
                    data-numeric
                  >
                    {formatDateTime(item.created_at)}
                  </span>
                </span>
                <Button
                  variant="ghost"
                  disabled={busy}
                  aria-label={`Restore the text of version ${item.version} for ${draft.candidate_name}`}
                  onClick={() => {
                    setSubject(item.subject);
                    setBody(item.body);
                  }}
                >
                  Restore this text
                </Button>
              </li>
            ))}
        </ul>
        <p className="mt-1 text-xs text-ink-muted">
          Restoring loads the text into the editor. Save it to keep it.
        </p>
      </details>
    </li>
  );
}
