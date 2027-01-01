"use client";

import { CaseLink } from "@/components/app/case-link";
import { Panel, Said } from "@/components/app/parts";
import { useViewer } from "@/components/app/session";
import { taka } from "@/lib/show";
import type { Case, CaseMessage, Hop } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Empty, Hint, MovingTaka, Part } from "./bits";
import { isForRelease } from "./summary";

const ROWS = "py-1 sm:py-1";

/** Where the money went, hop by hop. */
export function Path({ found }: { found: Case }) {
  const { bank } = useViewer();
  return (
    <Part id="path-title" title="Where the money went">
      {found.hops.length ? (
        <>
          <Panel className={ROWS}>
            <ol className="divide-y">{found.hops.map((hop, n) => <HopRow key={n} hop={hop} onlyReported={found.only_reported} />)}</ol>
          </Panel>
          <Hint>Amounts are the {found.only_reported ? "reported" : "stolen"} part of each transfer.{found.on_path && ` You see only transfers that touch ${bank}.`}</Hint>
        </>
      ) : <Empty>No stolen transfer has been traced.</Empty>}
    </Part>
  );
}

function HopRow({ hop, onlyReported }: { hop: Hop; onlyReported: boolean }) {
  const cash = hop.to_bank === "CASH";
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_minmax(6.5rem,1.1fr)_minmax(0,1fr)] items-center gap-x-3 gap-y-0.5 py-3 sm:grid-cols-[3rem_minmax(0,1fr)_minmax(7rem,1.1fr)_minmax(0,1fr)]">
      <p className="font-medium text-muted-foreground tabular-nums max-sm:col-span-3">{hop.at ?? "--:--"}</p>
      <End bank={hop.from_bank ?? "Not known"} account={hop.from ?? "Not known"} />
      <div className="text-center leading-snug tabular-nums">
        <strong className="font-semibold">{taka(hop.stolen_amount)}</strong>
        <span aria-hidden="true" className={cn("my-1 flex items-center", cash && !onlyReported ? "text-risk" : "text-primary")}>
          <span className="h-0.5 flex-1 bg-current" />
          <svg width="9" height="10" className="fill-current"><path d="M0 0l9 5l-9 5z" /></svg>
        </span>
        <span className="sr-only">went to</span>
        {hop.amount !== hop.stolen_amount && <small className="block text-[0.875rem] text-muted-foreground">of {taka(hop.amount)} sent</small>}
      </div>
      <End className={cn("max-sm:text-right", cash && !onlyReported && "text-risk")} bank={cash ? "Cash" : hop.to_bank ?? "Not known"} account={cash ? "Withdrawn" : hop.to ?? "Not known"} />
    </li>
  );
}

function End({ bank, account, className }: { bank: string; account: string; className?: string }) {
  return (
    <p className={cn("leading-snug wrap-anywhere", className)}>
      <strong className="block font-semibold">{bank}</strong>
      <span className="text-[0.9375rem] text-muted-foreground tabular-nums">{account}</span>
    </p>
  );
}

/** A row with an amount at its right side and a quiet line below. */
function AmountRow({ amount, note, children }: { amount: number; note: React.ReactNode; children: React.ReactNode }) {
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 py-3">
      <p className="wrap-anywhere">{children}</p>
      <p className="number font-semibold whitespace-nowrap"><MovingTaka amount={amount} /></p>
      <p className="col-span-2 text-[0.9375rem] wrap-anywhere text-muted-foreground">{note}</p>
    </li>
  );
}

export function Freezes({ found }: { found: Case }) {
  const { admin, bank } = useViewer();
  return (
    <Part id="freezes-title" title="Freezes">
      {found.freezes.length ? (
        <Panel className={ROWS}>
          <ul className="divide-y">
            {found.freezes.map((freeze, n) => (
              <AmountRow key={`${freeze.bank} ${freeze.account} ${n}`} amount={freeze.amount}
                note={<>{freeze.kind}. {freeze.status}.{freeze.expires_at && ` Ends at ${freeze.expires_at} if not confirmed.`}</>}>
                <strong className="font-semibold">{freeze.bank}</strong> <span className="tabular-nums">{freeze.account}</span>
              </AmountRow>
            ))}
          </ul>
        </Panel>
      ) : (
        <Empty>{isForRelease(found)
          ? `This case placed no freeze. It was about an earlier one, which ${found.outcome === "RELEASED" ? "is now lifted" : "stays"}.`
          : found.frozen_amount > 0 && !admin ? `No money is frozen at ${bank} in this case. ${taka(found.frozen_amount)} is frozen at another bank.`
          : "No money is frozen in this case."}</Empty>
      )}
    </Part>
  );
}

export function Linked({ found }: { found: Case }) {
  if (!found.linked_cases.length && !found.hidden_link) return null;
  return (
    <Part id="linked-title" title="Linked cases">
      {found.linked_cases.length ? (
        <>
          <Panel className={ROWS}>
            <ul className="divide-y">
              {found.linked_cases.map((other) => (
                <AmountRow key={`${other.case_id} ${other.account} ${other.bank}`} amount={other.amount}
                  note={<>Reached the same account: {other.bank ?? "bank not known"} <span className="tabular-nums">{other.account}</span></>}>
                  <CaseLink className="link font-semibold" runKey={found.run_key} caseId={other.case_id}>Case {other.case_id}</CaseLink>, {other.victim_bank ?? "bank not known"} customer
                </AmountRow>
              ))}
            </ul>
          </Panel>
          <Hint>Money from these cases reached {isForRelease(found) ? "this customer's account" : "the same account as in this case"}.</Hint>
        </>
      ) : <Empty>Another report names the same account. Only the banks in that case can see its details.</Empty>}
    </Part>
  );
}

/** What the customer wrote, what we said, and the report. Only for the bank of the customer, and the admin. */
export function Customer({ found }: { found: Case }) {
  return (
    <>
      <Part id="messages-title" title="What the customer wrote">
        {found.messages.length
          ? <div className="grid gap-4">{found.messages.map((message, n) => <Message key={n} message={message} />)}</div>
          : <Empty>No message from one of your customers is in this case.</Empty>}
      </Part>
      <Part id="caller-title" title="What we said when the case closed">
        {found.message_to_caller ? <Panel><Said>{found.message_to_caller}</Said></Panel> : <Empty>Written when the case closes.</Empty>}
      </Part>
      <Part id="report-title" title="Report to the bank">
        {found.report_to_bank ? <Panel><Said>{found.report_to_bank}</Said></Panel> : <Empty>Written when the case closes.</Empty>}
      </Part>
    </>
  );
}

function Message({ message }: { message: CaseMessage }) {
  return (
    <Panel className="grid gap-3">
      <p className="font-medium text-muted-foreground tabular-nums">{message.at ?? "--:--"}</p>
      <Said quote>{message.text}</Said>
      {message.files.map((file) => (
        <p key={file.name} className="wrap-anywhere">
          <strong className="font-semibold">File {file.name}:</strong> {file.what_it_says}.{" "}
          {file.matches_records === true ? "Matches our records."
            : file.matches_records === false ? <strong className="font-semibold text-unsure">Does not match our records, so it was not used as evidence.</strong>
            : "Not checked against our records yet."}
        </p>
      ))}
      {message.reply && (
        <div className="border-t pt-3">
          <p className="font-semibold">We replied:</p>
          <Said quote>{message.reply}</Said>
        </div>
      )}
      {message.questions.map((asked, n) => (
        <div key={n} className="border-t pt-3">
          <p><strong className="font-semibold">We asked:</strong> {asked.question}</p>
          {asked.answer ? (
            <div><strong className="font-semibold">Answer:</strong> <Said quote>{asked.answer}</Said></div>
          ) : <p className="text-muted-foreground">{asked.note}</p>}
        </div>
      ))}
    </Panel>
  );
}
