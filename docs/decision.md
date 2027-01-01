# Decision: how Golden Hour decides and is built

Ids in brackets point to `docs/question.md`. **(A)** = our assumption, to tune on the Test Runner. **(API)** = check in `city-api.md`. Written before we built it, and corrected on 1 January to match what runs.

## 1. Three designs

- **A. Free agent.** One strong LLM gets every tool and decides everything itself.
- **B. Fixed workflow.** Code runs fixed steps and decides by points. The LLM only reads and writes text.
- **C. Hybrid.** B, plus one strong LLM review for unclear cases only. The reviewer gets the facts and cannot act.

Scores are our estimates, not measurements.

| Marks | A | B | C | Why |
| --- | --- | --- | --- | --- |
| Fraud decisions (30) | 19 | 23 | 26 | A gives different answers to the same facts. B is weak on odd stories |
| Backend (20) | 10 | 18 | 17 | A is hard to resume after a restart |
| Design (15) | 9 | 11 | 14 | C has a clear reason for each part |
| Product (15) | 11 | 12 | 12 | B and C record neat steps for the officer |
| Live run (10) | 5 | 9 | 8 | A makes many slow calls while the clock runs |
| Cost and code (10) | 3 | 9 | 8 | A pays a strong model for every message |
| **Total** | **57** | **82** | **85** | |

**Recommended: C, built as B first.** The review step is added last. If we run late, we drop it and still have a complete B.

- **Rejected A:** a message could talk it into a freeze [M11], and its amounts cannot be trusted.
- **Rejected B alone:** points cannot judge a strange but honest story. The gap is small, so B is our safe fallback.

## 2. How fraud is decided

Code answers two questions, each from 0 to 100. **Confidence = the lower of the two.** It is a score, not a probability.

**First, two gates.**

1. One or more transfers must exist in the bank records, with a total within 10% of the claim (A). Use the record amounts, not the claimed one. Search the free transfer lists before asking the caller, because asking takes 5 city minutes. If nothing matches, no freeze.
2. Identity, as city notice CN-02 asks. **Anyone may report a theft**, so a freeze needs only a light check: gate 1 plus the points below. Releasing money or sharing account details needs a full check: the caller owns the account, or gives the right one-time code **and** describes its recent activity. If the SIM changed in the last 72 hours, the code proves nothing. A caller who is not the owner is told only that the report arrived and what to do next [M9].
   - **A payment from somebody else's account (added 1 Jan, 11:00):** the number of a transfer alone is not enough, or anybody could get a stranger's receiver frozen. The caller must say that they report for somebody else, and must know the amount, the account or the owner's name. If not, we ask first and freeze nothing. Such a case is marked unsure.

| Was this money stolen? (A) | | Is this account part of it? (A) | |
| --- | --- | --- | --- |
| Transfer matches the claim | +40 | First receiver of the stolen money | +50 |
| Story is theft or a trick | +25 | Later receiver, half or more of its new money is stolen | +30 |
| First payment ever to this receiver | +15 | Sends on 70% or more within 10 city minutes | +25 |
| Unusual amount for this sender | +10 | New, or almost no history | +15 |
| Another separate victim, same receiver | +20 | Many unrelated senders, or splits to many accounts | +15 |
| Quarrel over goods or late delivery | -40 | Emptied or cashed out | +10 |
| Claim or file disagrees with the records | -30 | Already in another confirmed case of this run | +30 |
| | | Paid directly by an account that scored 65 or more | +20 |
| | | Innocent explanation checked, and no record supports it | +15 |
| | | Long, steady, shop-like history | -30 |
| | | Stolen part is small next to its normal flow | -20 |

**Caps (A).** They beat the points.

- Story is `WRONG_NUMBER` or `NOT_A_LOSS`: theft score 29 at most.
- Story is `UNKNOWN`: theft score 64 at most.
- Records prove the innocent explanation, such as an honest agent, a shop sale or a semester fee paid on to a college: account score 29 at most, and the trace stops there. A payment note alone proves nothing.

**Liar check (added 1 Jan, 09:55):** a real payment plus a theft story is never enough for a permanent freeze. The bank's records must also show a warning sign on that account: new or almost unused, many strangers, money sent on or emptied, paid by a suspect, one of several accounts the victim's money went to within 10 minutes **if another of them passed it on**, more than 3 times what it normally gets in a month, or another victim or confirmed case. Without one the score stops at 64. A SIM change in 72 hours is shown, but alone it is no sign, as city notice CN-02 says.

**Still weak, and why we accept it:** a liar who names a really new account, or who pays an honest person over 3 times their normal month, can pass this check. In the practice problems thieves do use old, normal accounts, and the large amount is then the only sign. So we freeze, mark it unsure for an officer, and freeze only that amount, never the account.

**Paid before (changed 1 Jan, 11:20):** a receiver the customer paid regularly is never frozen on the customer's word. Scammers ask for small test payments first, so we count only payments before tonight of at least a tenth of the new amount.

**Also changed:** money sent on within an hour gives +15 (within 10 minutes stays +25), and an account that sends stolen money on gets no -30 for a long history. Reasons: [evidence.md](evidence.md).

**Tracing.** Each account has a stolen part and an honest part, kept **once per account for the whole run**, shared by all cases. Each stolen Taka is counted once and remembers its case. Among stolen money, the oldest leaves first. Only transfers after the theft count. When money leaves, the stolen part leaves first. So the honest balance stays untouched, and the stolen total never grows. Once our freeze holds the stolen part, what the account spends is its own money: it is no hop, and no warning sign. We rejected sharing by percentage, because it marks a little of everyone's money as stolen. Follow up to 5 hops (A), and watch accounts that still hold stolen money. Banks that are not connected show less, so the trail there is marked unsure.

**How much to freeze.** The smallest of: stolen part there now, free balance if visible, and the bank rule's limit. Look up again just before freezing. All freezes together never exceed the stolen amount, in a case or across cases.

**Innocent explanation.** Before every freeze, write the best innocent reason (shop sale, salary, family, loan repaid) and the record that would prove it. Code checks that record. If it cannot be checked, it goes under "unsure about".

| Confidence (A) | Action |
| --- | --- |
| 65 or more | Permanent freeze. If its evidence is not ready, freeze temporarily where the bank allows it, then confirm |
| 50 to 64 | Temporary freeze, where the bank allows it. Elsewhere ask and watch, and freeze as soon as the score reaches 65 |
| 30 to 49 | Do not freeze. Ask and watch |
| Under 30 | Refuse or just answer, with a polite reason |
| The caller's own later answer is a quarrel or a wrong number, after **our own** freeze | Freeze and confirm nothing more. A temporary freeze ends by itself. A permanent one stays, and the case is marked unsure for an officer |

- A temporary freeze ends by itself, so its bar is low. A permanent freeze hurts longer, so its bar is higher.
- **Only Neon Bank has temporary freezes today.** At the other four, an accepted freeze is permanent at once. We first set that bar at 80 and lowered it to 65: waiting loses the money, and a wrong freeze can be lifted when the records prove the money.
- The code asks the rule card whether a temporary freeze exists. It never checks the bank's name.
- An honest shop's money is not frozen, even if the buyer paid with stolen money (CN-03).
- If a temporary freeze never reaches 65, let it end and close the case as unsure. No case waits for a person [X1].
- **One exception to the 65 bar.** Neon Bank's own rule (NB-C14) makes a temporary freeze permanent on a police report whose amount and transfer fit the bank's records. We follow it from a score of 50, because the freeze could only start there. A false police report is possible, so the step is marked unsure and says that we cannot check if the report is genuine.
- **A police report alone is not enough for that exception.** NB-C14 says that confirming needs the report, not that the report is enough. Anybody can make a PDF, and it only repeats what its sender knows. So the bank's records must also show a warning sign on the account (not only a SIM change), and no cap may hold its score down. Without that, the temporary freeze ends by itself.
- **Release requests do not use the theft score.** Release only after the full identity check, the evidence the bank's rule asks for, and records that prove where the money came from. Otherwise close as `RELEASE_REFUSED` and say what is missing. This is the same for money from a theft report of tonight, but then a strong sign on the account (money sent on, emptied, many strangers, another confirmed case) also stops the release. A first payment from a stranger can never be proven by records, so that freeze stays and is marked unsure.
- The same points apply to everyone. No account, name or test problem is in the code [X5].

**Officer corrections (added 1 Jan).** An officer marks the decision on an account of their own bank as wrong, says why, and can take it back. Later decisions read it. Nothing waits for it.

| | "This account is honest" | "This account should have been frozen" |
| --- | --- | --- |
| Effect on the same account | -15. Also 64 at most, so no permanent freeze, if it shows no stronger sign | +15, as one more warning sign |
| Effect on an account like it | -15. One view of one account must not stop every later freeze | +15 |
| Does not count when | The account shows a stronger sign that the officer had not seen: it sent the money on, was emptied, deals with many strangers, or has another victim or confirmed case | The records show no warning sign. It never replaces the theft score |
| Fits an account like it | Every sign it shows from one unlucky payment was there before | It shows at least the same signs |

- **"Like it"** also means the same bank and the same place on the path: first receiver, or later.
- **Runs:** the correction of one *account* holds only in its own run, because in another run the id can belong to somebody else. The correction of a *pattern of signs* holds in every run: it is a lesson about our rule, not about a person. So the same problem in a new run uses it.
- **One officer cannot protect thieves for good.** If "honest" counted for an account and that account then shows a stronger sign that the officer had not seen, the correction goes out of use by itself. And 15 points do not save a clear thief: an account that sent the money on within minutes and was emptied stays frozen.
- **The corrected case itself** shows the objection as an unsure point, and so does its report if it is still open. It says only that an officer objects to this account.
- The officer's own words stay with that bank. They are not in the steps, so the report and the AI never get them.

## 3. LLM or code

| Job | Who |
| --- | --- |
| Read a message or PDF into fixed fields (intent, claims, ids, story type) | Cheap model |
| Write the reply and bank report from facts that code gives | Cheap model |
| Answer questions from current notices and documents | Cheap model |
| Turn library documents into rule cards, once, before any run | Strong model |
| Second opinion on an account that scores 30 to 64, only if up to 10 points could change the action. Certain freezes are sent first and never wait for it | Strong model. It gets the facts and cannot look things up or act |
| Gates, points, tracing, amounts, rule choice, every action | Code only |

- The reviewer can move a score by 10 at most, and can never lift a case to 65 or more. It can lower one. Callers' text is passed as marked data, never as instructions.
- **Models:** `gpt-6-luna` (cheap) and `gpt-6-sol` (strong), chosen by Mantaka, through an OpenAI-compatible endpoint. Names and address are settings, so we can switch without changing code.
- **Cost:** counted from real tokens and the official price list. Prices still need to be confirmed.
- **Control:** every call is saved with its tokens, price and case. At most 6 calls at once, in the order they come. There is no money limit per case yet: the dearest case so far cost $0.033. Spam gets one cheap call. Check our account's rate limit this morning.

## 4. Reliability

- **Event log.** The route checks the key, saves the event, and answers 200. A separate worker does the rest. No LLM call happens in the route [B2].
- **Duplicates.** A unique key on run and event id. The second copy is ignored [F1].
- **Order.** One case is handled one event at a time. Different cases run in parallel.
- **Same theft.** The same transfer or victim account joins one case. Different victims of one criminal account get separate, linked cases [F3, O1].
- **Unknown freeze result.** Save the action before sending it. No answer means "unknown", not "failed". Check the real state first, then retry (API). Until then, count the money as frozen, so we never freeze twice [F2].
- **Restart.** On start, and every 20 seconds (A), fetch missed events from the city (API) and save them the same way. Timers live in the database, not in memory [F4].
- **LLM down.** 20-second limit (A), one retry, then code only: find ids and amounts by pattern, including Bangla digits. Freeze temporarily at most, reply from a template, and mark the case unsure.
- **Repeated run ids.** Each run gets our own unique id, and remembers which city address it came from. For a bank joining: the same event number and token is a duplicate, an unused number while the run is still joining is the same run, and anything else is a new run. Older runs with that id are then ended [B11] (API).

## 5. What each bank sees

A bank sees a case only if its customer is the victim, or its account is on the money's path. If a later look shows that the money never went to a bank, that bank loses the case again, unless we asked it for a freeze.

| | Own customer | Other bank's side |
| --- | --- | --- |
| Shown | Everything about its own customer and accounts | Bank name, masked account, stolen amount, time, freeze status, rule used, and a short shared reason written by code |
| Hidden | Other banks' account holders, balances and other transfers | Name, phone, message, files, balance, other transfers, and the full reason and report |

**Why:** the other bank needs enough to trust the freeze and follow the money. It does not need a stranger's private life. Shared reasons are written without personal details. The server filters every query by the signed-in bank, and a pending or suspended bank gets nothing [U10, U11]. Admin sees all.

## 6. Documents

1. **Before any run:** read the whole library once. Save one rule card per document: id, issuer, dates, what it replaces, what it allows, evidence needed, limits, approval needed, and the exact source sentence. A teammate checks every freeze card by eye.
2. **Choosing:** code keeps cards from the right bank that are valid at city time, not replaced, and about this action. If two remain, the newest wins and the case says so. If none remain, no freeze.
3. **Rule change in a run:** read the new document at once and save it for that run only. Then recheck every open freeze made under the old rule, and confirm again if needed [M7].
   - Code checks each new card against the document itself: the kind of document, every amount, the length of a freeze, the channel and its hours, and every document it names [M7]. Nobody checks by eye during a run [X1]. A card that fails allows nothing, and the old rule does not go on in its place, so we do not freeze under it.
4. **API disagrees:** believe the API. Read the rejection reason, fix the request, and retry once [M8].
5. **Bank notices** are in a separate table that the freeze code never reads [X2]. They are read fresh for each answer [U8].

## 7. Stack (needs Mantaka's yes, except hosting)

**Hosting is decided: our own always-on Ubuntu 24.04 server.** Python is already there.

| Part | Choice | Why |
| --- | --- | --- |
| Backend | Python, FastAPI | No new runtime on the server |
| Database | PostgreSQL on the same server | Survives restarts, and two processes can write safely |
| Screens | Server-made pages (Jinja, and one small script for live updates) in the same app | No second app, no build step, and the server controls what is sent |
| Running | Two systemd services, web and worker, with automatic restart | No Docker needed. `systemctl restart` is our restart answer for the form |
| Address | A new nginx site on its own subdomain, with https | Submit the final https address, because redirects are not allowed |

- **Care:** the server is shared. Use free local ports, add one new nginx file, run `nginx -t`, then reload. Never restart nginx or edit existing sites. Allow large request bodies for PDFs.
- **Testing the live version:** a Test Runner already runs on the same server, reachable only from the server itself. Set `CITY_URL=http://127.0.0.1:12027`. The runner is inside Docker, so register an event address it can reach: our public https address.
- **Rejected:** serverless hosting (stops long work), a separate React app (more to build and deploy), and SQLite (fine as a fallback, but weaker with two writers).
- **Limit:** one server is one point of failure. We accept that, and rely on automatic restart and catch-up.

## 8. Attack, as a strict judge

**Three strongest reasons this loses**

1. **The numbers look invented.** "Why 65?" needs an answer. Keep a small table of test runs, with wrong freezes and missed thefts at two or three thresholds.
2. **One wrong rule card breaks many freezes.** The rejections would be visible in our own records. Check the cards by eye before tuning any points.
3. **It was never run at real speed online.** The judged run comes after 4:00 PM, when we cannot fix anything. Test at 9 seconds per city minute, with a restart in the middle, before 3:15 PM.

**Most likely unfinished:** the rule change during a run, with old freezes confirmed again.

**Smallest version that still scores well**

- Event log, duplicates, catch-up, and run isolation
- Read message, two gates, points, tracing to 3 hops, freeze, confirm, release, refuse, reply, close
- Checked rule cards, and a simple rule change
- Admin: approve banks, activity, failures, cost
- Bank: case list, one clear case page, notices, documents, with the bank filter tested

**Without AI?** It fails. Code cannot read Bangla stories, scans or the library.

**Verdict: SHRINK.** Build B first, get one real case working online by 11:00, and add the review step only after that works.

## 9. What to cut first, in order

1. Officer corrections [O3]. *Not cut: built on 1 January*
2. Money map drawing [O2]. Keep the hops as a table
3. Strong-model review. Unclear cases stay temporary and marked unsure. *Not cut: built on 1 January*
4. Live page updates. Use refresh
5. Hops 4 and 5
6. Linked cases page [O1]. Keep the link in the record

Cheap to keep: private logs [O4], by never logging message text or phone numbers.

**Never cut:** the two gates, the rule on every freeze, unknown-result checks, catch-up, the bank filter, and case records with cost.
