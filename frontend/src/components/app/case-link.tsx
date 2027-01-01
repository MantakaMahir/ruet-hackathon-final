"use client";

import { usePathname } from "next/navigation";
import { caseHref } from "@/lib/show";

/**
 * A link to one case, and with `list` back to all cases. From one case page to another it changes only the address,
 * so the case opens at once. From every other page it is an ordinary link.
 */
export function CaseLink({ runKey, caseId, list, hash = "", onClick, ...props }:
  { runKey?: string; caseId?: string; list?: boolean; hash?: string } & Omit<React.ComponentProps<"a">, "href">) {
  const inCases = usePathname().startsWith("/cases");
  const href = list ? "/cases" : caseHref(runKey!, caseId!) + hash;
  return (
    <a {...props} href={href} onClick={(event) => {
      onClick?.(event);
      if (!inCases || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      history.pushState(null, "", href);
      scrollTo({ top: 0, behavior: "instant" });
      document.getElementById("main")?.focus({ preventScroll: true });
    }} />
  );
}
