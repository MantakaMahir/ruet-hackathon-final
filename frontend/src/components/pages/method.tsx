"use client";

import { SignedIn } from "@/components/app/gate";
import { PageHead } from "@/components/app/parts";

export function MethodPage() {
  return <SignedIn><PageHead title="How we decide" /></SignedIn>;
}
