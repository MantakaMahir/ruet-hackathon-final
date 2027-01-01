"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { MotionConfig, motion } from "motion/react";
import { useSend } from "@/lib/api";
import { cn } from "@/lib/utils";
import { SessionProvider, useSession } from "./session";

const LINKS = [
  { href: "/admin", name: "Admin", only: "admin" },
  { href: "/cases", name: "Cases" },
  { href: "/messages", name: "Messages" },
  { href: "/notices", name: "Notices", only: "officer" },
  { href: "/documents", name: "Documents" },
  { href: "/method", name: "How we decide" },
];

/** The top bar and the frame of every page. */
export function AppFrame({ children }: { children: React.ReactNode }) {
  return (
    <MotionConfig reducedMotion="user" transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}>
      <SessionProvider>
        <a href="#main" className="absolute -left-[999px] z-10 rounded-md bg-card px-4 py-2 focus:top-2 focus:left-4">Skip to content</a>
        <TopBar />
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[80rem] px-4 pt-6 pb-16 outline-none sm:px-6 sm:pt-8">
          {children}
        </main>
      </SessionProvider>
    </MotionConfig>
  );
}

function TopBar() {
  const { session } = useSession();
  const path = usePathname();
  const viewer = session?.state === "ok" ? session.viewer : null;
  const links = viewer ? LINKS.filter((link) => !link.only || (link.only === "admin") === viewer.admin) : [];
  return (
    <>
      <header className="bg-bar text-white [&_:focus-visible]:outline-[#f2c14e]">
        <div className="mx-auto flex min-h-16 max-w-[80rem] flex-wrap items-center gap-x-8 px-4 max-lg:pt-2 sm:px-6">
          {/* A full page load on purpose: the server knows where each user starts. */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a href="/" className="flex items-center gap-2.5 text-xl font-semibold tracking-tight">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/static/icon.svg" alt="" width={28} height={28} />
            Golden Hour
          </a>
          {viewer && (
            <>
              <nav aria-label="Main" className="-mx-4 flex flex-1 overflow-x-auto px-2 max-lg:order-3 max-lg:basis-full sm:-mx-3 sm:px-0">
                {links.map((link) => {
                  const here = path === link.href || path.startsWith(`${link.href}/`);
                  return (
                    <Link key={link.href} href={link.href} prefetch={false} aria-current={here ? "page" : undefined}
                      className={cn("relative flex h-12 items-center px-3 whitespace-nowrap text-white/80 outline-offset-[-3px] transition-colors hover:text-white lg:h-16",
                        here && "font-medium text-white")}>
                      {link.name}
                      {here && <motion.span layoutId="here" initial={false} className="absolute inset-x-3 bottom-0 h-[3px] rounded-t-sm bg-[#f2c14e]" />}
                    </Link>
                  );
                })}
              </nav>
              <SignedInAs name={viewer.bank ?? "Admin"} email={viewer.email} />
            </>
          )}
        </div>
      </header>
      {viewer?.sample_loaded && (
        <p className="bg-unsure-soft px-4 py-1.5 text-center text-[0.9375rem] text-unsure"><strong>SAMPLE DATA</strong> is loaded. Made-up cases are marked SAMPLE DATA.</p>
      )}
    </>
  );
}

function SignedInAs({ name, email }: { name: string; email: string }) {
  const signOut = useSignOut();
  return (
    <div className="ml-auto flex min-w-0 items-center gap-3 text-[0.9375rem]">
      <span className="min-w-0 truncate"><strong className="font-semibold">{name}</strong> <span className="text-white/75 max-xl:hidden">{email}</span></span>
      <button type="button" onClick={signOut.run} disabled={signOut.busy}
        className="h-10 cursor-pointer rounded-lg border border-white/45 px-3 font-medium whitespace-nowrap transition-colors hover:bg-white/10 disabled:opacity-60">
        Sign out
      </button>
    </div>
  );
}

export function useSignOut() {
  const { busy, submit } = useSend();
  // A full page load, so that nothing of this user stays in the memory of the page.
  return { busy, run: () => void submit("/api/logout", {}, () => location.assign("/login")) };
}
