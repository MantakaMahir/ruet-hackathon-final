"use client";

import { CaseLink } from "@/components/app/case-link";
import { LoadProblem, Offline, PageHead, PageSkeleton } from "@/components/app/parts";
import { useApi } from "@/lib/api";
import { caseHref } from "@/lib/show";
import type { Case } from "@/lib/types";

export function CaseView({ runKey, caseId }: { runKey: string; caseId: string }) {
  const { data: found, problem, offline } = useApi<Case>(`/api${caseHref(runKey, caseId)}`, { live: true });
  if (problem) return <LoadProblem problem={problem} />;
  if (!found) return <PageSkeleton />;
  return (
    <>
      <Offline show={offline} />
      <p className="mb-3"><CaseLink list className="link">All cases</CaseLink></p>
      <PageHead title={found.outcome_text ?? "Open: we are still working on it"} />
    </>
  );
}
