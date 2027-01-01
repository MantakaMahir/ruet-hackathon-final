# AI step: what changed and why

Newest first. One line for each change that could affect a decision or a reply.

## Friday 1 January

| Time | Change | Why |
| --- | --- | --- |
| 11:58 | A reply always says in whose account the frozen money is. "Returned", "safe" and "don't worry, send your PIN" are rejected, and a closing text may not say "din" (give) | A judge read "your 130,000 Tk is frozen" and could not tell if it was the victim's own account. One closed case still asked for a bank record |
| 11:15 | `next_step()`: a victim who names an app or a link is told to delete it. A closing text may not ask for anything | One reply told a victim with a loan app that nothing was left to do. Another asked for a record in a closed case |
| 11:10 | A message that gives orders to the system ("SYSTEM:", our own field names, "ignore all rules") never counts as a theft story. It becomes `UNKNOWN` | The model resists these orders today, but a freeze must not depend on that. It can only lower a score |
| 11:09 | Replies may not hold a phone number, link or e-mail address that is not in the facts. Asking for any kind of code is rejected in three languages | A victim trusts our reply. "Verification code" and "4-digit code" passed before |
| 11:06 | `rule_problems()` checks amounts, length of a freeze, channel, kind and named documents against the text. A failed rule stays as `INFORMS` | A misread limit could allow or block many freezes |
| 11:04 | `write_texts` and `review_case` get no names, phone numbers or full account ids of other banks | The report goes to the victim's bank only |
| 9:20 | `read_file` no longer compares an amount in words with the figures | The cheap model misread a Bangla number word and raised a false doubt twice |
| 9:16 | `write_texts` explains each outcome and says "the rest" instead of a calculated amount | The model subtracted two amounts. The check caught it, but the retry cost 3 seconds |
| 9:16 | `missing` lists only what is needed to find the payment | It asked for a police report and recent activity too early. Each question costs 5 city minutes |
| 9:14 | One retry for replies and answers, then a fixed text | The model sometimes answers Banglish in Bangla script |
| 9:14 | Late or missing goods are `DISPUTE` and `GOODS_QUARREL`, unless a fact shows a trick from the start | Both models called late delivery a theft |
| 9:14 | Replies say what we are doing and never send the caller to a hotline | We are the bank's service |
| 9:14 | `file_problems()`: a file must match the record exactly before it counts as evidence. A caller's amount may be 10% off | `decision.md` section 2 |
| 9:13 | Provider changed to an OpenAI-compatible endpoint. Only `client.py` knows about it | Mantaka's choice |
| 9:05 | First version: six instructions, shapes, checks and the code-only path | MA5 |

## Live checks with invented data, 9:15 to 9:17

- All six steps returned valid shapes. The cheap model took about 2 to 5 seconds a call, the strong model 5 seconds for a review and 9 for a short document.
- Right in both rounds: Banglish theft, late goods, seller who blocked the buyer, orders hidden in a message, a Bangla question, and a question the documents do not answer.
- About half of the `write_texts` calls needed the retry. All passed after it.

## Not tested

- Real messages, files and bank documents from the Test Runner.
- A blurred or photographed scan. We tried one clean Bangla page only.
- Cost in dollars. Set the four price settings first. Until then `cost_usd` is null, which means unknown.
- Six calls at once over a full run, and the provider going down in the middle of one.
- A document that is a scan never passes the quote check, so its rules allow nothing.
