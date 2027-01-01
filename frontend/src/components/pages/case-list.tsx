"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { Empty, LoadProblem, Offline, PageHead } from "@/components/app/parts";
import { pageOf, Pager, usePage } from "@/components/app/pager";
import { useViewer } from "@/components/app/session";
import { CaseListHead, CaseListRow } from "@/components/case-list/case-row";
import { type Filter, FilterTag, isOpen, MATCHES } from "@/components/case-list/filters";
import { matchesSearch } from "@/components/case-list/search";
import { CaseListSkeleton } from "@/components/case-list/skeleton";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApi } from "@/lib/api";
import type { CaseRow } from "@/lib/types";

export function CaseList() {
  const viewer = useViewer();
  const { data: cases, problem, offline } = useApi<CaseRow[]>("/api/cases", { live: true });
  const [filter, setFilter] = useState<Filter | null>(null);
  const [search, setSearch] = useState("");

  if (problem) return <LoadProblem problem={problem} />;
  const lead = `${viewer.admin ? "All banks." : `Only cases that involve ${viewer.bank}.`} Urgent ones come first. This page updates by itself.`;
  if (!cases) return <><PageHead title="Cases" lead={lead} /><CaseListSkeleton /></>;

  const count = (which: Filter) => cases.filter(MATCHES[which]).length;
  const open = count("open"), urgent = count("urgent"), unsure = count("unsure"), closedUnsure = count("closed-unsure");
  const shown = cases.filter((row) => (!filter || MATCHES[filter](row)) && matchesSearch(row, search));
  const showAll = () => { setFilter(null); setSearch(""); };
  const tag = (which: Filter, look: "quiet" | "urgent" | "unsure" | "later", text: string) => (
    <FilterTag look={look} pressed={filter === which} onPress={() => setFilter(filter === which ? null : which)}>{text}</FilterTag>
  );
  const groups = [
    { id: "open", title: "Open", rows: shown.filter(isOpen) },
    { id: "closed", title: "Closed", rows: shown.filter((row) => row.outcome) },
    { id: "not-closed", title: "Not closed before the run ended", rows: shown.filter((row) => !row.outcome && row.run_over) },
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

      {cases.length > 0 && (
        <div role="search" className="mb-7 grid max-w-md gap-1.5">
          <Label htmlFor="search">Search by case, bank, amount or result</Label>
          <Input id="search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} maxLength={100}
            autoComplete="off" placeholder="R-38 K-1" />
        </div>
      )}

      <div role="status">
        {(filter || search.trim()) && (
          <p className="-mt-2 mb-6 flex animate-open flex-wrap items-center gap-x-4 gap-y-2">
            {shown.length ? `You see ${shown.length} of ${cases.length} cases.` : search.trim() ? "No case matches. Every word must match, and a number must be complete." : "No case matches this now."}
            <Button variant="outline" size="sm" onClick={showAll}>Show all cases</Button>
          </p>
        )}
      </div>

      {cases.length === 0 && (
        <Empty title="No cases yet">A case appears here when a customer reports stolen money that touches {viewer.bank ?? "any bank"}. This page updates by itself.</Empty>
      )}

      <div className="grid gap-9">
        {groups.map(({ id, title, rows }) => (
          <section key={id} aria-labelledby={`${id}-title`}>
            <div className="mb-3 flex min-h-10 flex-wrap items-center justify-between gap-3">
              <h2 id={`${id}-title`} tabIndex={-1} className="scroll-mt-4 outline-none">{title} <span className="font-normal text-muted-foreground">{rows.length}</span></h2>
              {id === "closed" && closedUnsure > 0 && tag("closed-unsure", "later", `${closedUnsure} unsure`)}
            </div>
            <PagedCases key={`${filter}/${search}`} name={`${id}/${filter}/${search}`} top={`${id}-title`} what={`${title.toLowerCase()} cases`} all={rows} />
          </section>
        ))}
      </div>
    </>
  );
}

function PagedCases({ name, top, what, all }: { name: string; top: string; what: string; all: CaseRow[] }) {
  const [page, setPage] = usePage(name);
  const { rows, ...at } = pageOf(all, page, 10);
  return (
    <>
      <div className="overflow-hidden rounded-xl border bg-card">
        <CaseListHead />
        <ul>
          <AnimatePresence key={at.now} initial={false}>
            {rows.map((row) => (
              <motion.li key={`${row.run_key}/${row.case_id}`} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                exit={{ opacity: 0, transition: { duration: 0.15 } }} className="border-t first:max-lg:border-t-0">
                <CaseListRow row={row} />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      </div>
      <Pager what={what} top={top} {...at} onPage={setPage} />
    </>
  );
}
