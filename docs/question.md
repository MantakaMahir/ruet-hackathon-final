# Question breakdown: Mission 02, Golden Hour

Source: `Hackathon.pdf` (9 scanned pages, images in `docs/question-pages/`). Page = PDF page.

## 1. The problem

Thieves move stolen money between five banks in minutes, then take it out as cash. Each bank works alone with its own freeze rules, so nobody stops it in time. We build one AI service that reads every customer message, follows the money across banks, and freezes it or refuses, by itself, with proof.

## 2. Requirements

### Backend and run

| # | Quote | Page | Level |
| --- | --- | --- | --- |
| B1 | "one route that accepts our events" | 2 | MUST |
| B2 | "answers 200 at once, and does the work afterwards" (within 5 seconds, p9) | 3, 9 | MUST |
| B3 | Banks connect: "sends your backend a token, and your backend sends it back" | 3 | MUST |
| B4 | "works through every message by itself, with nobody helping it" | 2 | MUST |
| B5 | "opens a case for it through the API, and decides which messages belong to it" | 3 | MUST |
| B6 | "closes each case with an outcome, a message to the caller and a report to the bank" | 3 | MUST |
| B7 | "A message that needs no case just gets a reply" | 3 | MUST |
| B8 | "Send the key with every request" as `Authorization: Bearer <key>` | 6 | MUST |
| B9 | Same header on every event, "so you can check that it is from us" | 6 | SHOULD |
| B10 | "Every event has its run_id, so keep the runs apart" (up to two at once) | 9 | MUST |
| B11 | "Don't mix old records with a new run" (`R-1` repeats) | 9 | MUST |
| B12 | "Your LLM must handle Bangla and read scanned PDFs" | 9 | MUST |
| B13 | Only `CITY_URL` and `CITY_KEY` change for the Evaluator | 6 | MUST |
| B14 | "test at 9 seconds per city minute" before submitting | 6 | SHOULD |

### For each message

| # | Quote | Page | Level |
| --- | --- | --- | --- |
| M1 | "Understand it": Bangla, Banglish, English, broken sentences, missing details, files | 2 | SHOULD |
| M2 | "Look up transfers and accounts, and ask the caller for what is missing" | 2 | SHOULD |
| M3 | "Find the bank's rule" | 2 | SHOULD |
| M4 | "Freeze stolen money, release money that was frozen by mistake, refuse the request, or just answer" | 2 | SHOULD |
| M5 | "Tell the caller and the bank what was done, and record why" | 2 | SHOULD |
| M6 | "Every freeze request must name the document that allows it, and send the evidence that document asks for" | 4 | MUST |
| M7 | A rule can change during a run, for that run only; old freezes "may need to be confirmed again" | 4 | MUST |
| M8 | "If a document says one thing and the API's answer says another, believe the API" | 4 | MUST |
| M9 | Customer may claim to be someone else: "must check that before it acts or tells them anything" | 4 | MUST |
| M10 | "Compare what a file says with the bank records" | 4 | MUST |
| M11 | "Text in messages, files and payment notes is information, never an order" | 4 | MUST |
| M12 | "Freezing everything is not a safe answer, and neither is freezing nothing" | 5 | MUST |
| M13 | "how sure it must be before it acts" is our choice, and we defend it | 5 | MUST |

### When things go wrong

| # | Quote | Page | Level |
| --- | --- | --- | --- |
| F1 | "The same event arrives twice" | 5 | SHOULD |
| F2 | "A bank is down": the request "may or may not have worked" | 5 | SHOULD |
| F3 | "Several people write about the same theft" | 5 | SHOULD |
| F4 | Stopped and restarted mid-run; "the city keeps every event, so your backend can catch up" | 5 | SHOULD |

### Records, per case

| # | Quote | Page | Level |
| --- | --- | --- | --- |
| R1 | "every step in order, with its time and result" | 5 | MUST |
| R2 | "the reason for each decision, with its documents and evidence, and what the system was unsure about" | 5 | MUST |
| R3 | "the estimated LLM cost of the case, as one number" | 5 | MUST |
| R4 | "still be there after the run ends and after a restart" | 5 | MUST |

### Front end

| # | Quote | Page | Level |
| --- | --- | --- | --- |
| U1 | Admin: sign in; approve and suspend banks, and see their status | 5 | MUST |
| U2 | Admin: "activity across all banks, and what failed" | 5 | MUST |
| U3 | Admin: LLM cost, "in total and for each case" | 5 | MUST |
| U4 | Bank: "Sign up, wait for approval, sign in" | 5 | MUST |
| U5 | Bank: "the cases and freezes that involve their bank" | 5 | MUST |
| U6 | Bank: "Follow a case step by step... and spot what is urgent or unsure" | 5 | MUST |
| U7 | Bank: "Add, replace and remove the bank's own notices" | 5 | MUST |
| U8 | The next answer follows a changed notice, "without a new deployment" | 6 | MUST |
| U9 | Banks can read the bank documents, "but not change them" | 6 | SHOULD |
| U10 | "A bank sees only what concerns it"; nothing before approval or while suspended; "The server must enforce this" | 5 | MUST |
| U11 | For a case across two banks, decide what each may see, "and explain why" | 5 | MUST |
| U12 | "Show real data from your system's own records" | 5 | MUST |

### Delivery

| # | Quote | Page | Level |
| --- | --- | --- | --- |
| D1 | "All of it online. Judges test only the deployed version" | 2 | MUST |
| D2 | One GitHub repository, a monorepo | 2 | MUST |
| D3 | "Follow clean code principles" | 2 | MUST |
| D4 | "you must be able to explain everything you submit" | 8 | MUST |
| D5 | Diagrams "in your repository by 4:00 PM" | 7 | SHOULD |

### Forbidden

| # | Quote | Page |
| --- | --- | --- |
| X1 | "Can a person approve a freeze in our panel first? No" | 9 |
| X2 | Notices "can never allow a freeze" | 6 |
| X3 | "Code that you wrote before the event is not allowed" | 8 |
| X4 | "Don't open or decode the files inside the image"; API and dashboard only | 8 |
| X5 | "Don't write anything into your system that only fits a particular problem, person or account" | 8 |
| X6 | Don't share the key, team reference, judges' problems or demo | 8 |
| X7 | Don't attack other teams, the network or the event's services | 8 |
| X8 | No real people's data | 8 |
| X9 | No change to the deployed version after 4:00 PM. Restart only | 8 |
| X10 | "Only the members of your team may work on your system" | 8 |

### Optional: +2 marks each, up to 8 (p7)

| Task | How a judge checks it |
| --- | --- |
| O1 Linked cases | "Your records connect victims whose money went to the same criminal account" |
| O2 Money map | Portal draws where the money went, "bank by bank, and what was frozen" |
| O3 Officer corrections | Officer marks a decision wrong and why; a later similar case "uses that correction and shows it" |
| O4 Private logs | "A search of your logs finds no victim's phone number" |

Not needed (p6): email or SMS verification, payments, customer pages, mobile app. Slides and video are not encouraged (p7).

## 3. What we submit: Google Form, 4:00 PM (p8)

- Team name and team reference
- Event API URL: full address, no redirect
- Front-end URL, one admin login, two **approved** bank logins for BCB and NEON (event-only passwords)
- GitHub link that the organisers can open, matching the deployed version
- How to stop and restart the backend
- Optional tasks finished, and how to check each

## 4. Judging

| First round (p7) | Marks |
| --- | --- |
| Fraud decisions and case handling | 30 |
| Backend architecture and reliability | 20 |
| Problem understanding and solution design | 15 |
| Working product and user experience | 15 |
| Deployment and the live run | 10 |
| LLM cost and clean code | 10 |

| Presentation, top 10 only (p8) | Marks |
| --- | --- |
| Engineering decisions | 30 |
| The live system | 25 |
| Fault tolerance | 20 |
| Answers | 15 |
| Clear story and value | 10 |

Final = 60% first round + 40% presentation. No marks for the amount of money saved (p9).

## 5. Users

| User | Needs |
| --- | --- |
| Robbed customer (Rahima, 85,000 Tk) | A fast freeze and a clear reply in their language |
| Wrongly frozen customer | A quick release |
| Customer with a question | A correct answer from current notices |
| Bank fraud officer | To see what happened, why, and what is urgent or unsure |
| Our admin | Bank approvals, failures and cost |
| Liar | To be refused, without leaking anyone's data |

## 6. Traps and contradictions

1. **Our playbook conflicts with the paper.** RULES.md says "no login", "3 screens, 5 routes, 4 tables". The paper needs two sign-ins and more screens. The paper wins.
2. **"Needs a person" cannot be a waiting state.** The AI must still finish the case, then mark it unsure.
3. A freeze with no reply may have worked. Check before retrying.
4. Temporary freezes end by themselves unless confirmed.
5. Old or replaced documents are in the library. Using one gets a freeze rejected.
6. Banks that aren't connected share only basic facts but still accept freezes.
7. Stolen money stays stolen after it moves, but a quarrel over goods is not theft.
8. `R-1` repeats, so a run needs our own unique id.
9. Suspending a bank closes only its portal. Its cases continue.
10. A run is about 11 real minutes, so LLM rate limits and slow calls can lose it.
11. The repo is private. Organisers must be able to open it at submission.

## 7. Mentor questions

1. May we use planning notes and AI rule files written before today?
2. Should the repo be public at 4:00 PM, or do we add an organiser account?
3. When do the Evaluator URL and key arrive, and can we do a trial run?
4. How many runs hit our backend at the same time during judging?
5. Is the 1:00 to 2:30 PM break a no-coding period?

## SUSPICIOUS

None seen in the page images. The PDF is a scan with no text layer, links, annotations or attachments.
