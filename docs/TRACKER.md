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
| MA4 Spec and contract | 9:45 | DONE, frozen |
| Bank rule choice, `choose_rule()` | 10:00 | DONE, 77 tests, no live run yet |
| Gates, score, tracing, amounts [M12 M13] | 9:45 | DONE, 121 tests with the rules, no live run yet | `docs/SPEC.md`, `docs/CONTRACT.md` |
| MA5 AI instructions (M1 to M13) | 10:15 | DONE, first version works live. Repeat after each score | `app/ai/` |
| MA6 Judge us | 12:30 | DOING: two strict rounds done (65, then 72 of 100), all ten weak points fixed | 3 fixes |
| MA7 Pitch, 4 minutes live plus 4 minutes of questions | 2:30 | TODO | `docs/pitch.md` |
| MA8 Question practice | 4:00 | TODO | |

## Ismail: backend, architecture, optimisation and VPS

| Step | By | Status |
| --- | --- | --- |
| Test Runner on our VPS, private to localhost | 9:10 | DONE (Mantaka) |
| VPS: PostgreSQL, subdomain with https, nginx site, two services [D1] | 9:50 | DONE, services start with the first deployment |
| Architecture diagram and the reasons behind it, `docs/architecture.md` [D5] | 10:30 | DONE |
| First live deployment, `docs/live.md` | 10:30 | DONE, every push to `main` goes live by itself |
| Read the backend code and explain it back [D4] | 11:00 | TODO |
| Measure speed and AI cost, then optimise, `docs/speed.md` | 12:15 | DONE, `docs/speed.md` |
| Restart test on the live version [F4 R4] | 12:15 | TODO |
| Evaluator URL and key set, `GET /v1/documents` works | When emailed | TODO |
| Organisers can open the repo [D2] | 3:15 | TODO |
| Approved BCB and NEON logins for the form | 3:15 | TODO |
| Submit the form | 3:30 | TODO |

## Backend: Ismail owns it. Mantaka's agent writes the first version, then hands it over

| Step | By | Status |
| --- | --- | --- |
| Events, bank connect, duplicates, catch-up [B1 B2 B3 B9 B10 B11 F1] | 9:35 | DONE |
| City client, retries, unknown results [B8 F2] | 9:45 | DONE |
| **One theft from message to close** | 10:00 | DONE |
| Watch, confirm, release, rule change, restart [M6 M7 M8 F4] | 11:00 | DONE, seen in live runs |

## Product and user experience: Mantaka owns it, Mobin shows the flow in the demo

| Step | By | Status |
| --- | --- | --- |
| Database tables, sign in, sign up, bank approval [U1 U4] | 9:45 | DONE |
| Case list and case page [U5 U6 R1 R2 R3] | 9:45 | DONE |
| Messages, notices, documents [B7 U7 U8 U9] | 10:00 | DONE |
| Admin activity, failures and cost [U2 U3] | 10:00 | DONE |
| One bank cannot open another bank's case [U10 U11] | 10:00 | DONE, tested in every test run |
| Money map [O2] | 12:00 | DONE |

## Mobin: testing, screens check and demo flow

| Step | By | Status |
| --- | --- | --- |
| 12 test cases, answers checked by a person | 9:45 | DONE |
| Run D1 to D12 and report problems in `docs/FEEDBACK.md` | 10:30 | DONE: Mantaka played them, Mobin read the results |
| Use every screen as an officer, then try to open another bank's case | 10:30 | DONE |
| One full run at 9 seconds per city minute [B14] | 12:15 | DONE by Mantaka: test-1 and test-8, 10:25 to 10:37 |
| Final full runs, test-7 and test-8 | 2:45 | DONE at 12:39: all 14 cases right, see `docs/scores.md` |

## Optional, only after one real case works

All four are built: private logs, linked cases, money map and officer corrections. How to check each: [submission.md](submission.md).
