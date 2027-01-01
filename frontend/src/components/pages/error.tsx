"use client";

import { useEffect, useSyncExternalStore } from "react";
import { ProblemPanel } from "@/components/app/parts";

const NOT_FOUND = { title: "We could not find that page", text: "It does not exist, or it is not one of your bank's cases." };
const never = () => () => {};

/** The server puts the words into the head of this file: <meta name="error-title">. */
function useWords(part: "title" | "text") {
  return useSyncExternalStore(never, () => document.querySelector<HTMLMetaElement>(`meta[name="error-${part}"]`)?.content ?? NOT_FOUND[part], () => "");
}

export function ErrorPage() {
  const title = useWords("title");
  const text = useWords("text");
  useEffect(() => {
    if (title) document.title = `${title} | Golden Hour`;
  }, [title]);
  return title ? <ProblemPanel title={title} text={text} action={{ href: "/", name: "Go to the start page" }} /> : null;
}
