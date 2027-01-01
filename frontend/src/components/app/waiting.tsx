"use client";

import { ProblemPanel } from "./parts";

export function Waiting() {
  return <ProblemPanel title="Waiting for approval" text="The admin has to approve it before you can see any case." />;
}
