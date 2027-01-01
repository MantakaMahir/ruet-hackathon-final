import type { Metadata } from "next";
import { CasesPage } from "@/components/pages/cases";

export const metadata: Metadata = { title: "Cases" };

/** One built file for the list and for every case. The page reads the ids from the address. */
export const generateStaticParams = () => [{ ids: [] }];

export default function Page() {
  return <CasesPage />;
}
