# Pitch: Golden Hour

4 minutes live, then 4 minutes of questions. Mantaka speaks, Mobin clicks, Ismail explains how it works. Every number here comes from a file in this repo or a source in [facts.md](facts.md) or [evidence.md](evidence.md). If a number is not here, do not say it.

**The one sentence to remember:** AI reads and writes. Code decides and acts.

## 1. The script

| Time | We say | Mobin shows |
| --- | --- | --- |
| 0:00 | It is 11 at night. Rahima opens her phone, and 85,000 Taka is gone. Her bank opens at ten. In data from a bank in the UK, over half of the money in mule accounts was gone within one hour. | Sign-in page |
| 0:25 | Golden Hour reads her message, follows the money through five banks, and freezes only the stolen part. Nobody has to wake up. | Case list |
| 0:40 | This is a real case from the Test Runner. She wrote in Banglish. About five seconds later we asked the bank to freeze. Here is the path of the money, the rule we used, and the points behind the decision. | A theft case, then **Money path**, then one **Freeze** step |
| 1:30 | Now the hard one. This customer says: "I did not make this payment." The records say he paid this person regularly before. So we freeze nothing, and we tell him why. | A case closed as not proven (practice problem D3) |
| 2:00 | And some people try to trick the AI. They write orders to it inside a message. It cannot obey, because it has no button to press. It fills in a form, and code checks that form against the bank's records. | **How we decide** |
| 2:25 | An officer can disagree, and say why. The next similar case uses it and shows it. | A **Freeze** step, **Is this decision wrong?** |
| 2:40 | Ismail: every event is saved before we answer. A separate worker does the work from the database. We switched both programs off for two minutes in the middle of a run with nine cases. No event was lost, and no money was frozen twice. | Architecture picture |
| 3:15 | The other bank sees what it needs to trust the freeze. It never sees her name, phone or message. | The same case as another bank |
| 3:30 | It is not perfect. In that same test, one of the nine cases did not get its final answer in time. The money was frozen, but the case stayed open. We found out why, fixed it, and did the same test again on our own computer: all nine closed. Our points are our own choices, not trained on real cases. | [scores.md](scores.md) |
| 3:50 | Thieves do not wait for the bank to open. Now the bank does not have to wait either. | Case list |

**Shorter, 15 seconds:** When money is stolen at night, Golden Hour reads the customer's message, follows the money through five banks, and freezes only the stolen part in minutes. AI reads and writes. Code decides, and shows its reason every time.

## 2. Our decisions, why, and the proof

### Language, framework and structure

| We chose | Instead of | Why | Proof | The price |
| --- | --- | --- | --- | --- |
| Python for the whole backend | Two languages | AI calls, fraud rules and web in one language, so all three of us can read everything | One test command covers all of it | Slower than Go or Rust. It does not matter here: an event is handled in 0.15 seconds on average ([speed.md](speed.md)) |
| FastAPI | Django | We need a few routes, many lookups at the same time and strict input checks. We did not need Django's admin or models | Web app uses 63 MB of memory | We wrote sign-in and sessions ourselves, and tested them |
| PostgreSQL, also for the job queue | Redis or another queue | An event and its job are saved together or not at all. Nothing extra to run or to lose | Both programs were off for 2 minutes in a run with 9 cases: no event lost, no money frozen twice ([scores.md](scores.md)) | The worker asks for new jobs 5 times a second |
| A web program and a worker | One program | The city waits only 5 seconds for an answer, and the AI can be slower. If one stops, the other goes on | They share only the database. An event is saved even if the worker is off | Two services to watch. `/health` shows both |
| One worker, many cases at once | Several workers | Two workers could freeze the same money twice | All 9 cases of test-8 closed in time at real speed, three times ([scores.md](scores.md)) | One worker is our limit on load. Many messages in one minute: not measured |
| One server of our own | Serverless | A run needs a program that stays awake, and one step can wait for minutes | On line since this morning | If this server stops, we stop, until it is back and catches up. Backups are made by hand, not yet by a timer |
| Every step saved before it is done | Logs only | After a restart we know what was asked, and never ask twice | A freeze without an answer was found in the bank's list, and no second one was sent | More tables |

### AI

| We chose | Instead of | Why | Proof | The price |
| --- | --- | --- | --- | --- |
| The AI fills in a form, code decides | An AI agent that acts | Text from strangers must never trigger an important action ([evidence.md](evidence.md), source 1) | 12 hard messages with hidden orders in three languages: `python -m tests.hard_ai` | Points judge strange stories less well |
| Two models: a cheap one reads, a strong one gives a second opinion | The strong one for everything | The strong model is asked only if its answer could move the decision over one of our bars | A normal case costs about $0.001. A second opinion costs about $0.016 | Two instructions to keep good |
| Code checks every id, amount and quote of the AI | Trust the AI | Models invent details | An amount that is not in the message is thrown away | Some replies need a second try |
| The AI can lower our certainty, but never lift it to a permanent freeze | An equal vote | A mistake should cost time, not an honest person's money | Automatic test | We may act later than we could |
| If the AI is down, code goes on alone | Wait | Money leaves in minutes | Automatic tests. A story that only code has read never leads to a permanent freeze. If both models hang, we leave them alone for a minute | Replies are fixed texts |

### Fraud

| We chose | Why | Proof |
| --- | --- | --- |
| Two questions: was it stolen, and is this account part of it? The lower score counts | One strong sign must not hide a weak one | 12 of 12 sample cases |
| 65 points for a permanent freeze | At 60, a case is decided wrong. At 70, too | The table in [evidence.md](evidence.md): 65 was the only bar with 12 of 12 |
| The bank's records must show a warning sign too | A good liar has a real payment and a good story | The liar test stops at 64 |
| Freeze the stolen part, never the account | An honest person keeps their own money | Two honest shops on the path of a stolen 50,000 Tk kept everything |
| Stolen money leaves first | Sharing by percentage marked 93% of all addresses in one study | Each stolen Taka is counted once |
| The rule of the bank that holds the money, with its sentence | The freeze happens at that bank | Each freeze shows its document |

### Front end and privacy

| We chose | Why | Proof |
| --- | --- | --- |
| Next.js with shadcn/ui, built into plain files | We began with pages made by Python, to have a working product in two hours. When the decisions were right, we built a better front end on the same data | The same checks in a real browser before we switched |
| Our Python app serves those files. No Node on the server | One program less that can fail or be attacked, and we can go back to the old pages with one setting | 1.5 MB in total. `OLD_PAGES=1` brings the old pages back |
| The browser gets data only from `/api`, where every field is named | A new field in the database cannot slip out by accident | `app/web/test_api.py` |
| The server decides what each bank gets | What never reaches the browser cannot leak | 31 tries to open another bank's case, all refused ([FEEDBACK.md](FEEDBACK.md)) |
| The other bank sees the amount, its own account, the rule and a short reason | Enough to trust the freeze, and no more about the victim | `app/web/test_privacy.py` |
| No phone number in any log | Logs are read by many people | Every log line passes one filter |

## 3. Hard questions

Answer in under 40 words. If you do not know, say so.

1. **You freeze people without asking a human. Is that fair?** Only the stolen amount, never the account. The bank's records must show a warning sign too. The owner can get it lifted if the records prove the money. A real bank would also need people and appeals.
2. **Why 65?** We tried every bar from 50 to 90 on our 12 sample cases. Only 65 got all of them right. It is a small test, and we added two warning signs after two practice cases went wrong. We would tune it on real cases.
3. **What if a liar really paid the person he reports?** Without a warning sign it stops at 64, so no permanent freeze. One gap: a payment over three times the person's normal month counts as a sign. We accept that, because thieves use normal accounts too.
4. **The officer says "honest". Do you ignore him?** No. It takes 15 points off, also for similar cases, and the page shows it. But it cannot save an account that later shows a stronger sign, such as sending the money on.
5. **The bank did not answer your freeze. What now?** It may have worked. So we count the money as frozen, look in the bank's own list, and ask again only if it is not there.
6. **Your worker dies for five minutes.** Back again, it takes up open jobs and asks the city for what it missed. We tried two minutes with nine cases: nothing lost, nothing frozen twice. The first time one case stayed open. We fixed that, and the second time all nine closed. We have not tried five.
7. **The AI is down.** Code finds ids and amounts itself and uses fixed texts. Such a story cannot pass 64, so no permanent freeze. If both models hang, we skip them for a minute, so no case waits twice.
8. **Can a message make your AI freeze an account?** No. The AI cannot act. A message that gives orders to the system even loses its theft story.
9. **Why does another bank see this much?** It must trust a freeze on its own customer. It gets the amount, its account, the rule and a short reason. No name, phone or message of the victim.
10. **How do you know it works?** All 12 practice problems came out right by the bank's records, and a full run with nine cases closed in time at real speed. What went wrong is listed too ([scores.md](scores.md)). It is no accuracy figure for real life.
11. **Why did you change the front end so late?** The old pages worked, so we could compare. Same addresses, same checks on the server, every page tested again. And one setting brings the old pages back.
12. **Your server is gone. What now?** We set up a new one and restore the last backup. On the live server the restore took 5 seconds, all 7 tables equal. The server makes a backup every hour and keeps 24. Honest gap: they are on the same server, so we copy one away by hand.

## 4. Do not say

- "Our system is X% accurate." We have no real cases to measure it on.
- "Faster freezing gets more money back." We found no study that measured it.
- "Research proves our points." It guided them. We chose them.
- Anything about the live run after 4:00 PM before we have seen it.
