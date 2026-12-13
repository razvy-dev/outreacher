"use client";

import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  AlertTriangle,
  BookmarkCheck,
  BookmarkPlus,
  ExternalLink,
  Mail,
  Plus,
  Search,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import {
  useAddManualCreatorCandidate,
  useDiscoverCreatorAnalogs,
  useLinkCreatorToLibrary,
} from "@/hooks/use-creator-analogs";
import type {
  CreatorCandidateItem,
  CreatorCandidatesPayload,
  CreatorScoreComponent,
  CreatorScoreEntry,
  CreatorScoresPayload,
} from "@/lib/api/generated/types.gen";

const CATEGORY_RO_LABEL: Record<string, string> = {
  singer_musician: "Cântăreți și muzicieni",
  youtuber: "YouTuberi",
  other_public_figure: "Alte persoane cunoscute local",
};

const manualSchema = z.object({
  category: z.enum(["singer_musician", "youtuber", "other_public_figure"]),
  display_name: z.string().min(1, "Numele este obligatoriu.").max(255),
  handle: z.string().min(1, "Handle-ul este obligatoriu.").max(128),
  platform: z.enum(["instagram", "tiktok", "youtube", "facebook", "other"]),
  profile_url: z.string().url("Introdu un URL http(s) valid pentru profil."),
  work_email: z.string().email("Introdu un email de business valid."),
  email_source_url: z.string().url("Introdu URL-ul public unde apare emailul."),
  followers_count: z.string().optional(),
  followers_source_url: z.string().optional(),
  local_popularity_summary: z.string().optional(),
  local_popularity_source_url: z.string().optional(),
  source_role_fit_notes: z
    .string()
    .min(5, "Explică pe scurt potrivirea cu rolul sursă.")
    .max(1000),
});

type ManualFormValues = z.infer<typeof manualSchema>;

const compactCount = new Intl.NumberFormat("en", {
  notation: "compact",
  maximumFractionDigits: 1,
});

function ScorePill({
  label,
  component,
}: {
  label: string;
  component: CreatorScoreComponent | undefined;
}) {
  if (!component) {
    return (
      <div className="rounded-lg border border-border-subtle p-2 text-xs">
        <div className="flex items-center justify-between gap-2">
          <span className="font-semibold text-ink">{label}</span>
          <Tag tone="neutral">Necunoscut</Tag>
        </div>
      </div>
    );
  }
  const isUnknown = component.score === null || component.score === undefined;
  return (
    <div className="rounded-lg border border-border-subtle p-2 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold text-ink">{label}</span>
        {isUnknown ? (
          <Tag tone="neutral">Necunoscut</Tag>
        ) : (
          <Tag tone={component.score === 2 ? "success" : component.score === 1 ? "brand" : "danger"}>
            {component.score}/2
          </Tag>
        )}
      </div>
      <p className="mt-1 text-ink-secondary">
        {isUnknown ? component.unknown_reason || component.reason : component.reason}
      </p>
    </div>
  );
}

function CandidateCard({
  runId,
  candidate,
  scoreEntry,
}: {
  runId: string;
  candidate: CreatorCandidateItem;
  scoreEntry: CreatorScoreEntry | undefined;
}) {
  const { linkCandidate, isLinking } = useLinkCreatorToLibrary(runId);
  const popularityUnknown = candidate.target_country_popularity?.status !== "evidenced";

  return (
    <li className="space-y-4 rounded-xl border border-border-subtle bg-surface-strong/30 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h5 className="font-semibold text-ink">{candidate.display_name}</h5>
            <Tag tone="neutral">@{candidate.handle}</Tag>
            <Tag tone="info">{candidate.platform}</Tag>
            {candidate.source_origin === "manual" && (
              <Tag tone="brand">Adăugat manual</Tag>
            )}
            {scoreEntry && (
              <Tag tone="success">
                Scor: {scoreEntry.total_score ?? 0}/{(scoreEntry.known_components_count ?? 0) * 2}
              </Tag>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3 text-xs text-ink-secondary">
            <a
              href={candidate.profile_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-brand underline"
            >
              Profil public
              <ExternalLink size={12} aria-hidden="true" />
            </a>
            <span className="inline-flex items-center gap-1">
              <Mail size={12} aria-hidden="true" />
              <span className="font-medium text-ink">{candidate.work_email}</span>
              <span>(</span>
              <a
                href={candidate.email_source_url}
                target="_blank"
                rel="noreferrer"
                className="underline"
              >
                sursă email
              </a>
              <span>)</span>
            </span>
          </div>
        </div>

        <Button
          type="button"
          variant="secondary"
          disabled={isLinking || Boolean(candidate.linked_creator_id)}
          onClick={() => void linkCandidate(candidate.candidate_id)}
        >
          {candidate.linked_creator_id ? (
            <>
              <BookmarkCheck size={14} aria-hidden="true" />
              Legat în bibliotecă
            </>
          ) : (
            <>
              <BookmarkPlus size={14} aria-hidden="true" />
              Salvează în bibliotecă
            </>
          )}
        </Button>
      </div>

      <div className="grid gap-3 text-xs sm:grid-cols-2">
        <div className="rounded-lg border border-border-subtle p-2.5">
          <p className="font-semibold text-ink">Followeri publici</p>
          <p className="mt-1 text-ink-secondary">
            {candidate.followers_count !== null && candidate.followers_count !== undefined
              ? compactCount.format(candidate.followers_count)
              : "Necunoscut"}
            {candidate.followers_source_url && (
              <>
                {" · "}
                <a
                  href={candidate.followers_source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline"
                >
                  sursă
                </a>
              </>
            )}
          </p>
        </div>

        <div className="rounded-lg border border-border-subtle p-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-ink">Popularitate în țara-țintă</p>
            {popularityUnknown ? (
              <Tag tone="neutral">Necunoscut</Tag>
            ) : (
              <Tag tone="success">Cu dovezi</Tag>
            )}
          </div>
          <p className="mt-1 text-ink-secondary">
            {popularityUnknown
              ? candidate.target_country_popularity?.unknown_reason ||
                "Numărul total de followeri nu dovedește singur popularitatea locală."
              : candidate.target_country_popularity?.summary}
          </p>
        </div>
      </div>

      <p className="text-xs text-ink-secondary">
        <span className="font-semibold text-ink">Potrivire rol sursă: </span>
        {candidate.source_role_fit_notes}
      </p>

      {scoreEntry && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          <ScorePill label="Rol / subiect" component={scoreEntry.source_role_fit} />
          <ScorePill label="Stil" component={scoreEntry.content_style} />
          <ScorePill label="Followeri" component={scoreEntry.follower_count} />
          <ScorePill
            label="Popularitate locală"
            component={scoreEntry.target_country_popularity}
          />
          <ScorePill label="Brand safety" component={scoreEntry.brand_safety} />
        </div>
      )}

      {(candidate.evidence_items?.length ?? 0) > 0 && (
        <div className="space-y-1">
          <p className="text-xs font-semibold text-ink">Dovezi citate</p>
          <ul className="space-y-1 text-xs text-ink-secondary">
            {candidate.evidence_items?.map((ev) => (
              <li key={ev.source_record_id}>
                <a
                  href={ev.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-brand underline"
                >
                  {ev.title || ev.publisher}
                </a>
                {ev.excerpt ? ` — ${ev.excerpt}` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}

export function CandidateAnalogsSection({
  runId,
  roleConfirmed,
  candidatesPayload,
  scoresPayload,
}: {
  runId: string;
  roleConfirmed: boolean;
  candidatesPayload: CreatorCandidatesPayload | null | undefined;
  scoresPayload: CreatorScoresPayload | null | undefined;
}) {
  const { discover, isDiscovering, error: discoverError } = useDiscoverCreatorAnalogs(runId);
  const { addManual, isAdding, error: manualError } = useAddManualCreatorCandidate(runId);
  const [showManualForm, setShowManualForm] = useState(false);

  const form = useForm<ManualFormValues>({
    resolver: zodResolver(manualSchema),
    defaultValues: {
      category: "singer_musician",
      display_name: "",
      handle: "",
      platform: "youtube",
      profile_url: "",
      work_email: "",
      email_source_url: "",
      followers_count: "",
      followers_source_url: "",
      local_popularity_summary: "",
      local_popularity_source_url: "",
      source_role_fit_notes: "",
    },
  });

  async function onManualSubmit(values: ManualFormValues) {
    const followersNum = values.followers_count?.trim()
      ? Number(values.followers_count.trim())
      : null;
    await addManual({
      category: values.category,
      display_name: values.display_name.trim(),
      handle: values.handle.trim(),
      platform: values.platform,
      profile_url: values.profile_url.trim(),
      work_email: values.work_email.trim(),
      email_source_url: values.email_source_url.trim(),
      followers_count:
        followersNum !== null && !Number.isNaN(followersNum) ? followersNum : null,
      followers_source_url: values.followers_source_url?.trim() || null,
      local_popularity_summary: values.local_popularity_summary?.trim() || null,
      local_popularity_source_url: values.local_popularity_source_url?.trim() || null,
      source_role_fit_notes: values.source_role_fit_notes.trim(),
    });
    form.reset();
    setShowManualForm(false);
  }

  const scoreByCandidateId = new Map<string, CreatorScoreEntry>();
  for (const group of scoresPayload?.categories ?? []) {
    for (const s of group.scores ?? []) {
      scoreByCandidateId.set(s.candidate_id, s);
    }
  }

  return (
    <section className="material-glass space-y-4 rounded-2xl border border-border-subtle p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-ink">
              2. Analogi locali pe categorii
            </h3>
            {candidatesPayload?.status === "ok" && (
              <Tag tone="success">{candidatesPayload.total_eligible} eligibili</Tag>
            )}
            {candidatesPayload?.status === "insufficient_evidence" && (
              <Tag tone="danger">Dovezi insuficiente</Tag>
            )}
            {candidatesPayload?.status === "unavailable" && (
              <Tag tone="danger">Indisponibil</Tag>
            )}
          </div>
          <p className="text-sm text-ink-secondary">
            {candidatesPayload?.analogy_disclaimer ??
              "Recomandările sunt analogi posibili bazati pe dovezi publice verificabile, nu echivalențe perfecte. Sunt incluși doar candidații cu email public de business."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            disabled={!roleConfirmed}
            onClick={() => setShowManualForm((prev) => !prev)}
          >
            <Plus size={16} aria-hidden="true" />
            Adaugă candidat manual
          </Button>
          <Button
            type="button"
            disabled={!roleConfirmed || isDiscovering}
            onClick={() => void discover({ max_candidates_per_category: 4 })}
          >
            <Search size={16} aria-hidden="true" />
            {isDiscovering ? "Se caută…" : "Caută analogi locali"}
          </Button>
        </div>
      </div>

      {!roleConfirmed && (
        <p className="rounded-xl border border-border-subtle bg-surface-strong/40 p-3 text-sm text-ink-secondary">
          Confirmă mai întâi rolul creatorului-sursă la pasul 1 pentru a debloca căutarea analogilor.
        </p>
      )}

      {discoverError && (
        <p role="alert" className="text-sm text-danger">
          Căutarea analogilor a eșuat. Verifică dacă rolul sursă este confirmat.
        </p>
      )}

      {candidatesPayload && (
        <div
          className={`rounded-xl border p-3 text-sm ${
            candidatesPayload.status === "ok"
              ? "border-border-subtle bg-surface-strong/30 text-ink-secondary"
              : "border-danger/40 bg-danger/5 text-ink"
          }`}
        >
          <div className="flex items-start gap-2">
            {candidatesPayload.status !== "ok" && (
              <AlertTriangle size={16} className="mt-0.5 shrink-0 text-danger" aria-hidden="true" />
            )}
            <div className="space-y-1">
              <p className="font-medium">{candidatesPayload.status_reason}</p>
              {(candidatesPayload.access_limitations?.length ?? 0) > 0 && (
                <ul className="list-disc pl-4 text-xs text-ink-secondary">
                  {candidatesPayload.access_limitations?.map((lim, idx) => (
                    <li key={idx}>{lim}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      {showManualForm && (
        <form
          onSubmit={form.handleSubmit(onManualSubmit)}
          className="space-y-4 rounded-xl border border-border-subtle bg-surface-strong/30 p-4"
        >
          <h4 className="text-sm font-semibold text-ink">
            Adaugă candidat cu email public și dovezi
          </h4>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Categorie" htmlFor="man-cat">
              <select
                id="man-cat"
                className="w-full rounded-xl border border-border-subtle bg-surface px-3 py-2 text-sm text-ink"
                {...form.register("category")}
              >
                <option value="singer_musician">Cântăreți și muzicieni</option>
                <option value="youtuber">YouTuberi</option>
                <option value="other_public_figure">Alte persoane cunoscute local</option>
              </select>
            </Field>
            <Field label="Platformă" htmlFor="man-plat">
              <select
                id="man-plat"
                className="w-full rounded-xl border border-border-subtle bg-surface px-3 py-2 text-sm text-ink"
                {...form.register("platform")}
              >
                <option value="youtube">YouTube</option>
                <option value="instagram">Instagram</option>
                <option value="tiktok">TikTok</option>
                <option value="facebook">Facebook</option>
                <option value="other">Altă platformă</option>
              </select>
            </Field>
            <Field label="Nume afișat" htmlFor="man-name">
              <Input id="man-name" {...form.register("display_name")} />
              {form.formState.errors.display_name?.message && (
                <p className="text-xs text-danger">
                  {form.formState.errors.display_name.message}
                </p>
              )}
            </Field>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Handle" htmlFor="man-handle">
              <Input id="man-handle" placeholder="@creator" {...form.register("handle")} />
              {form.formState.errors.handle?.message && (
                <p className="text-xs text-danger">
                  {form.formState.errors.handle.message}
                </p>
              )}
            </Field>
            <Field label="URL profil public" htmlFor="man-url">
              <Input id="man-url" placeholder="https://..." {...form.register("profile_url")} />
              {form.formState.errors.profile_url?.message && (
                <p className="text-xs text-danger">
                  {form.formState.errors.profile_url.message}
                </p>
              )}
            </Field>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Email public de business" htmlFor="man-email">
              <Input
                id="man-email"
                placeholder="booking@example.com"
                {...form.register("work_email")}
              />
              {form.formState.errors.work_email?.message && (
                <p className="text-xs text-danger">
                  {form.formState.errors.work_email.message}
                </p>
              )}
            </Field>
            <Field label="URL sursă unde apare emailul" htmlFor="man-email-src">
              <Input
                id="man-email-src"
                placeholder="https://..."
                {...form.register("email_source_url")}
              />
              {form.formState.errors.email_source_url?.message && (
                <p className="text-xs text-danger">
                  {form.formState.errors.email_source_url.message}
                </p>
              )}
            </Field>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Followeri (opțional)" htmlFor="man-followers">
              <Input id="man-followers" placeholder="ex. 120000" {...form.register("followers_count")} />
            </Field>
            <Field label="URL sursă followeri (opțional)" htmlFor="man-followers-src">
              <Input
                id="man-followers-src"
                placeholder="https://..."
                {...form.register("followers_source_url")}
              />
            </Field>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Dovadă popularitate locală (opțional)" htmlFor="man-pop">
              <Input
                id="man-pop"
                placeholder="Rezumat dovadă în țara-țintă"
                {...form.register("local_popularity_summary")}
              />
            </Field>
            <Field label="URL dovadă popularitate locală (opțional)" htmlFor="man-pop-src">
              <Input
                id="man-pop-src"
                placeholder="https://..."
                {...form.register("local_popularity_source_url")}
              />
            </Field>
          </div>

          <Field label="Potrivire cu rolul sursă" htmlFor="man-fit">
            <Input
              id="man-fit"
              placeholder="De ce este un analog relevant pentru rolul confirmat"
              {...form.register("source_role_fit_notes")}
            />
            {form.formState.errors.source_role_fit_notes?.message && (
              <p className="text-xs text-danger">
                {form.formState.errors.source_role_fit_notes.message}
              </p>
            )}
          </Field>

          {manualError && (
            <p role="alert" className="text-sm text-danger">
              Nu s-a putut adăuga candidatul. Verifică URL-urile și adresa de email.
            </p>
          )}

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setShowManualForm(false)}
            >
              Anulează
            </Button>
            <Button type="submit" disabled={isAdding}>
              {isAdding ? "Se salvează…" : "Salvează candidatul"}
            </Button>
          </div>
        </form>
      )}

      {candidatesPayload && (
        <div className="space-y-6">
          {(candidatesPayload.categories ?? []).map((group) => (
            <div key={group.category} className="space-y-3">
              <div className="flex items-center justify-between border-b border-border-subtle pb-2">
                <h4 className="text-sm font-semibold text-ink">
                  {CATEGORY_RO_LABEL[group.category] ?? group.label}
                </h4>
                <Tag tone="neutral">{group.candidates?.length ?? 0} candidați</Tag>
              </div>
              {(group.candidates?.length ?? 0) > 0 ? (
                <ul className="space-y-3">
                  {group.candidates?.map((cand) => (
                    <CandidateCard
                      key={cand.candidate_id}
                      runId={runId}
                      candidate={cand}
                      scoreEntry={scoreByCandidateId.get(cand.candidate_id)}
                    />
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-ink-secondary">
                  Niciun candidat contactabil cu dovezi în această categorie.
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
