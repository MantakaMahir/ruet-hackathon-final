import { Skeleton } from "@/components/ui/skeleton";

/** Grey tables in the shape of the admin page. */
export function AdminSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="grid gap-9">
      <div className="grid gap-x-8 gap-y-9 lg:grid-cols-[1.25fr_1fr]">
        <Table rows={5} />
        <Table rows={5} />
      </div>
      <Table rows={4} />
    </div>
  );
}

function Table({ rows }: { rows: number }) {
  return (
    <div>
      <Skeleton className="mb-3 h-7 w-32" />
      <div className="rounded-xl border bg-card">
        {Array.from({ length: rows }, (_, row) => (
          <div key={row} className="flex h-15 items-center justify-between gap-6 border-t px-4 first:border-t-0">
            <Skeleton className="h-5 w-1/3" />
            <Skeleton className="h-5 w-1/4" />
          </div>
        ))}
      </div>
    </div>
  );
}
