"use client";

import { SignedIn } from "@/components/app/gate";
import { PageHead } from "@/components/app/parts";

export function NoticesPage() {
  return <SignedIn><PageHead title="Notices" /></SignedIn>;
}
