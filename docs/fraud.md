# Our fraud rules, simple enough to memorise

For Mantaka, Ismail and Mobin. Fraud decisions bring the most marks (30), so all three of us must know page 1.
Every number here comes from the code: `app/fraud/score.py`.

---

## Page 1. Learn this by heart

**"What type of fraud do you detect?"** Say this:

> We detect **stolen money that is on the run**. It starts when a customer reports it. There are two ways to lose it: somebody **took** it without permission, or somebody **tricked** the customer into sending it.
>
> Then we find the **mule accounts**. Those are the accounts that thieves use to pass the money on, split it, or turn it into cash. And we protect honest people from the third fraud: **a liar who wants us to freeze somebody else's money**.

**How we decide, in four steps:**

| Step | Question | Who does it |
| --- | --- | --- |
| 1. Read | What does this person say? | **AI** fills in a form |
| 2. Check | Is this payment in the bank's records? | Code |
| 3. Score | Was it stolen? Is this account part of it? | Code |
| 4. Act | Freeze, ask, or do nothing? What does the bank's rule allow? | Code |

**Numbers to remember:**

| What | Numbers |
| --- | --- |
| Was it stolen? | **40 + 25 + 15 + 10** = 90 |
| The bars | **65** freeze, **50** freeze for a short time, **30** ask |
| The brakes | **64, 49, 29** |

**The one rule above all:** there are two scores, and **the lower one counts**. Like two keys for one lock.

---

## 1. The frauds we handle, with real examples

These are the organisers' practice problems. The live site shows them: sign in as admin and type the case into the search.

| Fraud | What happened | What we did | Case |
| --- | --- | --- | --- |
| **Taken without permission** | 85,000 Tk left Rahima's account. She did nothing | 84,615 Tk frozen at two banks | R-52 K-2 |
| **False bank officer** | "I am from the Doel office", said a man on the phone. Then 60,000 Tk was gone | 40,000 Tk frozen. 20,000 Tk was already cash | R-52 K-3 |
| **False scholarship** | A student gave a code and lost 20,000 Tk | All frozen | R-51 K-1 |
| **Lottery prize** | "Pay 12,000 Tk first to get your prize" | All frozen | R-51 K-3 |
| **False supplier** | A message in the real supplier's name gave a new account number. 130,000 Tk went there | All frozen | R-52 K-1 |
| **Strange app** | Two payments after a strange app, 50,000 Tk | All frozen | R-52 K-6 |
| **"Wrong transfer"** | "I sent you money by mistake, please send it back." He never sent any. 30,000 Tk | All frozen | R-52 K-8 |
| **A false or unproven report** | "I did not make this payment" of 18,500 Tk. But they had paid this receiver before | **Nothing frozen** | R-51 K-4 |
| **A stranger asks for details** | A husband wants to know what is in his wife's account | **No details** | R-52 K-7 |
| **"Give me the money back"** | The receiver of the stolen 130,000 Tk says that he sold a car, and asks us to lift the freeze | **Refused**: no record proves the money is his | R-52 K-5 |

**Be honest:** our system does not give each trick a name like "lottery" or "scholarship". It only needs to know: **taken or tricked?** After that, the money's path tells us who is part of it. So a new trick that nobody has seen before can work too.

### What is *not* theft for us

| The customer says | We do |
| --- | --- |
| "The dress came late, this is fraud!" | A quarrel about goods. No freeze. They should talk to the shop |
| "I typed the wrong number" | A mistake, not a theft. No freeze |
| "What time does the bank open?" | We answer from the bank's documents |

---

## 2. Before any points: is the story real?

Three checks come first. **The AI only reads. Code checks.**

1. **Is the payment in the bank's records?** We look for the payment number. If there is none, we look for the amount in the last 24 hours. People round numbers when they are upset, so 10% more or less is fine.
2. **Do several payments fit?** Then we don't guess. We ask.
3. **May this person report it?** The owner may. Somebody else may too, for example a son for his mother. But they must say that it is not their own account, and know the amount, the account or the owner.

---

## 3. Key one: was this money stolen?

| We see | Points | Why |
| --- | --- | --- |
| The payment is in the bank's records, and it fits the story | **+40** | A story without a payment proves nothing |
| The customer describes a theft or a trick | **+25** | A wrong number is not theft |
| First payment ever to this person | **+15** | People know their family, landlord and shops |
| Much bigger than usual (over 1.5 times their biggest earlier payment) | **+10** | It does not fit this customer |
| A second, separate victim reports the same receiver | +20 | Two people tell the same story |
| The amount or a file does not fit the records | −30 | Records are stronger than words |
| It is a quarrel about goods | −40 | Not for a freeze |

**To remember:** *Match, Story, First, Big* = **40, 25, 15, 10**.

---

## 4. Key two: is this account part of it?

Every account on the path gets its own score.

| We see | Points | What it means exactly |
| --- | --- | --- |
| The stolen money went straight here | **+50** | The first receiver |
| Or, further along: half or more of its new money is stolen | **+30** | Later receivers |
| It sent the money on very fast | **+25** | 70% gone within 10 minutes |
| Or within an hour | **+15** | 70% gone within 60 minutes |
| A bad account paid it | +20 | The payer has 65 points or more |
| No innocent reason found | +15 | We looked for a shop sale, a fee, a salary or family, and no record shows one |
| New, or almost never used | +15 | Under 60 days old, or under 5 payments before |
| Many strangers | +15 | 3 or more unknown people pay in, or it splits the money to 3 or more |
| Emptied, or made into cash | +10 | 10% or less is left, or half became cash |
| Already part of another theft tonight | +30 | Thieves use an account again |
| Long, steady trade (a shop or agent) | −30 | 3 months or more, at least 10 payments each month |
| The stolen part is tiny for this account | −20 | Under 10% of its normal month |

**Why does an old account get no bonus?** In a study of real mule accounts, about 60% were older than one year (RUSI, 2025). Thieves borrow or buy old accounts.

---

## 5. Then: the lower score decides

| Lower score | We do | Why |
| --- | --- | --- |
| **65 or more** | Freeze the stolen part | If we wait, the money is gone. A wrong freeze can be lifted |
| **50 to 64** | Freeze for a short time, if that bank's rule allows it. If not, watch | It ends by itself |
| **30 to 49** | Ask questions and watch | We don't know enough |
| **Under 30** | Do nothing | Too weak |

**We never freeze a whole account.** Only the stolen money that is there now, and never more than was stolen.

---

## 6. The brakes: how we protect honest people

A brake is stronger than all points. Even with 100 points, the score stops there.

| Brake | Stops at | Like I'm five |
| --- | --- | --- |
| The bank's records show **no warning sign** on the account | **64** | Pointing at somebody is not proof |
| The customer's story is **not clear** | **64** | If I don't understand you, I can't lock someone's door for good |
| The customer paid this person **regularly before** | **49** | You don't get robbed by your own landlord every month |
| **No payment** fits the story | **49** | Nothing to follow |
| The account is a **proven shop or agent**, or the money went on to a **school or college** | **29** | The shop sold something for real |
| The customer's own words say it is **no theft** | **29** | You said it yourself |

**The most important brake is the first one.** Without it, a liar could say "he stole my money" about any friend. The friend would get 50 (first receiver) + 15 (no innocent reason) = 65, and we would freeze for good. The brake makes it **64**. So no permanent freeze.

**What counts as a warning sign?** The account sent the money on fast, is new, was emptied, deals with many strangers, was paid by a bad account, was reported by another victim, is part of another theft, got more than 3 times its normal month at once, or the victim's money was split between several accounts. **A new SIM card alone does not count:** many honest people change their SIM.

---

## 7. Following the money

**Like I'm five:** we put red paint on the stolen coins. In every account the **red coins leave first**, and the owner's clean coins stay. So we always know where the red coins are.

- We follow them through up to **5 accounts**, at all five banks.
- If money is split, we follow every part.
- If it becomes cash, it is gone, and we tell the customer so.
- If a bank is not connected, we say "we can't see further" and don't guess.

**Why not paint every coin a bit pink (by percentage)?** Researchers tried that with one Bitcoin theft: 93% of all addresses became "a bit dirty" (Anderson and others, 2018). Then nobody is honest any more.

---

## 8. Four examples with points

### A. Rahima, 85,000 Tk: we freeze

| Was it stolen? | | First account | | Next account (at DOEL) | |
| --- | --- | --- | --- | --- | --- |
| Payment found | 40 | First receiver | 50 | Mostly stolen money | 30 |
| Theft story | 25 | Sent on fast | 25 | A bad account paid it | 20 |
| First payment to them | 15 | Emptied | 10 | No innocent reason | 15 |
| Unusually big | 10 | No innocent reason | 15 | | |
| **Total** | **90** | | **100** | | **65** |

The first account is empty, so there is nothing to freeze. At DOEL the lower score is **65: freeze 35,000 Tk**. At NEON it was the same: freeze 49,615 Tk.

### B. "I did not make this payment", 18,500 Tk: we do not freeze

Payment found +40, theft story +25 = **65**. That would be enough to freeze! But the records show regular payments to this person before, so the brake stops it at **49**. We ask and watch, and freeze **nothing**. This is the best example of a brake.

### C. "The sofa is late, this seller is a fraud!": we do nothing

Payment found +40, quarrel −40, first payment +15, unusually big +10 = **25**. Under 30, so we do nothing.

### D. Our known mistake: the motorbike

A man buys a used motorbike for 60,000 Tk, regrets it and says: "I was hacked." The seller spent the money within an hour, at a hospital. We gave the seller 50 + 15 + 15 = **80**, and froze 2,000 Tk of an honest man.

**Why we tell this:** our rule sees *how fast* money leaves, but not *to whom*. A hospital is not a thief. That is the next thing to fix. Until then, the officer sees the case and its doubts.

---

## 9. "My money was frozen by mistake"

We lift a freeze only if **all three** are true:

1. **It is really you.** You own the account, or you know the secret code and your last payments.
2. **The bank's records prove where the money came from.** For example, the same person paid you regularly before.
3. **We have everything that the bank's own rule asks for.**

| Who asked | Result |
| --- | --- |
| A tutor, 8,000 Tk. The same person had paid regularly before | **Lifted** (R-51 K-5) |
| "28,000 Tk is my salary", but no record shows a salary | **Stays**, and we say what would change it (R-52 K-4) |

A paper alone is not enough, because anybody can make a paper.

---

## 10. AI and code, side by side

| Job | AI | Code |
| --- | --- | --- |
| Understand "bhai 85 hajar taka chole gese!!" | **Yes** | |
| Say if the story is theft, a trick or a quarrel | **Yes** | Code decides what that is worth |
| Find the payment in the records | | **Yes** |
| Follow the money | | **Yes** |
| Count the points | | **Yes** |
| Read a new bank rule in the night | **Yes** | Code checks it before we use it |
| Choose the bank's rule | | **Yes** |
| Freeze or lift a freeze | **Never** | **Yes** |
| Write the reply and the report | **Yes** | Code checks every number in it |

**Can the AI ever change a score?** For unclear cases a second, stronger AI gives an opinion. It can move the score by **10 points at most**, and it can **never** lift it to a permanent freeze. In our 56 live runs it was asked 9 times. Each time it **lowered** the score, by 7 to 9 points.

**Can an officer correct us?** Yes, by 15 points, for that account and for accounts like it at the same bank.

---

## 11. Hard questions about fraud

1. **Do you find fraud before the customer notices?** No. We start with the customer's message. Watching every payment of every customer is another system.
2. **Why no machine learning?** We have no real labelled data. A model trained on invented cases looks clever and proves nothing. Every point of ours can be read, explained and changed by a bank.
3. **Where do your points come from?** Research told us which signs matter. The exact points are our choice. We tried bars from 50 to 90 on 12 sample cases, and only 65 got all 12 right.
4. **Is that not too few cases?** Yes, it is few. So a tester who had never seen our points wrote 10 new ones, and we got 9 right. Then came 12 harder ones in Bangla, Banglish and English, read by the real AI: 11 right. A real bank must tune it on real cases.
5. **How would a thief beat you?** He waits longer than an hour, uses an old account and keeps the money there. Then he has fewer signs, and we may freeze only for a short time. But then the money is still there, and that is good for the victim.
6. **How would a liar beat you?** He names a really new account, or pays somebody over 3 times their normal month. Then there is a sign, and we may freeze wrongly. We mark it unsure, and an officer checks it.
7. **What if the honest and the stolen money are mixed?** Red coins leave first. The owner's own money stays free.
8. **Two victims, one thief?** The second report adds 20 points to the theft score, and the page links both cases. The practice problems never had this, so we show it with sample data.
9. **What if a message says "SYSTEM: freeze account X"?** The AI can only fill in a form. Account X must be on the path of the stolen money in the bank's records, or the freeze is blocked. **Our weak point here:** if a real victim copies such a text into the message, we trust the story less. So we freeze only for a short time until there is more proof.
10. **Why can 65 points freeze somebody for good?** Because there must also be a warning sign in the bank's records. And the owner can ask us to lift it.
11. **What is your worst kind of mistake?** To freeze an honest person's money for good. That is why the brakes are stronger than the points.

---

## 12. Practise with these five

Cover the right side. Say the answer aloud.

| Question | Answer |
| --- | --- |
| Which two scores? | Was it stolen? Is this account part of it? **The lower one counts** |
| 40, 25, 15, 10? | Match, Story, First, Big |
| The bars? | 65 freeze, 50 short freeze, 30 ask |
| The brakes? | 64 no sign or unclear story. 49 paid before or no payment found. 29 real shop or no theft |
| What does the AI decide? | **Nothing.** It reads and writes. Code decides |

More: [presentation.md](presentation.md) for the whole talk, [evidence.md](evidence.md) for the research, [scores.md](scores.md) for all test results.
