import Link from "next/link";

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-semibold">Dashboard</h1>
      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/dashboard/product/add"
          className="ui-button ui-button-primary"
        >
          Add product
        </Link>
      </div>
    </div>
  );
}
