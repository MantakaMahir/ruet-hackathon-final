"use client";

import { useId, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { SignedIn } from "@/components/app/gate";
import { Empty, FieldError, LoadProblem, Offline, PageHead, PageSkeleton, Panel, Said, SendProblem } from "@/components/app/parts";
import { useViewer } from "@/components/app/session";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useApi, useSend } from "@/lib/api";
import type { Notice } from "@/lib/types";

export function NoticesPage() {
  return <SignedIn><Notices /></SignedIn>;
}

function Notices() {
  const { bank } = useViewer();
  const { data: notices, problem, offline, reload } = useApi<Notice[]>("/api/notices", { live: true });
  if (problem) return <LoadProblem problem={problem} />;
  if (!notices) return <PageSkeleton />;
  return (
    <>
      <Offline show={offline} />
      <PageHead title={`${bank} notices`}
        lead="Answers to customers use these. A change counts from the next answer. Notices never change how we freeze money." />
      <div className="grid items-start gap-x-8 gap-y-9 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <section aria-labelledby="list-title">
          <h2 id="list-title" className="mb-3">Current notices</h2>
          {notices.length === 0 && <Empty>No notices yet. Add the first one with the form.</Empty>}
          <AnimatePresence initial={false}>
            {notices.map((notice) => (
              <motion.div key={notice.id} layout="position" className="overflow-hidden" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                <NoticeCard notice={notice} reload={reload} />
              </motion.div>
            ))}
          </AnimatePresence>
        </section>
        <section aria-labelledby="add-title" className="lg:sticky lg:top-6">
          <h2 id="add-title" className="mb-3">Add a notice</h2>
          <Panel><NoticeForm path="/api/notices" button="Add notice" rows={6} saved={reload} /></Panel>
        </section>
      </div>
    </>
  );
}

function NoticeCard({ notice, reload }: { notice: Notice; reload: () => Promise<void> }) {
  const details = useRef<HTMLDetailsElement>(null);
  const remove = useSend();
  return (
    <div className="pb-4">
      <Panel>
        <article>
          <h3 className="wrap-anywhere">{notice.title}</h3>
          <Said className="mt-1">{notice.body}</Said>
          <p className="mt-3 text-[0.9375rem] text-muted-foreground">Notice {notice.id}, last changed {notice.updated_at}</p>
          <details ref={details} className="-mx-1.5 mt-3">
            <summary className="mx-1.5">Change or remove</summary>
            {/* The space at the sides keeps the focus outline visible while the part opens. */}
            <div className="grid gap-4 px-1.5 pt-4 pb-1.5">
              <NoticeForm path={`/api/notices/${notice.id}`} button="Save change" rows={4} notice={notice}
                saved={async () => { await reload(); details.current?.removeAttribute("open"); }} />
              <div className="grid justify-items-start gap-2 border-t pt-4">
                <Button variant="destructive" disabled={remove.busy} onClick={() => { if (confirm("Remove this notice? It cannot be brought back.")) void remove.submit(`/api/notices/${notice.id}/delete`, {}, reload); }}>Remove this notice</Button>
                <SendProblem problem={remove.problem} />
              </div>
            </div>
          </details>
        </article>
      </Panel>
    </div>
  );
}

/** Adds a notice, or changes `notice`. What the officer typed stays here, so a refresh never overwrites it. */
function NoticeForm({ path, button, rows, notice, saved }: { path: string; button: string; rows: number; notice?: Notice; saved: () => Promise<void> }) {
  const id = useId();
  const [typed, setTyped] = useState<{ title?: string; body?: string }>({});
  const { busy, problem, errors, submit } = useSend();
  const title = typed.title ?? notice?.title ?? "";
  const body = typed.body ?? notice?.body ?? "";
  return (
    <form className="grid gap-5" onSubmit={(event) => {
      event.preventDefault();
      void submit(path, { title, body }, async () => { await saved(); setTyped({}); });
    }}>
      <div>
        <Label htmlFor={`${id}title`} className="mb-1.5">Title</Label>
        <Input id={`${id}title`} name="title" maxLength={200} required value={title} onChange={(event) => setTyped({ ...typed, title: event.target.value })}
          aria-invalid={Boolean(errors.title)} aria-describedby={errors.title ? `${id}title-error` : undefined} />
        <FieldError id={`${id}title-error`}>{errors.title}</FieldError>
      </div>
      <div>
        <Label htmlFor={`${id}body`} className="mb-1.5">Notice</Label>
        <Textarea id={`${id}body`} name="body" rows={rows} maxLength={5000} required dir="auto" value={body} onChange={(event) => setTyped({ ...typed, body: event.target.value })}
          className={rows > 4 ? "min-h-44" : "min-h-32"} aria-invalid={Boolean(errors.body)} aria-describedby={errors.body ? `${id}body-error` : undefined} />
        <FieldError id={`${id}body-error`}>{errors.body}</FieldError>
      </div>
      <SendProblem problem={problem} />
      <Button type="submit" disabled={busy} className="justify-self-start">{button}</Button>
    </form>
  );
}
