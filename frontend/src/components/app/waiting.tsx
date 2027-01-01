"use client";

import { useEffect } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Door } from "./door";
import { useSignOut } from "./frame";
import { useSession } from "./session";

/** For an officer whom the admin has not let in yet, or whose bank was suspended. */
export function Waiting() {
  const { session, refresh } = useSession();
  const signOut = useSignOut();
  const suspended = session?.state === "suspended";
  const waiting = session?.state === "waiting";

  useEffect(() => {
    const before = document.title;
    document.title = `${suspended ? "Access paused" : "Waiting for approval"} | Golden Hour`;
    return () => { document.title = before; };
  }, [suspended]);

  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => { if (!document.hidden) void refresh(); }, 4000);
    return () => clearInterval(timer);
  }, [waiting, refresh]);

  const viewer = session?.viewer;
  if (!viewer) return null;
  return (
    <Door>
      {suspended ? (
        <div>
          <h1>Access for {viewer.bank} is paused</h1>
          <p className="mt-1.5 text-muted-foreground">The admin suspended this bank, so no cases are shown. Contact the admin to get access back.</p>
        </div>
      ) : (
        <>
          <div>
            <h1>Waiting for approval</h1>
            <p className="mt-1.5 text-muted-foreground">
              We have your request for <strong className="font-semibold text-foreground">{viewer.bank}</strong>. The admin has to approve it before you can see any case.
            </p>
          </div>
          <Alert variant="info">
            <AlertDescription>This page checks again by itself. You can also close it and sign in later.</AlertDescription>
          </Alert>
        </>
      )}
      <div className="grid justify-items-start gap-3 border-t pt-5">
        <p className="text-muted-foreground wrap-anywhere">Signed in as {viewer.email}</p>
        <Button variant="outline" onClick={signOut.run} disabled={signOut.busy}>Sign out</Button>
      </div>
    </Door>
  );
}
