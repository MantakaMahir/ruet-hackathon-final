"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ChevronLeftIcon } from "lucide-react";
import { SignedIn } from "@/components/app/gate";
import { Empty, LoadProblem, PageHead, PageSkeleton, Panel, Said } from "@/components/app/parts";
import { pageOf, Pager, usePage } from "@/components/app/pager";
import { useViewer } from "@/components/app/session";
import { FilterTag } from "@/components/case-list/filters";
import { Button } from "@/components/ui/button";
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
  const [issuer, setIssuer] = useState<string | null>(useViewer().bank); // kept here while a document is open
  return id ? <OneDocument key={id} id={id} /> : <DocumentList issuer={issuer} setIssuer={setIssuer} />;
}

function DocumentList({ issuer, setIssuer }: { issuer: string | null; setIssuer: (issuer: string) => void }) {
  const { data: documents, problem } = useApi<BankDocument[]>("/api/documents");
  useEffect(() => { document.title = "Documents | Golden Hour"; }, []);
  if (problem) return <LoadProblem problem={problem} />;
  if (!documents) return <PageSkeleton />;
  const groups = Map.groupBy(documents, (row) => row.issuer);
  const shown = issuer && groups.has(issuer) ? issuer : documents[0]?.issuer ?? "";
  return (
    <>
      <PageHead title="Bank documents"
        lead="The rules we follow. You can read them, but not change them here. Every bank sees the documents of all banks, because a freeze follows the rules of the bank that holds the money. They hold no customer's details." />
      {documents.length ? (
        <>
          <div role="group" aria-label="Whose documents" className="mb-7 flex flex-wrap gap-2.5">
            {[...groups].map(([name, group]) => (
              <FilterTag key={name} look="quiet" pressed={name === shown} onPress={() => setIssuer(name)}>{name} <span className="font-normal text-muted-foreground">{group.length}</span></FilterTag>
            ))}
          </div>
          <IssuerDocuments key={shown} issuer={shown} all={groups.get(shown) ?? []} />
        </>
      ) : <Empty>No documents are loaded.</Empty>}
    </>
  );
}

function IssuerDocuments({ issuer, all }: { issuer: string; all: BankDocument[] }) {
  const [page, setPage] = usePage(`documents/${issuer}`);
  const { rows, ...at } = pageOf(all, page, 10);
  return (
    <section>
      <h2 id="documents-title" tabIndex={-1} className="mb-3 scroll-mt-4 outline-none">{issuer}</h2>
      <Panel className="overflow-hidden p-0 sm:p-0">
        <Table>
          <TableHeader className="max-sm:sr-only">
            <TableRow className="hover:bg-transparent">
              <TableHead className="w-44">Document</TableHead><TableHead>Title</TableHead><TableHead className="w-36">From</TableHead><TableHead className="w-36">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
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
      <Pager what={`${issuer} documents`} top="documents-title" {...at} onPage={setPage} />
    </section>
  );
}

function OneDocument({ id }: { id: string }) {
  const { data: found, problem } = useApi<BankDocumentText>(`/api/documents/${encodeURIComponent(id)}`);
  useEffect(() => { if (found) document.title = `${found.title} | Golden Hour`; }, [found]);
  if (problem) return <LoadProblem problem={problem} />;
  if (!found) return <PageSkeleton />;
  return (
    <div className="animate-open">
      <Button asChild variant="outline" size="sm" className="mb-3">
        <Link href="/documents" prefetch={false}><ChevronLeftIcon aria-hidden />All documents</Link>
      </Button>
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
