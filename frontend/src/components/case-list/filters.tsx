"use client";

import { cn } from "@/lib/utils";
import type { CaseRow } from "@/lib/types";

/** The first three count open cases, like the numbers at the top of the page. The last one is for a later look at closed cases. */
export type Filter = "open" | "urgent" | "unsure" | "closed-unsure";

/** A case without an outcome in a run that is over stays as it is. Nobody works on it any more. */
export const isOpen = (row: CaseRow) => !row.outcome && !row.run_over;

export const MATCHES: Record<Filter, (row: CaseRow) => boolean> = {
  open: isOpen,
  urgent: (row) => isOpen(row) && row.urgent,
  unsure: (row) => isOpen(row) && row.unsure,
  "closed-unsure": (row) => Boolean(row.outcome) && row.unsure,
};

const LOOKS = {
  quiet: "border-input/50 bg-muted text-foreground hover:border-primary",
  urgent: "border-risk bg-risk text-white hover:bg-[#8a170d]",
  unsure: "border-[#d9a520] bg-unsure-strong text-[#402900] hover:bg-[#ffcc47]",
  later: "border-unsure/35 bg-unsure-soft text-unsure hover:border-unsure",
};

/** A count that is also a switch: press it to see only these cases, and again to see all. */
export function FilterTag({ look, pressed, onPress, children }:
  { look: keyof typeof LOOKS; pressed: boolean; onPress: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={pressed} onClick={onPress}
      className={cn("h-10 cursor-pointer rounded-md border px-3.5 font-semibold whitespace-nowrap tabular-nums transition-[background-color,border-color,box-shadow]",
        LOOKS[look], pressed && "ring-3 ring-primary ring-offset-2 ring-offset-background")}>
      {children}
    </button>
  );
}
