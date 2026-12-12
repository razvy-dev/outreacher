import { Suspense } from "react";
import { SettingsView } from "@/components/settings/settings-view";
import { SettingsSkeleton } from "@/components/settings/settings-ui";

export default function SettingsPage() {
  // SettingsView reads the tab and organization from the query string.
  return (
    <Suspense fallback={<SettingsSkeleton rows={3} />}>
      <SettingsView />
    </Suspense>
  );
}
