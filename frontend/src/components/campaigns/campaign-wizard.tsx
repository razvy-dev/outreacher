"use client";

import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/buttons/button";
import {
  CampaignCalendar,
  shortDayKey,
} from "@/components/campaigns/campaign-calendar";
import { CampaignInternationalizationResults } from "@/components/campaigns/campaign-internationalization-results";
import {
  CampaignDetailsForm,
  EMPTY_DETAILS,
  type CampaignDetailsValues,
} from "@/components/campaigns/campaign-details-form";
import {
  CampaignForm,
  EMPTY_SCHEDULE,
  type CampaignScheduleValues,
} from "@/components/campaigns/campaign-form";
import {
  CampaignProductsForm,
  EMPTY_PRODUCTS,
  type CampaignProductsValues,
} from "@/components/campaigns/campaign-products-form";
import {
  CampaignSourceForm,
  EMPTY_SOURCE,
  type CampaignSourceValues,
  type SourceErrors,
} from "@/components/campaigns/campaign-source-form";
import { LinkButton, Notice } from "@/components/setup/setup-ui";
import {
  isCampaignId,
  useCampaign,
  useCreateCampaign,
  useSourceLabels,
  useUpdateCampaign,
  useUploadCampaignFile,
} from "@/hooks/use-campaigns";
import { ApiError } from "@/lib/api/api-error";
import { client } from "@/lib/api/client";
import { shortsListShortsOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type {
  CampaignPublic,
  CampaignUpdate,
} from "@/lib/api/generated/types.gen";

type Step = 1 | 2 | 3 | 4 | 5;

const TOTAL_STEPS = 5;

const STEP_COPY: Record<Step, { title: string; description: string }> = {
  1: {
    title: "New campaign",
    description: "Name your campaign and choose its objective.",
  },
  2: {
    title: "Products",
    description:
      "Choose the products your organization is selling in this campaign.",
  },
  3: {
    title: "Original campaign",
    description:
      "Tell us about the campaign you want to rebuild. This step saves your campaign.",
  },
  4: {
    title: "Schedule",
    description:
      "Choose when the campaign runs. The dates are saved before planning.",
  },
  5: {
    title: "Plan your campaign",
    description:
      "Add shorts, notes and tasks to each day. Every change saves immediately.",
  },
};

/** Maps an API error to the field it is about (or a form-level message). */
function describeError(error: unknown): {
  field: keyof SourceErrors | null;
  message: string;
} {
  if (!(error instanceof ApiError)) {
    return { field: null, message: "Something went wrong. Try again." };
  }
  const message = error.message;
  switch (error.payload?.code) {
    case "invalid_source_country":
      return { field: "country", message };
    case "invalid_source_language":
      return { field: "language", message };
    case "invalid_original_text":
      return { field: "originalText", message };
    case "asset_not_found":
      return { field: "files", message };
    case "invalid_campaign_products":
    case "product_not_found":
      return {
        field: null,
        message:
          "One selected product is unavailable. Go back and choose the products again.",
      };
    case "campaign_conflict":
      return {
        field: null,
        message: "This campaign was changed elsewhere. Reload and try again.",
      };
    default:
      return { field: null, message };
  }
}

function sameIds(left: string[], right: string[]): boolean {
  if (left.length !== right.length) return false;
  const sorted = [...right].sort();
  return [...left].sort().every((id, index) => id === sorted[index]);
}

type WizardBodyProps = {
  initialStep?: Step;
  initialCampaign: CampaignPublic | null;
  initialDetails: CampaignDetailsValues;
  initialProducts: CampaignProductsValues;
  initialSource: CampaignSourceValues;
  initialSchedule?: CampaignScheduleValues;
};

function WizardBody({
  initialStep = 1,
  initialCampaign,
  initialDetails,
  initialProducts,
  initialSource,
  initialSchedule = EMPTY_SCHEDULE,
}: WizardBodyProps) {
  const { createCampaign, isSaving: isCreating } = useCreateCampaign();
  const { updateCampaign, isSaving: isUpdating } = useUpdateCampaign();
  const { uploadFile } = useUploadCampaignFile();
  const router = useRouter();
  // Files already uploaded in this session, so a retry never uploads twice.
  const uploaded = useRef(new Map<File, string>());

  const [step, setStep] = useState<Step>(initialStep);
  const [saved, setSaved] = useState<CampaignPublic | null>(initialCampaign);
  const [details, setDetails] = useState(initialDetails);
  const [products, setProducts] = useState(initialProducts);
  const [source, setSource] = useState(initialSource);
  const [schedule, setSchedule] =
    useState<CampaignScheduleValues>(initialSchedule);
  const [serverErrors, setServerErrors] = useState<SourceErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [scheduleError, setScheduleError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);

  const isSaving = isCreating || isUpdating || isUploading;

  // The schedule isn't stored yet: start it on the days of the saved shorts,
  // so they show up on the calendar without picking dates by hand.
  const { data: shortsRange } = useQuery({
    ...shortsListShortsOptions({
      client,
      query: { campaign_id: saved?.id ?? null },
    }),
    enabled: Boolean(saved?.id),
    select: (response): CampaignScheduleValues | null => {
      const days = response.data.map((short) => shortDayKey(short.date)).sort();
      if (days.length === 0) return null;
      return { startDate: days[0], endDate: days[days.length - 1] };
    },
  });

  const uploadNewFiles = async (files: File[]): Promise<string[]> => {
    const ids: string[] = [];
    for (const file of files) {
      let assetId = uploaded.current.get(file);
      if (!assetId) {
        assetId = (await uploadFile(file)).id;
        uploaded.current.set(file, assetId);
      }
      ids.push(assetId);
    }
    return ids;
  };

  /** Saves every campaign field the API stores: create once, then patch changes. */
  const save = async (values: CampaignSourceValues) => {
    setServerErrors({});
    setFormError(null);

    let assetIds: string[];
    setIsUploading(true);
    try {
      const newIds = await uploadNewFiles(values.newFiles);
      assetIds = [...values.savedAssetIds, ...newIds];
    } catch (error) {
      setServerErrors({ files: describeError(error).message });
      return;
    } finally {
      setIsUploading(false);
    }

    const input = {
      original_text: values.originalText.trim(),
      source_country_code: values.country[0].code,
      source_language_code: values.language[0].code,
      objective: details.objective || "awareness",
      asset_ids: assetIds,
    } as const;

    try {
      let result: CampaignPublic | null = saved;
      if (!saved) {
        const created = await createCampaign({
          name: details.name,
          product_ids: products.productIds,
          ...input,
        });
        // Move to the saved campaign's own route: a reload reopens it, and the
        // "New campaign" link starts a fresh wizard instead of reusing this one.
        router.replace(`/dashboard/campaigns/${created.id}?step=4`);
        return;
      } else {
        const changes: CampaignUpdate = {};
        const current = saved.current_input;
        if (details.name !== saved.name) changes.name = details.name;
        if (!sameIds(saved.product_ids ?? [], products.productIds)) {
          changes.product_ids = products.productIds;
        }
        if (current?.original_text !== input.original_text) {
          changes.original_text = input.original_text;
        }
        if (current?.source_country_code !== input.source_country_code) {
          changes.source_country_code = input.source_country_code;
        }
        if (current?.source_language_code !== input.source_language_code) {
          changes.source_language_code = input.source_language_code;
        }
        if (current?.objective !== input.objective) {
          changes.objective = input.objective;
        }
        if (!sameIds(current?.asset_ids ?? [], input.asset_ids)) {
          changes.asset_ids = input.asset_ids;
        }
        if (Object.keys(changes).length > 0) {
          result = await updateCampaign(saved.id, changes);
        }
      }
      setSaved(result);
      setSource({ ...values, savedAssetIds: assetIds, newFiles: [] });
      setStep(4);
    } catch (error) {
      const { field, message } = describeError(error);
      if (field) {
        setServerErrors({ [field]: message });
      } else {
        setFormError(message);
      }
    }
  };

  /** Persists the schedule on the campaign itself, not as a new input version. */
  const saveSchedule = async (values: CampaignScheduleValues) => {
    setScheduleError(null);
    if (!saved) {
      setScheduleError("Save the campaign details before choosing a schedule.");
      return;
    }

    const changes: CampaignUpdate = {};
    if (values.startDate !== (saved.start_date ?? "")) {
      changes.start_date = values.startDate;
    }
    if (values.endDate !== (saved.end_date ?? "")) {
      changes.end_date = values.endDate;
    }

    try {
      const result =
        Object.keys(changes).length > 0
          ? await updateCampaign(saved.id, changes)
          : saved;
      setSaved(result);
      setSchedule(values);
      setStep(5);
    } catch (error) {
      setScheduleError(describeError(error).message);
    }
  };

  const copy =
    step === 1 && saved
      ? { ...STEP_COPY[1], title: "Edit campaign" }
      : STEP_COPY[step];

  if (step === 5) {
    return (
      <div className="mx-auto w-full max-w-5xl space-y-6">
        <header className="space-y-3">
          <Button
            variant="ghost"
            onClick={() => setStep(1)}
          >
            <ArrowLeft
              size={16}
              aria-hidden="true"
            />
            Edit details
          </Button>
          <div className="space-y-1">
            <p className="text-sm font-medium text-brand">
              Step {step} of {TOTAL_STEPS}
            </p>
            <h1 className="text-3xl font-semibold text-ink">{copy.title}</h1>
            <p className="text-ink-secondary">
              {copy.description} Your campaign details are saved.
            </p>
          </div>
        </header>
        {saved ? (
          <CampaignCalendar
            key={`${saved.id}-${schedule.startDate}-${schedule.endDate}`}
            campaignId={saved.id}
            name={details.name}
            startDate={schedule.startDate}
            endDate={schedule.endDate}
          />
        ) : (
          <Notice
            tone="danger"
            title="Campaign is not saved yet"
          >
            <p className="text-ink-secondary">
              Save the campaign details before planning its calendar.
            </p>
          </Notice>
        )}
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-2xl space-y-6">
      <header className="space-y-1">
        <p className="text-sm font-medium text-brand">
          Step {step} of {TOTAL_STEPS}
        </p>
        <h1 className="text-3xl font-semibold text-ink">{copy.title}</h1>
        <p className="text-ink-secondary">{copy.description}</p>
      </header>

      {step === 1 && (
        <CampaignDetailsForm
          initialValues={details}
          onSubmit={(values) => {
            setDetails(values);
            setStep(2);
          }}
        />
      )}

      {step === 2 && (
        <CampaignProductsForm
          initialValues={products}
          onBack={() => setStep(1)}
          onSubmit={(values) => {
            setProducts(values);
            setStep(3);
          }}
        />
      )}

      {step === 3 && (
        <CampaignSourceForm
          initialValues={source}
          isSaving={isSaving}
          serverErrors={serverErrors}
          formError={formError}
          submitLabel={saved ? "Save changes" : "Save campaign"}
          onBack={(values) => {
            setSource(values);
            setServerErrors({});
            setFormError(null);
            setStep(2);
          }}
          onSubmit={save}
        />
      )}

      {step === 4 && (
        <CampaignForm
          key={schedule.startDate || !shortsRange ? "schedule" : "shorts"}
          initialValues={
            schedule.startDate || !shortsRange ? schedule : shortsRange
          }
          onBack={() => setStep(3)}
          isSaving={isUpdating}
          formError={scheduleError}
          onSubmit={saveSchedule}
        />
      )}
    </div>
  );
}

function CampaignNotFound() {
  return (
    <div className="mx-auto w-full max-w-2xl">
      <Notice
        tone="danger"
        title="Campaign not found"
      >
        <p className="text-ink-secondary">
          It may have been deleted, or it belongs to another organization.
        </p>
        <LinkButton href="/dashboard/campaigns/new">New campaign</LinkButton>
      </Notice>
    </div>
  );
}

/** Loads a saved campaign, then hands it to the wizard for editing. */
function SavedCampaignWizard({
  campaignId,
  initialStep,
}: {
  campaignId: string;
  initialStep: Step;
}) {
  const campaign = useCampaign(campaignId);
  const input = campaign.data?.current_input ?? undefined;
  const labels = useSourceLabels(
    input?.source_country_code,
    input?.source_language_code,
  );

  if (!isCampaignId(campaignId)) return <CampaignNotFound />;

  if (campaign.isPending || labels.isLoading) {
    return (
      <p
        role="status"
        className="text-ink-secondary"
      >
        Loading campaign…
      </p>
    );
  }

  if (campaign.isError || !campaign.data || !input) {
    if (
      !campaign.isError &&
      campaign.data?.source_campaign_id &&
      !input
    ) {
      return (
        <CampaignInternationalizationResults campaignId={campaignId} />
      );
    }
    return <CampaignNotFound />;
  }

  return (
    <WizardBody
      initialStep={initialStep}
      initialCampaign={campaign.data}
      initialDetails={{
        name: campaign.data.name,
        objective: input.objective,
      }}
      initialProducts={{ productIds: campaign.data.product_ids ?? [] }}
      initialSource={{
        country: [
          { code: input.source_country_code, label: labels.countryLabel },
        ],
        language: [
          { code: input.source_language_code, label: labels.languageLabel },
        ],
        originalText: input.original_text,
        savedAssetIds: input.asset_ids ?? [],
        newFiles: [],
      }}
      initialSchedule={{
        startDate: campaign.data.start_date ?? "",
        endDate: campaign.data.end_date ?? "",
      }}
    />
  );
}

/** Multi-step campaign flow: saves the campaign, then plans its calendar. */
export function CampaignWizard({
  campaignId,
  initialStep = 1,
}: {
  campaignId?: string;
  initialStep?: 1 | 4;
}) {
  if (campaignId) {
    return (
      <SavedCampaignWizard
        campaignId={campaignId}
        initialStep={initialStep}
      />
    );
  }
  return (
    <WizardBody
      initialCampaign={null}
      initialDetails={EMPTY_DETAILS}
      initialProducts={EMPTY_PRODUCTS}
      initialSource={EMPTY_SOURCE}
    />
  );
}
