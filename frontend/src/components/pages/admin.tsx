"use client";

import { SignedIn } from "@/components/app/gate";
import { PageHead } from "@/components/app/parts";

export function AdminPage() {
  return <SignedIn><PageHead title="Admin" /></SignedIn>;
}
