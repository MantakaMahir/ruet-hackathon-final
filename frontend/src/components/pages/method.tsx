"use client";

import { SignedIn } from "@/components/app/gate";
import { LoadProblem, PageHead, PageSkeleton, Panel } from "@/components/app/parts";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/lib/api";
import { signed } from "@/lib/show";
import type { Method } from "@/lib/types";

export function MethodPage() {
  return <SignedIn><HowWeDecide /></SignedIn>;
}

function HowWeDecide() {
  const { data: method, problem } = useApi<Method>("/api/method");
  if (problem) return <LoadProblem problem={problem} />;
  if (!method) return <PageSkeleton />;
  const { bars, sources } = method;
  return (
    <>
      <PageHead title="How we decide"
        lead={`AI reads the message and can misread it. Code checks the bank's records, adds these points and decides. The same facts always give the same points. Only for an unclear account, a second AI gives its view. It can move the result by ${bars.review} points at most, and it can never cause a permanent freeze.`} />

      <Section title="From points to action">
        <Panel className="grid gap-5">
          <p className="max-w-[75ch]">We ask two questions: <strong>was this money stolen?</strong> and <strong>is this account part of it?</strong> The lower score decides.</p>
          <dl className="grid gap-x-12 gap-y-4 sm:flex sm:flex-wrap">
            <Bar name="Permanent freeze" from={bars.freeze} />
            <Bar name="Temporary freeze" from={bars.temporary} />
            <Bar name="Ask and watch" from={bars.ask} />
          </dl>
          <p className="max-w-[75ch]">
            A caller&apos;s report alone is never enough. Without a warning sign in the bank&apos;s own records, the score of an account stops at {bars.no_sign}. Such signs are a new account, many strangers, money sent on, or far more money than usual. A changed SIM alone is no sign. We can still freeze an honest person, for example after one very large first payment. So we mark such a freeze as unsure, for an officer to check.
          </p>
        </Panel>
      </Section>

      <Section title="Was this money stolen?">
        <Rows heads={["Points", "Sign", "Why"]}>
          {method.theft.map(([points, sign, why]) => <SignRow key={sign} points={points} sign={sign} why={why} />)}
        </Rows>
      </Section>

      <Section title="Is this account part of it?">
        <Rows heads={["Points", "Sign", "Why", "Idea from"]}>
          {method.account.map(([points, sign, why, source]) => (
            <SignRow key={sign} points={points} sign={sign} why={why}><Source number={source} sources={sources} /></SignRow>
          ))}
        </Rows>
      </Section>

      <Section title="Research behind the design">
        <Rows heads={["Our choice", "What the research found", "Source"]}>
          {method.design.map(([choice, found, source]) => (
            <TableRow key={choice} className={STACKED}>
              <TableCell className="max-sm:p-0 max-sm:font-semibold sm:w-2/5">{choice}</TableCell>
              <TableCell className="max-sm:p-0">{found}</TableCell>
              <TableCell className="whitespace-nowrap max-sm:p-0"><Source number={source} sources={sources} /></TableCell>
            </TableRow>
          ))}
        </Rows>
      </Section>

      <Section title={`Why ${bars.freeze} and not another number?`}
        lead="A lower bar made one case wrong. With a higher bar, we would not have frozen most of the stolen money. We worked this out from the scores our system recorded on 1 January.">
        <Panel className="overflow-hidden p-0 sm:p-0">
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                {["Bar", "Our 12 sample cases", "Stolen money over the bar, 8 practice thefts"].map((head) => <TableHead key={head} className="py-2 leading-snug whitespace-normal">{head}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {method.tried.map(([bar, right, money]) => (
                <TableRow key={bar}>
                  <TableCell className="font-semibold whitespace-nowrap tabular-nums max-sm:pr-0">{bar}</TableCell><TableCell className="whitespace-nowrap tabular-nums max-sm:pr-0">{right}</TableCell><TableCell className="whitespace-nowrap tabular-nums">{money}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Panel>
      </Section>

      <Section title="What we do not claim">
        <Alert variant="unsure">
          <AlertDescription className="max-w-[75ch]">Research gave us the ideas, not the exact points. The points are our own, and we tested them only on sample and practice cases. We used no real customer data.</AlertDescription>
        </Alert>
      </Section>

      <Section title="Sources">
        <ol className="grid gap-2">
          {Object.entries(sources).map(([number, [name, link]]) => (
            <li key={number}>Research {number}: <a className="link wrap-anywhere" href={link} rel="noreferrer">{name}</a></li>
          ))}
        </ol>
      </Section>
    </>
  );
}

/** On a phone, the cells of a row stand under each other. */
const STACKED = "max-sm:grid max-sm:gap-1 max-sm:px-4 max-sm:py-3";

function Section({ title, lead, children }: { title: string; lead?: string; children: React.ReactNode }) {
  return (
    <section className="mt-9">
      <h2 className={lead ? undefined : "mb-3"}>{title}</h2>
      {lead && <p className="mt-1 mb-3 max-w-[70ch] text-pretty text-muted-foreground">{lead}</p>}
      {children}
    </section>
  );
}

function Bar({ name, from }: { name: string; from: number }) {
  return (
    <div className="max-sm:flex max-sm:items-baseline max-sm:justify-between">
      <dt className="text-[0.9375rem] text-muted-foreground">{name}</dt>
      <dd className="text-[1.75rem] leading-tight font-semibold tabular-nums">{from}+</dd>
    </div>
  );
}

function Rows({ heads, children }: { heads: string[]; children: React.ReactNode }) {
  return (
    <Panel className="overflow-hidden p-0 sm:p-0">
      <Table>
        <TableHeader className="max-sm:sr-only">
          <TableRow className="hover:bg-transparent">{heads.map((head) => <TableHead key={head} className={head === "Points" ? "number w-20" : undefined}>{head}</TableHead>)}</TableRow>
        </TableHeader>
        <TableBody>{children}</TableBody>
      </Table>
    </Panel>
  );
}

/** One sign. On a phone the points stand at the left of all its texts. */
function SignRow({ points, sign, why, children }: { points: number; sign: string; why: string; children?: React.ReactNode }) {
  return (
    <TableRow className={`${STACKED} max-sm:grid-cols-[2.75rem_minmax(0,1fr)] max-sm:gap-x-3`}>
      <TableCell className="number font-semibold max-sm:p-0">{signed(points)}</TableCell>
      <TableCell className="max-sm:p-0 max-sm:font-medium sm:w-2/5">{sign}</TableCell>
      <TableCell className="text-muted-foreground max-sm:col-start-2 max-sm:p-0 sm:text-foreground">{why}</TableCell>
      {children && <TableCell className="whitespace-nowrap max-sm:col-start-2 max-sm:p-0">{children}</TableCell>}
    </TableRow>
  );
}

function Source({ number, sources }: { number: number | null; sources: Method["sources"] }) {
  return number && sources[number]
    ? <a className="link" href={sources[number][1]} rel="noreferrer">Research {number}</a>
    : <span className="text-muted-foreground">Our choice</span>;
}
