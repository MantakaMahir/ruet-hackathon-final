# Feedback from testing

Tested at 09:50 on commit b064ec9, on a private local copy with sample data, and from outside on the live site. STOP breaks the demo or a MUST, FIX confuses the user, LATER is small.

## Open problems

Updated at 10:38 on commit c4cd30b. Numbers 6 to 13 were seen on the live site, with the real AI.

| # | Level | Owner | What happens | How to repeat it |
| --- | --- | --- | --- | --- |
| 6 | FIX, before the demo | Mantaka | When two people write about one theft and one of them does not own the account, nobody is told the result. The owner lost 85,000 Tk and we froze 84,615 Tk, but the final message only says that the account owner should write to the bank | Live, R-27 K-2. `may_know` in `app/worker/theft.py` needs every caller to be the owner, and both get one text. The owner's own message could get the full result as a reply, if the city allows it |
| 7 | FIX | Mantaka | A customer who only says thank you gets a case, three questions, and the answer "no account was frozen". The report to the bank calls it a possible theft | Live, R-26 K-5. The AI read it as UNCLEAR. `read_message.md` has no example of thanks or greetings |
| 8 | FIX | Mantaka | A customer asks if a branch has moved and for the new address. We say our documents do not confirm it, but notice OH-N04 gives the address and the date | Live, Messages, 23:24, OHB. `documents_for_answers()` in `app/worker/messages.py` leaves out notices that start later. For answers only, they could be included with their start date. Freeze rules must stay strict |
| 9 | FIX | Mantaka | A closed case asks the customer when the payment happened, and says the SMS photo may not show it. The same page says the photo has the time and matches our records | Live, R-26 K-2. The doubts from the first reading stay after the file is read |
| 10 | FIX | Mantaka | A refused case shows "Stolen 18,500 Tk" and "Not frozen 18,500 Tk" in red, as if we lost the money. The customer was told it is not clearly a theft | Live, R-26 K-4. "Reported" would be the right word when the result is Rejected |
| 3 | FIX, decision needed | Mantaka | If the AI cannot tell what the story is, a real theft stops at 64. Only NEON has temporary freezes, so at the other banks nothing is frozen. Not seen live so far | Cases 6, 8 and 11 with the story set to UNKNOWN |
| 5 | LATER, mostly fixed | Mantaka | An old, normal-looking account now gets a warning sign when the stolen money is over 3 times its usual month. Below that, nothing is frozen outside NEON until the money moves | Cases 6 and 8 with the receiver opened in 2023. With 8,000 Tk a month it freezes, with 20,000 Tk it does not |
| 11 | LATER | Mantaka | For a finished case, the Messages page still shows only "we are checking". The final message is only on the case page | Live, Messages, any closed case |
| 12 | LATER | Mantaka | The second AI opinion says if an officer should look at a case (`needs_person`), but we never save or show it | Search for `needs_person` in `app/` |
| 13 | LATER | Mantaka | For about a minute before a case closes, its page already shows the result and Admin counts it as closed | Live, the last minutes of a run |

## Fixed and tested again

| # | What was wrong | Checked at 09:58 |
| --- | --- | --- |
| 1 | The Documents page showed FC-02, from an issuer that may not make rules, as in force | FC-02 is now "not in force", and real rules such as BC-M04 still are. Seen on the live page too, 10:02 |
| 2 | A caller who really paid an honest person could get that person's money frozen for good | The same two tries now end with a temporary freeze at NEON and no freeze at OHB. All 12 cases still pass |
| 4 | After signing out, a copied old sign-in cookie still worked | Sessions now live in the database and end at sign-out. Automatic test, 10:10. Tried on the live site, 10:34: the old cookie leads to sign-in |

## Checked and working

Live site, signed in as BCB, NEON and admin, 10:38:

- One full run with 9 cases (R-27): every case closed before the end, and a rule that changed during the run was followed
- 31 tries to open a case of the other bank: all refused. No phone number in what the other bank sees
- Real AI on Bangla-English and English messages: thefts, release requests, a husband asking for his wife's balance, spam and questions. Replies were in the customer's language, apart from the problems above
- Files are now read and compared with our records

Local copy with sample data, 09:50, before the 09:52 changes:

- 45 of 46 checks as BCB officer, NEON officer, waiting officer and admin. The one that failed was number 4, now fixed
- Waiting and suspended officers see nothing, at once
- Bangla, HTML in a message, empty and too long forms, wrong passwords
- 13 pages on a laptop and a phone: nothing is wider than the screen

## Not tested

- D1 to D12 one by one by Mobin, who cannot start runs. The team's runs were read on the live site
- The speed of run R-27: we do not know if it used 9 seconds per city minute
- A notice changed by an officer and used in the next answer
- Messages in Bangla script with the real AI
- A stop of several minutes in the middle of a run
