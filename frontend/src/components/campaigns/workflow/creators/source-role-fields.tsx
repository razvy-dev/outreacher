import { Tag } from "@/components/campaigns/workflow/workflow-ui";
import type {
  FieldProvenance,
  RoleField,
} from "@/components/campaigns/workflow/creators/creator-analogs-utils";
import type { SourceCreatorRolePayload } from "@/lib/api/generated/types.gen";

export const ROLE_FIELDS: { key: RoleField; label: string }[] = [
  { key: "creator_name", label: "Creator" },
  { key: "category", label: "Category" },
  { key: "campaign_role", label: "Role in this campaign" },
  { key: "public_role", label: "Public role" },
  { key: "genre_or_topic", label: "Genre or topic" },
  { key: "audience", label: "Audience" },
  { key: "style", label: "Style" },
];

const PROVENANCE_LABELS: Record<FieldProvenance, string> = {
  materials: "From campaign materials",
  public_source: "From public source",
  user: "Stated by you",
  unknown: "Unknown",
};

export function provenanceOf(
  payload: SourceCreatorRolePayload | null,
  field: RoleField,
): FieldProvenance {
  const stored = payload?.field_provenance?.[field];
  if (stored) return stored;
  const value = payload?.[field];
  return value ? "materials" : "unknown";
}

/** Where a field value came from, as text. Never conveyed by color alone. */
export function ProvenanceChip({
  provenance,
}: {
  provenance: FieldProvenance;
}) {
  return (
    <Tag tone={provenance === "user" ? "info" : "neutral"}>
      {PROVENANCE_LABELS[provenance]}
    </Tag>
  );
}
