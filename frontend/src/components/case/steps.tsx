"use client";

import Link from "next/link";
import { useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { pageOf, Pager } from "@/components/app/pager";
import { Panel } from "@/components/app/parts";
import { documentHref, signed } from "@/lib/show";
import type { Case, Step } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Empty, Part } from "./bits";
import { Decision, isWritten, Used, type Drafts } from "./correction";

export const STEPS_ON_A_PAGE = 6;

/** What we did, in order. An open case shows its newest steps, until the officer picks a page (`page`) or works in one. A step that arrives while the page is open opens up and stays tinted for two seconds. */
export function Steps({ found, drafts, path, reload, page, setPage }:
  { found: Case; drafts: Drafts; path: string; reload: () => Promise<void>; page: number | null; setPage: (page: number) => void }) {
  const [wasOpen] = useState(!found.outcome);
  const [held, setHeld] = useState<number | null>(null); // where the list stood when the officer began to work in a step
  const at = pageOf(found.steps, page ?? (wasOpen ? Infinity : 1), STEPS_ON_A_PAGE);
  const newest = page === null && wasOpen;
  const before = newest ? held ?? Math.max(0, found.steps.length - STEPS_ON_A_PAGE) : (at.now - 1) * STEPS_ON_A_PAGE;
  const rows = found.steps.slice(before, before + STEPS_ON_A_PAGE);
  // A form stays at the step where the officer opened it, even when a later step now holds the newest decision.
  const decisions = new Map<number, NonNullable<Step["decision"]>>();
  for (const step of found.steps) {
    if (!step.decision) continue;
    const draft = drafts.of(step.decision.account_id);
    const stays = !step.decision.correction && isWritten(draft) && found.steps.some((other) => other.id === draft!.stepId);
    decisions.set(stays ? draft!.stepId : step.id, step.decision);
  }
  return (
    <Part id="steps-title" title={<>What we did, step by step {found.steps.length > 0 && <span className="font-normal text-muted-foreground tabular-nums">{found.steps.length}</span>}</>}>
      {found.steps.length ? (
        <>
          <Panel className="sm:px-6" onFocusCapture={() => { if (newest) setHeld(before); }}>
            <ol start={before + 1}>
              <AnimatePresence key={newest ? "newest" : at.now} initial={false}>
                {rows.map((step, index) => (
                  <StepItem key={step.id} step={step} number={before + index + 1} last={index === rows.length - 1}>
                    {step.used && <Used used={step.used} />}
                    {decisions.has(step.id) && <Decision step={step} decision={decisions.get(step.id)!} drafts={drafts} path={path} reload={reload} />}
                  </StepItem>
                ))}
              </AnimatePresence>
            </ol>
          </Panel>
          <Pager what="steps" top="steps-title" now={at.now} pages={at.pages} onPage={setPage} />
        </>
      ) : <Empty>{found.outcome ? "No steps were recorded." : "No steps yet. The first one appears in a few seconds."}</Empty>}
    </Part>
  );
}

function StepItem({ step, number, last, children }: { step: Step; number: number; last: boolean; children: React.ReactNode }) {
  const answer = step.title.startsWith("Caller's answer");  // "I will look for it" is an answer, not a failure
  const failed = step.ok === false && !answer;
  const still = useReducedMotion();
  return (
    <motion.li id={`step-${number}`} initial={still ? false : { height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }}
      className="group/step relative isolate grid scroll-mt-4 grid-cols-[2.75rem_0.75rem_minmax(0,1fr)] gap-x-3 sm:gap-x-4">
      <motion.span aria-hidden="true" className={cn("absolute -inset-x-3 -top-2 -z-10 rounded-lg bg-frozen-soft", last ? "-bottom-2" : "bottom-3")}
        initial={{ opacity: 1 }} animate={{ opacity: 0 }} transition={{ delay: 2, duration: 0.4 }} />
      <p className="font-medium text-muted-foreground tabular-nums">{step.at ?? "--:--"}</p>
      <span aria-hidden="true" className="relative">
        <span className={cn("absolute top-[0.45rem] left-0 size-3 border-2 transition-colors",
          failed ? "rounded-[3px] border-risk bg-risk" : step.ok ? "rounded-full border-primary bg-primary" : "rounded-full border-primary bg-card")} />
        {!last && <span className="absolute top-6 -bottom-1 left-[5px] w-0.5 bg-border" />}
      </span>
      <div className={cn("grid min-w-0 gap-1", !last && "pb-6")}>
        <h3 className="wrap-anywhere decoration-2 underline-offset-4 group-target/step:underline">{step.title}</h3>
        {step.result && !/^MSG-[\d*]+$/.test(step.result) && (
          <p className="wrap-anywhere"><strong className={cn("font-semibold", failed && "text-risk")}>{failed ? "Refused or failed" : answer ? "Answer" : step.ok ? "Result" : "Waiting"}:</strong> {step.result}</p>
        )}
        {step.reason && <p dir="auto" className="max-w-[75ch] text-pretty wrap-anywhere text-muted-foreground">{step.reason}</p>}
        {step.unsure_about && <p dir="auto" className="max-w-[75ch] text-pretty wrap-anywhere text-unsure"><strong className="font-semibold">Unsure about:</strong> {step.unsure_about}</p>}
        {(step.document_id || step.evidence.length > 0 || step.confidence !== null) && (
          <dl className="mt-1 flex flex-wrap gap-x-6 gap-y-1 rounded-md bg-background px-3 py-1.5 text-[0.9375rem]">
            {step.document_id && <Fact name="Bank rule"><Link prefetch={false} className="link" href={documentHref(step.document_id)}>{step.document_id}</Link></Fact>}
            {step.evidence.length > 0 && <Fact name="Evidence">{step.evidence.join(", ")}</Fact>}
            {step.confidence !== null && <Fact name="How sure">{step.confidence} of 100</Fact>}
          </dl>
        )}
        {step.points.length > 0 && (
          <details id={`points-${number}`} className="mt-2 text-[0.9375rem]">
            <summary>Why this score</summary>
            <table className="mt-2 mb-1">
              <tbody>
                {step.points.map((point, n) => (
                  <tr key={n} className="align-top">
                    <td className={cn("py-1 pr-3 text-right font-semibold whitespace-nowrap tabular-nums", point.points < 0 && "text-risk")}>{signed(point.points)}</td>
                    <td className="py-1 wrap-anywhere">{point.why}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        )}
        {children}
      </div>
    </motion.li>
  );
}

function Fact({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 gap-1.5">
      <dt className="whitespace-nowrap text-muted-foreground">{name}</dt>
      <dd className="wrap-anywhere tabular-nums">{children}</dd>
    </div>
  );
}
