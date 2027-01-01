// The shape of every answer of app/web/api.py. Money is whole Taka. Times are ready to show.

export type Session = {
  state: "signed_out" | "waiting" | "suspended" | "ok";
  viewer: { email: string; bank: string | null; admin: boolean; sample_loaded: boolean } | null;
  csrf: string;
};

export type OutcomeCode = "RECOVERED" | "PARTIAL" | "LOST" | "REJECTED" | "DUPLICATE" | "RELEASED" | "RELEASE_REFUSED";

/** All three are null while the case is open. */
export type Outcome = { outcome: OutcomeCode | null; outcome_word: string | null; outcome_text: string | null };

export type CaseSummary = Outcome & {
  run_key: string;
  run_id: string | null;
  case_id: string;
  opened_at: string | null;
  run_over: boolean;
  victim_bank: string | null;
  only_reported: boolean;
  stolen_amount: number | null;
  frozen_amount: number;
  urgent: boolean;
  unsure: boolean;
  unsure_reason: string | null;
  llm_cost_usd: number;
};

/** GET /api/cases */
export type CaseRow = CaseSummary & { linked: boolean };

export type Correction = { id: number; who: string; email: string | null; at: string; says: string; why: string };
export type UsedCorrection = {
  followed: boolean | null;
  who: string;
  at: string;
  says: string;
  why: string;
  taken_back: boolean;
  case: { run_key: string; case_id: string; run_id: string | null } | null;
};

export type Step = {
  id: number;
  at: string | null;
  title: string;
  reason: string | null;
  document_id: string | null;
  evidence: string[];
  confidence: number | null;
  unsure_about: string | null;
  result: string | null;
  ok: boolean | null;
  points: { points: number; why: string }[];
  used: UsedCorrection | null;
  /** Only on the newest decision about an account that the viewer may correct. */
  decision: { account_id: string; correction: Correction | null } | null;
};

export type Hop = {
  at: string | null;
  from: string | null;
  from_bank: string | null;
  to: string | null;
  to_bank: string | null;
  amount: number;
  stolen_amount: number;
};

export type MapBox = {
  bank: string | null;
  account: string | null;
  /** AGAIN: the money comes back to this account at a later step, whose number is in `again`. */
  state: "CASH" | "AGAIN" | "FROZEN" | "SENT" | "PASSED_ON" | "NOT_FROZEN";
  amount: number | null;
  again: number | null;
};
export type MapArrow = {
  amount: number;
  payments: number;
  cash: boolean;
  text: string;
  from: [column: number, row: number];
  to: [column: number, row: number];
};
export type MoneyMap = { headings: string[]; columns: MapBox[][]; arrows: MapArrow[] };

export type CaseMessage = {
  at: string | null;
  text: string;
  reply: string | null;
  files: { name: string; what_it_says: string; matches_records: boolean | null }[];
  questions: { question: string; answer: string | null; note: string | null }[];
};

/** GET /api/cases/{run_key}/{case_id} */
export type Case = CaseSummary & {
  on_path: boolean;
  sureness: string;
  /** Doubts that come from corrections. The others are in `steps[].unsure_about`. */
  doubts: string[];
  hidden_note: string | null;
  confidence: number | null;
  message_to_caller: string | null;
  report_to_bank: string | null;
  hidden_link: boolean;
  messages: CaseMessage[];
  steps: Step[];
  hops: Hop[];
  freezes: { bank: string; account: string; amount: number; kind: string; status: string; expires_at: string | null }[];
  money_map: MoneyMap | null;
  linked_cases: { case_id: string; victim_bank: string | null; amount: number; account: string; bank: string | null }[];
};

/** GET /api/messages */
export type Message = {
  at: string | null;
  bank: string | null;
  text: string;
  reply: string | null;
  final: string | null;
  reply_status: string | null;
  reason: string | null;
  sources: string[];
  run_key: string;
  case_id: string | null;
  llm_cost_usd: number;
};

/** GET /api/documents, and with `text` GET /api/documents/{document_id} */
export type BankDocument = { document_id: string; issuer: string; title: string; effective: string; in_force: boolean };
export type BankDocumentText = BankDocument & { text: string };

/** GET /api/notices */
export type Notice = { id: number; title: string; body: string; updated_at: string };

/** GET /api/admin */
export type Admin = {
  banks: { bank: string; status: "NONE" | "PENDING" | "APPROVED" | "SUSPENDED"; open_cases: number }[];
  users: { id: number; email: string; bank: string; approved: boolean }[];
  activity: { at: string | null; bank: string | null; case_id: string | null; title: string; ok: boolean | null }[];
  failures: { at: string | null; bank: string | null; case_id: string | null; what: string; next: string }[];
  llm_cost_usd_total: number;
  llm_calls_without_price: number;
  llm_cost_without_case: { what: string; usd: number }[];
  cases: (Outcome & { run_key: string; run_id: string | null; case_id: string; llm_cost_usd: number })[];
};

/** GET /api/method. The last item of an account or design row is the number of its source, or null for our own choice. */
export type Method = {
  bars: { freeze: number; temporary: number; ask: number; no_sign: number; review: number };
  theft: [points: number, sign: string, why: string][];
  account: [points: number, sign: string, why: string, source: number | null][];
  design: [choice: string, found: string, source: number | null][];
  tried: [bar: string, right: string, money: string][];
  sources: Record<string, [name: string, link: string]>;
};
