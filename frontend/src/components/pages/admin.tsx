"use client";

import { Banks, Officers } from "@/components/admin/people";
import { Activity, CaseCosts, Failures } from "@/components/admin/records";
import { AdminSkeleton } from "@/components/admin/skeleton";
import { SignedIn } from "@/components/app/gate";
import { LoadProblem, Offline, PageHead } from "@/components/app/parts";
import { useApi } from "@/lib/api";
import { usd } from "@/lib/show";
import type { Admin } from "@/lib/types";

export function AdminPage() {
  return <SignedIn><Overview /></SignedIn>;
}

function Overview() {
  const { data, problem, offline, reload } = useApi<Admin>("/api/admin", { live: true });
  if (problem) return <LoadProblem problem={problem} />;
  const lead = "Approve banks, and see what happened and what failed.";
  if (!data) return <><PageHead title="Admin" lead={lead} /><AdminSkeleton /></>;
  const { banks, users, failures, activity } = data;
  return (
    <>
      <Offline show={offline} />
      <PageHead title="Admin" lead={lead}>
        <dl className="flex flex-wrap gap-x-6 gap-y-3 sm:gap-x-9">
          <Figure name="Banks waiting">{banks.filter((bank) => bank.status === "PENDING").length}</Figure>
          <Figure name="Failures shown">{failures.length}</Figure>
          <Figure name="AI cost, total">{usd(data.llm_cost_usd_total)}</Figure>
        </dl>
      </PageHead>

      <div className="grid gap-9">
        <div className="grid items-start gap-x-8 gap-y-9 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <Section id="banks-title" title="Banks"><Banks banks={banks} users={users} reload={reload} /></Section>
          <Section id="officers-title" title="Officers"><Officers banks={banks} users={users} reload={reload} /></Section>
        </div>
        <Section id="failures-title" title="What failed" count={failures.length}><Failures failures={failures} /></Section>
        <div className="grid items-start gap-x-8 gap-y-9 lg:grid-cols-2">
          <Section id="activity-title" title="Activity across all banks"><Activity activity={activity} /></Section>
          <Section id="cost-title" title="AI cost per case"><CaseCosts {...data} /></Section>
        </div>
      </div>
    </>
  );
}

function Figure({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-[0.9375rem] text-muted-foreground">{name}</dt>
      <dd className="text-[1.375rem] leading-snug font-semibold tabular-nums">{children}</dd>
    </div>
  );
}

function Section({ id, title, count, children }: { id: string; title: string; count?: number; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="min-w-0">
      <h2 id={id} className="mb-3">{title}{count ? <> <span className="font-normal text-muted-foreground">{count}</span></> : null}</h2>
      {children}
    </section>
  );
}
