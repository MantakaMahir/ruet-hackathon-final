import { Skeleton } from "@/components/ui/skeleton";

/** Three grey rows in the shape of the list. */
export function CaseListSkeleton() {
  return (
    <div role="status" aria-label="Loading">
      <Skeleton className="mb-4 h-7 w-28" />
      <div className="overflow-hidden rounded-xl border bg-card">
        {[0, 1, 2].map((row) => (
          <div key={row} className="grid grid-cols-2 gap-x-6 gap-y-3 border-t px-4 py-5 first:border-t-0 sm:px-5 lg:grid-cols-[5.25rem_1fr_1.25fr_7.5rem_8.5rem_4.5rem]">
            <Skeleton className="h-6 w-16" />
            <Skeleton className="h-6 w-28 max-lg:justify-self-end" />
            <Skeleton className="h-6 w-full max-w-64" />
            <Skeleton className="h-6 w-full" />
            <Skeleton className="h-6 w-full" />
            <Skeleton className="h-6 w-12 lg:justify-self-end" />
          </div>
        ))}
      </div>
    </div>
  );
}
