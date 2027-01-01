"use client";

import { useEffect } from "react";
import { PageSkeleton } from "@/components/app/parts";
import { useSession } from "@/components/app/session";

/** Only for `next dev`. On the real site, the server answers "/" with a redirect. */
export function StartPage() {
  const { session } = useSession();
  useEffect(() => {
    if (session) location.replace(session.state === "signed_out" ? "/login" : session.viewer?.admin ? "/admin" : "/cases");
  }, [session]);
  return <PageSkeleton />;
}
