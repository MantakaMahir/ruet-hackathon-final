import type { Metadata } from "next";
import { WaitingPage } from "@/components/pages/waiting";

export const metadata: Metadata = { title: "Waiting for approval" };

export default function Page() {
  return <WaitingPage />;
}
