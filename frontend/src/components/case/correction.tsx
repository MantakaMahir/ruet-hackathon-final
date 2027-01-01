"use client";

import { CaseLink } from "@/components/app/case-link";
import { FieldError, SendProblem } from "@/components/app/parts";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useSend } from "@/lib/api";
import { langOf } from "@/lib/show";
import type { Correction, Step, UsedCorrection } from "@/lib/types";

/** A half-written correction. It lives above the steps, so that a refresh or a newer step cannot lose it. */
export type Draft = { stepId: number; open: boolean; verdict: string; why: string };
export type Drafts = {
  of: (account: string) => Draft | undefined;
  change: (account: string, draft: Draft | undefined) => void;
};
export const isWritten = (draft: Draft | undefined) => Boolean(draft && (draft.open || draft.verdict || draft.why));

const focusOn = (account: string) => requestAnimationFrame(() => document.getElementById(`correct-${account}`)?.focus({ preventScroll: true }));

export function Used({ used }: { used: UsedCorrection }) {
  return (
    <Alert variant="info" className="mt-2">
      <p><strong className="font-semibold">An officer&apos;s correction was {used.followed ? "used here" : "read here, but not followed"}.</strong> {used.who} wrote on {used.at} (real time): {used.says}.</p>
      <p dir="auto" lang={langOf(used.why)} className="wrap-anywhere">Reason: {used.why}</p>
      {used.case && (
        <p><CaseLink className="link" runKey={used.case.run_key} caseId={used.case.case_id}>Open the corrected case {used.case.case_id}{used.case.run_id && ` of run ${used.case.run_id}`}</CaseLink></p>
      )}
      {used.taken_back && <p>It is no longer in use. It was taken back or replaced, or an account like this later showed stronger signs.</p>}
    </Alert>
  );
}

/** Under the newest decision on an account: the correction that is in use, or the form to write one. */
export function Decision({ step, decision, drafts, path, reload }:
  { step: Step; decision: NonNullable<Step["decision"]>; drafts: Drafts; path: string; reload: () => Promise<void> }) {
  const account = decision.account_id;
  const draft = drafts.of(account);
  return (
    <>
      {decision.correction && <InUse account={account} correction={decision.correction} path={path} reload={reload} />}
      {(!decision.correction || draft?.verdict || draft?.why) && (
        <CorrectionForm step={step} account={account} draft={draft} path={path} change={(next) => drafts.change(account, next)}
          saved={async () => { await reload(); drafts.change(account, undefined); focusOn(account); }} />
      )}
    </>
  );
}

function InUse({ account, correction, path, reload }: { account: string; correction: Correction; path: string; reload: () => Promise<void> }) {
  const { busy, problem, submit } = useSend();
  return (
    <Alert variant="unsure" id={`correct-${account}`} tabIndex={-1} className="mt-2 animate-open justify-items-start outline-none">
      <p className="wrap-anywhere"><strong className="font-semibold">Marked as wrong.</strong> {correction.who}{correction.email && ` (${correction.email})`} wrote on {correction.at} (real time): {correction.says}.</p>
      <p dir="auto" lang={langOf(correction.why)} className="wrap-anywhere">Reason: {correction.why}</p>
      <p>Later decisions on accounts like this one use it.</p>
      <SendProblem problem={problem} />
      <Button type="button" variant="outline" size="sm" className="mt-2" disabled={busy}
        onClick={() => void submit(`${path}/corrections/${correction.id}/take-back`, {}, async () => { await reload(); focusOn(account); })}>
        Take it back
      </Button>
    </Alert>
  );
}

function CorrectionForm({ step, account, draft, path, change, saved }:
  { step: Step; account: string; draft: Draft | undefined; path: string; change: (draft: Draft) => void; saved: () => Promise<void> }) {
  const { busy, problem, errors, submit } = useSend();
  const now = draft ?? { stepId: step.id, open: false, verdict: "", why: "" };
  const verdictId = `verdict-${step.id}`, whyId = `why-${step.id}`;
  const described = (id: string, error?: string) => ({ "aria-invalid": Boolean(error), "aria-describedby": error ? `${id}-error` : undefined });
  return (
    <details id={`correct-${account}`} tabIndex={-1} className="mt-1 outline-none" open={now.open}
      onToggle={(event) => { if (event.currentTarget.open !== now.open) change({ ...now, stepId: step.id, open: event.currentTarget.open }); }}>
      <summary className="text-[0.9375rem]">Is this decision wrong?</summary>
      <form className="grid max-w-xl gap-4 pt-3 pb-1" onSubmit={(event) => {
        event.preventDefault();
        void submit(`${path}/corrections`, { account_id: account, verdict: now.verdict, why: now.why }, saved);
      }}>
        <div>
          <Label htmlFor={verdictId} className="mb-1.5">What is wrong?</Label>
          <NativeSelect id={verdictId} name="verdict" required value={now.verdict} onChange={(event) => change({ ...now, verdict: event.target.value })} {...described(verdictId, errors.verdict)}>
            <NativeSelectOption value="">Choose</NativeSelectOption>
            <NativeSelectOption value="HONEST">This account is honest</NativeSelectOption>
            <NativeSelectOption value="FREEZE">This account should have been frozen</NativeSelectOption>
          </NativeSelect>
          <FieldError id={`${verdictId}-error`}>{errors.verdict}</FieldError>
        </div>
        <div>
          <Label htmlFor={whyId} className="mb-1.5">Why?</Label>
          <Textarea id={whyId} name="why" dir="auto" rows={2} maxLength={300} required value={now.why} onChange={(event) => change({ ...now, why: event.target.value })} {...described(whyId, errors.why)} />
          <FieldError id={`${whyId}-error`}>{errors.why}</FieldError>
        </div>
        <p className="text-[0.9375rem] text-pretty text-muted-foreground">Later decisions on accounts like this one will use it. It does not lift a freeze.</p>
        <SendProblem problem={problem} />
        <Button type="submit" className="justify-self-start" disabled={busy}>Mark as wrong</Button>
      </form>
    </details>
  );
}
