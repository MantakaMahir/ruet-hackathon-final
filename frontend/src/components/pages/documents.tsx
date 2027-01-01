"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { ChevronLeftIcon } from "lucide-react";
import { SignedIn } from "@/components/app/gate";
import { Empty, LoadProblem, PageHead, PageSkeleton, Panel, Said } from "@/components/app/parts";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/lib/api";
import { documentHref } from "@/lib/show";
import type { BankDocument, BankDocumentText } from "@/lib/types";

export function DocumentsPage() {
  return <SignedIn><Suspense fallback={<PageSkeleton />}><ListOrDocument /></Suspense></SignedIn>;
}

/** /documents is the list, and /documents?read=ID is one document. */
function ListOrDocument() {
  const id = useSearchParams().get("read");
  return id ? <OneDocument key={id} id={id} /> : <DocumentList />;
}

function DocumentList() {
  const { data: documents, problem } = useApi<BankDocument[]>("/api/documents");
  useEffect(() => { document.title = "Documents | Golden Hour"; }, []);
  if (problem) return <LoadProblem problem={problem} />;
  if (!documents) return <PageSkeleton />;
  return (
    <>
      <PageHead title="Bank documents"
        lead="The rules we follow. You can read them, but not change them here. Every bank sees the documents of all banks, because a freeze follows the rules of the bank that holds the money. They hold no customer's details." />
      {documents.length ? [...Map.groupBy(documents, (row) => row.issuer)].map(([issuer, group]) => (
        <section key={issuer} className="mt-9">
          <h2 className="mb-3">{issuer}</h2>
          <Panel className="overflow-hidden p-0 sm:p-0">
            <Table>
              <TableHeader className="max-sm:sr-only">
                <TableRow className="hover:bg-transparent">
                  <TableHead className="w-44">Document</TableHead><TableHead>Title</TableHead><TableHead className="w-36">From</TableHead><TableHead className="w-36">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {group.map((row) => (
                  // On a phone each row is a small block: the title first, then the three facts in one line.
                  <TableRow key={row.document_id} className="max-sm:flex max-sm:flex-wrap max-sm:gap-x-4 max-sm:px-4 max-sm:py-3">
                    <TableCell className="whitespace-nowrap tabular-nums max-sm:order-1 max-sm:p-0 max-sm:text-[0.9375rem] max-sm:text-muted-foreground">{row.document_id}</TableCell>
                    <TableCell className="max-sm:basis-full max-sm:p-0">
                      <Link className="link" href={documentHref(row.document_id)} prefetch={false}>{row.title}</Link>
                    </TableCell>
                    <TableCell className="whitespace-nowrap tabular-nums max-sm:order-2 max-sm:p-0 max-sm:text-[0.9375rem] max-sm:text-muted-foreground">{row.effective}</TableCell>
                    <TableCell className="whitespace-nowrap max-sm:order-3 max-sm:p-0 max-sm:text-[0.9375rem]">
                      {row.in_force ? <span className="font-semibold text-good">In force</span> : <span className="text-muted-foreground">Not in force</span>}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Panel>
        </section>
      )) : <Empty>No documents are loaded.</Empty>}
    </>
  );
}

function OneDocument({ id }: { id: string }) {
  const { data: found, problem } = useApi<BankDocumentText>(`/api/documents/${encodeURIComponent(id)}`);
  useEffect(() => { if (found) document.title = `${found.title} | Golden Hour`; }, [found]);
  if (problem) return <LoadProblem problem={problem} />;
  if (!found) return <PageSkeleton />;
  return (
    <div className="animate-open">
      <p className="mb-3">
        <Link className="link inline-flex items-center gap-1" href="/documents" prefetch={false}><ChevronLeftIcon className="size-4" aria-hidden />All documents</Link>
      </p>
      <article className="max-w-[52rem]">
        <h1>{found.title}</h1>
        <p className="mt-2 mb-5 text-muted-foreground">
          {found.document_id}, issued by {found.issuer}, starts {found.effective}.{" "}
          <strong className={found.in_force ? "font-semibold text-good" : "font-semibold text-foreground"}>{found.in_force ? "In force" : "Not in force"}.</strong> Read only.
        </p>
        {found.text ? <Panel className="sm:p-7"><Said>{found.text}</Said></Panel> : <Empty>This document is a PDF, and its text is not saved here.</Empty>}
      </article>
    </div>
  );
}
