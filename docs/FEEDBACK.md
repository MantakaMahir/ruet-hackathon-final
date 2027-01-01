# Feedback from testing

Tested at 09:50 on commit b064ec9, on a private local copy with sample data, and from outside on the live site. STOP breaks the demo or a MUST, FIX confuses the user, LATER is small.

## Open problems

| # | Level | Owner | What happens | How to repeat it |
| --- | --- | --- | --- | --- |
| 1 | FIX, before the demo | Mantaka | The Documents page says "The rules we follow" and shows FC-02, "Emergency Directive 2", as **In force**. Its issuer may not make bank rules. The freeze code already refuses it, so only the page is wrong | Sign in, open Documents, find "Byte City Fraud Control Council". The page's `in_force` in `app/web/page_data.py` does not check the issuer. `document_problem()` in `rules.py` does |
| 2 | FIX, decision needed | Mantaka | A caller who really paid an honest person, then calls it a trick, gets that person's money frozen. At Old Harbour Bank it is permanent. An ordinary personal account that gets the money first scores 65 even with no other warning sign: 50 as first receiver, and 15 because no record supports an innocent reason | Case 9 with the story changed to a trick. With 20,000 Tk at NEON, or 28,000 Tk at OHB, the freeze is permanent |
| 3 | FIX, decision needed | Mantaka | If the AI cannot tell what the story is, a real theft stops at 64. Only NEON has temporary freezes, so at the other banks nothing is frozen. A later statement can repair this, but only if the AI reads that one well | Cases 6, 8 and 11 with the story set to UNKNOWN |
| 4 | LATER | Mantaka | After signing out, a copied old sign-in cookie still works, for up to 12 hours | Copy the cookie, sign out, open /cases with the old cookie |

**Care with number 2:** asking for an extra warning sign before every permanent freeze would also stop cases 6 and 8, where the money is still waiting in a new account. Run `python tests/run_cases.py` after any change to the points.

## Checked and working

- 45 of 46 checks as BCB officer, NEON officer, waiting officer and admin. The one that failed is number 4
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
