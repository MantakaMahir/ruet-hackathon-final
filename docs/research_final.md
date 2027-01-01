# Golden Hour: final research summary

1 January 2027. This joins two research reports into one. I checked the numbers where they disagreed.
**Read level:** KEY PARTS = abstract and main results were read, not every page. ABSTRACT = abstract only.

## 1. Do these 3 things before 12:30 PM

1. **Stop a liar from causing a permanent freeze (15 to 25 min).** Today a real payment (+40) and a theft story (+25) already give 65. A first receiver (+50) with a new account (+15) also gives 65. So a good lie can freeze an innocent person.
   **Fix:** a permanent freeze also needs one sign from the bank records that the caller cannot invent: another separate victim, a receiver already in a confirmed case, money sent on fast, or a cash-out. Without one, use a temporary freeze if the bank allows it. Otherwise ask and watch.
2. **Fix two scoring rules (20 min).**
   - **Long history (-30):** do not give it when the account sends the money on fast. About 60% of mule accounts in real UK bank data were over 1 year old (paper 4). Today such an account scores 50 + 25 + 10 - 30 = 55 and escapes.
   - **Sends on 70% (+25 within 10 minutes):** also give about +15 within 60 minutes. The +15 is our guess. Check it against city time.
3. **Run 6 hard tests and write down the results (25 to 40 min).** False claim, honest shop with many customers, duplicate report, mixed balance, wrong number in a scanned file, and an order to the AI hidden in Bangla, Banglish and English. Report counts, such as "5 of 6 correct".

**If time is left (10 min):** give the LLM the last 3 messages, not only the newest one (paper 10).

## 2. Papers

| # | Paper and link | Abstract in simple words | For us |
| --- | --- | --- | --- |
| 1 | [Bitcoin Redux](https://www.pure.ed.ac.uk/ws/files/251179449/Bitcoin_Redux_ANDERSON_DOA31032018_VOR.pdf). Anderson and others, 2018, workshop. KEY PARTS | Traces stolen coins after they mix with clean ones. For one theft, sharing by percentage marked 93% of all addresses. First in, first out marked 1.35%. | **SUPPORTS** rejecting percentages. **CHALLENGES** stolen-first: the old court rule is first in, first out. |
| 2 | [Context matters](https://doi.org/10.1016/j.fsidi.2022.301475). Tironsakkul and others, 2022, journal. ABSTRACT (the other agent reports reading the full text) | Follows stolen Bitcoin in known thefts and looks at who owns each address. Its "Dirty-First" method shows promise. | **IMPROVES.** The other agent says Dirty-First stops at mixed money, and ours continues. So do not say it proves our method. |
| 3 | [FlowScope](https://cdn.aaai.org/ojs/5906/5906-13-9131-1-10-20200513.pdf). Li and others, AAAI 2020, peer reviewed. KEY PARTS | Finds money laundering by following money through a chain of accounts. In real bank data it caught the thieves with about 10% less dirty money moved than other methods needed. | **SUPPORTS** following money over many steps. |
| 4 | [Following the Fraud: The Role of Money Mules](https://static.rusi.org/following-the-fraud-the-role-of-money-mules.pdf). Westmore and Owen, RUSI, 2025, report. KEY PARTS | Studies real mule accounts from Lloyds Bank (UK). Over half of the money left within an hour. Less than 15% was still there after 24 hours. | **SUPPORTS** speed and sharing. **CHALLENGES** our account age points. |
| 5 | [Following the money](https://zenodo.org/records/25584795/files/Adero-Following-the-money.pdf). Adero, 2026, working paper, simulated data. KEY PARTS | Per 100 checks, a points scorecard found 22 mules and a network model found 56. When mules waited 1 to 4 days, almost every method failed. | **CHALLENGES** our points table. |
| 6 | [Cost Sensitive Credit Card Fraud Detection](https://albahnsen.github.io/files/Cost%20Sensitive%20Credit%20Card%20Fraud%20Detection%20using%20Bayes%20Minimum%20Risk%20-%20Publish.pdf). Bahnsen and others, IEEE ICMLA 2013, peer reviewed. KEY PARTS | Chooses the decision by the cost of each mistake, not by accuracy. This cut the cost of card fraud by 23%. | **IMPROVES** our 65 bar: it should come from the harm of a wrong freeze against a missed theft. |
| 7 | [Design Patterns for Securing LLM Agents](https://arxiv.org/abs/2506.08837). Beurer-Kellner and others, 2025, preprint. KEY PARTS | Main rule: once an LLM reads untrusted text, that text must not be able to trigger any important action. | **SUPPORTS** our main idea directly. |
| 8 | [Defeating Prompt Injections by Design (CaMeL)](https://arxiv.org/abs/2503.18813). Debenedetti and others, 2025, preprint. KEY PARTS | Puts a code safety layer around the LLM. It solved 77% of tasks with provable security, against 84% with no defence. | **SUPPORTS** code control. It does not stop a caller who simply lies. |
| 9 | [Detection, Attribution, Narration](https://arxiv.org/abs/2607.17586). Zhang and others, OCBC Bank, 2026, workshop. KEY PARTS | A real bank scores mules with a trained model, and an LLM only writes the explanation. Correct alerts rose from 61% to 89%. | **SUPPORTS** "code scores, LLM explains". **CHALLENGES** us: a person still checks each alert there. |
| 10 | [Bangla Task-Oriented Dialogue](https://arxiv.org/abs/2610.18060). Lamia and others, 2026, preprint. KEY PARTS | 209 service chats in Bangla, English and Banglish. The best small model understood 57% to 63% of requests. Without earlier messages, models lost 19 to 26 points. Large LLMs were not tested. | **SUPPORTS** checking every id and amount with code. |
| 11 | [Script Shift](https://zenodo.org/records/23878541/files/ScriptShift_arxiv_2026-10-14.pdf). Oli and others, 2026, preprint. KEY PARTS | Hides orders to the AI in text. English attacks worked 45% of the time. Bangla and Banglish attacks worked 8%. | **SUPPORTS** our defence. Test all three forms. |
| 12 | [Project Hertha](https://www.bis.org/publ/othp96.htm). BIS and Bank of England, 2025, report, simulated data. KEY PARTS | Banks found 12% more bad accounts with help from the shared payment system, and 26% more for new crime patterns. | **SUPPORTS** one service for all five banks. |

**Extra, if a judge asks:** [AgentDojo](https://arxiv.org/abs/2406.13352) (629 attack tests for AI agents), [RBIH mule study](https://arxiv.org/abs/2610.21314) (India: found 9 in 10 mules), [Bangla OCR](https://aclanthology.org/2023.emnlp-industry.44/) (4 million images, abstract only), [Federal Reserve on false claims](https://www.frbservices.org/news/fed360/issues/assessing-customer-intent-authorized-party-fraud-trends/).

## 3. Why the tracing rule matters

An account gets Tk 100 honest money, then Tk 100 stolen money, then sends Tk 100 out. How much of it is stolen?

| Stolen first (ours) | First in, first out | Last in, first out | By percentage |
| --- | --- | --- | --- |
| Tk 100 | Tk 0 | Tk 100 | Tk 50 |

No paper proves which one is right for banks. Say: "This is our chosen rule. It is simple, and it never counts the same stolen Taka twice." Save the rule's name in every trace.

## 4. Datasets

| Dataset | What is inside | Use |
| --- | --- | --- |
| **Our own 12 sample cases** | Stories with expected answers | **Use first today.** A person must check the answers first. |
| [Financial scams](https://data.mendeley.com/datasets/znsk27yk3h/2) | Scam and normal messages in Bangla and English. CC BY 4.0 | Test message reading |
| [BanglaTOD](https://huggingface.co/datasets/afri7here/BanglaTOD) | 209 chats, 25 about mobile money. I saw no licence on the page | Test Bangla and Banglish |
| [BanglaTLit](https://github.com/farhanishmam/BanglaTLit) | 42,700 Banglish and Bangla pairs. Check the licence | Test Banglish spelling |
| [IBM AML](https://github.com/IBM-Labs/AML-Data) | Simulated transfers between many banks, with labels. CDLA-Sharing-1.0 | Best for tracing. Start with a small file |

No dataset has everything we need (complaints, money path, bank rules and freeze results together).

## 5. For the pitch

**Name these 3 papers:** RUSI (4), Design Patterns (7), Project Hertha (12).

- **Speed:** "In a UK bank's data, over half of the money in mule accounts was gone within one hour." (4)
- **Safety:** "Researchers say text from strangers must never be able to trigger an important action. In our system, only code can freeze money." (7)
- **Sharing:** "In a simulated test by the BIS and the Bank of England, a shared view helped banks find 12% more bad accounts." (12)

**Hardest question:** "Why should we trust a permanent freeze with no person checking it?"
**Honest answer:** "This is a prototype for a fictional city. Our points are guesses and are not yet tested on real cases. Every freeze has a written reason and covers only the stolen amount. A real bank would also need people, appeals and real testing."
Once change 1 is built, add: "A story alone can never cause a permanent freeze."

**Do not say:**
- "Our system is X% accurate." We have no results yet.
- "Faster freezing gets more money back." We found no study that measures it.
- "Research proves our tracing rule or our 65 bar." It does not.
- "We can detect liars." We found no strong study on this for bank transfers.

## 6. How the two reports compare

| Topic | My report | Other agent's report | Final choice |
| --- | --- | --- | --- |
| Callers who lie | Only named the problem | Gave a clear fix | **Other agent.** Now change 1 |
| Scoring rules | Found the old account problem in real bank data | Said the points are not proven | **Mine.** Now change 2 |
| Testing | Little | Good test list | **Other agent.** Now change 3 |
| CaMeL result | 77% | 67% | **77%.** 67% is from the older version of the same paper |
| Dirty-First | Said it may be like ours | Said it stops at mixed money | **Other agent.** I could not open the full text to confirm |
| OCBC paper | Workshop paper, main results read | "Not verified", abstract only | **Mine** |
| Bangla scam messages | Included | Missing | **Mine** |
| Length | One page, easy | Long, more detail | Short, with the best details added |
