import type { Metadata } from "next";
import { ErrorPage } from "@/components/pages/error";

export const metadata: Metadata = { title: "Error" };

export default function Page() {
  return <ErrorPage />;
}
