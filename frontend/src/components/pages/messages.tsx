"use client";

import { SignedIn } from "@/components/app/gate";
import { PageHead } from "@/components/app/parts";

export function MessagesPage() {
  return <SignedIn><PageHead title="Messages" /></SignedIn>;
}
