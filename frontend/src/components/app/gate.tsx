"use client";

import { useEffect } from "react";
import { useSession } from "./session";
import { PageSkeleton, ProblemPanel } from "./parts";
import { Waiting } from "./waiting";

/** Draws a page only for somebody who may see it. Everybody else gets the page that explains why not. */
export function SignedIn({ children }: { children: React.ReactNode }) {
  const { session, unreachable } = useSession();
  if (!session) {
    return unreachable
      ? <ProblemPanel title="We cannot reach the server right now" text="Nothing is lost. Trying again every 4 seconds." />
      : <PageSkeleton />;
  }
  if (session.state === "signed_out") return <SignedOut />;
  if (session.state !== "ok") return <Waiting />;
  return <div className="animate-open">{children}</div>;
}

function SignedOut() {
  // Whoever was never signed in here goes straight to the form. The server does the same for a full page load.
  useEffect(() => {
    document.getElementById("signed-out")?.focus();
  }, []);
  return <ProblemPanel id="signed-out" title="You are signed out" text="Sign in again to go on." action={{ href: "/login", name: "Sign in" }} />;
}
