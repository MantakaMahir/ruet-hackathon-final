"use client";

import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { taka } from "@/lib/show";
import { cn } from "@/lib/utils";

/** An amount that moves to its new value, but only when it changes while the page is open. */
export function MovingTaka({ amount }: { amount: number }) {
  const still = useReducedMotion();
  const [shown, setShown] = useState(amount);
  const at = useRef(amount);
  useEffect(() => {
    if (at.current === amount) return;
    const run = animate(at.current, amount, {
      duration: still ? 0 : 0.6,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (value) => { at.current = value; setShown(Math.round(value)); },
    });
    return () => run.stop();
  }, [amount, still]);
  return <>{taka(shown)}</>;
}

/** One part of the page, with the heading that the links above jump to. */
export function Part({ id, title, children }: { id: string; title: React.ReactNode; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id}>
      <h2 id={id} tabIndex={-1} className="mb-3 scroll-mt-4 outline-none">{title}</h2>
      {children}
    </section>
  );
}

export function Hint({ className, ...props }: React.ComponentProps<"p">) {
  return <p className={cn("mt-2 text-[0.9375rem] text-pretty text-muted-foreground", className)} {...props} />;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-xl border border-dashed border-input/70 px-5 py-4 text-muted-foreground">{children}</p>;
}
