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
| Linked cases | Built. Not yet seen with real cases | Open a case whose money reached the same account as another victim's. "Linked cases" names the other one |
| Money map | Built | Open a theft case and click **Money path**: each move, bank by bank. **Freezes**, next to it, shows what was frozen |
| Officer corrections | Not built. Do not claim it | - |
| Private logs | Not proven yet | Search the logs of both services for the victim's phone number: `sudo journalctl -u golden-hour-web -u golden-hour-worker \| grep "<number>"`. It should find nothing |

Private logs: a search at 9:49 found no phone number in 584 log lines. But no event had contained one yet, so search again after a run that has phone numbers.

## Before we press submit

- [ ] Team name and reference are filled in
- [ ] The organisers can open the repository. At 9:46 it was still private
- [ ] The admin, BCB and NEON logins work on the live link
- [ ] The Evaluator address and key are set and tested: [live.md](live.md)
- [ ] `/health` looks healthy
- [ ] The last commit on `main` is the deployed version
- [ ] The passwords are only in the form, never in this repository
