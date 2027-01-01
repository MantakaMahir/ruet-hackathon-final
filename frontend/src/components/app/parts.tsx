"use client";

import { motion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { frozenShare, langOf } from "@/lib/show";
import type { CaseSummary, Outcome, OutcomeCode } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Heading of a page. `children` stands at the right side on wide screens. */
export function PageHead({ title, lead, children }: { title: React.ReactNode; lead?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
      <div>
        <h1>{title}</h1>
        {lead && <p className="mt-1.5 max-w-[70ch] text-pretty text-muted-foreground">{lead}</p>}
      </div>
      {children}
    </div>
  );
}

/** One white surface with a thin line around it. Never put one inside another. */
export function Panel({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("rounded-xl border bg-card p-4 sm:p-5", className)} {...props} />;
}

export function Empty({ title, children }: { title?: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-input/70 px-5 py-4 text-muted-foreground">
      {title && <h2 className="mb-1 text-foreground">{title}</h2>}
      <p>{children}</p>
    </div>
  );
}

/** A whole page that only says what is wrong, and what to do next. */
export function ProblemPanel({ id, title, text, action }: { id?: string; title: string; text: string; action?: { href: string; name: string } }) {
  return (
    <section id={id} tabIndex={-1} className="grid max-w-2xl justify-items-start gap-3 rounded-xl border bg-card p-6 outline-none sm:p-8" aria-live="polite">
      <h1>{title}</h1>
      <p className="text-muted-foreground">{text}</p>
      {action && <Button asChild className="mt-2"><a href={action.href}>{action.name}</a></Button>}
    </section>
  );
}

/** For useApi(): the answer is an error and there is no older data to show. */
export function LoadProblem({ problem }: { problem: { status: number; title: string; text: string } }) {
  return <ProblemPanel title={problem.title} text={problem.text} action={problem.status === 404 ? { href: "/", name: "Go to the start page" } : undefined} />;
}

export function PageSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="grid gap-4">
      <Skeleton className="h-9 w-56" />
      <Skeleton className="mb-4 h-5 w-full max-w-md" />
      <Skeleton className="h-28 rounded-xl" />
      <Skeleton className="h-28 rounded-xl" />
      <Skeleton className="h-28 rounded-xl" />
    </div>
  );
}

/** The refresh failed, and the page still shows the last good answer. */
export function Offline({ show }: { show: boolean }) {
  return (
    <div role="status" className="sticky top-0 z-10">
      {show && (
        <p className="mb-5 animate-open rounded-lg bg-risk px-4 py-2 font-medium text-white">
          No connection to the server. You see the last page we got. Trying again every 4 seconds.
        </p>
      )}
    </div>
  );
}

// --- Labels. They say it in words, and colour only helps. ---

export function Attention({ row }: { row: Pick<CaseSummary, "urgent" | "unsure" | "outcome"> }) {
  return (
    <>
      {row.urgent && !row.outcome && <Badge className="bg-risk text-white">Urgent</Badge>}
      {row.unsure && <Badge className="border-[#d9a520] bg-unsure-strong text-[#402900]">Unsure</Badge>}
    </>
  );
}

export function SampleTag({ runKey }: { runKey: string }) {
  return runKey === "SAMPLE" ? <Badge className="border-dashed border-input bg-card text-xs text-muted-foreground">SAMPLE DATA</Badge> : null;
}

const OUTCOME_COLOURS: Partial<Record<OutcomeCode, string>> = {
  RECOVERED: "border-good/30 bg-good-soft text-good",
  PARTIAL: "border-unsure/30 bg-unsure-soft text-unsure",
  LOST: "border-risk/30 bg-risk-soft text-risk",
};

/** The result of a case. It moves only when the result changes while you look. */
export function OutcomeTag({ row }: { row: Outcome }) {
  return (
    <motion.span key={row.outcome ?? "OPEN"} initial={false} className="inline-flex">
      <Badge className={row.outcome ? OUTCOME_COLOURS[row.outcome] ?? "border-input/40 bg-muted text-foreground" : "border-primary/30 bg-accent text-primary"}>
        {row.outcome_word ?? "Open"}
      </Badge>
    </motion.span>
  );
}

/** How much of the stolen money is frozen: blue is frozen, red is still at risk. */
export function FrozenBar({ row, className }: { row: Pick<CaseSummary, "stolen_amount" | "frozen_amount">; className?: string }) {
  const share = frozenShare(row);
  return (
    <span role="progressbar" aria-label="Share of the stolen money that is frozen" aria-valuemin={0} aria-valuemax={100} aria-valuenow={share}
      className={cn("block h-2 overflow-hidden rounded-full bg-risk-track", className)}>
      <motion.span className="block h-full origin-left rounded-full bg-frozen" initial={{ scaleX: 0 }} animate={{ scaleX: share / 100 }} transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }} />
    </span>
  );
}

/** What a customer, an officer or the AI wrote. */
export function Said({ children, quote = false, className }: { children: string; quote?: boolean; className?: string }) {
  const Tag = quote ? "blockquote" : "p";
  return <Tag dir="auto" lang={langOf(children)} className={cn("prose-text", className)}>{children}</Tag>;
}

export function FieldError({ id, children }: { id: string; children?: string }) {
  return children ? <p id={id} className="mt-1.5 animate-open text-[0.9375rem] font-medium text-risk">{children}</p> : null;
}

/** Why a button or a form did not work, when it is not about one field. */
export function SendProblem({ problem }: { problem: { title: string; text: string; errors?: unknown } | null }) {
  return <div role="alert" className="empty:absolute">{problem && !problem.errors && <p className="animate-open text-[0.9375rem] font-medium text-risk">{problem.title}. {problem.text}</p>}</div>;
}
