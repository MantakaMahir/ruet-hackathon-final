# Spec: Golden Hour

**DRAFT. Freezes with CONTRACT.md as soon as Mantaka and Ismail have read both, 9:45 at the latest.** Ids in brackets point to `question.md`.

## 1. User

A fraud officer at Byte City Bank (fictional). At 11:10 PM, Rahima writes that 85,000 Tk is gone. Part is in a mobile wallet and the rest is at another bank. The officer can see only their own bank, and the money will soon be cash.

## 2. One sentence

We help banks freeze stolen money across all five banks within minutes, instead of each bank working alone while the money leaves.

"Within minutes" is our target, not a measured result.

## 3. Demo path

| # | Click | The judge sees |
| --- | --- | --- |
| 1 | Sign in as the BCB officer | Cases arriving live, urgent and unsure ones on top |
| 2 | Open a theft case | What happened, how much was stolen, how much is frozen |
| 3 | Scroll the steps | Each step with time, reason, bank rule, evidence and result |
| 4 | Look at the money path | Each hop, bank by bank |
| 5 | Open a refused or unsure case | Why we did not freeze, and what we were unsure about |
| 6 | Sign in as the NEON officer, open a shared case | The customer's private details are hidden, with the reason |
| 7 | Change a notice | The next answer uses it |
| 8 | Sign in as admin | Banks, failures, and AI cost in total and per case |

## 4. Features

| Feature | Covers | It works when |
| --- | --- | --- |
| **Strong 1: trace, decide, act** | B1-B13, M1-M13, F1-F4 | A full test problem runs with no click. Every freeze names a rule and evidence, and a restart in the middle loses nothing |
| **Strong 2: a case an officer can follow** | R1-R4, U2, U3, U5, U6, U10-U12 | A teammate explains any decision from the page alone, and another bank's officer gets `404` on a case that is not theirs |
| **Simple: accounts, notices, documents** | U1, U4, U7-U9 | Sign up, approve, suspend, edit a notice, and read a document |

Delivery: D1 to D5 are in `TRACKER.md`.

## 5. Who does what

| AI | Code | People |
| --- | --- | --- |
| Reads messages and scans, writes replies, turns documents into rule cards, reviews unclear cases | Gates, score, tracing, amounts, rule choice, evidence, every action | Review afterwards, approve banks, write notices. **Nobody approves a freeze** |

## 6. What happens to one message

1. Save the event and answer `200`.
2. AI reads the message. A question or spam gets a reply and no case.
3. Code finds the transfer and checks the two gates. If the transfer is unclear, ask the caller.
4. Same theft as an open case? Join it. Otherwise open a case.
5. Trace the money and score each account. Watch the ones that matter.
6. Choose the rule of the bank that **holds the money**. Collect its evidence in parallel.
7. Look up the account again, then freeze the right amount.
8. Confirm what needs confirming. Follow money that moved.
9. Close with an outcome, a message to the caller and a report to the bank.

**Current bank differences.** These come from rule cards, never from bank names in code. Details are in `bank-rules.md`.

| Bank | Before we send a freeze |
| --- | --- |
| BCB | One request per account per case. Above 100,000, get approval first |
| DOEL | 50,000 at most per request, so split larger amounts |
| NEON | Above 25,000 needs a police report. Without one, freeze temporarily for 30 minutes, then confirm |
| OHB | Look up the account first. From 23:30, use the `NIGHT` channel |
| SKY | Needs the caller's statement, so ask early |

**Time limits before the run ends, in city minutes:** start the last confirm at 5, the last freeze plus confirm at 12, and close every case by 2. These include a small margin.

## 7. Build order

| Ismail | Mobin |
| --- | --- |
| 1. App, database, `/health`, live on the VPS | 1. Sign in and sign up |
| 2. `/events`, bank connect, duplicates, catch-up | 2. Case list with sample data |
| 3. City client with saved actions | 3. Case page: summary, steps, freezes, path |
| 4. Read a message, reply to a question | 4. Connect both to real data |
| 5. **One theft: trace, freeze, close. Live by 11:00** | 5. Admin: approve, activity, failures, cost |
| 6. Score, amounts, all bank rules | 6. Notices and documents |
| 7. Watch, confirm, release, rule change | 7. Bank privacy tests |
| 8. Unknown results, restart test | 8. Full runs at 9 seconds per city minute |

Mantaka: AI instructions and output shapes, rule cards checked by eye, then score tuning.

Pieces 1 to 5 on the left and 1 to 4 on the right make one real case work from message to screen.

## 8. Not building

Customer pages, email or SMS checks, payments, a mobile app, a separate React app, model training, returning money to victims, and an approve-freeze button.

Later, only if the core works: strong-model review, then O4, O1, O2 and O3.

## 9. Numbers we will measure

1. City minutes from the first message to the first active freeze
2. Wrong freezes and missed thefts over the test problems, judged by us by hand
3. AI cost per case

## Assumptions

- The score points and the bars (30, 50, 65) are our guesses, to tune on the runner.
- The unclear API and bank points in `city-api.md` section 8 and `bank-rules.md` section 8 are not tested.
