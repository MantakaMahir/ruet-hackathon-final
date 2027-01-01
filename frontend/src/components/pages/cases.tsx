"use client";

import { usePathname } from "next/navigation";
import { SignedIn } from "@/components/app/gate";
import { CaseList } from "./case-list";
import { CaseView } from "./case-view";

/** /cases is the list, and /cases/{run_key}/{case_id} is one case. */
export function CasesPage() {
  return <SignedIn><ListOrCase /></SignedIn>;
}

function ListOrCase() {
  const [runKey, caseId] = usePathname().split("/").slice(2).map(decodeURIComponent);
  return runKey && caseId ? <CaseView key={`${runKey}/${caseId}`} runKey={runKey} caseId={caseId} /> : <CaseList />;
}
