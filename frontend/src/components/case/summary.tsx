"use client";

import { AnimatePresence, motion } from "motion/react";
import { Attention, FrozenBar, OutcomeTag, Panel, SampleTag } from "@/components/app/parts";
import { useViewer } from "@/components/app/session";
import { Alert } from "@/components/ui/alert";
import { frozenShare, taka, usd } from "@/lib/show";
import type { Case } from "@/lib/types";
import { cn } from "@/lib/utils";
import { MovingTaka } from "./bits";

/** What the officer has to do, because we do the rest. */
function whatToDo(found: Case, bank: string | null) {
  if (found.only_reported) return found.unsure ? "Read what we are unsure about. Nothing is frozen." : "Nothing. We found no theft, so nothing is frozen.";
  if (found.outcome === "RELEASE_REFUSED") return "Check the owner's papers, because we cannot. The bank's records alone do not prove where this money came from.";
  if (found.run_over && !found.outcome) return "Nothing. This run is over.";
  if (found.frozen_amount > 0 && found.unsure) return !bank || found.freezes.some((freeze) => freeze.bank === bank)
    ? "Check the account we froze. If its owner is honest, open its Freeze step and tell us that the decision is wrong."
    : "Nothing. The bank that holds the money checks the frozen account.";
  return found.outcome ? "Nothing. This case is finished." : "Nothing yet. We are still following the money.";
}

/** "49,615 Tk at NEON, 35,000 Tk at DOEL": the freezes that this bank may see and that still hold money. */
function whereFrozen(found: Case) {
  const held = new Map<string, number>();
  for (const freeze of found.freezes)
    if (["Active", "Starting", "Under review"].includes(freeze.status)) held.set(freeze.bank, (held.get(freeze.bank) ?? 0) + freeze.amount);
  return [...held].map(([bank, amount]) => `${taka(amount)} at ${bank}`).join(", ");
}

export const isForRelease = (found: Case) => found.outcome === "RELEASED" || found.outcome === "RELEASE_REFUSED";

/** What matters first: what came of it, how much is saved, and how much is still at risk. */
export function Summary({ found, onLatest }: { found: Case; onLatest: () => void }) {
  const title = found.outcome_text ?? (found.run_over ? "Not closed before the run ended" : "Open: we are still working on it");
  const first = found.hops[0];
  const told = found.steps.flatMap((step) => step.unsure_about || []);
  const allTold = told.join("");
  const doubts = [...new Set([...told, ...found.doubts.filter((doubt) => !allTold.includes(doubt))])].filter((doubt) => doubt !== found.unsure_reason);
  const latest = found.outcome ? undefined : found.steps.at(-1);
  return (
    <section aria-label="Summary">
      <Panel className="grid gap-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="min-w-0">
            <p className="text-[0.9375rem] text-muted-foreground">
              {found.run_id && `Run ${found.run_id}, `}case {found.case_id}, {found.victim_bank ?? "bank not known"} customer, opened {found.opened_at ?? "time not known"}
            </p>
            <h1 className="mt-1">
              <AnimatePresence initial={false} mode="wait">
                <motion.span key={title} className="block" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>{title}</motion.span>
              </AnimatePresence>
            </h1>
            {first && first.stolen_amount === found.stolen_amount && (
              <p className="mt-1.5 text-lg text-pretty">
                {first.at && `At ${first.at}, `}{taka(first.stolen_amount)} went from {first.from_bank ?? "a bank we do not know"} to {first.to_bank === "CASH" ? "cash" : first.to_bank ?? "a bank we do not know"}.
              </p>
            )}
          </div>
          <p className="flex flex-wrap gap-1.5 empty:hidden">
            <Attention row={found} />
            {found.outcome && <OutcomeTag row={found} />}
            <SampleTag runKey={found.run_key} />
          </p>
        </div>

        <Figures found={found} />

        {Boolean(found.stolen_amount) && !found.only_reported && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
            <FrozenBar row={found} className="h-3 min-w-48 flex-1" />
            <span className="font-semibold tabular-nums">{frozenShare(found)}% frozen</span>
          </div>
        )}

        <p className="max-w-[85ch] text-pretty"><strong className="font-semibold">What you need to do:</strong> {whatToDo(found, useViewer().bank)}</p>

        {(found.unsure_reason || doubts.length > 0) && (
          <Alert variant="unsure">
            <h2 className="text-[1.0625rem]">What we are unsure about</h2>
            <ul className={cn("grid max-w-[85ch] gap-1", doubts.length + Number(Boolean(found.unsure_reason)) > 1 && "list-disc pl-5")}>
              {found.unsure_reason && <li dir="auto">{found.unsure_reason}</li>}
              {doubts.map((doubt) => <li key={doubt} dir="auto">{doubt}</li>)}
            </ul>
          </Alert>
        )}
        {found.hidden_note && (
          <Alert variant="info"><p className="max-w-[85ch] text-pretty"><strong className="font-semibold">Some details are hidden.</strong> {found.hidden_note}</p></Alert>
        )}

        <div className="flex flex-wrap justify-between gap-x-6 gap-y-1.5 border-t pt-4">
          {latest && (
            <p className="min-w-0 wrap-anywhere">
              <strong className="font-semibold">Latest step{latest.at && `, ${latest.at}`}:</strong>{" "}
              <a className="link" href={`#step-${found.steps.length}`} onClick={onLatest}>{latest.title}</a>{latest.result && `. ${latest.result}`}
            </p>
          )}
          <p className="text-[0.9375rem] text-muted-foreground tabular-nums">AI cost {usd(found.llm_cost_usd)}</p>
        </div>
      </Panel>
    </section>
  );
}

function Figures({ found }: { found: Case }) {
  const stolen = found.stolen_amount;
  const notFrozen = Math.max((stolen ?? 0) - found.frozen_amount, 0);
  const forRelease = isForRelease(found);
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-5 sm:flex sm:flex-wrap sm:gap-x-14">
      {found.only_reported ? (
        <>
          <Figure name="Reported">{stolen ? taka(stolen) : "No amount"}</Figure>
          {found.frozen_amount > 0 && <Figure name="Frozen"><MovingTaka amount={found.frozen_amount} /></Figure>}
        </>
      ) : forRelease ? (
        <>
          <Figure name="The customer asked">Lift a freeze</Figure>
          <Figure name="The freeze">{found.outcome === "RELEASED" ? "Was lifted" : "Stays for now"}</Figure>
        </>
      ) : (
        <>
          <Figure name="Stolen">{stolen ? <MovingTaka amount={stolen} /> : found.outcome ? "None found" : "Not known yet"}</Figure>
          <Figure name="Frozen" note={whereFrozen(found)} className="text-frozen"><MovingTaka amount={found.frozen_amount} /></Figure>
          {Boolean(stolen) && <Figure name="Not frozen" className={cn(notFrozen > 0 && "text-risk")}><MovingTaka amount={notFrozen} /></Figure>}
        </>
      )}
      {!forRelease && (
        <Figure name="How sure" note={found.sureness}>
          {found.confidence === null ? "-" : <>{found.confidence} <small className="text-base font-normal text-muted-foreground">of 100</small></>}
        </Figure>
      )}
    </dl>
  );
}

function Figure({ name, note, className, children }: { name: string; note?: string; className?: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-[0.9375rem] text-muted-foreground">{name}</dt>
      <dd className={cn("text-2xl leading-tight font-semibold tracking-tight tabular-nums sm:text-[2rem] sm:whitespace-nowrap", className)}>{children}</dd>
      {note && <dd className="mt-0.5 text-[0.9375rem] text-muted-foreground">{note}</dd>}
    </div>
  );
}
