import { Suspense } from "react";
import { CreatorsView } from "@/components/creators/creators-view";
import { SettingsSkeleton } from "@/components/settings/settings-ui";

export default function CreatorsPage() {
  // CreatorsView reads the organization from the query string.
  return (
    <Suspense fallback={<SettingsSkeleton rows={2} />}>
      <CreatorsView />
    </Suspense>
  );
}
