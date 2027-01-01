"use client";

import { useEffect } from "react";
import { PageSkeleton, ProblemPanel } from "@/components/app/parts";
import { useSession } from "@/components/app/session";
import { Waiting } from "@/components/app/waiting";

/** The server sends this page at any address that the officer may not open yet. */
export function WaitingPage() {
  const { session, unreachable } = useSession();
  const state = session?.state;
  useEffect(() => {
    if (state === "signed_out") location.assign("/login");
    else if (state === "ok" && location.pathname === "/waiting") location.assign("/");
    else if (state === "ok") location.reload(); // let in meanwhile: now the server sends the page of this address
  }, [state]);

  if (state === "waiting" || state === "suspended") return <Waiting />;
  return !session && unreachable
    ? <ProblemPanel title="We cannot reach the server right now" text="Nothing is lost. Trying again every 4 seconds." />
    : <PageSkeleton />;
}
