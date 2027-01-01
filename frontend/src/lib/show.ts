export const taka = (amount: number | null | undefined) => `${(amount ?? 0).toLocaleString("en-US")} Tk`;
export const usd = (cost: number) => `$${cost.toFixed(4)}`;
export const signed = (points: number) => (points < 0 ? `−${-points}` : `+${points}`);
export const caseHref = (runKey: string, caseId: string) => `/cases/${encodeURIComponent(runKey)}/${encodeURIComponent(caseId)}`;
export const documentHref = (id: string) => `/documents?read=${encodeURIComponent(id)}`;

/** Rounded down, so 100% always means all of it. */
export const frozenShare = (c: { stolen_amount: number | null; frozen_amount: number }) =>
  c.stolen_amount ? Math.min(Math.floor((100 * c.frozen_amount) / c.stolen_amount), 100) : 0;

/** The language for a screen reader and for line breaks. Banglish is written with Latin letters, so it stays as it is. */
export const langOf = (text: string) => (/[\u0980-\u09FF]/.test(text) ? "bn" : undefined);
