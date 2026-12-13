import { apiErrorCode } from "@/components/campaigns/workflow/workflow-utils";
import type {
  CreatorAnalogsOverview,
  CreatorCandidate,
  CreatorSignal,
  EvidenceItem,
  ExclusionCount,
  SourceCreatorRolePayload,
} from "@/lib/api/generated/types.gen";

export type CreatorCategory = CreatorCandidate["category"];
export type SignalKey = CreatorSignal["key"];
export type ExclusionReason = ExclusionCount["reason"];
export type RoleField = NonNullable<
  SourceCreatorRolePayload["user_edited_fields"]
>[number];
export type FieldProvenance = NonNullable<
  SourceCreatorRolePayload["field_provenance"]
>[string];

/** Polling runs only while a job started from this panel is running. */
export function hasRunningJob(
  overview: CreatorAnalogsOverview | undefined,
): boolean {
  if (!overview) return false;
  const { jobs } = overview;
  return [jobs.source_role, jobs.discovery, jobs.outreach_drafts].some(
    (job) => job.status === "running",
  );
}

export const CATEGORY_ORDER: CreatorCategory[] = [
  "singer_musician",
  "youtuber",
  "other_public_figure",
];

/** Fallbacks only: the backend sends the canonical labels in the overview. */
export const DEFAULT_CATEGORY_LABELS: Record<CreatorCategory, string> = {
  singer_musician: "Singers & musicians",
  youtuber: "YouTubers",
  other_public_figure: "Other locally famous people",
};

export function categoryLabel(
  labels: Record<string, string>,
  category: CreatorCategory,
): string {
  return labels[category] ?? DEFAULT_CATEGORY_LABELS[category];
}

export const CATEGORY_OPTIONS: { value: CreatorCategory; label: string }[] =
  CATEGORY_ORDER.map((value) => ({
    value,
    label: DEFAULT_CATEGORY_LABELS[value],
  }));

export const SIGNAL_ORDER: SignalKey[] = [
  "role_topic",
  "style",
  "followers",
  "local_popularity",
  "brand_safety",
];

export function signalLabel(key: SignalKey, countryName: string): string {
  const labels: Record<SignalKey, string> = {
    role_topic: "Role & topic fit",
    style: "Style",
    followers: "Followers",
    local_popularity: `Popularity in ${countryName}`,
    brand_safety: "Brand safety",
  };
  return labels[key];
}

const FIT_RATINGS = {
  positive: "Close match",
  mixed: "Partial match",
  negative: "Weak match",
};

export const RATING_LABELS: Record<
  SignalKey,
  Record<"positive" | "mixed" | "negative", string>
> = {
  role_topic: FIT_RATINGS,
  style: FIT_RATINGS,
  followers: {
    positive: "Evidenced",
    mixed: "Evidenced",
    negative: "Evidenced",
  },
  local_popularity: {
    positive: "Evidenced",
    mixed: "Limited evidence",
    negative: "Evidence of low local reach",
  },
  brand_safety: {
    positive: "No concern in cited sources",
    mixed: "Mixed reports",
    negative: "Concern reported",
  },
};

export const EXCLUSION_LABELS: Record<ExclusionReason, string> = {
  name_not_in_evidence: "Name not found in the cited evidence",
  no_evidence: "No public evidence found",
  no_fit_evidence: "No evidence of fit with the source role",
  no_fetchable_own_page: "No readable page of their own found",
  platform_page_not_publicly_readable:
    "Only a social platform page, which is not read",
  own_page_not_confirmed: "Page could not be confirmed as their own",
  robots_disallowed: "Page asks automated readers to stay out",
  fetch_failed: "Page could not be fetched",
  no_email_on_page: "No business email published on the page",
  email_obfuscated: "Email hidden or obfuscated, so not used",
  email_not_business_labeled: "Email not labelled as a business contact",
  verification_time_budget_exhausted: "Verification time budget ran out",
  over_candidate_cap: "Over the candidate limit",
};

/** Codes that mean "the capability is not available", not "try again". */
export const UNAVAILABLE_CODES: ReadonlySet<string> = new Set([
  "web_search_not_configured",
  "web_search_provider_error",
  "web_search_timeout",
  "chat_provider_not_configured",
  "creator_analysis_failed",
]);

export const JOB_ERROR_MESSAGES: Record<string, string> = {
  web_search_not_configured:
    "Web search is not configured for this workspace, so public sources cannot be searched.",
  web_search_provider_error:
    "The web search provider returned an error. Nothing was searched.",
  web_search_timeout:
    "The web search provider did not answer in time. Nothing was searched.",
  chat_provider_not_configured:
    "The AI provider is not configured for this workspace.",
  creator_analysis_failed:
    "The analysis could not be completed from the available evidence.",
  job_timeout: "The job took too long and was stopped. You can try again.",
  enqueue_failed: "The job could not be queued. You can try again.",
  creator_analogs_job_failed: "The job failed. You can try again.",
};

export const BLOCKED_MESSAGES: Record<string, string> = {
  source_creator_role_not_confirmed:
    "Confirm the source creator and role in step 1 first.",
  source_creator_not_present:
    "This campaign was marked as having no creator, so there is nothing to compare.",
  creator_analogs_job_running: "Another job is running. Wait for it to finish.",
  creator_discovery_limit_reached:
    "The search limit for this run has been reached.",
  no_candidates: "Run the search in step 2 first to get candidates.",
  creator_candidates_stale:
    "The candidates are out of date. Search again in step 2.",
};

export function blockedMessage(code: string | null | undefined): string {
  if (!code) return "This step is not available yet.";
  return BLOCKED_MESSAGES[code] ?? "This step is not available yet.";
}

export function isUnavailableCode(code: string | null | undefined): boolean {
  return code !== null && code !== undefined && UNAVAILABLE_CODES.has(code);
}

export function jobErrorMessage(code: string | null | undefined): string {
  if (!code) return JOB_ERROR_MESSAGES.creator_analogs_job_failed;
  return JOB_ERROR_MESSAGES[code] ?? JOB_ERROR_MESSAGES.creator_analogs_job_failed;
}

export const STALE_MESSAGE = "This changed in another tab. Reloaded.";

const ACTION_ERROR_MESSAGES: Record<string, string> = {
  creator_analogs_stale: STALE_MESSAGE,
  creator_analogs_job_running:
    "Another job is running for this run. Wait for it to finish.",
  creator_analogs_limit_reached: "The limit for this job has been reached.",
  creator_discovery_limit_reached:
    "The search limit for this run has been reached.",
  creator_analogs_queue_unavailable:
    "The job queue is unavailable right now. Try again shortly.",
  creator_role_invalid:
    "The creator name and category are required to confirm a role.",
  source_creator_role_not_confirmed:
    "Confirm the source creator and role first.",
  source_creator_not_present:
    "This campaign was marked as having no creator.",
  creator_candidates_stale:
    "The candidates changed since you selected them. Review and try again.",
  creator_candidate_not_contactable:
    "One of the selected candidates has no verified business email.",
  creator_candidate_not_found: "That candidate no longer exists.",
  creator_outreach_draft_not_found: "That draft no longer exists.",
  creator_outreach_draft_stale:
    "The candidate or role changed, so this draft cannot be approved. Review it first.",
  workflow_run_not_found: "This run is no longer available to your organization.",
};

/** Human message for a failed analogs request, with a caller fallback. */
export function describeActionError(error: unknown, fallback: string): string {
  const code = apiErrorCode(error);
  if (code && ACTION_ERROR_MESSAGES[code]) return ACTION_ERROR_MESSAGES[code];
  return fallback;
}

export type CategoryGroup = {
  category: CreatorCategory;
  candidates: CreatorCandidate[];
};

/** All three categories in fixed order, empty ones included. */
export function groupByCategory(
  candidates: CreatorCandidate[],
): CategoryGroup[] {
  return CATEGORY_ORDER.map((category) => ({
    category,
    candidates: candidates.filter((item) => item.category === category),
  }));
}

export function evidenceById(
  evidence: EvidenceItem[] | undefined,
): Map<string, EvidenceItem> {
  return new Map((evidence ?? []).map((item) => [item.evidence_id, item]));
}

export function hostnameOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function isHttpUrl(url: string | null | undefined): url is string {
  if (!url) return false;
  try {
    const protocol = new URL(url).protocol;
    return protocol === "https:" || protocol === "http:";
  } catch {
    return false;
  }
}
