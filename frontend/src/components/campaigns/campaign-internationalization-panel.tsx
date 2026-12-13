"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Controller, useForm } from "react-hook-form";
import {
  ArrowUpRight,
  Globe,
  LoaderCircle,
  Play,
  Plus,
  Sparkles,
} from "lucide-react";
import { z } from "zod";
import { Button } from "@/components/buttons/button";
import { StatusBadge, Tag } from "@/components/campaigns/workflow/workflow-ui";
import { CountryMultiSelect } from "@/components/inputs/country-multi-select";
import { Field } from "@/components/inputs/field";
import { FieldError, Notice } from "@/components/setup/setup-ui";
import {
  useCreateCampaignInternationalization,
  useStartCampaignInternationalization,
} from "@/hooks/use-campaign-internationalization";
import { useCampaign, useCampaigns } from "@/hooks/use-campaigns";
import { ApiError } from "@/lib/api/api-error";
import { client } from "@/lib/api/client";
import { countriesLookupCountriesOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

const internationalizationSchema = z.object({
  targetCountries: z
    .array(
      z.object({
        code: z.string().min(2).max(2),
        label: z.string(),
      }),
    )
    .min(1, "Select at least one target country."),
});

type InternationalizationFormValues = z.infer<
  typeof internationalizationSchema
>;

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  return fallback;
}

/**
 * Target-country selector and generation launcher for a source campaign.
 * Hidden for internationalized child campaigns, which render their own results view.
 */
export function CampaignInternationalizationPanel({
  campaignId,
}: {
  campaignId: string;
}) {
  const router = useRouter();
  const campaign = useCampaign(campaignId);
  const allCampaigns = useCampaigns();
  const { createInternationalization } =
    useCreateCampaignInternationalization();
  const { startGeneration } = useStartCampaignInternationalization();

  const [pendingAction, setPendingAction] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [createdNotice, setCreatedNotice] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<InternationalizationFormValues>({
    resolver: zodResolver(internationalizationSchema),
    defaultValues: { targetCountries: [] },
  });

  const localizedCampaigns = (allCampaigns.data ?? []).filter(
    (item) => item.source_campaign_id === campaignId,
  );

  const allCountryCodes = [
    ...new Set(
      localizedCampaigns.flatMap((item) => item.target_country_codes ?? []),
    ),
  ];

  const countryLabels = useQuery({
    ...countriesLookupCountriesOptions({
      client,
      query: { codes: allCountryCodes },
    }),
    enabled: allCountryCodes.length > 0,
    staleTime: Infinity,
    retry: false,
  });

  if (campaign.isPending || campaign.isError || !campaign.data) {
    return null;
  }

  if (campaign.data.source_campaign_id) {
    return null;
  }

  const countryName = (code: string) =>
    countryLabels.data?.data.find((item) => item.alpha2_code === code)?.name ??
    code;

  const isBusy = pendingAction !== null;
  const hasSchedule = Boolean(
    campaign.data.start_date && campaign.data.end_date,
  );

  const runCreate = async (
    values: InternationalizationFormValues,
    andStart: boolean,
  ) => {
    if (isBusy) return;
    setActionError(null);
    setCreatedNotice(null);
    setPendingAction(andStart ? "create_and_start" : "create");

    const countryCodes = values.targetCountries.map((country) => country.code);

    let createdId: string;
    try {
      const created = await createInternationalization({
        source_campaign_id: campaignId,
        target_country_codes: countryCodes,
      });
      createdId = created.id;
      reset({ targetCountries: [] });
    } catch (error) {
      setActionError(
        errorMessage(
          error,
          "Could not create the target-market campaign. Please try again.",
        ),
      );
      setPendingAction(null);
      return;
    }

    if (!andStart) {
      const labels = values.targetCountries
        .map((country) => country.label)
        .join(", ");
      setCreatedNotice(
        `Target-market campaign created for ${labels}. Click Generate when you are ready to run it.`,
      );
      setPendingAction(null);
      return;
    }

    try {
      await startGeneration(createdId);
      router.push(`/dashboard/campaigns/${createdId}`);
    } catch (error) {
      setActionError(
        errorMessage(
          error,
          "The target-market campaign was created, but generation could not be started. Try clicking Generate below.",
        ),
      );
      setPendingAction(null);
    }
  };

  const handleStartExisting = async (targetCampaignId: string) => {
    if (isBusy) return;
    setActionError(null);
    setCreatedNotice(null);
    setPendingAction(targetCampaignId);
    try {
      await startGeneration(targetCampaignId);
      router.push(`/dashboard/campaigns/${targetCampaignId}`);
    } catch (error) {
      setActionError(
        errorMessage(
          error,
          "Generation could not be started. Please try again.",
        ),
      );
      setPendingAction(null);
    }
  };

  return (
    <section
      aria-labelledby="campaign-internationalization-heading"
      className="mx-auto w-full max-w-5xl space-y-6"
    >
      <header className="space-y-1">
        <p className="inline-flex items-center gap-2 text-sm font-semibold text-brand">
          <Globe
            size={16}
            aria-hidden="true"
          />
          Internationalization
        </p>
        <h2
          id="campaign-internationalization-heading"
          className="text-2xl font-semibold text-ink"
        >
          Target markets &amp; generation
        </h2>
        <p className="max-w-2xl text-sm text-ink-secondary">
          Select the target countries for this campaign, save them as a
          localized campaign, and start generating country-specific versions.
        </p>
      </header>

      <form
        noValidate
        onSubmit={handleSubmit((values) => runCreate(values, true))}
        className="material-glass-featured space-y-5 rounded-2xl border border-border-subtle p-5 sm:p-6"
      >
        <div className="space-y-2">
          <Field
            label="Target countries"
            htmlFor="campaign-target-countries"
          >
            <Controller
              name="targetCountries"
              control={control}
              render={({ field }) => (
                <CountryMultiSelect
                  id="campaign-target-countries"
                  name={field.name}
                  value={field.value}
                  onChange={field.onChange}
                  placeholder="Select target countries"
                />
              )}
            />
          </Field>
          <FieldError
            id="campaign-target-countries-error"
            message={errors.targetCountries?.message}
          />
        </div>

        {!hasSchedule && (
          <p className="text-xs leading-5 text-ink-muted">
            Tip: set a start and end date in Step 4 (Schedule) so localized
            Shorts can be viewed on the campaign calendar.
          </p>
        )}

        {actionError && (
          <Notice
            tone="danger"
            title="Could not start campaign generation"
          >
            <p className="text-sm text-ink-secondary">{actionError}</p>
          </Notice>
        )}

        {createdNotice && (
          <Notice
            tone="success"
            title="Target-market campaign ready"
          >
            <p className="text-sm text-ink-secondary">{createdNotice}</p>
          </Notice>
        )}

        <div className="flex flex-col-reverse gap-3 border-t border-border-subtle pt-4 sm:flex-row sm:items-center sm:justify-end">
          <Button
            type="button"
            variant="secondary"
            disabled={isBusy}
            onClick={handleSubmit((values) => runCreate(values, false))}
          >
            {pendingAction === "create" ? (
              <LoaderCircle
                size={16}
                className="animate-spin"
                aria-hidden="true"
              />
            ) : (
              <Plus
                size={16}
                aria-hidden="true"
              />
            )}
            {pendingAction === "create"
              ? "Saving target markets…"
              : "Create target campaign"}
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={isBusy}
          >
            {pendingAction === "create_and_start" ? (
              <LoaderCircle
                size={16}
                className="animate-spin"
                aria-hidden="true"
              />
            ) : (
              <Sparkles
                size={16}
                aria-hidden="true"
              />
            )}
            {pendingAction === "create_and_start"
              ? "Starting generation…"
              : "Generate campaign"}
          </Button>
        </div>
      </form>

      {localizedCampaigns.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-ink-secondary">
            Target-market campaigns ({localizedCampaigns.length})
          </h3>
          <div className="grid gap-3">
            {localizedCampaigns.map((item) => {
              const countries = item.target_country_codes ?? [];
              const isStartingThis = pendingAction === item.id;
              return (
                <div
                  key={item.id}
                  className="material-glass flex flex-col gap-4 rounded-2xl border border-border-subtle p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">
                        {item.name}
                      </span>
                      <StatusBadge status={item.status} />
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {countries.map((code) => (
                        <Tag key={code}>
                          {countryName(code)} · {code}
                        </Tag>
                      ))}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      variant="primary"
                      disabled={isBusy}
                      onClick={() => void handleStartExisting(item.id)}
                    >
                      {isStartingThis ? (
                        <LoaderCircle
                          size={16}
                          className="animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Play
                          size={16}
                          aria-hidden="true"
                        />
                      )}
                      {isStartingThis ? "Starting…" : "Generate"}
                    </Button>
                    <Link
                      href={`/dashboard/campaigns/${item.id}`}
                      className="ui-button ui-button-secondary"
                    >
                      <span>View results</span>
                      <ArrowUpRight
                        size={16}
                        aria-hidden="true"
                      />
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
