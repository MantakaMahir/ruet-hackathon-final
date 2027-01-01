"use client";

import { CaseLink } from "@/components/app/case-link";
import { Attention, FrozenBar, OutcomeTag, SampleTag } from "@/components/app/parts";
import { Badge } from "@/components/ui/badge";
import { frozenShare, taka, usd } from "@/lib/show";
import type { CaseRow } from "@/lib/types";
import { cn } from "@/lib/utils";

/** The columns of a wide screen. A phone and a tablet stack each case instead. */
const COLUMNS = "lg:grid-cols-[5.25rem_minmax(0,1fr)_minmax(0,1.25fr)_7.5rem_8.5rem_4.5rem] lg:gap-x-6";

/** What stands in the column Frozen when the case itself froze nothing. */
const NO_FREEZE: Record<string, string> = { RELEASED: "Freeze lifted", RELEASE_REFUSED: "Older freeze stays" };

export function CaseListHead() {
  return (
    <p aria-hidden="true" className={cn("hidden px-5 py-2.5 text-[0.9375rem] font-medium text-muted-foreground lg:grid", COLUMNS)}>
      <span>Attention</span><span>Case</span><span>Result</span>
      <span className="number">Stolen</span><span className="number">Frozen</span><span className="number">AI cost</span>
    </p>
  );
}

/** One case: the whole row is the link. Under 1024 px, the state and the money come first and the small print after. */
export function CaseListRow({ row }: { row: CaseRow }) {
  const urgent = row.urgent && !row.outcome;
  const counted = Boolean(row.stolen_amount) && !row.only_reported;
  return (
    <CaseLink runKey={row.run_key} caseId={row.case_id} className={cn(
      "group grid grid-cols-10 items-start gap-x-2 px-4 py-4 -outline-offset-3 transition-colors sm:px-5", COLUMNS,
      urgent ? "bg-risk-soft hover:bg-[#fae2df]" : "hover:bg-accent/60")}>
      {(urgent || row.unsure) ? (
        <span className="order-2 col-span-5 flex flex-wrap justify-end gap-1.5 lg:order-none lg:col-span-1 lg:flex-col lg:justify-start"><Attention row={row} /></span>
      ) : <span className="order-2 col-span-5 lg:order-none lg:col-span-1" />}

      <span className="contents lg:block">
        <span className="order-1 col-span-5 flex flex-wrap items-center gap-x-2 gap-y-1">
          <strong className="text-lg leading-snug font-semibold text-primary underline decoration-primary/40 underline-offset-4 group-hover:decoration-primary group-hover:decoration-2">{row.run_id ? `${row.run_id}, ` : ""}{row.case_id}</strong>
          <SampleTag runKey={row.run_key} />
          {row.linked && <Badge className="border-input/40 bg-muted text-foreground">Linked</Badge>}
        </span>
        <span className="order-7 col-span-7 mt-1.5 max-lg:pr-2 text-[0.9375rem] text-muted-foreground lg:mt-0.5 lg:block">
          {row.victim_bank ?? "Bank not known"} customer, opened {row.opened_at ?? "time not known"}
        </span>
      </span>

      <span className="contents lg:block">
        <span className="order-3 col-span-10 mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1 lg:mt-0 lg:block">
          <OutcomeTag row={row} />
          <span className="text-[0.9375rem] text-muted-foreground lg:mt-1 lg:block">
            {row.outcome_text ?? (row.run_over ? "Not closed before the run ended" : "Still working on it")}
          </span>
        </span>
        {row.unsure_reason && <span className="order-6 col-span-10 mt-2.5 text-[0.9375rem] text-pretty text-unsure lg:mt-1 lg:block">Unsure: {row.unsure_reason}</span>}
      </span>

      <span className="order-4 col-span-4 mt-3 tabular-nums lg:order-none lg:col-span-1 lg:mt-0 lg:text-right">
        {!row.only_reported && <span className="block text-[0.9375rem] text-muted-foreground lg:sr-only">Stolen </span>}
        {row.only_reported
          ? <Quiet>{row.stolen_amount ? `Reported ${taka(row.stolen_amount).replace(" ", "\u00a0")}` : "No amount"}</Quiet>
          : row.stolen_amount ? <Money>{taka(row.stolen_amount)}</Money> : <Quiet>{row.outcome ? "None found" : "Not known yet"}</Quiet>}
      </span>

      <span className="order-5 col-span-6 mt-3 tabular-nums lg:order-none lg:col-span-1 lg:mt-0 lg:text-right">
        <span className="block text-[0.9375rem] text-muted-foreground lg:sr-only">Frozen </span>
        {row.frozen_amount || counted ? <Money>{taka(row.frozen_amount)}</Money> : <Quiet>{NO_FREEZE[row.outcome ?? ""] ?? "Nothing"}</Quiet>}
        {counted && (
          <>
            <FrozenBar row={row} className="mt-1.5 mb-1" />
            <span className="block text-[0.9375rem] text-muted-foreground">{frozenShare(row)}% frozen</span>
          </>
        )}
      </span>

      <span className="order-8 col-span-3 mt-1.5 justify-self-end text-[0.9375rem] whitespace-nowrap text-muted-foreground tabular-nums lg:order-none lg:col-span-1 lg:mt-0.5">
        <span className="lg:sr-only">AI cost </span>{usd(row.llm_cost_usd)}
      </span>
    </CaseLink>
  );
}

const Money = ({ children }: { children: string }) => <strong className="text-lg leading-snug font-semibold whitespace-nowrap">{children}</strong>;
const Quiet = ({ children }: { children: string }) => <span className="text-muted-foreground">{children}</span>;
