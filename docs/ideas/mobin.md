# Mobin: the user, and one idea

Same user as `docs/SPEC.md`. FACT has a link here or in `docs/facts.md`. PAPER is from the question paper. ASSUMPTION is our guess.

## Who has this problem most

The fraud officer on the night desk at one bank, when a customer writes that their money is gone. (PAPER for the story, ASSUMPTION that the night desk is the worst moment)

## What happens today

| Step | Where time, money or trust is lost | Mark |
| --- | --- | --- |
| 1. The customer sees alerts, or only notices later | In one case Tk 10 lakh left in five minutes, and the complaint came the next day | FACT 3 |
| 2. The customer calls the bank, then complains to the branch, then the head office, then Bangladesh Bank | Each stage starts only when the one before did not solve it | FACT, [Dhaka Tribune, 21 Dec 2026](https://www.dhakatribune.com/bangladesh/428151/money-missing-from-your-bank-account-here-s-what) |
| 3. The officer checks the story against their own bank's records | The story may be unclear, in Bangla or Banglish, or a lie | PAPER |
| 4. The money is already at another bank or in a wallet | The officer sees only their own bank | FACT 4 for the movement, PAPER for the limited view |
| 5. The officer contacts the other bank and asks for a freeze | Each bank has different rules, so a request can be refused and sent again | PAPER for the rules, ASSUMPTION for the contact |
| 6. The customer waits for news | Most of the money never comes back | FACT 2 |

## What would confuse or frighten the officer on a screen

All ASSUMPTION. Test with a real person if we can.

1. **"The system froze it. Why?"** Show the reason, the bank rule and the evidence next to every freeze.
2. **A score with no meaning.** "62" says nothing. Write "Not sure, because the other bank shows limited records".
3. **"Frozen" when it is only temporary.** Show when it ends, and the amount still loose.
4. **Everything in red.** If every case looks urgent, none is. Keep red for money that can still move.
5. **Fear of freezing an honest person.** Show the innocent reason we checked.
6. **Hidden fields that look like a bug.** Say "Hidden: customer of another bank", never leave a blank.
7. **Codes such as `BASIS_INVALID`.** Use plain words. Bangla must display correctly.

## One idea

The officer opens one page and reads the case like a short story: what was stolen, where it went bank by bank, what is frozen, and what can still get away. Every decision has its reason beside it, so the officer can explain it to an angry customer in one minute.
