// import { Suspense } from "react";
// import { CreatorsView } from "@/components/creators/creators-view";
// import { SettingsSkeleton } from "@/components/settings/settings-ui";
import { redirect } from "next/navigation";

export default function CreatorsPage() {
  redirect("/dashboard");
  // CreatorsView reads the organization from the query string.
  // return (
  //   <Suspense fallback={<SettingsSkeleton rows={2} />}>
  //     <CreatorsView />
  //   </Suspense>
  // );
}
