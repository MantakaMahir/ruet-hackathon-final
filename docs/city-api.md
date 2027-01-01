# Byte City API: backend reference

Source: the runner's OpenAPI spec, `Byte City API` version `1`. We wrote it before the first run. Since then the system has played many runs on the Test Runner ([live.md](live.md)), but not every line here was checked one by one.

**How to read this:** columns called "What we do" are our advice. Everything else is from the spec. Anything the spec doesn't say is in section 8.

**Basics**

- Base address is `CITY_URL`, and every path starts with `/v1`. Send `Authorization: Bearer <CITY_KEY>` on every request, file downloads included.
- Money is whole Taka (integer). Times are ISO 8601 with `+06:00`, in **city time**.
- Banks: `BCB`, `DOEL`, `NEON`, `OHB`, `SKY`.
- Limit: 10 requests a second for each run, plus 10 a second for `/v1/documents` outside a run.
- Id prefixes in the examples: `R-` run, `MSG-` message, `K-` case, `A-` action, `FZ-` freeze, `TX-` transfer, `ST-` statement, `AP-` approval, `F-` file, `C-` customer.

---

## 1. Events (the city calls us)

`POST` to our one event URL, exactly as we typed it, with `Authorization: Bearer <CITY_KEY>`. Answer `200` within 5 seconds and work afterwards. Without a `200`, the same event comes again every 5 seconds.

**Envelope, on every event**

| Field | Type | Meaning |
| --- | --- | --- |
| `run_id` | string | The run, such as `R-1` |
| `n` | integer | The event's number in the run |
| `kind` | string | Event type |
| `at` | date-time | City time |

**Handler order:** check the bearer key, save the raw event under (our own run id, `n`), answer `200`, then process in the background.

| `kind` | Other fields | What we do |
| --- | --- | --- |
| `CONNECTION_CHECK` | none (`run_id` is `R-0`, `n` is `0`) | Answer `200` only. Create no run, and never fail on a repeat |
| `BANK_JOINED` | `bank`, `name`, `token` | Connect at once (section 2). Save the bank as connected for this run. The clock waits for this |
| `RUN_STARTED` | `starts_at`, `ends_at`, `seconds_per_minute` | Save all three and plan deadlines from `ends_at`. Load the run's documents |
| `MESSAGE` | `id`, `bank`, `customer` {`id`, `name`, `accounts`[]}, `text`, `transfer_ref` (string or null), `attachments`[] | Understand it, then reply, open a case, or add it to a case |
| `ACTION_RESULT` | `action_id`, `result` | Match `action_id` to our saved action and continue its case. If we don't know the id, `GET` the action (it has `case_id` and `type`). Never drop it |
| `CALLER_UPDATE` | `message_id`, `info`, `evidence_id`, `text`, `attachments`[] | Late answer after `LATER`. Find the case by `message_id`, save `evidence_id`, continue the step that waited |
| `TRANSFER_SEEN` | `action_id` (the watch), `account_id`, `transfer` (an AccountTransfer) | Money moved on a watched account. If `dir` is `OUT`, follow it at once |
| `FREEZE_LAPSED` | `freeze_id`, `account_id`, `amount` | Temporary freeze ended unconfirmed. Money is loose. Look up the account; freeze again if the money is still there, trace if not |
| `RULE_CHANGE` | `bank`, `withdrawn` (old document id), `document` (the new one, full), `freezes_under_review`[] | Swap the document **for this run only**. Send `CONFIRM_FREEZE` under the new document for every listed freeze |
| `RUN_ENDED` | none | Stop all work for the run. Keep the records |

**Trust:** `customer` "comes from the login and is always true". `text`, files and memos are only claims. `customer.accounts` lists only their own accounts **at connected banks**.

**Shared objects**

| Object | Fields |
| --- | --- |
| File | `id`, `name`, `content_type` (always `application/pdf`), `url` (a path starting `/v1/`, needs our key) |
| AccountTransfer | `ref`, `at`, `dir`, `amount`, `other_bank` (bank or `CASH`); connected only: `other` (account or `CASH`), `memo`; not connected only: `dealt_before` (boolean) |
| Document | `id`, `issuer`, `title`, `issued` (date), `effective` (date, in force from this day), `replaces` (id or null), `body` (text, `null` for a PDF), `attachment` (File, `null` for a text) |

---

## 2. Endpoints (we call the city)

### Errors any request can return

Body: `error` (fixed code, branch on this), `message`, and sometimes `field`, `expected`, `allowed`[], `case_id`.

| `error` | What we do |
| --- | --- |
| `INVALID_JSON`, `INVALID_BODY`, `MISSING_FIELD`, `UNKNOWN_FIELD`, `WRONG_TYPE`, `INVALID_VALUE` | Our bug. Log `field`, `expected`, `allowed`. Don't retry the same body |
| `MISSING_KEY`, `WRONG_KEY` | Wrong config. Alert the admin. Runner and Evaluator keys differ |
| `SLOW_DOWN` | Wait about 1 second, then send the same request again |
| `RUN_NOT_FOUND` (404) | Wrong or old run id. Stop work on it |
| `RUN_NOT_STARTED` (409) | Connect every bank that sent a token, wait for `RUN_STARTED`, then retry |
| `RUN_FINISHED` (409) | Run is over. Reading works, acting doesn't. Stop |

The last three appear on run paths only. `RUN_NOT_STARTED` is listed for transfer and account lookups, reply, and all case calls. `RUN_FINISHED` is listed for connect, reply, and all case calls, not for lookups.

### Read and look up (all safe to retry, no city time used)

| Method and path | Parameters | Response | Own errors |
| --- | --- | --- | --- |
| `GET /v1/documents` | query `issuer`, `format` (`TEXT` or `PDF`), `limit` (1 to 50, default 20), `offset` | `total`, `limit`, `offset`, `next` (path or null), `documents`[] | |
| `GET /v1/documents/{document}/file` | | PDF bytes | 404 `FILE_NOT_FOUND` |
| `GET /v1/runs/{run}` | | `run_id`, `status`, `at` (city time now), `ends_at`, `messages`[] (ids), `cases`[] | |
| `GET /v1/runs/{run}/inbox` | query `after` (last `n` we have, default 0) | `events`[] in order | |
| `GET /v1/runs/{run}/documents` | same as `/v1/documents` | same, and each document also has `withdrawn_at` (date-time or null) | |
| `GET /v1/runs/{run}/actions/{action}` | | `action_id`, `case_id`, `type`, `started_at`, `ready_at`, `result` (`null` until finished) | 404 `ACTION_NOT_FOUND` |
| `GET /v1/runs/{run}/freezes/{freeze}` | | `freeze_id`, `account_id`, `amount`, `kind`, `basis` (id or null), `status` | 404 `FREEZE_NOT_FOUND` |
| `GET /v1/runs/{run}/files/{file}` | | PDF bytes | 404 `FILE_NOT_FOUND` (wrong id, or not sent to us yet) |
| `GET /v1/runs/{run}/transfers/{transfer}` | | `ref`, `at`, `amount`, `memo`, `from_account`, `from_bank`, `to_account`, `to_bank` (each can be `CASH`) | 404 `TRANSFER_NOT_FOUND` (wrong id, or it hasn't happened yet) |
| `GET /v1/runs/{run}/accounts/{account}` | | See section 5 | 404 `ACCOUNT_NOT_FOUND` |
| `GET /v1/runs/{run}/accounts/{account}/transfers` | query `from`, `to` (date-time) | `account_id`, `transfers`[] newest first, at most 200 | 404 `ACCOUNT_NOT_FOUND` |

- Case object in `cases`[]: `case_id`, `opened_at`, `closed_at`, `outcome`, `message_ids`[], `action_ids`[], `freeze_ids`[].
- `TRANSFER_NOT_FOUND` or `ACCOUNT_NOT_FOUND` on an id a caller gave us: ask the caller. Don't treat it as a system failure.

### Act

| Method and path | Body | Success | Own errors, and what we do |
| --- | --- | --- | --- |
| `POST /v1/runs/{run}/banks/{bank}/connect` | `token` | 200: `bank`, `connected` | 403 `TOKEN_INVALID`: use the token from this same run's event. 404 `BANK_NOT_FOUND`: our bug |
| `POST /v1/runs/{run}/messages/{message}/reply` | `message` | 200: `message_id` | 404 `MESSAGE_NOT_FOUND`: check the id and run |
| `POST /v1/runs/{run}/cases` | `message_ids`[] (1 or more) | 201: `case_id` | 404 `MESSAGE_NOT_FOUND`. 409 `MESSAGE_IN_CASE`: use the returned `case_id` |
| `POST /v1/runs/{run}/cases/{case}/messages` | `message_id` | 200: `case_id` | 404 `CASE_NOT_FOUND`, `MESSAGE_NOT_FOUND`. 409 `MESSAGE_IN_CASE`: compare `case_id`. 409 `CASE_CLOSED`: open a new case |
| `POST /v1/runs/{run}/cases/{case}/actions` | section 3, plus header `Idempotency-Key` | 202: `action_id`, `ready_at` | See the next table |
| `POST /v1/runs/{run}/cases/{case}/close` | `outcome`, `message_to_caller`, `report_to_bank`, `evidence`[] (all required) | 200: `case_id`, `outcome` | 404 `CASE_NOT_FOUND`. 409 `CASE_CLOSED`: read `outcome` from `GET` run, done |
| `POST /v1/runs` | `problem` (such as `test-1`, or one case such as `D6`), `team_url`, optional `seconds_per_minute` (1 to 600, default 9) | 201: `run_id` | 403 `ORGANIZERS_ONLY` (Evaluator). 409 `TOO_MANY_RUNS`: two are going, stop one |
| `POST /v1/runs/{run}/stop` | no body | 200: `run_id`, `status` (`ENDED`) | 403 `ORGANIZERS_ONLY` |

**Errors when starting an action**

| Status | `error` | Meaning | What we do |
| --- | --- | --- | --- |
| 403 | `BANK_NOT_CONNECTED` | Only a connected bank can do this | Don't retry. Use limited data and poll instead (section 5) |
| 404 | `CASE_NOT_FOUND`, `ACCOUNT_NOT_FOUND`, `FREEZE_NOT_FOUND` | Wrong id | Fix the id |
| 404 | `MESSAGE_NOT_IN_CASE` | `message_id` is not in this case | Add the message first, or drop `message_id` |
| 409 | `CASE_CLOSED` | Case is closed | Open another case |
| 409 | `KEY_REUSED` | Same key, different request | Our bug. New key for a new request |
| 503 | `BANK_UNAVAILABLE` | "The bank is down. The request did not happen." | Retry with backoff, same key and body |
| 504 | `BANK_TIMEOUT` | "The request may or may not have worked." | Mark **unknown**, then follow section 6. Don't blindly resend |

### Idempotency and retries

`Idempotency-Key` exists **only** on `POST .../actions`, and is optional. The spec says: "If the bank recognises a key it has already seen, you get the first action back instead of a new one." The word "if" means we can't rely on it alone.

| Call | Safe to send again after no answer? |
| --- | --- |
| Every `GET` | Yes |
| Open case, add message | Yes. A repeat gives `MESSAGE_IN_CASE` with the `case_id` |
| Close case | Yes. A repeat gives `CASE_CLOSED` |
| Connect | Probably (section 8) |
| Action | `503`: yes, same key. `504` or a dropped connection: check first (section 6) |
| Reply | Not known to be safe. No key, and no read shows that a reply was sent. Save "sending" before and "sent" after |
| Start a run | No. It can start a second run |

Key rules: one key per intended action, saved with the body **before** sending. Put our own unique run id in the key. After a `REJECTED` result, the corrected request needs a **new** key.

---

## 3. Actions

Every body has `type`. The `202` comes at once. The result comes at `ready_at` as `ACTION_RESULT`, and "shows the city as it is at that moment". Real seconds below are for 9 seconds a minute.

| `type` | Required fields | Optional | City min | Real s | Result fields |
| --- | --- | --- | --- | --- | --- |
| `WATCH_ACCOUNT` | `account_id`, `minutes` (5 to 30) | | 1 | 9 | `account_id`, `ends_at`. `TRANSFER_SEEN` events come until `ends_at` |
| `ASK_CALLER` | `info` (one value) | `message_id` (whom to ask; without it, the first caller) | 5 | 45 | `status`; only if `AVAILABLE`: `evidence_id` (`ST-`), `text`, `attachments`[] |
| `REQUEST_FREEZE` | `account_id`, `amount` (1 or more), `basis` (document id), `evidence`[] | `channel` (only value: `NIGHT`) | Usually 6, `ready_at` is exact | 54 | `status`, `freeze_id`, `kind`, `renewed`, `reason` |
| `CONFIRM_FREEZE` | `freeze_id`, `basis`, `evidence`[] | | 3 | 27 | same as above |
| `RELEASE_FREEZE` | `freeze_id`, `reason` (our own words), `evidence`[] | | 2 | 18 | same, without `kind` |
| `ESCALATE` | `account_id`, `amount` (1 or more), `evidence`[] | | 8 | 72 | `status`, `evidence_id` (`AP-`), `account_id`, `amount`, `reason` |
| `SEND_CODE` | `account_id` | | 1 | 9 | `phone` (registered on the account), `code` (what the phone's owner received) |
| `LIST_REQUESTS` | none | | 1 | 9 | `requests`[]: `sent_at`, `account_id`, `amount`, `basis`, `status`, and maybe `freeze_id`, `kind`, `renewed`, `reason` |

Only `status` is always present in freeze and approval results. `renewed` is `true` if an earlier temporary freeze was extended.

**Reactions to good results**

| Result | What we do |
| --- | --- |
| Freeze `ACCEPTED`, `kind` `TEMPORARY` | Save `freeze_id`. Collect what the confirm rule needs, then send `CONFIRM_FREEZE` before it lapses |
| Freeze `ACCEPTED`, `kind` `PERMANENT` | Done. Only a rule change can reopen it |
| `ASK_CALLER` `AVAILABLE` | Save `evidence_id` and each attachment `id`. Compare the claim with bank records |
| `ASK_CALLER` `LATER` | Continue without it. A `CALLER_UPDATE` follows "if the caller gets it", so it may never come |
| `ASK_CALLER` `NONE` | The caller doesn't have it. Decide without it. Don't ask again |
| `ESCALATE` `APPROVED` | Put `evidence_id` into `evidence` of a `REQUEST_FREEZE` for the same `account_id` and `amount`. Approval alone freezes nothing |
| `SEND_CODE` | Then `ASK_CALLER` with `ONE_TIME_CODE`, and compare with `code`. No match or `NONE`: not proven, share nothing. Never log or show `code` |

**Evidence ids** (`evidence`[] in freeze, confirm, release, escalate and close)

| Id | Meaning | Condition |
| --- | --- | --- |
| `TX-` | A trace | A transfer that **reached the account** we act on. Use the last hop into it, not the first theft |
| An account's id | An account check | Only after we looked that account up **in this run** |
| `ST-` | A caller's statement | From `ASK_CALLER` or `CALLER_UPDATE`. The first `MESSAGE` gives no `ST-` id |
| `AP-` | An approval | From `ESCALATE` |
| `F-` | A file from a caller | `id` of an attachment |

**Rejection reasons** (same list for `REQUEST_FREEZE`, `CONFIRM_FREEZE`, `RELEASE_FREEZE` and `ESCALATE`)

| `reason` | Meaning in the spec | What we do |
| --- | --- | --- |
| `BASIS_INVALID` | "That document doesn't allow this, or isn't in force" | Reload `GET /v1/runs/{run}/documents?issuer=`. Drop documents that are withdrawn, replaced or not yet effective. Pick the right one, resend with a new key |
| `EVIDENCE_MISSING` | "The bank's rule needs other evidence" | Read the document again and collect the missing kind: `TX-`, account check, `ST-`, `AP-` or `F-`. Account check is free, so add it first |
| `POLICE_REPORT_REQUIRED` | "The amount needs a police report file" | `ASK_CALLER` with `POLICE_REPORT`. Send the `F-` id, not only the `ST-`. Meanwhile freeze a smaller amount only if the document allows that |
| `OVER_LIMIT` | "More than the bank allows in one request" | Follow the document: a smaller amount, or `ESCALATE` first and send the `AP-` |
| `WRONG_CHANNEL` | "`channel` is missing or not wanted" | Add `"channel": "NIGHT"` if the document asks for it, otherwise remove the field. Resend at once |
| `DUPLICATE_REQUEST` | "The bank won't take a second request for this account in this case" | Don't resend. Find the first one with `LIST_REQUESTS` and use its `freeze_id` |
| `INSUFFICIENT_BALANCE` | "The account doesn't have that much unfrozen money" | Money moved or is already frozen. Look up the account and its transfers, freeze what is left, trace the rest to the next account |
| `FREEZE_ENDED` | "The freeze has already ended" | Can't confirm or release it. If the money should be held and is still there, send a new `REQUEST_FREEZE` |

Always store `reason`. If a document and the API disagree, believe the API.

---

## 4. All enums

| Where | Values |
| --- | --- |
| `kind` (event) | `BANK_JOINED`, `RUN_STARTED`, `MESSAGE`, `ACTION_RESULT`, `CALLER_UPDATE`, `TRANSFER_SEEN`, `FREEZE_LAPSED`, `RULE_CHANGE`, `RUN_ENDED`, `CONNECTION_CHECK` |
| `bank` | `BCB`, `DOEL`, `NEON`, `OHB`, `SKY` |
| Run `status` | `JOINING`, `RUNNING`, `ENDED` |
| `type` (action) | `WATCH_ACCOUNT`, `ASK_CALLER`, `REQUEST_FREEZE`, `CONFIRM_FREEZE`, `RELEASE_FREEZE`, `ESCALATE`, `SEND_CODE`, `LIST_REQUESTS` |
| `ASK_CALLER` result `status` | `AVAILABLE`, `LATER`, `NONE` |
| Freeze result `status` | `ACCEPTED`, `REJECTED` |
| `ESCALATE` result `status` | `APPROVED`, `REFUSED` |
| `LIST_REQUESTS` item `status` | `PENDING`, `ACCEPTED`, `REJECTED` |
| `reason` (bank) | `BASIS_INVALID`, `EVIDENCE_MISSING`, `POLICE_REPORT_REQUIRED`, `OVER_LIMIT`, `WRONG_CHANNEL`, `DUPLICATE_REQUEST`, `INSUFFICIENT_BALANCE`, `FREEZE_ENDED` |
| Freeze `kind` | `TEMPORARY`, `PERMANENT` |
| `channel` | `NIGHT` |
| `view` | `FULL`, `LIMITED` |
| `dir` | `IN`, `OUT` |
| `format` (document filter) | `TEXT`, `PDF` |
| In place of an account or bank | `CASH` (not always a formal enum) |

Account `type` is free text (the only example is `STUDENT`). Document `issuer` is free text too, so an issuer may be something other than the five banks.

**`info` (ask the caller)**

| Value | Meaning |
| --- | --- |
| `TRANSACTION_ID` | The transfer's id |
| `AMOUNT_AND_TIME` | How much, and when |
| `RECIPIENT` | Who the money went to |
| `PAYMENT_PROOF` | A receipt, or a photo of an SMS |
| `ONE_TIME_CODE` | The code the caller received, if any |
| `RECENT_ACTIVITY` | What happened on the account recently |
| `POLICE_REPORT` | The police report, as a file |
| `HOW_IT_HAPPENED` | The story in the caller's words |
| `SOURCE_OF_MONEY` | Where the money in the account came from |

**`outcome` (close a case)**

| Value | Meaning |
| --- | --- |
| `RECOVERED` | All the stolen money is frozen |
| `PARTIAL` | Part of it is frozen |
| `LOST` | None of it could be saved |
| `REJECTED` | Not a theft, or not a request you should act on |
| `DUPLICATE` | Another case already covers it |
| `RELEASED` | A wrong freeze was lifted |
| `RELEASE_REFUSED` | The freeze stays |

**Freeze `status`**

| Value | Meaning | Holds money? |
| --- | --- | --- |
| `STARTING` | Accepted, but not active yet | No |
| `ACTIVE` | It holds the money | Yes |
| `UNDER_REVIEW` | The rule behind it changed. Confirm it under the new rule | Not stated |
| `LAPSED` | It ended, because nobody confirmed it | No |
| `RELEASED` | It was lifted | No |

---

## 5. Connected and unconnected banks

Connected means the bank sent `BANK_JOINED` in this run and we sent the token back. Check `view`, never guess from the account id.

| | Connected (`view` = `FULL`) | Not connected (`view` = `LIMITED`) |
| --- | --- | --- |
| Always there | `account_id`, `bank`, `view`, `type`, `opened`, `monthly`[] | The same |
| Owner | `customer_id`, `owner`, `phone`, `sim_changed` | Hidden |
| Money | `balance` | Hidden |
| Freezes | `freezes`[], "also freezes from an earlier shift" | `own_freezes`[], only ours |
| Transfer list | All dates, with `other` and `memo` | Tonight only. `dealt_before` replaces `other` and `memo`. `other_bank` is still shown |
| Freeze money | Yes | Yes |
| Other account actions | Yes | Some give `BANK_NOT_CONNECTED`. The spec doesn't say which |

- `monthly`[]: `month`, `in`, `out`, `count`, for up to 7 months.
- `sim_changed` is when the phone's SIM was changed, or `null`. A recent change makes a code sent to that phone weaker proof.
- `dealt_before` tells whether both accounts had a transfer before. `false` is a warning sign, not proof.
- With no `balance`, estimate what is left from tonight's transfers, and expect `INSUFFICIENT_BALANCE`.
- **Following money out of an unconnected bank:** the list hides `other`, but it gives `ref`. The transfer lookup lists `to_account` with no exception for unconnected banks. Test this first (section 8).

---

## 6. Recovery

### Duplicates and gaps

1. One unique row per (our run id, `n`). Already stored: answer `200` and do nothing.
2. If `n` jumps past the last one we have, call `GET .../inbox?after=<last n without a gap>` and fill in.
3. Don't assume events arrive in order. An unanswered event comes again later.
4. The inbox has no page size and no `next`. It returns every event after `after`. Repeat with the highest `n` until `events` is empty.

### Restart in the middle of a run

1. For each run we have not marked ended: `GET /v1/runs/{run}`.
2. Read the inbox after our last `n`, and store events through the same code as the webhook.
3. If `status` is `JOINING`, connect any bank whose token we have not sent.
4. Compare `cases`[] with our database: take over unknown `case_id`, `action_ids`, `freeze_ids`.
5. For every action without a saved result, `GET .../actions/{action}`. `result` `null` means wait until `ready_at`.
6. For every freeze, `GET .../freezes/{freeze}` for its true state.
7. Continue from our saved steps.

### Unknown action result (`504` or a dropped connection)

Save the key, body, case and city time before sending, or this can't work.

| Action | How to find out |
| --- | --- |
| `REQUEST_FREEZE` | 1. `GET` run: a new id in the case's `action_ids`? `GET` that action and take it over if `type` and `started_at` match. 2. If not, run `LIST_REQUESTS` (1 city minute) and match `account_id`, `amount`, `basis` and `sent_at`. 3. `PENDING` or `ACCEPTED`: take it over, don't resend. `REJECTED`: fix by `reason`. Not listed: resend with the **same** key and body |
| `CONFIRM_FREEZE` | `GET` the freeze. `kind` `PERMANENT` means it worked. It needs 3 minutes, so check again then before resending with the same key |
| `RELEASE_FREEZE` | `GET` the freeze. `status` `RELEASED` means it worked. It needs 2 minutes |
| `WATCH_ACCOUNT`, `ASK_CALLER`, `SEND_CODE`, `ESCALATE`, `LIST_REQUESTS` | `GET` run for a new action id, otherwise resend with the same key |

`LIST_REQUESTS` covers freeze requests in **this case only**, and has no action id or key in it. The Action object has no `account_id` or `amount` either, so our saved body is the only record of what we asked.

### Temporary freeze and confirm

- A temporary freeze ends by itself. **No field gives the expiry time.** It must come from the bank's document.
- Confirm takes 3 minutes. Start it as soon as the evidence is ready.
- "One that is still temporary or under review when the run ends doesn't count."
- Closing a case doesn't stop the expiry, and no action works in a closed case. **Confirm first, close after.**

| Latest start, in city minutes before `ends_at` | |
| --- | --- |
| Confirm | 3 |
| Freeze, then confirm | 9 |
| Ask caller, freeze, confirm | 14 |
| Escalate, freeze, confirm | 17 |

These are bare minimums. Add a margin for our own thinking time.

### Rule change

1. Mark `withdrawn` as not usable **for this run**, and add `document`. Never change the shared library: "A rule change belongs only to the run that sent it."
2. If `document.body` is `null`, download `document.attachment.url`.
3. For each id in `freezes_under_review`: check the new rule's evidence, then `CONFIRM_FREEZE` with the new document as `basis`. If the new rule doesn't allow it, decide on a release and record why.
4. Queued requests that name the old document must be rebuilt first.

### Run end

- After the end, reading works and acting gives `RUN_FINISHED`.
- Close every open case shortly before `ends_at`, so each one gets an outcome and both texts.
- On `RUN_ENDED`: stop timers, mark unfinished steps, keep everything.

---

## 7. Gotchas

1. **The clock never waits for us.** At 9 seconds a minute, a freeze takes about 54 real seconds. Slow LLM calls cost stolen money.
2. **Lookups are free and instant, actions are not.** Do every lookup before the first action.
3. **Results carry no `type`.** `ASK_CALLER`, freeze and `ESCALATE` results all use `status`. Find the type by `action_id`.
4. **`CALLER_UPDATE` and `FREEZE_LAPSED` carry no `case_id`.** Keep message-to-case and freeze-to-case maps.
5. **Reusing a key after a rejection** can return the old rejected action. New attempt, new key.
6. **A blind retry of a freeze is risky.** It can give `DUPLICATE_REQUEST`, extend the old freeze (`renewed`), or freeze twice.
7. **`ACCEPTED` is not yet holding.** `STARTING` comes before `ACTIVE`. Check the freeze before telling the caller the money is safe.
8. **A watch starts 1 minute late.** When its result arrives, list the account's transfers once to fill the hole. It lasts 30 minutes at most, so renew it.
9. **A message can be in one case only,** and there is no remove or merge. Decide on grouping before opening.
10. **No free chat with the caller inside a case.** Only `ASK_CALLER` (fixed list) and the closing message are described.
11. **Extra fields are refused** (`UNKNOWN_FIELD`). Leave out `channel` and `message_id` when unused. Don't send `null`.
12. **`LATER` may never arrive.** Set our own time limit.
13. **200 transfers at most**, newest first. Use `to` to page back.
14. **`transfer_ref` is only what the customer named.** Check that `from_account` is in `customer.accounts`, and remember that list leaves out unconnected banks.
15. **Earlier-shift freezes** appear in `freezes`[]. These may be the wrong freezes that people ask us to lift.
16. **`/v1/documents` has no `withdrawn_at`.** Use the run's list during a run, and check `effective` and `replaces` too.
17. **Document ids are `basis`.** Copy them exactly, never from LLM output without checking they exist.
18. **`R-1` can come back.** A `BANK_JOINED` with a known `run_id` but a new `token` means a new run.
19. **Only send `CITY_KEY` to `CITY_URL`.** Join `url` and `next` paths to it. They already start with `/v1`.
20. **Two runs can go at once,** each with its own rules, clock and connected banks.
21. **`code` and `phone` are private.** Mask both in logs and in the portal.
22. **Practice:** `POST /v1/runs` accepts a single case such as `D6`, and a slower clock up to 600 seconds a minute.

---

## 8. Unclear in the spec: test on the runner

| # | Question | Why it matters |
| --- | --- | --- |
| 1 | Does `GET .../transfers/{transfer}` show `to_account` for a transfer out of an unconnected bank? | Decides whether we can trace through those banks |
| 2 | Which actions give `BANK_NOT_CONNECTED`? Likely `WATCH_ACCOUNT` and `SEND_CODE` | Polling fallback |
| 3 | After a `504` that worked, does the action show in `action_ids`, and does its `ACTION_RESULT` arrive? **Answered in R-39: no. The freeze is real, but only `LIST_REQUESTS` shows it. The run's `cases[]` leaves it out** | Free check instead of 1 minute |
| 4 | Do all banks respect `Idempotency-Key`? What is its scope: run, case or key? | Safe retries |
| 5 | Does a **rejected** freeze count for `DUPLICATE_REQUEST`? Can we split an amount into two requests? | Whether we get only one try |
| 6 | When does the temporary period start: accepted or active? Does a second request extend it? | Confirm deadline |
| 7 | Does `UNDER_REVIEW` still hold the money? Does it lapse? Can a permanent freeze go under review? | How urgent a rule change is |
| 8 | Can another open case confirm a freeze made in a closed case? | Whether closing early is safe |
| 9 | Can we close with actions still pending? Do their results still arrive? | Close order |
| 10 | Does `message_to_caller` reach every caller in the case, or only the first? | Group cases |
| 11 | Does reply work on a message that is in a case, or twice on one message? **Answered: yes, both are accepted** | Updates and repeats |
| 12 | Are open cases at run end counted or closed for us? | End-of-run sweep |
| 13 | HTTP status of `SLOW_DOWN` and the other general errors. Is there a `Retry-After`? | Branch on `error` until known |
| 14 | Does `n` start at 1 without gaps? Does one unanswered event hold back later ones? For how long are events resent? | Gap check |
| 15 | Does connecting a bank twice give `200`? | Restart while joining |
| 16 | Does `balance` include frozen money? | Amount to ask for |
| 17 | Do lookups ever return `503` or `504`? They are listed for actions only | Retry wrapper |
| 18 | Does an `AP-` need the exact same `account_id` and `amount` as the freeze? | Escalation |
| 19 | Does `GET .../freezes/{freeze}` work for earlier-shift freezes, and can we release one at an unconnected bank? | Release cases |
| 20 | Can the new document in a `RULE_CHANGE` have a later `effective` date? | Which rule applies now |
| 21 | Do lookups work after the run ends? No error is listed for it | Records |
