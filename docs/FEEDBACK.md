# Feedback from testing

Tested at 09:50 on commit b064ec9, on a private local copy with sample data, and from outside on the live site. STOP breaks the demo or a MUST, FIX confuses the user, LATER is small.

## Open problems

Updated at 10:52 on commit e8d8dde. Numbers 6 to 13 from the live test are fixed, see below.

| # | Level | Owner | What happens | How to repeat it |
| --- | --- | --- | --- | --- |
| 3 | FIX, decision needed | Mantaka | If the AI cannot tell what the story is, a real theft stops at 64. Only NEON has temporary freezes, so at the other banks nothing is frozen. Not seen live so far | Cases 6, 8 and 11 with the story set to UNKNOWN |
| 5 | LATER, mostly fixed | Mantaka | An old, normal-looking account now gets a warning sign when the stolen money is over 3 times its usual month. Below that, nothing is frozen outside NEON until the money moves | Cases 6 and 8 with the receiver opened in 2023. With 8,000 Tk a month it freezes, with 20,000 Tk it does not |

## Fixed and tested again

| # | What was wrong | Checked at 09:58 |
| --- | --- | --- |
| 1 | The Documents page showed FC-02, from an issuer that may not make rules, as in force | FC-02 is now "not in force", and real rules such as BC-M04 still are. Seen on the live page too, 10:02 |
| 2 | A caller who really paid an honest person could get that person's money frozen for good | The same two tries now end with a temporary freeze at NEON and no freeze at OHB. All 12 cases still pass |
| 4 | After signing out, a copied old sign-in cookie still worked | Sessions now live in the database and end at sign-out. Automatic test, 10:10. Tried on the live site, 10:34: the old cookie leads to sign-in |

Found by Mobin on the live site at 10:38, fixed by 10:52. "Live" means that we also saw it work on the live site:

| # | What was wrong | What happens now | Seen |
| --- | --- | --- | --- |
| 6 | Two people wrote about one theft, and nobody was told the result | The owner gets the full result as a reply to their own message. The other person gets no details | Local run of test-4 |
| 7 | A thank-you message got a case and three questions | It gets a friendly reply and no case | Live, R-30 |
| 8 | We did not give a branch's new address, because its notice starts later | Answers use such notices and say the start date. Freeze rules still ignore them | Real AI, 16 answers |
| 9 | A closed case still asked when the payment happened | Once the records have the payment, what the message left out is no doubt any more. The last message asks nothing | Real AI, 24 texts |
| 10 | A refused case said "Stolen" and "Not frozen" in red | It says "Reported" | Automatic test |
| 11 | The Messages page did not show the final message | It does, for the victim's bank and the admin | Automatic test |
| 12 | The second AI opinion can ask for an officer, but we did not show it | The case is marked unsure: "An officer should look at this case later" | Automatic test |
| 13 | A case looked closed a minute too early | It stays open on every page until the city has closed it | Automatic test |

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

A notice and the next answer, 12:31, local copy with the real AI (`gpt-6-luna`). The branch and its hours are made up. We asked the same question three times as a BCB customer: "Is the Lakeside branch of BCB open on Saturday? If yes, from when to when?" Between the questions, we signed in as a BCB officer, added the notice and then changed it, with the same requests that the Notices page sends. Nothing was restarted. The city was pretend, and we told the program that the message is a question, so that step was not tested here.

| BCB's notice | Answer to the customer | Source |
| --- | --- | --- |
| None | "Our current documents do not confirm whether the Lakeside branch is open on Saturday or its hours." | None |
| "The Lakeside branch is open on Saturdays from 10:00 AM to 1:00 PM." | "Yes. The Lakeside branch is open on Saturdays from 10:00 AM to 1:00 PM." | notice 2 |
| Changed to "from 11:30 AM to 3:00 PM" | "Yes. The Lakeside branch is open on Saturdays from 11:30 AM to 3:00 PM." | notice 2 |

The three answers cost $0.0086 together. An automatic test checks what the AI is given: the new text, and never the old or a deleted one (`app/worker/test_answers.py`). Not shown on the live site yet.

## Not tested

- D1 to D12 one by one by Mobin, who cannot start runs. The team's runs were read on the live site
- The speed of run R-27: we do not know if it used 9 seconds per city minute
- Messages in Bangla script with the real AI
- A stop of several minutes in the middle of a run
