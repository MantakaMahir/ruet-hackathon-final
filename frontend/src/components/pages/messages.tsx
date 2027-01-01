"use client";

import { AnimatePresence, motion } from "motion/react";
import { CaseLink } from "@/components/app/case-link";
import { SignedIn } from "@/components/app/gate";
import { Empty, LoadProblem, Offline, PageHead, PageSkeleton, Panel, Said, SampleTag } from "@/components/app/parts";
import { pageOf, Pager, usePage } from "@/components/app/pager";
import { useViewer } from "@/components/app/session";
import { useApi } from "@/lib/api";
import { usd } from "@/lib/show";
import type { Message } from "@/lib/types";

export function MessagesPage() {
  return <SignedIn><Messages /></SignedIn>;
}

function Messages() {
  const viewer = useViewer();
  const { data: messages, problem, offline } = useApi<Message[]>("/api/messages", { live: true });
  const [page, setPage] = usePage("messages");
  if (problem) return <LoadProblem problem={problem} />;
  if (!messages) return <PageSkeleton />;
  const { rows, ...at } = pageOf(withKeys(messages), page, 10);
  return (
    <>
      <Offline show={offline} />
      <PageHead title="Messages"
        lead={`Every message from ${viewer.admin ? "customers of all banks" : `${viewer.bank} customers`} and our reply, also when no case was opened.`} />
      {messages.length ? (
        <section id="messages" tabIndex={-1} aria-label="Messages" className="scroll-mt-4 outline-none">
          <AnimatePresence key={at.now} initial={false}>
            {rows.map(([key, message]) => (
              <motion.div key={key} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0 }}>
                <MessageCard message={message} />
              </motion.div>
            ))}
          </AnimatePresence>
          <Pager what="messages" top="messages" {...at} onPage={setPage} />
        </section>
      ) : <Empty title="No messages yet">Messages from your bank&apos;s customers appear here. This page updates by itself.</Empty>}
    </>
  );
}

/** A message has no id here. The same text twice gets a number, counted from the oldest, so a new one never changes the others. */
function withKeys(messages: Message[]): [string, Message][] {
  const seen = new Map<string, number>();
  return messages.toReversed().map((message): [string, Message] => {
    const name = [message.run_key, message.at, message.bank, message.text].join("|");
    const count = (seen.get(name) ?? 0) + 1;
    seen.set(name, count);
    return [`${name}|${count}`, message];
  }).toReversed();
}

const SMALL_HEADING = "mb-1 text-[0.9375rem]";

function MessageCard({ message }: { message: Message }) {
  return (
    <div className="pb-4">
      <Panel>
        <article>
          <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[0.9375rem] text-muted-foreground">
            <strong className="font-semibold tabular-nums">{message.at ?? "--:--"}</strong> {message.bank ?? "Bank not known"} customer <SampleTag runKey={message.run_key} />
          </p>
          <div className="mt-3 grid gap-x-10 gap-y-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <div>
              <h2 className={SMALL_HEADING}>Customer</h2>
              <Said quote>{message.text}</Said>
            </div>
            <div>
              <h2 className={SMALL_HEADING}>
                Our reply{message.reply && message.reply_status && <span className="font-normal text-muted-foreground"> ({message.reply_status.toLowerCase()})</span>}
              </h2>
              {message.reply ? <Said>{message.reply}</Said> : <p className="text-muted-foreground">{message.reply_status ?? "No reply yet"}.</p>}
              {message.final && (
                <>
                  <h2 className={`${SMALL_HEADING} mt-4`}>Final message <span className="font-normal text-muted-foreground">(when the case closed)</span></h2>
                  <Said>{message.final}</Said>
                </>
              )}
            </div>
          </div>
          <dl className="mt-4 flex flex-wrap gap-x-7 gap-y-1 border-t pt-3 text-[0.9375rem]">
            <Fact name="Case">{message.case_id ? <CaseLink className="link" runKey={message.run_key} caseId={message.case_id}>{message.case_id}</CaseLink> : "No case"}</Fact>
            {message.reason && <Fact name="Why">{message.reason}</Fact>}
            {message.sources.length > 0 && <Fact name="Sources">{message.sources.join(", ")}</Fact>}
            <Fact name="AI cost">{usd(message.llm_cost_usd)}</Fact>
          </dl>
        </article>
      </Panel>
    </div>
  );
}

function Fact({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 gap-2">
      <dt className="whitespace-nowrap text-muted-foreground">{name}</dt>
      <dd className="tabular-nums wrap-anywhere">{children}</dd>
    </div>
  );
}
