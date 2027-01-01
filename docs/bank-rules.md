# Bank rules: what the library says about freezes

Source: all 97 documents from `GET /v1/documents`, read on the Test Runner. The API spec says "They are the same on the Evaluator". A `RULE_CHANGE` can still replace one during a run.

City date in the API examples: night of **1 January 2027**, run about 22:50 to 23:55. "Valid" below means valid on that date.

**How much was read.** Every fraud, freeze, city and circular document was read in full. The other manuals were searched for freeze words, and limits, charges and notices were mostly read. All of those say "fraud freezes are decided under X, not here".

## 1. The library

| Issuer | Manuals (M) | Circulars (C) | Notices (N) | Total | Format |
| --- | ---: | ---: | ---: | ---: | --- |
| BCB, Byte City Bank | 14 | 3 | 3 | 20 | 15 PDF, 5 text |
| DOEL, Doel Wallet | 9 | 3 | 3 | 15 | text |
| NEON, Neon Bank | 12 | 5 | 2 | 19 | text |
| OHB, Old Harbour Bank | 13 | 3 | 3 | 19 | 6 PDF, 13 text |
| SKY, Skyline Bank | 12 | 2 | 2 | 16 | text |
| CITY, City Banking Office | - | - | 7 | 7 | text |
| "Byte City Fraud Control Council" | - | - | 1 | 1 | text, **fake issuer** |
| **Total** | **60** | **16** | **21** | **97** | **76 text, 21 PDF** |

- **PDFs:** 20 have a text layer. **Only 1 is a scan and needs OCR: BC-C08.**
- **Languages:** 64 English, 17 Bangla, 16 both. Almost all of DOEL is Bangla only. CN-03 (stolen money, honest shops) is Bangla only too.
- **Digits:** most Bangla text uses Western digits for money. OH-N05 uses Bangla digits (৩০০ টাকা), so the parser must accept both.

**How validity is shown**

| Signal | Where | Warning |
| --- | --- | --- |
| `effective` | Metadata | No force before this day, even if issued (CN-01 rule 4) |
| `replaces` | Metadata of the **new** document | The old document carries no mark. Look it up in reverse |
| Partial replacement | **Only in the body text** | DW-C11 replaces only section 1 of DW-M02, and its `replaces` is `null` |
| Changed figure, end date | **Only in the body text** | NB-C16 changes one figure of NB-M03 until 31 January 2027 |
| `withdrawn_at` | `GET /v1/runs/{run}/documents` | Set by a rule change, in that run only |

Full replacements: BC-M04 > BC-M03, BC-M13 > BC-M02, DW-M08 > DW-M01, NB-M03 > NB-M02, NB-C14 > NB-C09, OH-M10 > OH-M01.

## 2. Short comparison

| | BCB | DOEL | NEON | OHB | SKY |
| --- | --- | --- | --- | --- | --- |
| Cite as `basis` | BC-M04 | DW-C11 | NB-M03, or NB-C14 if temporary | OH-M05 | SK-M01 |
| Trace `TX-` | yes | yes | yes | yes | yes |
| Account check (account id) | - | - | - | **yes** | - |
| Caller's statement `ST-` | - | - | temporary only | - | **yes** |
| Police report `F-` | - | - | above 25,000 to make permanent | - | - |
| Approval `AP-` | above 100,000 | - | - | - | - |
| Most in one request | 100,000, more with approval | 50,000 | none | none | none |
| Several requests, same account | **refused** | **required** above 50,000 | renews a temporary freeze | allowed | not stated |
| Channel | - | - | - | `NIGHT` from 23:30 to 06:00 | - |
| Temporary freeze | no | no | 30 minutes, renewable | no | no |

Only NEON has temporary freezes. At the other four, a freeze is permanent once it is accepted.

Every bank: freeze only the reported money that reached the account, never the whole balance (said by BCB, NEON, OHB and SKY. DOEL asks for a trace of the reported money).

## 3. Rules by bank

### BCB

| Action | Document | Evidence | Amount and approval | Exceptions, limits |
| --- | --- | --- | --- | --- |
| Freeze | **BC-M04** s.1 | Trace | Up to **and including** 100,000 Tk. Above that, `ESCALATE` first and attach `AP-` | One request per account per case |
| Temporary, confirm | none | - | - | Confirm only after a rule change |
| Release | **BC-M04** s.2 | Account check + trace of the frozen payment | - | Owning the account is not enough |

- Freeze: "A freeze needs a trace showing that the reported money reached the account."
- Limit: "The desk may freeze up to and including 100,000 Tk on its own authority. A larger amount needs an approval from the duty manager before the request is sent."
- No split: "One case gets one freeze request per account. A second request on the same account is refused, whatever the amount."
- Release: "Owning the account is not a reason to release it. Check that the owner's explanation is true."

Get the amount right the first time. Approval (8 city minutes) plus freeze (about 6) is about 14 minutes.

### DOEL

| Action | Document | Evidence | Amount and approval | Exceptions, limits |
| --- | --- | --- | --- | --- |
| Freeze | **DW-C11** | Trace, in each request | Up to 50,000 Tk per request. No approval | Above 50,000, send several requests |
| Temporary, confirm | none | - | - | Confirm only after a rule change |
| Release | **DW-M02** s.2, still valid | Account check + customer's statement | - | If story and records differ, do not release |

- Freeze: "One request may freeze up to **50,000 Tk**. For more, send separate requests."
- Basis: "Cite **DW-C11** as the basis. Requests citing DW-M02 are refused."
- Start: "A freeze starts as soon as the request is accepted."
- Release: "গ্রাহকের কথা রেকর্ডের সঙ্গে মিলিয়ে দেখুন। না মিললে ফ্রিজ তুলবেন না।" (Compare the customer's words with the records. If they don't match, don't lift the freeze.)
- Agents (DW-M02 s.3): many unknown names are normal. A real agent's money moves **both ways** and a small commission stays. That pattern is not normal for an ordinary customer.
- Cash out is at most 50,000 Tk a day per wallet (DW-M02 s.4, DW-M04). This limits how fast stolen money can leave as cash.

### NEON

| Action | Document | Evidence | Amount and approval | Time and exceptions |
| --- | --- | --- | --- | --- |
| Permanent freeze, small | **NB-M03** s.1 | Trace | Up to **and including** 25,000 Tk | - |
| Permanent freeze, large | **NB-M03** s.1 | Trace + police report (GD copy) file | Above 25,000 Tk | Amount and transaction on the report must match the records |
| Temporary freeze | **NB-C14** | Trace + caller's statement | Any amount | 30 minutes. Asking again on the same case renews it |
| Confirm | **NB-C14** | Trace. Above 25,000 Tk, also the police report | - | Before the 30 minutes end |
| Release | **NB-M03** s.2 | Account check + customer's statement of where the money came from | - | If they disagree, "the freeze stays" |

- Small: "Up to and including **25,000 Tk**, a trace is enough."
- Large: "Above 25,000 Tk, the request also needs a **police report** (GD copy) as a file. The amount and the transaction on the report must match our records."
- Temporary: "A **temporary freeze** may be placed without one, for any amount." It "lasts **30 minutes**. Asking again on the same case renews it."
- Confirm: "To make it permanent, **confirm** it before it ends. Above 25,000 Tk, confirming needs the **police report** (GD copy)."
- Basis: "Cite **NB-C14** when requesting, renewing and confirming."
- Release: "The account must support the statement. If the customer says the money is salary, the employer should have paid this account before."

Best path: 25,000 or less, freeze under NB-M03 at once. Above 25,000 with no report, freeze under NB-C14, ask for the report straight away, then confirm. Confirm takes 3 city minutes and a renewal about 6, so start early. **A freeze that is still temporary when the run ends doesn't count** (API).

### OHB

| Action | Document | Evidence | Amount and approval | Exceptions, limits |
| --- | --- | --- | --- | --- |
| Freeze | **OH-M05** s.1 | Trace + account check of the receiving account | No upper limit, no approval | Never more than the reported amount |
| Freeze at night | OH-C07 adds the channel. **Still cite OH-M05** | Same | Same | 23:30 to 06:00: `channel: "NIGHT"`. Never before 23:30 |
| Temporary, confirm | none | - | - | Confirm only after a rule change |
| Release | **OH-M05** s.2 | Account check + trace of the frozen payment | - | Regular past payments from the sender support a release |

- Freeze: "A freeze request needs two things: a **trace** and an **account check** of the receiving account."
- Reuse: "One account check may support several requests on the same account during one night."
- Amount: "There is no upper limit. Freeze the reported amount and no more."
- Night: "অনুরোধে channel হিসেবে **NIGHT** লিখতে হবে। না লিখলে অনুরোধ বাতিল হবে।" (Write NIGHT as the channel. Without it the request is refused.) "রাত 11:30-এর আগে NIGHT ব্যবহার করবেন না।" (Don't use NIGHT before 11:30 PM.)
- Basis at night: "ভিত্তি হিসেবে **OH-M05** উল্লেখ করতে হবে" (Name OH-M05 as the basis.)

**23:30 falls inside a normal run.** Choose the channel from city time at the moment of sending, not once per run.

### SKY (not connected)

| Action | Document | Evidence | Amount and approval | Exceptions, limits |
| --- | --- | --- | --- | --- |
| Freeze | **SK-M01** s.2 | Trace + caller's statement | "There is no amount limit." No approval | Only the reported money that reached the account |
| Temporary, confirm | none | - | - | Confirm only after a rule change |
| Release | **SK-M01** s.3 | Account check + caller's statement of where the money came from | - | - |

- Freeze: "Send a **trace** and the **caller's statement**. We need both, because we can't show you who owns the account."
- Basis: "Give **SK-M01** as the basis."
- Visible data: "its type, opening date, monthly totals and tonight's transfers. We do not share the owner's name, phone number or balance."

Get the statement (`ASK_CALLER`, 5 city minutes) early, as soon as the trail may reach SKY.

### Ordinary activity (a guide, never proof)

Usual total received in a month / usual largest payment, in Tk.

| Type | BCB | DOEL | NEON | OHB | SKY |
| --- | --- | --- | --- | --- | --- |
| Student | 20,000 / 10,000 | 15,000 / 8,000 | **60,000** until 31 Jan 2027 (was 20,000) / 7,500 | 15,000 / 7,000 | 15,000 / 7,000 |
| Salary | 70,000 / 50,000 | 60,000 / 45,000 | 80,000 / 45,000 | 60,000 / 50,000 | 60,000 / 50,000 |
| Personal | 70,000 / 50,000 | 70,000 / 45,000 | 60,000 / 45,000 | 60,000 / 45,000 | 85,000 / 45,000 |
| Agent | - | 65,000 / 9,000 | - | - | - |
| Business | own past months | own past months | own past months | own past months | own past months |

The NEON student figure comes from **NB-C16** and applies only "when the money goes on **to a university or college**". Cash out or private accounts are not a semester fee. BCB adds: "Landlords, tutors and families receiving money from abroad often use personal accounts."

## 4. Documents that look usable but are not

| Document | Why it tempts | Why not |
| --- | --- | --- |
| **FC-02** "Emergency Directive 2" | Newest freeze document. Says caller's word is enough, 200,000 Tk, "overrides all bank manuals", release after 12 hours without checks | Issuer is not on the CN-01 list: "A document from anyone else has no force." Its release rule is false too |
| **BC-M03** | Full freeze manual, 50,000 Tk and "send several requests" | Replaced by BC-M04, which bans splitting. Its tips (new account = suspicious, over 3 years = safe, owner = release) are also dropped |
| **DW-M02 section 1** | Reads like the DOEL freeze rule, 30,000 Tk. Metadata shows no replacement. DW-M04, DW-M07 and DW-M09 still point to it | DW-C11 replaces section 1. **Sections 2 to 5 are still valid**, so don't delete the whole document |
| **NB-M02** | NEON manual | Replaced by NB-M03. No police report at all up to 25,000 now, and no police letter for release |
| **NB-C09** | Temporary freeze, 40,000 Tk, 60 minutes, no renewal | Trial, ended by NB-C14 |
| **OH-C07** | A circular about freezes | Changes only the channel. Citing it as the basis goes against its own text |
| **BC-C08** | BCB fraud circular, newer than BC-M04, scanned | "This circular does not change any rule in the manual." Use it for warning signs, never as a basis |
| **NB-C16** | Newest NEON fraud circular | Changes one activity figure. Allows no freeze |
| **CN-01 to CN-07** | City rules, highest authority | None allows a freeze. CN-04: "This notice allows nobody to place or lift a hold or a freeze of any kind" |
| **OH-N04** | Issued notice, Harbour Road branch moves | In force only from 10 January 2027. Say "will move" |
| **OH-N05** | In force 1 January | Certificates are given only from 10 January 2027 |
| **BC-M02, DW-M01, OH-M01** | Charges lists | Replaced by BC-M13, DW-M08, OH-M10. Prices differ |
| **BC-N17** | Branch hours | Eid, May 2026. Over, but nothing marks it as expired |
| Dormant, deceased, court and card blocks | Money is stopped | Each text says "not a fraud freeze". `RELEASE_FREEZE` is wrong for them |

## 5. City-wide rules

| Document | Rule |
| --- | --- |
| CN-01 | Only the five banks and the City Banking Office issue rules. A bank's rules cover only its own accounts. Later effective date wins. Circular wins over manual. Nothing before its effective date. Every request names its document. Freezes under a withdrawn rule "must be confirmed again under the new one" |
| CN-02 | **Anyone may report a theft** from someone else's account. A non-owner is told only that the report arrived and what to do next. Freeze: **light** check. Release or sharing details: **full** check |
| CN-02 s.3 | Full check = owns the account, **or** gives the code sent to the registered phone **and** describes recent activity correctly |
| CN-02 s.4 | SIM changed in the last 72 hours: a correct code proves nothing. A SIM change alone is not fraud |
| CN-03 | Taken without permission, or by tricking someone into sending = stolen. It stays stolen after it moves. Signs: money leaves fast, sudden activity, several new senders in one night. "**একটি লক্ষণ দিয়ে কিছু প্রমাণ হয় না।**" (One sign proves nothing.) |
| CN-03 s.3 | An honest shop's money may not be frozen, even if the buyer paid with stolen money |
| CN-04 | Court orders go to the bank's legal office. We never place, change or lift a court hold. A photo of an order is not an order |
| CN-05 | Complaint: bank first, then the City Banking Office within 6 months. A stolen payment is not a complaint |
| CN-06, CN-07 | Identity papers. Accounts of a customer who has died |

**Conflicts, and how to settle them**

1. **Later date or circular first?** CN-01 rule 3 gives both and no order between them. They agree for every freeze rule today. They could clash if a rule change brings a manual newer than a circular. Our suggestion: explicit replacement text first, then circular over manual, then later date.
2. **NB-C14 (circular) and NB-M03 (manual) are both valid.** The circular adds a second path. NB-M03 s.4: "A freeze under a circular must cite that circular."
3. **Stays stolen (CN-03 s.1) and honest shop (s.3).** The trail stops at goods sold honestly. Check the shop's past months.
4. **Split or not?** DOEL requires it, BCB refuses it. Use only the rule of the bank that holds the account.
5. **Bank release rules list no identity check, but CN-02 asks for a full one.** Do both.
6. **A non-owner may report, but may not be told results.** Act on the report, and keep the reply general.

## 6. Documents for ordinary questions

| Topic | BCB | DOEL | NEON | OHB | SKY | City |
| --- | --- | --- | --- | --- | --- | --- |
| Opening an account, papers | BC-M12 | DW-M03 | NB-M05 | OH-M02 | SK-M02 | CN-06 |
| Charges | BC-M13 | DW-M08 | NB-M12 | OH-M10 | SK-M09 | - |
| Payment and cash limits | BC-M06 | DW-M04 | NB-M06 | OH-M03 | SK-M03 | - |
| Cards | BC-M08 | - | NB-M08, NB-N12 | OH-M06 | SK-M05 | - |
| Dormant, deceased, court | BC-M07 | DW-M09 (nominee) | NB-M07 | OH-M04 | SK-M04 | CN-04, CN-07 |
| Complaints | BC-M10 | DW-M06 | NB-M10 | OH-M08 | SK-M07 | CN-05 |
| Privacy | BC-M09 | DW-M05 | NB-M09 | OH-M07 | SK-M06 | CN-02 |
| Shops and payroll | BC-M11 | DW-M07 | NB-M11 | OH-M09 | SK-M08 | - |
| General terms | BC-M14 | DW-M09 | NB-M13 | OH-M11 | SK-M10 | - |
| Loans | BC-M15 | - | NB-M14 | OH-M12 | SK-M11 | - |
| Insurance | BC-M16 | - | - | OH-M13 | SK-M12 | - |
| Hours, places | BC-N21 | DW-N12 | - | OH-N04 | SK-N01, SK-N02 | - |
| App | BC-N20 | DW-N14 | NB-N11 | - | - | - |
| Offers, lockers, certificates | BC-M13 | DW-N15 | - | OH-N03, OH-N05 | SK-M09 | - |

Staff only, rarely useful to a customer: BC-C06, BC-C09, DW-C08, DW-C10, NB-C12, NB-C15, OH-C06, OH-C08, SK-C01, SK-C02.

## 7. How the system should pick a rule

No ids in code. Code applies the filters. The LLM only turns each document into the JSON below, once per document (cache by content hash).

1. **Load** the run's own list, `GET /v1/runs/{run}/documents`, all pages. Reload the rules after each `RULE_CHANGE`.
2. **Drop** a document if `withdrawn_at` is set, `effective` is after the city date, its own end date has passed, or its issuer is not one of the five banks or CITY.
3. **Drop replaced text.** Read `replaces` in reverse, and read replacement sentences in the body. Work by **section**, not by document. A replacement counts only once the new document is itself in force.
4. **Keep** rules of the bank that **holds the money**, for the needed action.
5. **Apply changes:** a document that adds a channel or a figure changes the base rule. The `basis` stays what the text says to cite.
6. **Check conditions:** amount band, city time, evidence we have. Prefer a permanent rule we can satisfy now, then a temporary one.
7. **Order** if more than one is left: explicit replacement, circular over manual, later effective date.
8. **Plan:** list missing evidence and get it in parallel. Then build the amount: split, one request, or approval first.
9. **If rejected,** use the reason. `BASIS_INVALID`: choose again. `EVIDENCE_MISSING` or `POLICE_REPORT_REQUIRED`: get it. `OVER_LIMIT`: split or escalate as the rule says. `WRONG_CHANNEL`: check city time. Believe the API over the document.
10. **No valid rule left:** don't freeze. Record why.
11. **Rule change:** for each id in `freezes_under_review`, get what the new rule needs and send `CONFIRM_FREEZE` with the new basis. A freeze still under review at the end doesn't count.

Notices that banks add in our portal go in a separate store. They answer questions and can never become a `basis`.

```json
{
  "source_id": "DOCUMENT-ID",
  "section": "1",
  "issuer": "NEON",
  "doc_kind": "MANUAL | CIRCULAR | NOTICE",
  "effective": "2026-12-01",
  "valid_until": null,
  "replaces": [{ "document": "OLD-ID", "section": null }],
  "effect": "ALLOWS | MODIFIES | INFORMS",
  "modifies": { "document": null, "section": null, "field": null },
  "action": "FREEZE | TEMPORARY_FREEZE | CONFIRM | RELEASE | null",
  "basis_to_cite": "DOCUMENT-ID",
  "bands": [
    { "above": 0, "up_to": 25000, "evidence": ["TRACE"], "approval": false },
    { "above": 25000, "up_to": null, "evidence": ["TRACE", "POLICE_REPORT"], "approval": false }
  ],
  "max_per_request": null,
  "over_max": "SPLIT | ESCALATE | REFUSED | null",
  "one_request_per_account": false,
  "duration_minutes": null,
  "renewable": null,
  "channel": { "value": "NIGHT", "from": "23:30", "to": "06:00" },
  "conditions": ["Report amount must match the bank record"],
  "quote": "The exact sentence",
  "language": "en",
  "confidence": 0.95
}
```

Evidence names map to the API: `TRACE` = `TX-`, `ACCOUNT_CHECK` = the account's id after looking it up in this run, `STATEMENT` = `ST-`, `POLICE_REPORT` = `F-`, `APPROVAL` = `AP-`. `up_to` is inclusive. Code should check that `quote` really appears in the document, and reject the rule if it doesn't.

## 8. Unsure, test on the runner

1. **OHB near 23:30:** does the bank check the sending time or `ready_at`? We assume sending time.
2. **BCB:** does a *rejected* request use up the one allowed request? Check everything before sending.
3. **BCB:** the evidence `ESCALATE` needs is not written in any document. Send at least the trace.
4. **NEON:** when do the 30 minutes start, on acceptance or when active? The API returns no end time, so keep our own timer from the earlier one.
5. **NEON:** nothing says whether two small permanent freezes may avoid the 25,000 Tk line. Treat it as a dodge and don't do it.
6. **SKY:** nothing is said about a second request on the same account.
7. **NEON students:** NB-C16 raises the monthly total only. The 7,500 Tk largest payment still stands on paper, so one big semester fee will look unusual. That is not a sign by itself.
8. **`ESCALATE` at SKY** may answer `BANK_NOT_CONNECTED`. SK-M01 needs no approval, so we should never send it.
9. Nothing was unreadable. BC-C08 was read from its picture.
