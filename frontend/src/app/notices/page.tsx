import type { Metadata } from "next";
import { NoticesPage } from "@/components/pages/notices";

export const metadata: Metadata = { title: "Notices" };

export default function Page() {
  return <NoticesPage />;
}
