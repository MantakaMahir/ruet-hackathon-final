# The live system

| What | Address |
| --- | --- |
| Website | https://golden-hour.160-236-58-81.sslip.io |
| Event API | https://golden-hour.160-236-58-81.sslip.io/events |
| Health check | https://golden-hour.160-236-58-81.sslip.io/health |

Healthy looks like this: `{"ok":true,"database":true,"worker_seen_seconds_ago":0}`. If `worker_seen_seconds_ago` is `null` or keeps growing, the worker is down.

Everything runs on one server. Log in with `ssh bdix-vps` (a name in your own SSH settings). The code is in `/opt/golden-hour`, and the settings are in `/opt/golden-hour/.env`.

## Stop, start and restart the backend

The backend is two services: `golden-hour-web` receives events and shows pages, and `golden-hour-worker` does the case work.

```bash
sudo systemctl stop golden-hour-web golden-hour-worker
sudo systemctl start golden-hour-web golden-hour-worker
sudo systemctl restart golden-hour-web golden-hour-worker
systemctl is-active golden-hour-web golden-hour-worker    # should say "active" twice
```

Nothing else is needed after a restart. The worker continues its unfinished jobs and asks the city for the events it missed. Both services also start again by themselves after a crash.

Do not restart during a test run, unless the restart is the test.

## Read the logs

```bash
sudo journalctl -u golden-hour-worker -f                     # live
sudo journalctl -u golden-hour-web --since "10 min ago"
sudo journalctl -u golden-hour-worker --since today | grep -E "ERROR|Traceback"
```

## Deploy and roll back

Never deploy by hand. A push to `main` that changes `app/`, `tests/` or `requirements.txt` is tested by GitHub and then put on the server.

- **The new version does not start:** `deploy/deploy.sh` checks `/health` and goes back to the last version by itself.
- **It starts, but works badly:** undo the commit and push. The same tests and deploy run again.

```bash
git revert <commit>
git push
```

The deploy script refuses every deploy after 4:00 PM on 1 January. After that we may only restart.

## Switch to the Evaluator

Do this once, when the organisers email the address and key, and only when no test run is active. Never put the key in chat or in git.

1. Open the settings and change only `CITY_URL` (the address, without `/v1`) and `CITY_KEY`:
   ```bash
   sudo nano /opt/golden-hour/.env
   ```
2. Restart both services:
   ```bash
   sudo systemctl restart golden-hour-web golden-hour-worker
   ```
3. Test the new key. This does not print it. It should say `200`:
   ```bash
   sudo bash -c 'set -a; . /opt/golden-hour/.env; curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $CITY_KEY" "$CITY_URL/v1/documents?limit=1"'
   ```
4. Open `/health` and check that it looks healthy.

`401` means the key is wrong. Old runs stay in the database and do not mix with new ones, because each run is saved with its city address and our own id.

## What we checked

| Check, 1 January | Result |
| --- | --- |
| `/health` and `/login` over https | `200` |
| `/events` with a wrong key | `401`, no redirect |
| `GET /v1/documents` with the Test Runner key (step 3 above) | `200` |
| Services start again after a deploy | Yes, seen at 9:44 |
| `deploy.sh` on the server is the same as in the repo | Yes |
| Restart in the middle of a run | A deploy restarted both services during R-4 and R-5. Both runs ended with every event saved and handled |
| Services stopped for several minutes during a run | Not tested |
| Automatic rollback | Not tested |
| Switch to the Evaluator | Not tested, no key yet |
