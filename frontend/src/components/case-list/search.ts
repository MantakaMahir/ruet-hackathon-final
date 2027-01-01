import type { CaseRow } from "@/lib/types";

/** What the row of this case shows. The search reads only this, so it finds nothing that the list does not say. */
const shownText = (row: CaseRow) => [
  row.run_id, row.case_id, row.victim_bank ?? "Bank not known", row.opened_at,
  row.run_key === "SAMPLE" && "SAMPLE DATA", row.linked && "Linked", row.urgent && !row.outcome && "Urgent", row.unsure && "Unsure",
  row.outcome ? "Closed" : row.run_over ? "Not closed" : "Open", row.outcome_word, row.outcome_text, row.unsure_reason,
  row.stolen_amount, row.frozen_amount || null,
].filter(Boolean).join(" ");

/** In small letters. 130,000 is the same as 130000, and the comma in "R-38, K-1" is no part of a word. */
const wordsOf = (text: string) => text.toLowerCase().replace(/(?<=\d),(?=\d)/g, "").split(/[\s,;]+/).filter(Boolean);

/** Every word must start a word of the row. A number must be the whole number: K-1 does not find K-10. */
export function matchesSearch(row: CaseRow, search: string) {
  const shown = wordsOf(shownText(row)).flatMap((word) => [word, ...word.split("-").slice(1)]);
  return wordsOf(search).every((asked) =>
    shown.some((word) => word.startsWith(asked) && !(/\d$/.test(asked) && /^\d/.test(word.slice(asked.length)))));
}
