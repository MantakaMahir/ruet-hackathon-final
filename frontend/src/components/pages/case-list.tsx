"use client";

import { CaseLink } from "@/components/app/case-link";
import { LoadProblem, Offline, PageHead, PageSkeleton, Panel } from "@/components/app/parts";
import { useApi } from "@/lib/api";
import type { CaseRow } from "@/lib/types";

export function CaseList() {
  const { data: cases, problem, offline } = useApi<CaseRow[]>("/api/cases", { live: true });
  if (problem) return <LoadProblem problem={problem} />;
  if (!cases) return <PageSkeleton />;
  return (
    <>
      <Offline show={offline} />
      <PageHead title="Cases" />
      <Panel>{cases.map((row) => <p key={row.run_key + row.case_id}><CaseLink className="link" runKey={row.run_key} caseId={row.case_id}>{row.run_id}, {row.case_id}</CaseLink></p>)}</Panel>
    </>
  );
}
