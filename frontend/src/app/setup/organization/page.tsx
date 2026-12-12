"use client";

import { useRouter } from "next/navigation";
import { OrganizationForm } from "@/components/setup/organization-form";
import { useSaveOrganization } from "@/hooks/use-organization-setup";
import type { OrganizationCreate } from "@/lib/api/generated/types.gen";

export default function OrganizationSetupPage() {
  const router = useRouter();
  const { saveOrganization, organization, isSaving, isSaved } =
    useSaveOrganization();

  const handleSubmit = async (payload: OrganizationCreate) => {
    const saved = await saveOrganization(payload);
    router.push(`/setup/profile/${saved.id}`);
  };

  return (
    <div className="space-y-4">
      <OrganizationForm
        isSaving={isSaving}
        locked={isSaved}
        submitLabel={isSaved ? "Saved" : "Save organization"}
        onSubmit={handleSubmit}
      />
      {isSaved && organization && (
        <p
          role="status"
          className="text-sm text-success"
        >
          Saved “{organization.name}”. Taking you to the next step…
        </p>
      )}
    </div>
  );
}
