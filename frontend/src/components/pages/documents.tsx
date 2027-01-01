"use client";

import { SignedIn } from "@/components/app/gate";
import { PageHead } from "@/components/app/parts";

export function DocumentsPage() {
  return <SignedIn><PageHead title="Documents" /></SignedIn>;
}
