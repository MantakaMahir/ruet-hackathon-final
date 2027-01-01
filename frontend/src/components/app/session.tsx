"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { listenForLockOut, setCsrf } from "@/lib/api";
import type { Session } from "@/lib/types";

type State = { session: Session | null; /** The server cannot be reached and we know nothing yet. */ unreachable: boolean; refresh: () => Promise<Session | null> };
const SessionContext = createContext<State>({ session: null, unreachable: false, refresh: async () => null });

export const useSession = () => useContext(SessionContext);
/** The signed-in user. Only for what is drawn inside <SignedIn>, where there always is one. */
export const useViewer = () => useContext(SessionContext).session!.viewer!;

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [unreachable, setUnreachable] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const answer = await fetch("/api/session", { cache: "no-store" });
      if (!answer.ok) throw new Error(String(answer.status));
      const found: Session = await answer.json();
      setCsrf(found.csrf);
      setUnreachable(false);
      setSession((now) => (JSON.stringify(now) === JSON.stringify(found) ? now : found));
      return found;
    } catch {
      setUnreachable(true);
      return null;
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the state changes only after the answer came
    void refresh();
    listenForLockOut(() => void refresh());
  }, [refresh]);

  useEffect(() => {
    if (session || !unreachable) return;
    const timer = setInterval(() => void refresh(), 4000);
    return () => clearInterval(timer);
  }, [session, unreachable, refresh]);

  return <SessionContext value={{ session, unreachable, refresh }}>{children}</SessionContext>;
}
