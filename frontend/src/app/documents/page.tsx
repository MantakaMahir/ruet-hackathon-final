import type { Metadata } from "next";
import { DocumentsPage } from "@/components/pages/documents";

export const metadata: Metadata = { title: "Documents" };

export default function Page() {
  return <DocumentsPage />;
}
