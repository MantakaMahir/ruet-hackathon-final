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

**On every theft report:** ask for the caller's statement (`HOW_IT_HAPPENED`) at once. SKY needs it, and so does a temporary freeze at NEON.

**Latest start before the run ends, in city minutes**

| Confirm | Freeze | Freeze, then confirm | Ask, then freeze | Approval, then freeze |
| --- | --- | --- | --- | --- |
| 6 | 9 | 12 | 14 | 17 |

Prepare closing texts by 6, with a template if the AI is slow. Keep cases that hold freezes open until 3, because a rule change may need a new confirm. Close everything by 2. Renew a temporary freeze 8 minutes before it ends.

## 7. Build order

**Target: a working prototype at 10:00.**

| Ismail | Mantaka, with agents | Mobin, testing only |
| --- | --- | --- |
| 1. `/events`, `/health`, bank connect, duplicates, catch-up | 1. AI step and rule cards | 1. 12 test cases with answers checked by a person |
| 2. City client with saved actions and jobs | 2. Gates, score, tracing, amounts | 2. Run single cases D1 to D12 as soon as one works |
| 3. Read a message, reply to a question | 3. Database tables, sign-in and all screens | 3. Try the screens as a bank officer |
| 4. **One theft: trace, freeze, close. By 10:00** | 4. Connect the screens to real records | 4. Bank privacy tests |
| 5. Live on the VPS | 5. Tune the points, keep a results table | 5. Full-speed run by 12:15, again at 2:45 |
| 6. All bank rules, watch, confirm, release | 6. Architecture diagram, then the pitch | |
| 7. Rule change, unknown results, restart test | | |

## 8. Not building

Customer pages, email or SMS checks, payments, a mobile app, a separate React app, model training, returning money to victims, and an approve-freeze button.

Later, only if the core works: O4, O1, O2, then the strong-model review. Officer corrections (O3) are dropped.

## 9. Numbers we will measure

1. City minutes from the first message to the first active freeze
2. Wrong freezes and missed thefts over the test problems, judged by us by hand
3. AI cost per case

## Assumptions

- The score points and the bars (30, 50, 65) are our guesses, to tune on the runner.
- The unclear API and bank points in `city-api.md` section 8 and `bank-rules.md` section 8 are not tested.
