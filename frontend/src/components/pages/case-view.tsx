"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { flushSync } from "react-dom";
import { ChevronLeftIcon } from "lucide-react";
import { CaseLink } from "@/components/app/case-link";
import { LoadProblem, Offline } from "@/components/app/parts";
import type { Draft, Drafts } from "@/components/case/correction";
import { MoneyMap } from "@/components/case/money-map";
import { Customer, Freezes, Linked, Path } from "@/components/case/side";
import { Steps, STEPS_ON_A_PAGE } from "@/components/case/steps";
import { Summary } from "@/components/case/summary";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/lib/api";
import { caseHref } from "@/lib/show";
import type { Case } from "@/lib/types";

export function CaseView({ runKey, caseId }: { runKey: string; caseId: string }) {
  const path = `/api${caseHref(runKey, caseId)}`;
  const { data: found, problem, offline, reload } = useApi<Case>(path, { live: true });
  const [written, setWritten] = useState<Record<string, Draft | undefined>>({});
  const change = useCallback((account: string, draft: Draft | undefined) => setWritten((now) => ({ ...now, [account]: draft })), []);
  const drafts = useMemo<Drafts>(() => ({ of: (account) => written[account], change }), [written, change]);

  const pageWith = (step: number) => Math.ceil(step / STEPS_ON_A_PAGE);
  const [stepPage, setStepPage] = useState(() => pageWith(Number(/^#step-(\d+)$/.exec(location.hash)?.[1])) || null);

  const title = problem?.title ?? `Case ${caseId}`;
  useEffect(() => {
    document.title = `${title} | Golden Hour`;
    return () => { document.title = "Cases | Golden Hour"; };
  }, [title]);

  // The browser looked for the #part of the address before the data came, so look again.
  const ready = Boolean(found);
  useEffect(() => {
    if (ready && location.hash) document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();
  }, [ready]);

  if (problem) return <LoadProblem problem={problem} />;
  if (!found) return <CaseSkeleton />;
  return (
    <>
      <Offline show={offline} />
      <Button asChild variant="outline" size="sm" className="mb-3"><CaseLink list><ChevronLeftIcon aria-hidden />All cases</CaseLink></Button>
      {/* The step must be on the page before the browser follows the link to it. */}
      <Summary found={found} onLatest={() => flushSync(() => setStepPage(pageWith(found.steps.length)))} />
      <JumpLinks found={found} />
      <div className="mt-8 grid grid-cols-1 gap-9">
        {found.money_map && <MoneyMap map={found.money_map} onPath={found.on_path} />}
        <div className="grid grid-cols-1 items-start gap-9 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-8">
          <Steps found={found} drafts={drafts} path={path} reload={reload} page={stepPage} setPage={setStepPage} />
          <div className="grid min-w-0 grid-cols-1 gap-9">
            <Path found={found} />
            <Freezes found={found} />
            <Linked found={found} />
            {!found.on_path && <Customer found={found} />}
          </div>
        </div>
      </div>
    </>
  );
}

function JumpLinks({ found }: { found: Case }) {
  const linked = new Set(found.linked_cases.map((other) => other.case_id)).size;
  const links = [
    found.money_map ? ["#map-title", "Money map"] : ["#path-title", "Where the money went"], ["#steps-title", "Steps"], ["#freezes-title", "Freezes"],
    linked > 0 && ["#linked-title", `Linked cases (${linked})`], !found.on_path && ["#messages-title", "Customer"],
  ].filter((link) => link !== false);
  return (
    <nav aria-label="On this page" className="-mx-4 mt-4 flex gap-2 overflow-x-auto px-4 py-1 sm:-mx-6 sm:px-6">
      {links.map(([href, name]) => (
        <a key={href} href={href} className="inline-flex h-10 items-center rounded-lg border bg-card px-3 text-[0.9375rem] font-medium whitespace-nowrap text-primary transition-colors hover:border-primary">{name}</a>
      ))}
    </nav>
  );
}

function CaseSkeleton() {
  return (
    <div role="status" aria-label="Loading">
      <Skeleton className="mb-3 h-10 w-28" />
      <div className="grid gap-5 rounded-xl border bg-card p-4 sm:p-7">
        <Skeleton className="h-4 w-full max-w-80" />
        <Skeleton className="h-8 w-full max-w-md" />
        <div className="grid grid-cols-2 gap-5 sm:flex sm:gap-14">{[0, 1, 2, 3].map((n) => <Skeleton key={n} className="h-14 sm:w-32" />)}</div>
        <Skeleton className="h-3 rounded-full" />
      </div>
      <div className="mt-4 flex gap-2">{[0, 1, 2].map((n) => <Skeleton key={n} className="h-10 w-24" />)}</div>
      <Skeleton className="mt-9 h-48 rounded-xl" />
      <div className="mt-9 grid gap-9 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-8">
        <Skeleton className="h-96 rounded-xl" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    </div>
  );
}
