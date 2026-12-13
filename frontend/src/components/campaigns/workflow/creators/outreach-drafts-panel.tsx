"use client";

import { useState } from "react";
import { CheckCircle2, FileText, Mail, Pencil, XCircle } from "lucide-react";
import { Button } from "@/components/buttons/button";
import { Input } from "@/components/inputs/input";
import { StatusBadge, Tag } from "@/components/campaigns/workflow/workflow-ui";
import {
  useGenerateOutreachDrafts,
  useUpdateOutreachDraft,
} from "@/hooks/use-creator-analogs";
import type {
  OutreachDraftItem,
  OutreachDraftsPayload,
} from "@/lib/api/generated/types.gen";

function DraftCard({
  runId,
  draft,
}: {
  runId: string;
  draft: OutreachDraftItem;
}) {
  const { updateDraft, isUpdating } = useUpdateOutreachDraft(runId);
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [rights, setRights] = useState(draft.paid_usage_rights_terms);

  async function saveEdits() {
    await updateDraft(draft.draft_id, {
      subject,
      body,
      paid_usage_rights_terms: rights,
    });
    setEditing(false);
  }

  return (
    <li className="space-y-3 rounded-xl border border-border-subtle bg-surface-strong/30 p-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="font-semibold text-ink">{draft.candidate_name}</h4>
            <StatusBadge status={draft.status ?? "draft"} />
            <Tag tone="neutral">v{draft.version ?? 1}</Tag>
            <Tag tone="info">{draft.target_language}</Tag>
          </div>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-ink-secondary">
            <Mail size={13} aria-hidden="true" />
            <span>{draft.work_email}</span>
            <span>·</span>
            <a
              href={draft.email_source_url}
              target="_blank"
              rel="noreferrer"
              className="underline"
            >
              Sursă email
            </a>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              setSubject(draft.subject);
              setBody(draft.body);
              setRights(draft.paid_usage_rights_terms);
              setEditing((prev) => !prev);
            }}
          >
            <Pencil size={14} aria-hidden="true" />
            {editing ? "Anulează" : "Editează"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={isUpdating}
            onClick={() =>
              void updateDraft(draft.draft_id, { status: "approved" })
            }
          >
            <CheckCircle2 size={14} aria-hidden="true" />
            Approve
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={isUpdating}
            onClick={() =>
              void updateDraft(draft.draft_id, { status: "rejected" })
            }
          >
            <XCircle size={14} aria-hidden="true" />
            Reject
          </Button>
        </div>
      </div>

      {editing ? (
        <div className="space-y-3 pt-2">
          <div className="space-y-1">
            <label className="text-xs font-medium text-ink-secondary">Subiect</label>
            <Input value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-ink-secondary">Conținut ciornă</label>
            <textarea
              rows={5}
              className="w-full rounded-xl border border-border-subtle bg-surface px-3 py-2 text-sm text-ink focus:border-brand focus:outline-none"
              value={body}
              onChange={(e) => setBody(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-ink-secondary">
              Drepturi de utilizare plătită (Paid usage rights)
            </label>
            <Input value={rights} onChange={(e) => setRights(e.target.value)} />
          </div>
          <div className="flex justify-end">
            <Button type="button" disabled={isUpdating} onClick={() => void saveEdits()}>
              {isUpdating ? "Se salvează…" : "Salvează versiune nouă"}
            </Button>
          </div>
        </div>
      ) : (
        <div className="space-y-2 text-sm">
          <p className="font-medium text-ink">Subiect: {draft.subject}</p>
          <p className="whitespace-pre-wrap text-ink-secondary">{draft.body}</p>
          {(draft.requested_deliverables?.length ?? 0) > 0 && (
            <div className="text-xs text-ink-secondary">
              <span className="font-semibold text-ink">Deliverables cerute: </span>
              {draft.requested_deliverables?.join(" · ")}
            </div>
          )}
          <div className="text-xs text-ink-secondary">
            <span className="font-semibold text-ink">Paid usage rights: </span>
            {draft.paid_usage_rights_terms}
          </div>
        </div>
      )}
    </li>
  );
}

export function OutreachDraftsPanel({
  runId,
  draftsPayload,
  hasEligibleCandidates,
}: {
  runId: string;
  draftsPayload: OutreachDraftsPayload | null | undefined;
  hasEligibleCandidates: boolean;
}) {
  const { generate, isGenerating, error } = useGenerateOutreachDrafts(runId);

  return (
    <section className="material-glass space-y-4 rounded-2xl border border-border-subtle p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-ink">
              3. Ciorne outreach (doar pentru review uman)
            </h3>
            <Tag tone="neutral">Fără trimitere automată</Tag>
          </div>
          <p className="text-sm text-ink-secondary">
            {draftsPayload?.review_note ??
              "Ciornele sunt generate doar pentru review uman. Nu există funcționalitate de trimitere email sau DM."}
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          disabled={!hasEligibleCandidates || isGenerating}
          onClick={() => void generate({})}
        >
          <FileText size={16} aria-hidden="true" />
          {isGenerating ? "Se generează…" : "Generează ciorne outreach"}
        </Button>
      </div>

      {error && (
        <p role="alert" className="text-sm text-danger">
          Nu s-au putut genera ciornele. Asigură-te că există cel puțin un candidat contactabil.
        </p>
      )}

      {draftsPayload && (draftsPayload.drafts?.length ?? 0) > 0 ? (
        <ul className="space-y-3">
          {draftsPayload.drafts?.map((draft) => (
            <DraftCard key={draft.draft_id} runId={runId} draft={draft} />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-ink-secondary">
          Nu există încă ciorne de outreach generate pentru acest run.
        </p>
      )}
    </section>
  );
}
