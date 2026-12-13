"use client";

import { useEffect } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { CheckCircle2, Search, Sparkles } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { Field } from "@/components/inputs/field";
import { Input } from "@/components/inputs/input";
import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import {
  useConfirmSourceCreatorRole,
  useExtractSourceCreatorRole,
} from "@/hooks/use-creator-analogs";
import type { SourceCreatorRolePayload } from "@/lib/api/generated/types.gen";

const roleSchema = z.object({
  creator_name: z.string().max(255).optional(),
  creator_handle: z.string().max(128).optional(),
  proposed_role: z.string().min(2, "Descrie rolul creatorului în campanie.").max(255),
  role_category: z.enum([
    "singer_musician",
    "youtuber",
    "other_public_figure",
    "unknown",
  ]),
  role_summary: z.string().min(5, "Adaugă un rezumat scurt al rolului.").max(2000),
  confirmation_note: z.string().max(1000).optional(),
});

type RoleFormValues = z.infer<typeof roleSchema>;

const CATEGORY_OPTIONS = [
  { value: "singer_musician", label: "Cântăreț / muzician" },
  { value: "youtuber", label: "YouTuber" },
  { value: "other_public_figure", label: "Altă persoană cunoscută public" },
  { value: "unknown", label: "Necunoscut" },
] as const;

export function SourceRoleCard({
  runId,
  sourceRole,
}: {
  runId: string;
  sourceRole: SourceCreatorRolePayload | null | undefined;
}) {
  const { extract, isExtracting, error: extractError } = useExtractSourceCreatorRole(runId);
  const { confirm, isConfirming, error: confirmError } = useConfirmSourceCreatorRole(runId);

  const form = useForm<RoleFormValues>({
    resolver: zodResolver(roleSchema),
    defaultValues: {
      creator_name: sourceRole?.creator_name ?? "",
      creator_handle: sourceRole?.creator_handle ?? "",
      proposed_role: sourceRole?.proposed_role ?? "",
      role_category: sourceRole?.role_category ?? "other_public_figure",
      role_summary: sourceRole?.role_summary ?? "",
      confirmation_note: sourceRole?.confirmation_note ?? "",
    },
  });

  useEffect(() => {
    if (!sourceRole) return;
    form.reset({
      creator_name: sourceRole.creator_name ?? "",
      creator_handle: sourceRole.creator_handle ?? "",
      proposed_role: sourceRole.proposed_role ?? "",
      role_category: sourceRole.role_category ?? "other_public_figure",
      role_summary: sourceRole.role_summary ?? "",
      confirmation_note: sourceRole.confirmation_note ?? "",
    });
  }, [sourceRole, form]);

  async function onSubmit(values: RoleFormValues) {
    await confirm({
      creator_name: values.creator_name?.trim() || null,
      creator_handle: values.creator_handle?.trim() || null,
      proposed_role: values.proposed_role.trim(),
      role_category: values.role_category,
      role_summary: values.role_summary.trim(),
      confirmation_note: values.confirmation_note?.trim() || null,
    });
  }

  const isConfirmed = sourceRole?.status === "confirmed";

  return (
    <section className="material-glass space-y-4 rounded-2xl border border-border-subtle p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-ink">
              1. Creatorul-sursă și rolul în campanie
            </h3>
            {isConfirmed ? (
              <Tag tone="success">
                <CheckCircle2 size={12} aria-hidden="true" />
                Confirmat
              </Tag>
            ) : sourceRole?.status === "proposed" ? (
              <Tag tone="brand">Necesită confirmare</Tag>
            ) : sourceRole?.status === "unknown" ? (
              <Tag tone="danger">Necunoscut — completează manual</Tag>
            ) : (
              <Tag tone="neutral">Neextras</Tag>
            )}
          </div>
          <p className="text-sm text-ink-secondary">
            Rolul propus este o ipoteză bazată pe materialele campaniei și trebuie confirmat sau corectat înainte de căutarea analogilor.
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          onClick={() => void extract()}
          disabled={isExtracting}
        >
          <Sparkles size={16} aria-hidden="true" />
          {isExtracting ? "Se extrage…" : sourceRole ? "Re-extrage rolul" : "Extrage rolul sursă"}
        </Button>
      </div>

      {extractError && (
        <p role="alert" className="text-sm text-danger">
          Extragerea automată a rolului a eșuat. Poți completa și confirma rolul manual mai jos.
        </p>
      )}

      {sourceRole?.unknown_reason && !isConfirmed && (
        <div className="rounded-xl border border-border-subtle bg-surface-strong/40 p-3 text-sm text-ink-secondary">
          <span className="font-semibold text-ink">Motiv necunoscut: </span>
          {sourceRole.unknown_reason}
        </div>
      )}

      {sourceRole && (sourceRole.evidence?.length ?? 0) > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-ink-secondary">
            Dovezi din materialele campaniei
          </p>
          <ul className="space-y-2">
            {sourceRole.evidence?.map((ev, index) => (
              <li
                key={`${ev.source_label}-${index}`}
                className="rounded-xl border border-border-subtle bg-surface-strong/30 p-3 text-xs text-ink-secondary"
              >
                <p className="font-semibold text-ink">{ev.source_label}</p>
                <p className="mt-1 whitespace-pre-wrap">{ev.excerpt}</p>
                {ev.url && (
                  <a
                    href={ev.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-block text-brand underline"
                  >
                    {ev.url}
                  </a>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Nume creator sursă (opțional)" htmlFor="src-creator-name">
            <Input
              id="src-creator-name"
              placeholder="ex. Nume artist / prezentator sau necunoscut"
              {...form.register("creator_name")}
            />
          </Field>
          <Field label="Handle / profil (opțional)" htmlFor="src-creator-handle">
            <Input
              id="src-creator-handle"
              placeholder="ex. @handle"
              {...form.register("creator_handle")}
            />
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Rol propus în campanie"
            htmlFor="src-proposed-role"
          >
            <Input
              id="src-proposed-role"
              placeholder="ex. Cântăreț pop pentru public tânăr / YouTuber tech"
              {...form.register("proposed_role")}
            />
            {form.formState.errors.proposed_role?.message && (
              <p className="text-xs text-danger">
                {form.formState.errors.proposed_role.message}
              </p>
            )}
          </Field>
          <Field label="Categorie rol" htmlFor="src-role-category">
            <select
              id="src-role-category"
              className="w-full rounded-xl border border-border-subtle bg-surface px-3 py-2 text-sm text-ink focus:border-brand focus:outline-none"
              {...form.register("role_category")}
            >
              {CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Field
          label="Rezumat rol și context"
          htmlFor="src-role-summary"
        >
          <textarea
            id="src-role-summary"
            rows={3}
            className="w-full rounded-xl border border-border-subtle bg-surface px-3 py-2 text-sm text-ink focus:border-brand focus:outline-none"
            placeholder="Explică rolul creatorului în campania-sursă și publicul asociat."
            {...form.register("role_summary")}
          />
          {form.formState.errors.role_summary?.message && (
            <p className="text-xs text-danger">
              {form.formState.errors.role_summary.message}
            </p>
          )}
        </Field>

        <Field label="Notă de confirmare / corecție (opțional)" htmlFor="src-confirm-note">
          <Input
            id="src-confirm-note"
            placeholder="Motivul confirmării sau ajustării rolului"
            {...form.register("confirmation_note")}
          />
        </Field>

        {confirmError && (
          <p role="alert" className="text-sm text-danger">
            Nu s-a putut salva confirmarea rolului. Verifică datele introduse.
          </p>
        )}

        <div className="flex justify-end">
          <Button type="submit" disabled={isConfirming}>
            <Search size={16} aria-hidden="true" />
            {isConfirming
              ? "Se confirmă…"
              : isConfirmed
                ? "Actualizează rolul confirmat"
                : "Confirmă rolul pentru căutare"}
          </Button>
        </div>
      </form>
    </section>
  );
}
