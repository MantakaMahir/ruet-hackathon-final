# Draft for the Google Form

Target: submit at 3:30 PM. The form closes at 4:00 PM.

| Field | Answer |
| --- | --- |
| Team name | Type it into the form |
| Team reference | Type it only into the form |
| Event API URL | https://golden-hour.160-236-58-81.sslip.io/events |
| Front-end URL | https://golden-hour.160-236-58-81.sslip.io |
| Admin login | Sent privately |
| BCB bank login | Sent privately |
| NEON bank login | Sent privately |
| GitHub link | https://github.com/MantakaMahir/ruet-hackathon-final |

## How to stop and restart the backend

On our server:

```bash
sudo systemctl stop golden-hour-web golden-hour-worker
sudo systemctl start golden-hour-web golden-hour-worker
```

Nothing else is needed. After a start, the worker continues its unfinished work and asks the city for the events it missed.

## Optional tasks

| Task | Status | How to check it |
| --- | --- | --- |
| Linked cases | Built and tested with our sample cases S-1 and S-3. In practice problems 1 to 8 no two victims' money reached the same account, so there it shows nothing. [This picture](images/linked-cases.png) shows sample data, not a real run: a NEON officer opens the case of a BCB customer and sees the link to the other victim, S-3 | Open a case whose money reached the same account as another victim's. "Linked cases" names the other one |
| Money map | Built | Open a theft case and click **Money path**: each move, bank by bank. **Freezes**, next to it, shows what was frozen |
| Officer corrections | Built. Only decisions made after 10:50 on 1 January have the form | As an officer of the bank that holds the account, open a case, go to a "Freeze" step and click **Is this decision wrong?** Choose, write why, save. Play the same problem again: the new decision shows who corrected it, when and why, and its points change by 15 |
| Private logs | Built. An automatic test sends phone numbers through both programs and finds none in the log (`app/test_private_logs.py`) | Search the logs of both services for the victim's phone number: `sudo journalctl -u golden-hour-web -u golden-hour-worker \| grep "<number>"`. It should find nothing |

Private logs: a search of the live logs at 12:09 (10,456 lines, 44 runs) found no phone number and none of the 21 different customer messages. The practice problems never sent us a phone number, so the proof for phone numbers is the automatic test.

## The same as plain text, to copy into the form

A Google Form can't show tables. Copy everything in the box.

```text
STOP:    sudo systemctl stop golden-hour-web golden-hour-worker
RESTART: sudo systemctl start golden-hour-web golden-hour-worker
After a start, the worker continues its unfinished work and fetches the events it missed.

OPTIONAL TASKS: all four are built.

1. Linked cases. Open a case and look at the box "Linked cases": it names every other case that touches the same account. In the case list, such cases have the tag "Linked" (type "linked" into the search). In the practice problems, no two victims paid the same account, so there it links a request to lift a freeze with the theft behind it. We show two linked victims with sample data on our own computer (ask us at the visit), in docs/images/linked-cases.png and in an automatic test.

2. Money map. Open a theft case and click "Money path": every move of the money, bank by bank. "Freezes", next to it, shows what was frozen. Example: run R-52, case K-2.

3. Officer corrections. Sign in as the bank that holds the account, open a case, go to a "Freeze" step, click "Is this decision wrong?", choose, write why and save. In a later, similar case, the decision names the correction, says if it was followed and why, and changes the points by 15. Two examples with the NEON login: in run R-36, case K-1, step "Freeze: NB-7315", the correction took 15 points away (click "Why this score"). In run R-42, case K-1, it was read but not followed, because the records showed stronger signs.

4. Private logs. Run this on the server with the victim's phone number. It should find nothing:
sudo journalctl -u golden-hour-web -u golden-hour-worker | grep "<number>"
Automatic test: app/test_private_logs.py
```

## Before we press submit

Checked on 1 January at 14:52, on the live site:

- [x] The admin, BCB and NEON logins work
- [x] `/health` looks healthy
- [x] The event address answers over `https` without a redirect. **Never write `http://` in the form:** that one redirects
- [x] No password, key or token is in the repository or its history
- [x] No phone number is in today's logs (16,983 lines)

Still to do:

- [ ] Get the link of the form from the organisers
- [ ] The Evaluator address and key are set and tested, with one command: [live.md](live.md#switch-to-the-evaluator)
- [ ] The organisers can open the repository. It is still private
- [ ] The last commit on `main` is the deployed version
- [ ] Type the team name, the team reference and the passwords only into the form, never into this file. Other teams must not see the reference
