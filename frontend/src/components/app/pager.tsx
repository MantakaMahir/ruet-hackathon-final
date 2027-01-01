"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";

const kept = new Map<string, number>(); // the page of each list, so that a list opens where the officer left it

/** The page number of the list `name`. Give the component `name` as its key when the name can change. */
export function usePage(name: string) {
  const [page, setPage] = useState(() => kept.get(name) ?? 1);
  return [page, (next: number) => { kept.set(name, next); setPage(next); }] as const;
}

/** One page of `rows`. A list that got shorter shows its last page. */
export function pageOf<T>(rows: T[], page: number, size: number) {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const now = Math.min(Math.max(1, page), pages);
  return { rows: rows.slice((now - 1) * size, now * size), now, pages };
}

/** Under a list that has more than one page. A new page starts at its top, the element with the id `top`. */
export function Pager({ what, top, now, pages, onPage }: { what: string; top: string; now: number; pages: number; onPage: (page: number) => void }) {
  if (pages === 1) return null;
  const go = (page: number) => {
    onPage(page);
    const start = document.getElementById(top);
    start?.scrollIntoView();
    start?.focus({ preventScroll: true });
  };
  return (
    <nav aria-label={`Pages of ${what}`} className="mt-4 flex flex-wrap items-center gap-2.5">
      <Button variant="outline" size="sm" disabled={now === 1} onClick={() => go(now - 1)}>Previous</Button>
      <NativeSelect aria-label="Page" className="w-40" value={now} onChange={(event) => go(Number(event.target.value))}>
        {Array.from({ length: pages }, (_, n) => <NativeSelectOption key={n} value={n + 1}>Page {n + 1} of {pages}</NativeSelectOption>)}
      </NativeSelect>
      <Button variant="outline" size="sm" disabled={now === pages} onClick={() => go(now + 1)}>Next</Button>
    </nav>
  );
}
