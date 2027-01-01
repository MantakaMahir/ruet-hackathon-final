# Contract: who builds against what

**DRAFT. Freezes as soon as Mantaka and Ismail have read it, 9:45 at the latest.** Stack as proposed in `decision.md`. City field names are in `city-api.md`. After the freeze, only Mantaka changes this file.

## 1. Parts

```text
City --events--> web (FastAPI) --saves event--> PostgreSQL <--reads-- pages (Jinja)
                                                    |
City <--lookups, actions-- worker <--next job-------+
                             |
                             +--> AI step (Claude): reads and writes text, never acts
```

| Folder | Owner | Holds |
| --- | --- | --- |
| `app/web/` | Ismail | Event route, sign-in checks, page routes |
| `app/web/templates/`, `app/web/static/` | Mobin | Screens |
| `app/web/page_data.py` | Ismail, Mobin starts it with sample data | The functions in section 4 |
| `app/worker/` | Ismail | Event handling, case steps, timers, catch-up |
| `app/city/` | Ismail | City API client |
| `app/fraud/` | Ismail, rules by Mantaka | Gates, score, tracing, amounts, rule choice. No network calls |
| `app/ai/` | Mantaka | Instructions, output shapes, model calls, cost |
| `tests/` | Mobin | Cases and answers |

## 2. Tables

Every run table has `run_key`, our own unique id, because the city repeats `R-1`. Money is whole Taka. Times are city time unless the name ends in `_real`.

| Table | Fields |
| --- | --- |
| `runs` | `run_key`, `city_run_id`, `status`, `starts_at`, `ends_at`, `seconds_per_minute`, `last_n` |
| `run_banks` | `run_key`, `bank`, `token`, `connected` |
| `events` | `run_key`, `n`, `kind`, `at`, `payload`, `processed_at_real`, `error`. Unique: `run_key` + `n` |
| `messages` | `run_key`, `message_id`, `bank`, `customer_id`, `text`, `transfer_ref`, `read_result`, `reply_text`, `reply_status`, `case_id` |
| `cases` | `run_key`, `case_id`, `victim_bank`, `status`, `outcome`, `stolen_amount`, `frozen_amount`, `confidence`, `urgent`, `unsure`, `unsure_reason`, `message_to_caller`, `report_to_bank`, `opened_at`, `closed_at` |
| `case_banks` | `run_key`, `case_id`, `bank`, `role` (`VICTIM` or `ON_PATH`). Decides who may see the case |
| `steps` | `id`, `run_key`, `case_id`, `at`, `bank` (null = victim's bank only), `type`, `title`, `reason`, `document_id`, `evidence`, `unsure_about`, `result`, `ok` |
| `actions` | `key` (idempotency), `run_key`, `case_id`, `type`, `body`, `action_id`, `status` (`SENDING`, `UNKNOWN`, `WAITING`, `DONE`, `FAILED`), `ready_at`, `result` |
| `freezes` | `run_key`, `freeze_id`, `case_id`, `bank`, `account_id`, `amount`, `kind`, `status`, `document_id`, `expires_at` |
| `hops` | `run_key`, `case_id`, `transfer_ref`, `from_account`, `from_bank`, `to_account`, `to_bank`, `amount`, `stolen_amount`, `at`, `hop` |
| `rule_cards` | `document_id`, `run_key` (null = library), `issuer`, `effective`, `replaces`, `withdrawn`, `card`, `source_text` |
| `llm_calls` | `run_key`, `case_id`, `message_id`, `purpose`, `model`, `tokens_in`, `tokens_out`, `cost_usd`, `ms`, `ok` |
| `users` | `id`, `email`, `password_hash`, `role` (`ADMIN` or `OFFICER`), `bank`, `status` (`PENDING`, `APPROVED`, `SUSPENDED`) |
| `notices` | `id`, `bank`, `title`, `body`, `created_at_real`, `updated_at_real` |

Passwords are hashed. Phone numbers and one-time codes are never logged, and never saved outside the raw event or action result.

## 3. Routes

| Route | Who | What |
| --- | --- | --- |
| `POST /events` | City key | Save, answer `200` |
| `GET /health` | Anyone | `{"ok": true, "database": true, "worker_seen_seconds_ago": 3}` |
| `GET, POST /login`, `POST /logout`, `GET, POST /signup` | Anyone | New officers start as `PENDING` |
| `GET /admin` | Admin | Banks, activity, failures, cost |
| `POST /admin/users/{id}/approve`, `/suspend` | Admin | Changes `status` |
| `GET /cases`, `GET /cases/{run_key}/{case_id}` | Admin, approved officer | List and one case |
| `GET /notices`, `POST /notices`, `/notices/{id}`, `/notices/{id}/delete` | Approved officer | Own bank only |
| `GET /documents` | Admin, approved officer | Read only |

Errors: `401` wrong key or not signed in (pages redirect to `/login`). `403` pending or suspended. `404` not found, **or not this bank's case**, so we never reveal that it exists. `422` bad form, shown next to the field. `/events` answers `503` if the save failed, so the city sends it again.

## 4. Page data (Mobin builds on these shapes)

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
  "hidden_note": None,            # for ON_PATH: what is hidden, and why
  "customer_message": "...",      # None for ON_PATH
  "message_to_caller": "...",     # None for ON_PATH
  "report_to_bank": "...",
  "steps": [{"at": "23:13", "title": "Asked for a freeze", "reason": "...",
             "document_id": "DOC-ID", "evidence": ["TX-1"],
             "unsure_about": "...", "result": "Accepted, temporary", "ok": True}],
  "hops": [{"from": "BC-***12", "from_bank": "BCB", "to": "DW-***34",
            "to_bank": "DOEL", "amount": 50000, "stolen_amount": 50000, "at": "23:02"}],
  "freezes": [{"bank": "DOEL", "account": "DW-***34", "amount": 30000,
               "kind": "TEMPORARY", "status": "ACTIVE", "expires_at": "23:40"}],
  "linked_cases": ["K-3"]}        # only cases this viewer may open

admin_overview() -> {
  "users": [{"id": 1, "email": "officer@example.com", "bank": "BCB", "status": "PENDING"}],
  "activity": [{"at": "23:13", "bank": "DOEL", "case_id": "K-1", "title": "...", "ok": True}],
  "failures": [{"at": "23:14", "bank": "OHB", "case_id": "K-2", "what": "...", "next": "Checking before retry"}],
  "llm_cost_usd_total": 0.19}

list_notices(viewer) -> [{"id": 1, "title": "...", "body": "...", "updated_at": "..."}]
list_documents(viewer) -> [{"document_id": "...", "issuer": "...", "title": "...", "effective": "...", "in_force": True}]
```

Ids above are made-up examples. Sample data shows a "SAMPLE DATA" label.

## 5. What the AI returns

**Read a message**

```json
{
  "language": "BANGLA | BANGLISH | ENGLISH | MIXED",
  "intent": "REPORT_THEFT | ASK_RELEASE | REQUEST_FREEZE_OTHER | QUESTION | DISPUTE | SPAM | UNCLEAR",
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

**Review an unclear case.** Only for cases scoring 40 to 79.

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

**Write texts:** `{"message_to_caller", "report_to_bank"}`, from facts that code supplies.

**Code checks after every call:** the shape is valid, every id exists in our records, amounts match the records, `adjust` is between -10 and 10, and a review never lifts a case to 65 or more. If a check fails or the AI is down, use the code-only path and mark the case unsure.

`needs_person` marks the case for later review. **It never makes the case wait.**
