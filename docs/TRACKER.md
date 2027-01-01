# Team tracker

**Target: working prototype at 10:00.**

**Times are the latest finish. Done early? Start the next step at once.**

Status: TODO, DOING, DONE, BLOCKED. Ids in brackets point to `docs/question.md`.

## Mantaka

| Step | By | Status | Output |
| --- | --- | --- | --- |
| MA1 Break down the question | 9:05 | DONE | `docs/question.md` |
| City API map from the Test Runner docs | 9:15 | DONE, not tested on the runner yet | `docs/city-api.md` |
| MA2 Compare designs and choose | 9:20 | DONE, stack needs Mantaka's yes | `docs/decision.md` |
| MA3 Attack the choice | 9:25 | DONE, verdict SHRINK | `docs/decision.md` |
| Bank rules library | 9:15 | DONE, not tested on the runner yet |
| Attack the spec with 3 agents | 9:30 | DONE, fixes made |
| MA4 Spec and contract | 9:45 | READY TO FREEZE, Mantaka and Ismail read it |
| Bank rule choice, `choose_rule()` | 10:00 | DONE, 77 tests, no live run yet |
| Gates, score, tracing, amounts [M12 M13] | 9:45 | DOING | `docs/SPEC.md`, `docs/CONTRACT.md` |
| MA5 AI instructions (M1 to M13) | 10:15 | TODO | AI instructions folder |
| MA6 Judge us | 12:30 | TODO | 3 fixes |
| MA7 Pitch, 4 minutes live plus 4 minutes of questions | 2:30 | TODO | `docs/pitch.md` |
| Architecture diagram [D5] | 3:15 | TODO | `docs/` |
| MA8 Question practice | 4:00 | TODO | |

## Ismail

| Step | By | Status |
| --- | --- | --- |
| Test Runner running on our VPS, private to localhost | 9:10 | DONE (Mantaka) |
| Blank app and database deployed [D1] | 9:45 | TODO |
| Event route, bank connect, duplicates, run ids [B1 B2 B3 B9 B10 B11 F1] | 10:15 | TODO |
| City API client, retries, unknown results [B8 F2] | 10:45 | TODO |
| One real case works, then live | 10:00, live by 11:00 | TODO |
| Documents, rule changes, freeze, confirm, release [M6 M7 M8] | 11:45 | TODO |
| Restart and catch up [F4 R4] | 12:15 | TODO |
| Evaluator URL and key set, `GET /v1/documents` works | When emailed | TODO |
| Organisers can open the repo [D2] | 3:15 | TODO |
| Approved BCB and NEON logins for the form | 3:15 | TODO |
| Submit the form | 3:30 | TODO |

## Screens: Mantaka, with an agent

| Step | By | Status |
| --- | --- | --- |
| Database tables, sign in, sign up, bank approval [U1 U4] | 9:45 | DOING |
| Case list and case page [U5 U6 R1 R2 R3] | 9:45 | DOING |
| Messages, notices, documents [B7 U7 U8 U9] | 10:00 | DOING |
| Admin activity, failures and cost [U2 U3] | 10:00 | DOING |
| One bank cannot open another bank's case [U10 U11] | 10:00 | DOING |
| Money map [O2] | 12:00 | TODO |

## Mobin: testing only

| Step | By | Status |
| --- | --- | --- |
| 12 test cases, answers checked by a person | 9:45 | TODO |
| Run D1 to D12 and report problems in `docs/FEEDBACK.md` | 10:30 | TODO |
| Use every screen as an officer, then try to open another bank's case | 10:30 | TODO |
| One full run at 9 seconds per city minute [B14] | 12:15 | TODO |
| Final full runs, test-7 and test-8 | 2:45 | TODO |

## Optional, only after one real case works

O4 private logs, O1 linked cases, O2 money map. O3 is dropped.
