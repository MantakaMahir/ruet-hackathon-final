# Feedback from testing

Tested at 09:50 on commit b064ec9, on a private local copy with sample data, and from outside on the live site. STOP breaks the demo or a MUST, FIX confuses the user, LATER is small.

## Open problems

Updated at 09:58 on commit 05b607e.

| # | Level | Owner | What happens | How to repeat it |
| --- | --- | --- | --- | --- |
| 3 | FIX, decision needed | Mantaka | If the AI cannot tell what the story is, a real theft stops at 64. Only NEON has temporary freezes, so at the other banks nothing is frozen. A later statement can repair this, but only if the AI reads that one well | Cases 6, 8 and 11 with the story set to UNKNOWN |
| 5 | FIX, decision needed | Mantaka | Side effect of fixing number 2: if the thief uses an old, normal-looking account and the money is still there, the score stops at 64. Outside NEON nothing is frozen until the money moves | Cases 6 and 8 with the receiver opened in 2023 and 12 payments a month |
| 4 | LATER | Mantaka | After signing out, a copied old sign-in cookie still works, for up to 12 hours | Copy the cookie, sign out, open /cases with the old cookie |

## Fixed and tested again

| # | What was wrong | Checked at 09:58 |
| --- | --- | --- |
| 1 | The Documents page showed FC-02, from an issuer that may not make rules, as in force | FC-02 is now "not in force", and real rules such as BC-M04 still are. Checked in the code, not on the live page |
| 2 | A caller who really paid an honest person could get that person's money frozen for good | The same two tries now end with a temporary freeze at NEON and no freeze at OHB. All 12 cases still pass |

## Checked and working

- 45 of 46 checks as BCB officer, NEON officer, waiting officer and admin. The one that failed is number 4. These ran before the 09:52 changes
- A bank cannot open, change or find another bank's case, message or notice. A hidden case looks the same as a missing one
- Waiting and suspended officers see nothing, at once
- Bangla, HTML in a message, empty and too long forms, wrong passwords
- 13 pages on a laptop and a phone: nothing is wider than the screen
- Live site: every page asks for sign-in, `/events` refuses a missing or wrong key
- All automatic tests, with a real database: 306 passed, 8 skipped in 8.67s

## Not tested

- D1 to D12 on the Test Runner. Mobin has no access to the server yet
- Any real message read by the AI, and the replies
- Signed-in pages on the live site. They need an approved login
- A full run at 9 seconds per city minute, and a changed notice used in the next answer
