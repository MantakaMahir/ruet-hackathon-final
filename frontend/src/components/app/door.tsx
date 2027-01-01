const SAYS = [
  "Every step shows its time, reason, bank rule and evidence.",
  "Each case says how sure we are, and what we are unsure about.",
  "A bank sees only the cases that involve it.",
];

/** The pages before an officer is let in: sign in, sign up, waiting. */
export function Door({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto grid max-w-[62rem] animate-open overflow-hidden rounded-2xl border bg-card md:mt-6 md:min-h-[33rem] md:grid-cols-2">
      <div className="flex flex-col justify-between gap-10 bg-primary p-6 text-white md:p-10">
        <p className="text-2xl leading-snug font-semibold tracking-tight text-balance md:text-[1.75rem]">Follow stolen money from bank to bank, and freeze it before it becomes cash.</p>
        <ul className="max-md:hidden">
          {SAYS.map((line) => <li key={line} className="border-t border-white/25 py-3 text-white/85">{line}</li>)}
        </ul>
      </div>
      <section className="grid content-center gap-6 p-6 md:p-10">{children}</section>
    </div>
  );
}
