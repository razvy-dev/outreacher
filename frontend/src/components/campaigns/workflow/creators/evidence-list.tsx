import type { ReactNode } from "react";
import { ExternalLink } from "lucide-react";
import {
  hostnameOf,
  isHttpUrl,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import type {
  EvidenceItem,
  RoleEvidence,
} from "@/lib/api/generated/types.gen";

type EvidenceOrigin = "search_summary" | "page_text" | "campaign_material";

/** One quoted piece of evidence, whatever artifact it came from. */
export type EvidenceView = {
  id: string;
  origin: EvidenceOrigin;
  label: string | null;
  url: string | null;
  title: string | null;
  excerpt: string;
};

const ORIGIN_LABELS: Record<EvidenceOrigin, string> = {
  search_summary: "Search summary",
  page_text: "Page text",
  campaign_material: "Campaign material",
};

const ORIGIN_HINTS: Record<EvidenceOrigin, string> = {
  search_summary:
    "This is the search provider's cited summary of the page, not text read from the page itself.",
  page_text: "This text was read from the public page itself.",
  campaign_material: "This quote comes from the campaign materials.",
};

export function viewsFromEvidenceItems(items: EvidenceItem[]): EvidenceView[] {
  return items.map((item) => ({
    id: item.evidence_id,
    origin:
      item.excerpt_origin === "page_text" ? "page_text" : "search_summary",
    label: item.publisher || null,
    url: item.url,
    title: item.title || null,
    excerpt: item.excerpt,
  }));
}

export function viewsFromRoleEvidence(items: RoleEvidence[]): EvidenceView[] {
  return items.map((item) => ({
    id: item.evidence_id,
    origin:
      item.kind === "campaign_material"
        ? "campaign_material"
        : "search_summary",
    label: item.label || null,
    url: item.url ?? null,
    title: item.title ?? null,
    excerpt: item.quote,
  }));
}

function EvidenceRow({ item }: { item: EvidenceView }) {
  return (
    <li className="min-w-0 space-y-1.5">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span title={ORIGIN_HINTS[item.origin]}>
          <Tag tone={item.origin === "page_text" ? "success" : "neutral"}>
            {ORIGIN_LABELS[item.origin]}
          </Tag>
        </span>
        {isHttpUrl(item.url) ? (
          <a
            href={item.url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex min-w-0 items-center gap-1 text-info underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-brand"
          >
            <span className="truncate">
              {hostnameOf(item.url)}
              {item.title ? `: ${item.title}` : ""}
            </span>
            <ExternalLink
              size={12}
              aria-hidden="true"
              className="shrink-0"
            />
          </a>
        ) : (
          <span className="text-ink-secondary">
            {item.label ?? item.title ?? "Source"}
          </span>
        )}
      </div>
      <blockquote className="break-words rounded-lg border border-border-subtle px-3 py-2 text-sm text-ink-secondary">
        {item.excerpt}
      </blockquote>
    </li>
  );
}

export function EvidenceList({ items }: { items: EvidenceView[] }) {
  if (items.length === 0) return null;
  return (
    <ul className="space-y-3">
      {items.map((item) => (
        <EvidenceRow
          key={item.id}
          item={item}
        />
      ))}
    </ul>
  );
}

/** Native disclosure so evidence stays reachable without a new drawer. */
export function EvidenceDisclosure({
  count,
  label = "Evidence",
  children,
}: {
  count: number;
  label?: string;
  children: ReactNode;
}) {
  if (count === 0) return null;
  return (
    <details className="min-w-0">
      <summary className="cursor-pointer text-xs font-medium text-ink-secondary hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
        {label} (<span data-numeric>{count}</span>)
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}
