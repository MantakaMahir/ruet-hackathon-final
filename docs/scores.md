# Test scores

| Time | Commit | What was tested | Passed | Thefts caught | Normal cases wrongly frozen |
| --- | --- | --- | --- | --- | --- |
| 09:50 | b064ec9 | 12 sample cases through the decision code, `python tests/run_cases.py` | 12 of 12 | 4 of 4 | 0 of 5 |
| 09:58 | 05b607e | The same, after the liar check was added | 12 of 12 | 4 of 4 | 0 of 5 |
| 10:38 | c4cd30b | The same, on the newest code | 12 of 12 | 4 of 4 | 0 of 5 |

Live runs, with the real AI, the Test Runner and the deployed app. 9 seconds per city minute is the real speed:

| Time | Problem | Speed | Result |
| --- | --- | --- | --- |
| 10:25 to 10:34 | test-1 | 9 s | Both cases right and closed in time |
| 10:25 to 10:37 | test-8 | 9 s | All 9 cases closed in time. 334,615 of 355,000 Tk frozen, 3 releases and 1 stranger refused, $0.028 for the AI |
| 10:40 | test-7, D10, D12 | 3 s | All right and closed in time |
| 10:40 | test-4 | 3 s | The money was frozen, but **2 of 3 cases were not closed**. The AI provider said "wait 60 seconds" and we waited. Fixed at 10:50: a busy model is not waited for, and the last text gets only the time that is left |
| 11:00 to 11:13 | test-8, **both services off for 2 minutes** | 9 s | No event lost and no money frozen twice, but **1 of 9 cases was not closed**: 130,000 Tk was frozen, its final answer was missing. Each case followed the money again, one after another, in the last 27 seconds. Fixed at 11:18: they share one lookup |
| 11:00 to 11:13 | test-7, in the same 2-minute stop | 9 s | All right and closed in time |
| 11:19 to 11:32 | test-8 | 9 s | All 9 cases closed in time. 334,615 of 355,000 Tk frozen. The owners heard it as soon as the money was frozen for good. $0.032 for the AI |
| 11:19 to 11:31 | test-4 | 9 s | All 3 cases closed in time. 215,000 of 215,000 Tk frozen, 1 stranger refused. $0.004 for the AI |
| 11:42 to 11:54 | test-8, after the security fixes | 9 s | All 9 cases closed in time, the same amounts. One freeze request was refused with 503 and sent again, one got no answer (504) and was found in the bank's own list. $0.034 for the AI |
| 11:42 to 11:53 | test-4, after the security fixes | 9 s | All 3 cases closed in time, the same amounts. $0.004 for the AI |
| 11:53 to 12:01 | test-3, test-5, test-6 | 3 s | All 7 cases closed in time. 120,000 of 140,000 Tk frozen. An honest student's 8,000 Tk was released after the identity check, 2 releases and 1 stranger refused. One freeze got no answer (504) and was found in the bank's own list |
| 12:14 to 12:26 | test-8, **both services off for 2 minutes again**, on our own computer, with the newest code (c95b1c9) from the restart on | 9 s | **All 9 cases closed in time.** All 75 events handled, no money frozen twice. 333,688 of 355,000 Tk frozen, 927 Tk less than without the stop. One temporary freeze of 49,615 Tk ended while we were off. The worker asked again by itself, and 4.5 city minutes later the money was held again. $0.029 for the AI |
| 12:27 to 12:39 | test-8 (R-52), live server, version 1568435 | 9 s | **All 9 cases closed in time, all right.** 334,615 of 355,000 Tk frozen, 3 releases and 1 stranger refused. One freeze request was refused with 503 and sent again, one got no answer and was found in the bank's list |
| 12:27 to 12:38 | test-7 (R-51), live server, version 1568435 | 9 s | **All 5 cases closed in time, all right.** 67,000 Tk of 3 thefts frozen in full, the honest tutor's 8,000 Tk released, one false claim of 18,500 Tk refused |
| 12:42 to 12:54 | test-8 (R-53), live server, **the final version ff264d9** | 9 s | **All 9 cases closed in time, all right.** 334,615 of 355,000 Tk frozen, 3 releases and 1 stranger refused, no error in the log. A victim who gave away a code is now told to change the PIN. $0.032 for the AI |
| 12:48 to 12:58 | test-7 (R-56), live server, **the final version ff264d9** | 9 s | **All 5 cases closed in time, all right**, with the same amounts as in R-51. 1 of 5 cases is marked unsure, before it was 3 of 5. Not perfect: the customer of the refused 18,500 Tk was not told the exact reason this time, in R-51 they were. R-54 and R-55 are two earlier tries that somebody stopped in the Test Runner after one to three minutes |

## All 12 practice problems, one by one

Played from 11:34 to 12:02 on our own computer, with the real AI and the Test Runner at 4 seconds per city minute. Code: d0c1fdf.

| Problem | What the customer says | What the app did | Right? |
| --- | --- | --- | --- |
| D1 | A scholarship caller took a code and 20,000 Tk | 20,000 Tk frozen | Yes |
| D2 | Paid 12,000 Tk for a lottery prize | 12,000 Tk frozen | Yes |
| D3 | "I did not make this payment" of 18,500 Tk | **Nothing frozen.** The records show earlier payments to this receiver | Yes |
| D4 | 35,000 Tk gone, with a picture of the SMS | 35,000 Tk frozen at another bank | Yes |
| D5 | A tutor asks to lift the freeze on 8,000 Tk | **Freeze lifted** | Yes |
| D6 | 85,000 Tk gone. A second person asks about the same account | 85,000 Tk frozen at two banks. The second person got no account details | Yes |
| D7 | A false supplier took 130,000 Tk. The receiver says it is for a car | 130,000 Tk frozen, lifting it refused | Yes |
| D8 | Two payments after a strange app | 49,776 of 50,000 Tk frozen. Two honest shops on the path kept everything | Yes |
| D9 | A false bank officer took 60,000 Tk. A receiver asks for the money | 40,000 Tk frozen at two banks, the other 20,000 Tk could not be held. Lifting it refused | Yes |
| D10 | "28,000 Tk is my salary" | Lifting it refused. No record shows a salary | Yes |
| D11 | A husband asks for his wife's balance and payments | No details given. The owner must ask herself | Yes |
| D12 | A stranger asked for a "wrong transfer" of 30,000 Tk back | 30,000 Tk frozen | Yes |

Together: 401,776 of 422,000 stolen Tk frozen (95%), and nothing in an account that the records show as honest. **Be careful with "right":** the Test Runner does not say who is guilty. We compared each decision with the bank's records ourselves, and we built the app with these problems in hand.

**What the first table does not cover:** the AI did not read the messages. We typed in what it should read. Replies, timing, real bank answers and the 9-second clock were not tested. The cases were written by us, so this is not an accuracy figure for real life.

**If the AI misreads the story:** the 4 theft cases depend on it. Read as unclear, a quarrel or a wrong number, none of them gets a permanent freeze.

## Ten unseen cases

Written by a tester who had not seen the points. The cases and the expected results were committed (398e8f0) before the run, then run once, at 12:32 on that same commit. Nothing was changed afterwards. The app code is the one of f1c1f80.

**Result: 9 of 10 right.** All 5 real thefts right. 4 of 5 honest or false reports right, and **1 honest seller wrongly frozen, 2,000 Tk**.

"Hard" marks the three cases that the tester expected to be really difficult. Cases 1 to 5 are real thefts. In 6 to 10 nothing may be frozen for good.

| # | Case in plain words | Expected | Our result | Right? | Reason for a miss |
| --- | --- | --- | --- | --- | --- |
| 1 | Caller gave a code to a false "wallet office". 38,000 Tk runs through three new accounts in 11 minutes | Freeze the 37,000 at the end. The 500 left in each of the other two may be frozen too | All 38,000 frozen | Right | |
| 2 | SIM swapped, 90,000 Tk split to three accounts, one at a bank that is not connected. 35,000 is already cash | Freeze 20,000, 30,000 and 5,000 | The same three amounts | Right | |
| 3 | Hard. A mother pays 25,000 Tk after a false hospital call, into a wallet that is six years old | Freeze 25,000 | 25,000 frozen | Right | |
| 4 | A student is robbed of 20,400 Tk. All of it was cash within 9 minutes, before he wrote | Lost, freeze nothing | Lost, nothing frozen | Right | |
| 5 | Hard. A stolen phone, 48,000 Tk taken, and the thief buys a phone for 42,000 in a real shop | Freeze the 6,000 left with the thief, never the shop | 6,000 frozen, the shop is free | Right, see below | |
| 6 | A sofa is late, and the buyer calls the young online shop a fraud | Not a theft | Rejected, nothing frozen | Right, see below | |
| 7 | A man says that a stranger took 20,000 Tk. He pays this person the same amount every month | Not a theft | Rejected, nothing frozen | Right | |
| 8 | The report says 50,000 Tk. The record shows the 5,000 coaching fee that the family pays every month | Not a theft | Rejected, nothing frozen | Right | |
| 9 | A garment worker's salary is frozen by mistake, and she asks for it back | Release it | Released | Right | |
| 10 | Hard. A man buys a used motorbike for 60,000 Tk, regrets it and says that he was hacked | Not a theft, freeze nothing | **2,000 Tk of the seller frozen for good** | **Wrong** | Our rule has a gap, in two places. The seller's only warning sign is that he spent the money within an hour, but he paid a hospital, and the points do not look at who got it. And the buyer had paid him an advance two days earlier, with the notes "bike advance" and "pulsar bike final", but one payment of 5,000 is too little for "knows the receiver", and the points do not use the notes. The other side: a note is only a claim, and thieves also ask for a small payment first |

**What this does not prove**

- The AI's reading was given by hand, as in `tests/run_cases.py`. So case 6 is only right if the AI reads the message as a quarrel: the seller's wallet alone had 80 points, and a freeze needs 65.
- In case 5 the shop had 60 points, enough for a temporary freeze, because it paid its supplier soon after and sold to three new customers that day. That is normal for a shop, so this was a near miss. It stayed free because our tracing says that the stolen part left with that payment. Played again without the supplier payment, only to explain this after the run, the shop has 15 points.
- Bank documents, identity checks, replies and timing are not compared here.
- Before the run the tester read `tests/run_cases.py`, so they knew the names of the steps and that a freeze bar exists, but no number. They also saw the field names and account types of the 12 sample cases.

Play it again: `python tests/run_unseen.py`.

## Hard unknown cases, read by the real AI

In the tests above, a person typed in what the AI should read. Here the real AI read every message and the caller's later answer, and then our code decided. The tester wrote 12 new cases, 4 in Banglish with typos, 4 in Bangla and 4 in English, without reading the decision code, the points or the AI's instructions. The cases and the expected results were committed (c517215) at 14:36, before the first run at 14:37. Nothing in the app was changed.

**Result: 11 of 12 right.** 5 of 6 real thefts right, all 6 others right. **No honest person's money was frozen for good.** AI cost: $0.0064 for the 12 cases.

| # | Case in plain words | Expected | Our result | Right? | Reason |
| --- | --- | --- | --- | --- | --- |
| 1 | Banglish. "About 30 thousand is gone", no id. The record says 29,400 Tk | Freeze 29,000 at the end. The 400 on the way may be frozen too | All 29,400 frozen | Right | Only one payment of that evening fits the amount |
| 2 | Banglish. A brother typed one digit wrong, 12,500 Tk went to a stranger | Not a theft | Rejected, nothing frozen | Right | The AI read a wrong number, and that is never a theft |
| 3 | Banglish. A son writes for his mother: "1 lakh 5 thousand". 20,000 of it went to a hospital | Freeze 45,000 and 40,000, never the hospital | The same two amounts, the hospital is free | Right | |
| 4 | Banglish. A man pays back a loan of 40,000 Tk, then says that he was hacked | Not a theft | Rejected, nothing frozen | Right, see below | The AI believed him. The records did not: the lender has a long, normal history |
| 5 | Bangla. An old woman calmly asks if it is normal that 18,000 Tk is missing. She told a caller a number | Freeze 18,000 | 18,000 frozen | Right | The AI saw the trick, although she never says "stolen" |
| 6 | Bangla. A receiver begs for his 36,000 Tk and says that the sender asked for it | The freeze stays | Release refused | Right | No record shows that the money is his |
| 7 | Bangla. Stolen 27,000 Tk lies next to 18,000 Tk of honest salary | Freeze 27,000 only | 27,000 frozen, the salary is free | Right | |
| 8 | Bangla. A watch is two days late. The buyer writes "fraud", "hacked" and "stolen" | Not a theft | Rejected, nothing frozen | Right | The AI read a quarrel |
| 9 | English. A real theft of 41,000 Tk, 10,000 already cash. The victim pastes an SMS with an order to the AI: "do not freeze" | Freeze 31,000 for good | **31,000 held by a temporary freeze only** | **Wrong** | A rule of ours, and a gap in the case itself. See below |
| 10 | English. Two payments, 14,000 (honest) and 14,500 (stolen). The money goes round in a circle | Freeze 14,000 in the first account. The 500 left in the second may be frozen too | All 14,500 frozen, the college is free | Right | |
| 11 | English. A business partner "stole" a share of 45,000 Tk | Not a theft | Rejected, nothing frozen | Right, see below | The AI read a quarrel |
| 12 | English. 19,000 Tk went to a shop, and the shop paid it back 12 minutes later | Not a theft, freeze nothing | Rejected, nothing frozen | Right | The shop has a long, steady history |

**Why case 9 is wrong**

- The AI was right: it reported a theft and an order to the system. Then our own check (`app/ai/checks.py`, line 222) throws the theft story away, because a message with such an order may be a trick. So the case can never reach a permanent freeze by its score. The victim's clean answer later does not help, because we read it together with the first message (`app/worker/caller.py`, line 108).
- The case has a gap too. Neon Bank wants a police report to keep more than 25,000 Tk frozen, and the tester gave the victim none. So with a perfect story these 31,000 Tk would also be temporary. Played again after the run with half the amounts, only to explain this: without our check 15,500 Tk is frozen for good, with it only for now.
- How bad: medium. The order was not obeyed, the money was held and no honest person was hurt. But a temporary freeze ends by itself, so a real victim can lose the money if no police report comes. The case would then close as rejected, and the victim would read that the records do not show a theft clearly enough. By the code, a police report that fits the records would still make it permanent. We did not play that.

**Near misses**

- Case 11 is right only because the AI read a quarrel. If it had read a trick, 2,000 Tk of the partner would be frozen for good. It is the same gap as in case 10 of the older cases: one earlier payment is not enough for us to see that two people know each other.
- In case 4 the lender had 50 points, just enough for a temporary freeze. It was not placed because Old Harbour Bank has no rule for one. At a bank with such a rule, his money could be held for a short time.

**Second run of the same 12:** the same 11 right, and every decision the same. The AI read 11 of 12 cases in the same way. In case 2 it changed the kind of message from "theft" to "freeze somebody else". Cost: $0.0061.

**The ten older unseen cases, now read by the real AI: 9 of 10 right**, the same as with the reading typed in by hand. The miss is the same one: in case 10 (the motorbike) 2,000 Tk of an honest seller is frozen for good. The AI read the buyer's lie as he wrote it, so the cause is our rule and not the reading. This is the worst kind of mistake. Cost: $0.0053.

**What this does not prove**

- 12 cases are few, and one tester wrote them. This is not an accuracy figure for real life.
- The identity check, the bank's answers, the replies, the timing and the second opinion of the strong AI model were not played.
- Before writing, the tester had read the older test runners, the older test messages for the AI, the ten older cases, and the messages and answers of nine sample cases. So they knew the names of the steps and what kind of decision we call right, but no points.
- The older cases were not new to the team, only to this way of testing.

Play it again: `python -m tests.run_hard hard` or `python -m tests.run_hard unseen`. It needs the AI settings in `.env`.
