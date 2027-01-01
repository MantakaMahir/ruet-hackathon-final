"use client";

import { AnimatePresence, motion } from "motion/react";
import { CaseLink } from "@/components/app/case-link";
import { Empty, OutcomeTag, SampleTag } from "@/components/app/parts";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { usd } from "@/lib/show";
import type { Admin } from "@/lib/types";

/** The first ones, and the rest under a line that opens. */
function FirstAndRest<T>({ id, all, first, what, children }:
  { id: string; all: T[]; first: number; what: string; children: (part: T[]) => React.ReactNode }) {
  return (
    <>
      {children(all.slice(0, first))}
      {all.length > first && (
        <details id={id} className="mt-3">
          <summary className="py-1.5">Show {all.length - first} {what}</summary>
          <div className="pt-2">{children(all.slice(first))}</div>
        </details>
      )}
    </>
  );
}

export function Failures({ failures }: Pick<Admin, "failures">) {
  if (!failures.length) return <Empty>Nothing has failed.</Empty>;
  return (
    <FirstAndRest id="more-failures" all={failures} first={6} what="older failures">
      {(part) => (
        <div className="overflow-hidden rounded-xl border bg-card">
          <Table>
            <TableHeader className="max-md:sr-only">
              <TableRow><TableHead>Time</TableHead><TableHead>Bank</TableHead><TableHead>Case</TableHead><TableHead>What failed</TableHead><TableHead>What happens next</TableHead></TableRow>
            </TableHeader>
            <TableBody>
              {part.map((failure, n) => (
                <TableRow key={n} className="max-md:flex max-md:flex-wrap max-md:gap-x-3 max-md:gap-y-1 max-md:px-4 max-md:py-3 max-md:[&>td]:p-0">
                  <TableCell className="font-medium whitespace-nowrap text-muted-foreground tabular-nums">{failure.at ?? "--:--"}</TableCell>
                  <TableCell>{failure.bank ?? "-"}</TableCell>
                  <TableCell className="whitespace-nowrap">{failure.case_id ?? "-"}</TableCell>
                  <TableCell className="wrap-anywhere max-md:basis-full md:min-w-64">{failure.what}</TableCell>
                  <TableCell className="text-muted-foreground max-md:basis-full"><span className="md:hidden">Next: </span>{failure.next}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </FirstAndRest>
  );
}

/** A name for each step that stays the same when newer ones arrive. Steps come without an id. */
function withNames(activity: Admin["activity"]) {
  const seen = new Map<string, number>();
  return activity.toReversed().map((step) => {
    const words = [step.at, step.bank, step.case_id, step.title].join("|");
    seen.set(words, (seen.get(words) ?? 0) + 1);
    return { ...step, name: `${words}|${seen.get(words)}` };
  }).toReversed();
}

export function Activity({ activity }: Pick<Admin, "activity">) {
  if (!activity.length) return <Empty>No activity yet.</Empty>;
  return (
    <FirstAndRest id="more-activity" all={withNames(activity)} first={10} what="older steps">
      {(part) => (
        <ul className="overflow-hidden rounded-xl border bg-card px-4 py-1 sm:px-5">
          <AnimatePresence initial={false}>
            {part.map((step) => (
              <motion.li key={step.name} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0 } }}
                className="grid grid-cols-[3rem_minmax(0,1fr)] gap-3 border-t py-2.5 first:border-t-0">
                <span className="font-medium text-muted-foreground tabular-nums">{step.at ?? "--:--"}</span>
                <span className="wrap-anywhere">
                  <strong className="font-semibold">{step.title}</strong>{" "}
                  <span className="text-[0.9375rem] whitespace-nowrap text-muted-foreground">{step.bank ?? "No bank"}, {step.case_id}</span>
                  {step.ok === false && <span className="font-semibold text-risk"> Refused or failed</span>}
                </span>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </FirstAndRest>
  );
}

export function CaseCosts({ cases, llm_calls_without_price: noPrice, llm_cost_without_case: others }:
  Pick<Admin, "cases" | "llm_calls_without_price" | "llm_cost_without_case">) {
  return (
    <>
      {noPrice > 0 && <p className="-mt-1.5 mb-3 text-[0.9375rem] text-pretty text-muted-foreground">{noPrice} AI calls have no known price, so these sums leave them out.</p>}
      {!cases.length && !others.length ? <Empty>No cases yet.</Empty> : (
        <FirstAndRest id="more-costs" all={[...cases, ...others]} first={10} what="more rows">
          {(part) => (
            <div className="overflow-hidden rounded-xl border bg-card">
              <Table>
                <TableHeader><TableRow><TableHead>Case</TableHead><TableHead>Result</TableHead><TableHead className="text-right">AI cost</TableHead></TableRow></TableHeader>
                <TableBody>
                  {part.map((row) => "what" in row ? (
                    <TableRow key={row.what}>
                      <TableCell className="text-muted-foreground">Not tied to a case</TableCell>
                      <TableCell>{row.what}</TableCell>
                      <TableCell className="text-right tabular-nums">{usd(row.usd)}</TableCell>
                    </TableRow>
                  ) : (
                    <TableRow key={`${row.run_key}/${row.case_id}`}>
                      <TableCell>
                        <CaseLink runKey={row.run_key} caseId={row.case_id} className="link inline-block py-1 whitespace-nowrap">{row.run_id ? `${row.run_id}, ` : ""}{row.case_id}</CaseLink>{" "}
                        <SampleTag runKey={row.run_key} />
                      </TableCell>
                      <TableCell><OutcomeTag row={row} /></TableCell>
                      <TableCell className="text-right tabular-nums">{usd(row.llm_cost_usd)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </FirstAndRest>
      )}
    </>
  );
}
