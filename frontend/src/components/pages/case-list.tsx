"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { Empty, LoadProblem, Offline, PageHead } from "@/components/app/parts";
import { useViewer } from "@/components/app/session";
import { CaseListHead, CaseListRow } from "@/components/case-list/case-row";
import { type Filter, FilterTag, MATCHES } from "@/components/case-list/filters";
import { CaseListSkeleton } from "@/components/case-list/skeleton";
import { Button } from "@/components/ui/button";
import { useApi } from "@/lib/api";
import type { CaseRow } from "@/lib/types";

export function CaseList() {
  const viewer = useViewer();
  const { data: cases, problem, offline } = useApi<CaseRow[]>("/api/cases", { live: true });
  const [filter, setFilter] = useState<Filter | null>(null);

  if (problem) return <LoadProblem problem={problem} />;
  const lead = `${viewer.admin ? "All banks." : `Only cases that involve ${viewer.bank}.`} Urgent ones come first. This page updates by itself.`;
  if (!cases) return <><PageHead title="Cases" lead={lead} /><CaseListSkeleton /></>;

  const count = (which: Filter) => cases.filter(MATCHES[which]).length;
  const open = count("open"), urgent = count("urgent"), unsure = count("unsure"), closedUnsure = count("closed-unsure");
  const shown = filter ? cases.filter(MATCHES[filter]) : cases;
  const tag = (which: Filter, look: "quiet" | "urgent" | "unsure" | "later", text: string) => (
    <FilterTag look={look} pressed={filter === which} onPress={() => setFilter(filter === which ? null : which)}>{text}</FilterTag>
  );
  const groups = [
    { title: "Open", rows: shown.filter((row) => !row.outcome) },
    { title: "Closed", rows: shown.filter((row) => row.outcome) },
  ].filter((group) => group.rows.length);

  return (
    <>
      <Offline show={offline} />
      <PageHead title="Cases" lead={lead}>
        {cases.length > 0 && (
          <div role="group" aria-label="Show only some open cases" className="flex flex-wrap gap-2.5">
            {open || filter === "open" ? tag("open", "quiet", `${open} open now`)
              : <p className="flex h-10 items-center rounded-md bg-muted px-3.5 font-semibold">0 open now</p>}
            {(urgent > 0 || filter === "urgent") && tag("urgent", "urgent", `${urgent} urgent`)}
            {(unsure > 0 || filter === "unsure") && tag("unsure", "unsure", `${unsure} unsure`)}
          </div>
        )}
      </PageHead>

      <div role="status">
        {filter && (
          <p className="-mt-2 mb-6 flex animate-open flex-wrap items-center gap-x-4 gap-y-2">
            {shown.length ? `You see ${shown.length} of ${cases.length} cases.` : "No case matches this now."}
            <Button variant="outline" size="sm" onClick={() => setFilter(null)}>Show all cases</Button>
          </p>
        )}
      </div>

      {cases.length === 0 && (
        <Empty title="No cases yet">A case appears here when a customer reports stolen money that touches {viewer.bank ?? "any bank"}. This page updates by itself.</Empty>
      )}

      <div className="grid gap-9">
        {groups.map(({ title, rows }) => (
          <section key={title} aria-labelledby={`${title}-title`}>
            <div className="mb-3 flex min-h-10 flex-wrap items-center justify-between gap-3">
              <h2 id={`${title}-title`}>{title} <span className="font-normal text-muted-foreground">{rows.length}</span></h2>
              {title === "Closed" && closedUnsure > 0 && tag("closed-unsure", "later", `${closedUnsure} unsure`)}
            </div>
            <div className="overflow-hidden rounded-xl border bg-card">
              <CaseListHead />
              <ul>
                <AnimatePresence initial={false}>
                  {rows.map((row) => (
                    <motion.li key={`${row.run_key}/${row.case_id}`} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                      exit={{ opacity: 0, transition: { duration: 0.15 } }} className="border-t first:max-lg:border-t-0">
                      <CaseListRow row={row} />
                    </motion.li>
                  ))}
                </AnimatePresence>
              </ul>
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
