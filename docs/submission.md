# Draft for the Google Form

Target: submit at 3:30 PM. The form closes at 4:00 PM.

| Field | Answer |
| --- | --- |
| Team name | |
| Team reference | |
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

## Before we press submit

- [ ] Team name and reference are filled in
- [ ] The organisers can open the repository. At 9:45 it was still private
- [ ] The admin, BCB and NEON logins work on the live link
- [ ] The Evaluator address and key are set and tested: [live.md](live.md)
- [ ] `/health` looks healthy
- [ ] The last commit on `main` is the deployed version
- [ ] The passwords are only in the form, never in this repository
