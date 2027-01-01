"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** What the server said when it refused. `status` 0 means that we did not reach it. */
export type Problem = { status: number; error: string; title: string; text: string; errors?: Record<string, string> };

const NO_CONNECTION: Problem = {
  status: 0, error: "offline", title: "We cannot reach the server right now", text: "Nothing is lost. Trying again every 4 seconds.",
};
const EVERY = 4000;

async function readProblem(answer: Response): Promise<Problem> {
  const body = await answer.json().catch(() => ({}));
  return { error: "failed", title: "That did not work", text: "Go back and try again.", ...body, status: answer.status };
}

// --- Who is told when the sign-in ended or the access changed. session.tsx listens. ---
type Listener = (problem: Problem) => void;
let onLockedOut: Listener = () => {};
export function listenForLockOut(listener: Listener) {
  onLockedOut = listener;
}

// --- Reading ---
const kept = new Map<string, { text: string; data: unknown }>(); // the last answer of each address, so that going back is instant

/**
 * Reads /api/... and, with `live`, reads it again every 4 seconds. A page only draws again when the answer changed,
 * so focus, scroll position and half-written forms stay. After a failed refresh the last good data stays, with `offline`.
 */
export function useApi<T>(path: string | null, { live = false } = {}) {
  const [state, setState] = useState<{ path: string | null; data?: T; problem?: Problem; offline: boolean }>(() => ({
    path, data: path ? (kept.get(path)?.data as T | undefined) : undefined, offline: false,
  }));
  const newest = useRef(0);

  const reload = useCallback(async () => {
    if (!path) return;
    const turn = ++newest.current;
    const show = (next: (before: T | undefined) => { data?: T; problem?: Problem; offline: boolean }) => {
      if (turn === newest.current) setState((now) => ({ path, ...next(now.path === path ? now.data : undefined) }));
    };
    try {
      const answer = await fetch(path, { headers: { Accept: "application/json" }, cache: "no-store" });
      if (answer.ok) {
        const text = await answer.text();
        const before = kept.get(path);
        const data = before?.text === text ? before.data : JSON.parse(text);
        kept.set(path, { text, data });
        setState((now) => turn !== newest.current || (now.path === path && now.data === data && !now.offline && !now.problem)
          ? now : { path, data, offline: false });
        return;
      }
      const problem = await readProblem(answer);
      if (problem.status === 401 || problem.status === 403) onLockedOut(problem);
      else if (problem.status === 404) { kept.delete(path); show(() => ({ problem, offline: false })); }
      else show((data) => (data ? { data, offline: true } : { problem, offline: false }));
    } catch {
      show((data) => (data ? { data, offline: true } : { problem: NO_CONNECTION, offline: false }));
    }
  }, [path]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the state changes only after the answer came
    void reload();
    const again = () => { if (!document.hidden) void reload(); };
    const timer = live ? setInterval(again, EVERY) : undefined;
    if (live) document.addEventListener("visibilitychange", again);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", again); };
  }, [live, reload]);

  const current = state.path === path ? state : { data: path ? (kept.get(path)?.data as T | undefined) : undefined, problem: undefined, offline: false };
  return { data: current.data, problem: current.problem, offline: current.offline, loading: !current.data && !current.problem, reload };
}

// --- Writing ---
let csrf = "";
export function setCsrf(token: string) {
  csrf = token;
}

/** Sends a form with its CSRF token. null means it worked. `errors` names each wrong field. */
export async function send(path: string, fields: Record<string, string> = {}): Promise<Problem | null> {
  try {
    const answer = await fetch(path, { method: "POST", body: new URLSearchParams({ ...fields, csrf }), cache: "no-store" });
    if (answer.ok) return null;
    const problem = await readProblem(answer);
    if (problem.status === 401 || (problem.status === 403 && problem.error !== "failed")) onLockedOut(problem);
    return problem;
  } catch {
    return { ...NO_CONNECTION, text: "Nothing was sent. Check your connection and try again." };
  }
}

/** One form or button: `busy` while it is sent, and the `problem` of the last try. */
export function useSend() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const submit = useCallback(async (path: string, fields?: Record<string, string>, done?: () => unknown) => {
    setBusy(true);
    const failed = await send(path, fields);
    setProblem(failed);
    if (!failed) await done?.();
    setBusy(false);
    return !failed;
  }, []);
  return { busy, problem, errors: problem?.errors ?? {}, submit };
}
