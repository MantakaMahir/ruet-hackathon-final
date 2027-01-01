"use client";

import { AnimatePresence, motion } from "motion/react";
import { Empty, SendProblem } from "@/components/app/parts";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSend } from "@/lib/api";
import type { Admin } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS = {
  NONE: { text: "Has not asked", look: "text-muted-foreground" },
  PENDING: { text: "Waiting for you", look: "font-semibold text-unsure" },
  APPROVED: { text: "Approved", look: "font-semibold text-good" },
  SUSPENDED: { text: "Suspended", look: "font-semibold text-risk" },
};

/** On a phone, a row stands on two lines instead of in columns. */
const FOLDED_ROW = "max-md:grid max-md:items-center max-md:gap-x-4 max-md:px-4 max-md:py-3 max-md:[&>td]:p-0 -outline-offset-3";

const rowId = (bank: string) => `bank-${bank}`;

/** One button that changes an approval. Only this one shows that it is busy. */
function Approval({ path, row, label, hint, reload, children, ...button }: {
  path: string; row: string; label?: string; hint?: string; reload: () => Promise<void>; children: React.ReactNode;
} & Pick<React.ComponentProps<typeof Button>, "variant">) {
  const { busy, problem, submit } = useSend();
  return (
    <form className="grid justify-items-start gap-1" onSubmit={(event) => {
      event.preventDefault();
      // The button is gone afterwards, so the keyboard goes on from the row that it changed.
      void submit(path, {}, reload).then((worked) => worked && document.getElementById(row)?.focus({ preventScroll: true }));
    }}>
      <Button type="submit" size="sm" disabled={busy} aria-busy={busy} aria-label={label} {...button}>{children}</Button>
      {hint && <p className="text-[0.9375rem] text-muted-foreground wrap-anywhere">{hint}</p>}
      <SendProblem problem={problem} />
    </form>
  );
}

const approveOfficer = (id: number) => `/api/admin/users/${encodeURIComponent(id)}/approve`;
const changeBank = (bank: string, what: "approve" | "suspend") => `/api/admin/banks/${encodeURIComponent(bank)}/${what}`;

export function Banks({ banks, users, reload }: Pick<Admin, "banks" | "users"> & { reload: () => Promise<void> }) {
  const waitingFirst = [...banks.filter((bank) => bank.status === "PENDING"), ...banks.filter((bank) => bank.status !== "PENDING")];
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table>
        <TableHeader className="max-md:sr-only">
          <TableRow><TableHead>Bank</TableHead><TableHead>Status</TableHead><TableHead className="text-right">Open cases</TableHead><TableHead>Action</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {waitingFirst.map(({ bank, status, open_cases }) => {
            const waiting = users.filter((user) => user.bank === bank && !user.approved);
            return (
              <TableRow key={bank} id={rowId(bank)} tabIndex={-1} className={cn(FOLDED_ROW, "max-md:grid-cols-[4rem_minmax(0,1fr)_auto] max-md:gap-y-2.5", status === "PENDING" && "bg-unsure-soft hover:bg-unsure-soft")}>
                <TableCell className="font-semibold">{bank}</TableCell>
                <TableCell>
                  <AnimatePresence initial={false} mode="wait">
                    <motion.span key={status} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }} className={cn("whitespace-nowrap", STATUS[status].look)}>
                      {STATUS[status].text}
                    </motion.span>
                  </AnimatePresence>
                </TableCell>
                <TableCell className="tabular-nums md:text-right"><span className="text-muted-foreground md:sr-only">Open cases </span>{open_cases}</TableCell>
                <TableCell className="max-md:col-span-3">
                  {status === "PENDING" && waiting.length ? (
                    <div className="grid gap-3">
                      {waiting.map((user) => (
                        <Approval key={user.id} path={approveOfficer(user.id)} row={rowId(bank)} reload={reload}
                          label={`Approve ${bank} and let in ${user.email}`} hint={`and let in ${user.email}`}>Approve {bank}</Approval>
                      ))}
                    </div>
                  ) : status === "PENDING" || status === "SUSPENDED" ? (
                    <Approval path={changeBank(bank, "approve")} row={rowId(bank)} reload={reload}>Approve {bank}</Approval>
                  ) : status === "APPROVED" ? (
                    <Approval path={changeBank(bank, "suspend")} row={rowId(bank)} reload={reload} variant="destructive">Suspend {bank}</Approval>
                  ) : <span className="text-muted-foreground">Nobody has signed up</span>}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}

export function Officers({ banks, users, reload }: Pick<Admin, "banks" | "users"> & { reload: () => Promise<void> }) {
  if (!users.length) return <Empty>No officer has signed up yet.</Empty>;
  const waitingBanks = banks.filter((bank) => bank.status === "PENDING").map((bank) => bank.bank);
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table>
        <TableHeader className="max-md:sr-only">
          <TableRow><TableHead>Email</TableHead><TableHead>Bank</TableHead><TableHead>Status</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {users.map((user) => (
            <TableRow key={user.id} id={`officer-${user.id}`} tabIndex={-1} className={cn(FOLDED_ROW, "max-md:grid-cols-[minmax(0,1fr)_auto] max-md:gap-y-0.5")}>
              <TableCell className="wrap-anywhere max-md:col-span-2">{user.email}</TableCell>
              <TableCell className="max-md:text-muted-foreground">{user.bank}</TableCell>
              <TableCell>
                {user.approved ? <span className={STATUS.APPROVED.look}>Approved</span> : (
                  <Approval path={approveOfficer(user.id)} row={`officer-${user.id}`} reload={reload} variant="outline">
                    Approve officer{waitingBanks.includes(user.bank) && ` and ${user.bank}`}
                  </Approval>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
