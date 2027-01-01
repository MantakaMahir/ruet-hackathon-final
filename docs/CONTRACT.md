# Contract: who builds against what

**FROZEN. Approved by Ismail and Mantaka.** Only Mantaka changes it. City field names are in `city-api.md`.

## 1. Parts

```text
City --events--> web (FastAPI) --saves event--> PostgreSQL <--reads-- pages (Jinja)
                                                    |
City <--lookups, actions-- worker <--next job-------+
                             |
                             +--> AI step (GPT-6): reads and writes text, never acts
```

| Folder | Owner | Holds |
| --- | --- | --- |
| `app/web/` | Mantaka | Sign-in, page routes, screens, styles, `page_data.py` (section 4) |
| `app/web/events.py` | Ismail | `POST /events` and `/health` |
| `app/db/` | Ismail | `schema.sql` (section 2) and the connection |
| `app/worker/` | Ismail | Event handling, case steps, timers, catch-up |
| `app/city/` | Ismail | City API client |
| `app/fraud/` | Mantaka | Gates, score, tracing, amounts, rule choice. No network calls |
| `app/ai/` | Mantaka | Instructions, output shapes, model calls, cost |
| `tests/` | Mobin | Cases and answers |

## 2. Tables

Every run table has `run_key`, our own unique id, because the city repeats `R-1`. Money is whole Taka. Times are city time unless the name ends in `_real`.

| Table | Fields |
| --- | --- |
| `runs` | `run_key`, `city_url`, `city_run_id`, `status`, `starts_at`, `ends_at`, `seconds_per_minute`, `clock_city`, `clock_real`, `last_n` |
| `run_banks` | `run_key`, `bank`, `token`, `connected` |
| `events` | `run_key`, `n`, `kind`, `at`, `payload`, `processed_at_real`, `error`. Unique: `run_key` + `n` |
| `messages` | `run_key`, `message_id`, `at`, `bank`, `customer_id`, `text`, `transfer_ref`, `read_result`, `reply_text`, `reply_status`, `reply_reason`, `reply_sources`, `case_id` |
| `cases` | `run_key`, `case_id`, `victim_bank`, `status`, `outcome`, `stolen_amount`, `frozen_amount`, `confidence`, `urgent`, `unsure`, `unsure_reason`, `message_to_caller`, `report_to_bank`, `opened_at`, `closed_at` |
| `case_banks` | `run_key`, `case_id`, `bank`, `role` (`VICTIM` or `ON_PATH`). Decides who may see the case |
| `steps` | `id`, `run_key`, `case_id`, `at`, `bank` (whose records this step used), `type`, `title`, `reason`, `shared_text`, `document_id`, `evidence`, `confidence`, `points`, `unsure_about`, `result`, `ok` |
| `actions` | `key` (idempotency), `run_key`, `case_id`, `type`, `body`, `account_id`, `amount`, `action_id`, `status` (`READY`, `SENDING`, `UNKNOWN`, `WAITING`, `DONE`, `FAILED`), `sent_at`, `attempts`, `error`, `ready_at`, `result` |
| `jobs` | `id`, `run_key`, `case_id`, `message_id`, `kind`, `payload`, `unique_key`, `due_at_real`, `locked_until_real`, `attempts`, `status`, `last_error`. Every wait, timer and retry |
| `case_keys` | `run_key`, `key` (a checked transfer or victim account), `case_id`. Unique: `run_key` + `key`. Insert before opening a case |
| `evidence` | `run_key`, `evidence_id`, `kind`, `case_id`, `message_id`, `account_id`, `amount`, `read_result`, `at` |
| `stolen_parts` | `run_key`, `account_id`, `case_id`, `theft_ref`, `amount`, `since`. Stolen money on each account now |
| `freezes` | `run_key`, `freeze_id`, `case_id`, `bank`, `account_id`, `amount`, `kind`, `status`, `document_id`, `expires_at` |
| `hops` | `run_key`, `case_id`, `transfer_ref`, `from_account`, `from_bank`, `to_account`, `to_bank`, `amount`, `stolen_amount`, `at`, `hop` |
| `rule_cards` | `run_key`, `document_id`, `section`, `action`, `issuer`, `effective`, `withdrawn_at`, `card`. Copied into each run at its start, so a rule change stays in that run |
| `llm_calls` | `run_key`, `case_id`, `message_id`, `purpose`, `model`, `tokens_in`, `tokens_out`, `cost_usd`, `ms`, `ok` |
| `banks` | `bank`, `status` (`NONE`, `PENDING`, `APPROVED`, `SUSPENDED`). **The admin approves the bank** |
| `users` | `id`, `email`, `password_hash`, `role` (`ADMIN` or `OFFICER`), `bank`, `approved`. First admin comes from environment variables |
| `notices` | `id`, `bank`, `title`, `body`, `created_at_real`, `updated_at_real` |

**Save together:** marking an event processed and adding its next jobs and actions is one database transaction. Tracing takes a lock on the run. One worker process only.

Case cost = calls with that `case_id`, plus calls for its messages.

Passwords are hashed. Phone numbers and one-time codes are never logged, and never saved outside the raw event or action result.

## 3. Routes

| Route | Who | What |
| --- | --- | --- |
| `POST /events` | City key | Save, answer `200` |
| `GET /health` | Anyone | `{"ok": true, "database": true, "worker_seen_seconds_ago": 3}` |
| `GET, POST /login`, `POST /logout`, `GET, POST /signup` | Anyone | Sign-up picks a bank and sets it to `PENDING`. A new officer at an approved bank also waits: `users.approved` is false until the admin approves |
| `GET /admin` | Admin | Banks, activity, failures, cost |
| `POST /admin/banks/{bank}/approve`, `/suspend`, `POST /admin/users/{id}/approve` | Admin | Checked again on every request, so suspending works at once |
| `GET /cases`, `GET /cases/{run_key}/{case_id}` | Admin, approved officer | List and one case |
| `POST /cases/{run_key}/{case_id}/corrections`, `/corrections/{id}/take-back` | Admin, approved officer | Mark a decision as wrong, or take that back. Only accounts of the own bank |
| `GET /messages` | Admin, approved officer | Every message and our reply, also those without a case. Own customers only |
| `GET /notices`, `POST /notices`, `/notices/{id}`, `/notices/{id}/delete` | Approved officer | Own bank only |
| `GET /documents` | Admin, approved officer | Read only |

Errors: `401` wrong key or not signed in (pages redirect to `/login`). `403` pending or suspended. `404` not found, **or not this bank's case**, so we never reveal that it exists. `422` bad form, shown next to the field. `/events` answers `503` if the save failed, so the city sends it again.

## 4. Page data (the screens use these shapes)

`viewer` is the signed-in user. The server applies the bank filter inside these functions, never in the template.

```python
list_cases(viewer) -> [{
  "run_key": "k1", "case_id": "K-1", "opened_at": "23:12", "status": "OPEN",
  "outcome": None, "victim_bank": "BCB", "stolen_amount": 50000,
  "frozen_amount": 30000, "urgent": True, "unsure": True,
  "unsure_reason": "Receiver's bank shows limited records", "llm_cost_usd": 0.0021}]

get_case(viewer, run_key, case_id) -> {
  # every list_cases field, plus:
  "your_role": "VICTIM",
  "hidden_note": None,            # for officers: what is hidden, and why. None for the admin
  "confidence": 75,
  "messages": [{"at": "23:10", "text": "...", "files": [{"name": "...", "what_it_says": "...", "matches_records": False}]}],  # own customers only
  "message_to_caller": "...",     # None for ON_PATH
  "report_to_bank": "...",        # None for ON_PATH
  "steps": [{"at": "23:13", "title": "Asked for a freeze", "reason": "...",
             "document_id": "DOC-ID", "evidence": ["TX-1"],
             "confidence": 75, "points": [{"why": "First receiver of the stolen money", "points": 50}],
             "unsure_about": "...", "result": "Accepted, temporary", "ok": True}],
  "hops": [{"from": "BC-***12", "from_bank": "BCB", "to": "DW-***34",
            "to_bank": "DOEL", "amount": 50000, "stolen_amount": 50000, "at": "23:02"}],
  "freezes": [{"bank": "DOEL", "account": "DW-***34", "amount": 30000,
               "kind": "TEMPORARY", "status": "ACTIVE", "expires_at": "23:40"}],
  "linked_cases": [{"case_id": "K-3", "victim_bank": "NEON", "amount": 20000,  # one entry per shared account
                    "account": "DW-***34", "bank": "DOEL"}]}  # only cases this viewer may open

list_messages(viewer) -> [{"at": "23:20", "bank": "NEON", "text": "...", "reply": "...",
  "reply_status": "SENT", "reason": "Question about opening hours", "sources": ["notice 1"],
  "case_id": None, "llm_cost_usd": 0.0004}]

admin_overview() -> {
  "banks": [{"bank": "BCB", "status": "APPROVED", "open_cases": 2}],
  "users": [{"id": 1, "email": "officer@example.com", "bank": "BCB", "approved": False}],
  "activity": [{"at": "23:13", "bank": "DOEL", "case_id": "K-1", "title": "...", "ok": True}],
  "failures": [{"at": "23:14", "bank": "OHB", "case_id": "K-2", "what": "...", "next": "Checking before retry"}],
  "llm_cost_usd_total": 0.19, "llm_calls_without_price": 2,       # a price we do not know is NULL, not 0
  "llm_cost_without_case": [{"what": "Reading bank documents", "usd": 0.0134}]}

list_notices(viewer) -> [{"id": 1, "title": "...", "body": "...", "updated_at": "..."}]
list_documents(viewer) -> [{"document_id": "...", "issuer": "...", "title": "...", "effective": "...", "in_force": True}]
```

**For an `ON_PATH` viewer:** `messages` is empty, `message_to_caller`, `report_to_bank` and `unsure_reason` are `None`, `hops` shows only hops that touch their bank, and each step shows `shared_text` as its `reason`, without `evidence`, `points` or `unsure_about`, unless that step used their own bank's records. The victim's bank gets the same treatment for steps that used another bank's records. Admin sees everything.

Ids above are made-up examples. Sample data shows a "SAMPLE DATA" label.

## 5. What the AI returns

**Read a message**

```json
{
  "language": "BANGLA | BANGLISH | ENGLISH | MIXED",
  "intent": "REPORT_THEFT | ASK_RELEASE | REQUEST_FREEZE_OTHER | QUESTION | DISPUTE | THANKS | SPAM | UNCLEAR",
  "claims": {"amount": 50000, "time_text": "11 tar dike", "transfer_ids": [], "account_ids": [], "receiver_text": null},
  "story_type": "UNAUTHORISED | TRICKED | GOODS_QUARREL | WRONG_NUMBER | NOT_A_LOSS | UNKNOWN",
  "claims_to_be_someone_else": false,
  "contains_orders_to_system": false,
  "missing": ["TRANSACTION_ID"],
  "quotes": ["exact words that support the intent"],
  "unsure_about": []
}
```

**Read a file:** `{"file_kind", "amount", "date_text", "transfer_ids", "account_ids", "names", "readable", "unsure_about"}`

**Review an unclear case.** Before acting only for cases scoring 40 to 64. At 65 or more, freeze first and review after.

```json
{
  "adjust": -5,
  "theft_explanation": {"text": "...", "evidence": ["TX-1"]},
  "innocent_explanation": {"text": "...", "evidence": ["DW-1"]},
  "rejected_because": "...",
  "needs_person": true,
  "unsure_about": ["..."]
}
```

**Answer a question:** `{"answer", "answered", "document_ids", "quotes", "unsure_about"}`. **Read a bank document:** `{"rules": [...]}`, several rules per document. All values are in `app/ai/shapes.py`.

**Write texts:** `{"message_to_caller", "report_to_bank"}`, from facts that code supplies.

**Code checks after every call:** the shape is valid, every id exists in our records, amounts match the records, `adjust` is between -10 and 10, and a review never lifts a case to 65 or more. A file that does not match the records never counts as evidence. If a check fails or the AI is down, use the code-only path and mark the case unsure.

`needs_person` marks the case for later review. **It never makes the case wait.**

## 6. How the code parts connect

Each part only calls the functions below. Money is `int` Taka. Times are `datetime` with the city's time zone.

```python
# app/fraud/  pure functions, no network, no database
# trace.py
trace_run(thefts, transfers) -> TraceResult
    # thefts:    [{"case_id", "transfer_ref"}]   transfers: [{"ref", "at", "amount", "from_account",
    #            "from_bank", "to_account", "to_bank", "memo"}]  for the whole run
    # result.holdings: {account_id: [{"case_id", "theft_ref", "amount", "since"}]}
    # result.hops:     [{"case_id", "transfer_ref", "from_account", "from_bank", "to_account",
    #                    "to_bank", "amount", "stolen_amount", "at", "hop"}]
# score.py
match_claim(claim, victim_transfers, now) -> {"refs": [...], "total": int, "sure": bool, "why": str}
score_theft(facts) -> Score            # Score(total, points=[{"why", "points"}], capped_by, unsure_about)
score_account(facts) -> Score
innocent_check(account, transfers) -> {"proven": bool, "explanation": str, "evidence": [...], "unsure_about": [...]}
# decide.py
decide(theft_score, account_score, review_adjust=0) -> {"confidence", "action", "reason"}
    # action: FREEZE, TEMPORARY_OR_WATCH, ASK_AND_WATCH, REFUSE
freeze_amount(stolen_here, free_balance, already_frozen_for_case) -> int
decide_release(identity_ok, source_proven, evidence_complete) -> {"action": "RELEASE" | "REFUSE", "reason"}
# rules.py
choose_rule(...)                       # built and tested

# app/ai/steps.py      every async function returns StepResult(data, usage, problems, used_fallback)
#                      usage is a list: one llm_calls row each, two after a retry. problems: mark the case unsure
read_message, read_file, write_texts, answer_question, review_case, read_document

# app/db/connection.py
connect()                              # psycopg connection from DATABASE_URL
# app/db/schema.sql                    # section 2, safe to run twice

# app/web/main.py      creates the FastAPI app and includes app.web.events.router
# app/web/events.py    router with POST /events and GET /health
# app/worker/main.py   python -m app.worker.main
```

Settings, all from `.env`: `DATABASE_URL`, `CITY_URL`, `CITY_KEY`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_CHEAP_MODEL`, `LLM_STRONG_MODEL`, `SESSION_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`.
