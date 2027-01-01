# Why we designed it this way

Each main choice, the research behind it, and how we tested it. Mobin found the papers ([research_final.md](research_final.md)). On 1 January we opened them again and checked each number below in the text.

**What research does not prove:** our exact points, our bars of 50 and 65, and our stolen-money-first tracing rule. Those are our own choices, tested only on sample cases.

## Choices and proof

| Our choice | What the research says | How we use it | Our test |
| --- | --- | --- | --- |
| The AI reads and writes. Only code can move or freeze money | After an AI reads untrusted text, it must be "impossible for that input to trigger any consequential actions" [1]. CaMeL is built that way: it solved 77% of test tasks with provable security, against 84% without protection [8] | The AI fills a strict form. Code checks every id and amount against the records, then decides | 12 hard messages with hidden orders and lies in English, Banglish and Bangla (`python -m tests.hard_ai`, needs the AI settings). We saved no output, so we give no score here |
| Test attacks in Bangla and Banglish too | Hidden orders worked in 45.4% of English tests and 7.9% of Bangla-form tests [2] | The same protection for every language | In the same 12 |
| Act in minutes | In mule accounts at one UK bank, 28% of the money left within 15 minutes and 25% more within an hour [3] | First freeze request 0.5 to 1.9 city minutes after the message, when the bank needs no statement | 3 live cases, [speed.md](speed.md) |
| Money sent on is a warning sign, even after 30 minutes | Same study [3] | +25 within 10 minutes, +15 within an hour | Automatic test |
| An old account is not a safe account | About 60% of known mule accounts were older than one year [3] | No age bonus for an account that passes stolen money on | Automatic test |
| Follow the money over many steps | Middle accounts pass on most of what they receive and keep little [4] | We trace up to 5 steps and score accounts that were emptied | 12 of 12 sample cases |
| Do not spread the stain by percentage | For one Bitcoin theft, sharing by percentage marked 93% of all addresses. First in, first out marked 1.35% [5] | Stolen money leaves first, and each Taka is counted once | Automatic tests |
| One service for all banks | With help from the payment system, banks found 12% more illicit accounts, in simulated data [6] | One trace over all five banks. Each bank sees only its own part | `app/web/test_privacy.py`, in each test run, and 31 live tries to open another bank's case, all refused |
| Code scores, AI explains | A published system scores mule accounts with a trained model, and an AI writes the explanation [7] | Each step shows its points, rule and evidence | On every case page |

## Why the bar is 65

We played our 12 sample cases with other bars (`python tests/try_bars.py`). For the practice problems test-1 to test-7 we took the score the live system saved for each frozen account, and counted what would still be over the bar.

| Bar for a permanent freeze | Sample cases right | Stolen money over the bar, 8 practice thefts |
| --- | --- | --- |
| 50 to 60 | 11 of 12 | Not measured |
| **65** | **12 of 12** | **402,000 Tk** |
| 70 to 80 | 11 of 12 | 165,000 Tk |
| 85 to 90 | 8 of 12 | 50,000 Tk |

In those problems, every account we froze scored 65 to 90. The one receiver we believe was wrongly reported scored 49.

**Be careful with this table.** The cases are few, the Test Runner does not say who is guilty, and we added two warning signs after seeing cases D9 and D12. So it shows that 65 fits these cases, not how the system does in a real bank. In the sample cases, bars of 50 to 60 froze the same 178,000 Tk and hit no honest account either. They only got one case's action wrong. We keep 65 because a freeze for good should need more than the caller's word and one point of doubt.

## What the research changed in our system

| Before | After | Result |
| --- | --- | --- |
| A real payment and a good lie could freeze an honest person's money for good | The bank's records must also show a warning sign on that account | The liar test now stops at 64, so no permanent freeze, unless the payment is over 3 times the receiver's normal month (see below). Still 12 of 12 sample cases |
| Only money sent on within 10 minutes counted | Within an hour counts too | Automatic test |
| A long history lowered the score of an account that sent stolen money on | It no longer does | Automatic test |

**One suggestion we did not follow.** The first idea was to wait until the money moves before any permanent freeze. In our live cases D1, D4 and D7 that would have blocked 185,000 Tk of freezes, because the money was still in the first account. So a new account also counts as a sign. A recent SIM change is shown, but alone it is no sign, as city notice CN-02 says. Case D9 then showed one more: the victim's 60,000 Tk was split to three accounts within minutes, and two of them looked normal alone. That split is now a sign too. Case D12 showed a third: the thief's account looked normal, but the stolen 30,000 Tk was over 4 times its normal month, and our rule lost it. More than 3 times the normal month is now a sign. **The price:** a liar who really pays an honest person such a large amount can pass, and the owner must then ask for a release.

## Limits

- Our points are guesses. There was no labelled data to train on.
- The UK study covers one bank, and its authors say so.
- Most AI safety papers here are preprints. Nobody has reviewed them yet.
- In a real bank, people would also have to check freezes and hear appeals.

## Sources

1. Beurer-Kellner and others, [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837), 2025, preprint, section 3.1
2. Oli, Zahidy and Rahman, [Script Shift](https://zenodo.org/records/23878541), 2026, preprint, abstract
3. Westmore and Owen, [Following the Fraud: The Role of Money Mules](https://static.rusi.org/following-the-fraud-the-role-of-money-mules.pdf), RUSI, 2025, page 8 of the PDF
4. Li and others, [FlowScope](https://cdn.aaai.org/ojs/5906/5906-13-9131-1-10-20200513.pdf), AAAI 2020, page 3
5. Anderson and others, [Bitcoin Redux](https://www.pure.ed.ac.uk/ws/files/251179449/Bitcoin_Redux_ANDERSON_DOA31032018_VOR.pdf), 2018, page 9 of the PDF
6. BIS Innovation Hub, [Project Hertha](https://www.bis.org/publ/othp96.htm), 2025, summary
7. Zhang and others, [Detection, Attribution, Narration](https://arxiv.org/abs/2607.17586), 2026, abstract
8. Debenedetti and others, [Defeating Prompt Injections by Design](https://arxiv.org/abs/2503.18813) (CaMeL), 2025, preprint, abstract. We use the same principle and one small part, the origin check in `from_records()`. We did not build their system
