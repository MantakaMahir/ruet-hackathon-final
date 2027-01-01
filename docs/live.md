# The live system

| What | Address |
| --- | --- |
| Website | https://golden-hour.160-236-58-81.sslip.io |
| Event API | https://golden-hour.160-236-58-81.sslip.io/events |
| Health check | https://golden-hour.160-236-58-81.sslip.io/health |

Healthy looks like this: `{"ok":true,"database":true,"worker_seen_seconds_ago":0}`. If `ok` is `false`, the worker was not seen for 60 seconds (`null` means it is not connected at all), or the database is down.

Everything runs on one server. Log in with `ssh bdix-vps` (a name in your own SSH settings). The code is in `/opt/golden-hour`, and the settings are in `/opt/golden-hour/.env`.

## Stop, start and restart the backend

The backend is two services: `golden-hour-web` receives events and shows pages, and `golden-hour-worker` does the case work.

```bash
sudo systemctl stop golden-hour-web golden-hour-worker
sudo systemctl start golden-hour-web golden-hour-worker
sudo systemctl restart golden-hour-web golden-hour-worker
systemctl is-active golden-hour-web golden-hour-worker    # should say "active" twice
```

Nothing else is needed after a restart. The worker continues its unfinished jobs, tries failed ones again, and asks the city for the events it missed. Both services also start again by themselves after a crash.

Do not restart during a test run, unless the restart is the test.

## Read the logs

```bash
sudo journalctl -u golden-hour-worker -f                     # live
sudo journalctl -u golden-hour-web --since "10 min ago"
sudo journalctl -u golden-hour-worker --since today | grep -E "ERROR|Traceback"
```

## Deploy and roll back

Never deploy by hand. A push to `main` that changes `app/`, `frontend/`, `tests/` or `requirements.txt` is tested by GitHub and then put on the server.

GitHub first turns the pages in `frontend/` into plain files in `app/web/site/`. They travel to the server with the rest of the app, so the server needs no Node.js. If they are missing, the deployment stops and the running version stays.

- **The new version does not start:** `deploy/deploy.sh` checks `/health` and goes back to the last version by itself.
- **It starts, but works badly:** undo the commit and push. The same tests and deploy run again.

```bash
git revert <commit>
git push
```

### Go back to the old pages

The older server-made pages are still in the app. Use them if the new pages have a serious fault. Nothing in the database changes:

```bash
echo 'OLD_PAGES=1' | sudo tee -a /opt/golden-hour/.env
sudo systemctl restart golden-hour-web
```

To show the new pages again, delete that line and restart `golden-hour-web` again. Pages that are open in a browser keep working in both directions.

The deploy script refuses every deploy after 4:00 PM on 1 January. After that we may only restart.

## Repair

| What you see | What to do |
| --- | --- |
| `/health` says `"ok":false,"database":true` | The worker is down. Read its log (above), then `sudo systemctl restart golden-hour-worker` |
| `/health` says `"database":false` | `sudo systemctl restart postgresql`. Our services connect again by themselves |
| `/health` gives `502` | The web service is down: `sudo systemctl restart golden-hour-web` |
| The address does not answer at all | `sudo nginx -t && sudo systemctl restart nginx` |
| The browser says the certificate is old | `sudo certbot renew`. It normally renews by itself |
| The admin page shows a job as FAILED | Read its error. While the run goes on, it gets new tries every 20 seconds |
| The city was away, or answers with errors | Nothing. The worker asks again every few seconds |
| The server is lost | Set up a new one (below) and restore the last backup |

## Back up and restore the database

The backup holds customers' messages and password hashes. Keep it private and never put it in git.

```bash
# Back up. This can run at any time.
sudo -u postgres pg_dump -Fc golden > ~/golden.dump

# Restore. This replaces everything in the database, in one step: if it fails, nothing changes.
sudo systemctl stop golden-hour-web golden-hour-worker && sudo -u postgres pg_restore --clean --if-exists --single-transaction -d golden < ~/golden.dump; sudo systemctl start golden-hour-web golden-hour-worker
```

Copy the file to your own computer too: `scp bdix-vps:golden.dump .`

Tried on the live server on 1 January at 12:07: a fresh backup restored into a spare database in 5 seconds, and all 7 tables we counted had the same number of rows (1,302 steps, 977 events, 118 cases).

**Automatic backup:** the server makes one every hour and keeps the newest 24, in `/var/lib/golden-hour-backup`. Only the database user can read them. They are on the same server, so copy one to another computer now and then.

```bash
systemctl list-timers golden-hour-backup                     # when is the next one?
sudo systemctl start golden-hour-backup                      # make one now
```

To install it: copy `deploy/golden-hour-backup.service` and `deploy/golden-hour-backup.timer` to `/etc/systemd/system/`, then `sudo systemctl daemon-reload && sudo systemctl enable --now golden-hour-backup.timer`.

## Set up a new server

For Ubuntu 24.04, as root, from a copy of this repo. The address contains the server's IP, so on another server change `160-236-58-81` in `deploy/nginx-golden-hour.conf`, in step 5 and in the links above.

1. Install the packages, and make the user and its folder:
   ```bash
   apt install postgresql nginx certbot python3-venv
   useradd --system --user-group --home-dir /opt/golden-hour --shell /usr/sbin/nologin golden-hour
   install -d /opt/golden-hour && install -d -o golden-hour -g golden-hour /opt/golden-hour/.venv
   runuser -u golden-hour -- python3 -m venv /opt/golden-hour/.venv
   ```
2. Make the database. It asks for a new password, which goes into `DATABASE_URL` in the next step:
   ```bash
   sudo -u postgres createuser --pwprompt golden && sudo -u postgres createdb -O golden golden
   ```
3. Write the settings. Only root and the app may read them:
   ```bash
   install -m 640 -g golden-hour .env.example /opt/golden-hour/.env && nano /opt/golden-hour/.env
   ```
4. Install the two services. They start at the first deploy:
   ```bash
   cp deploy/golden-hour-web.service deploy/golden-hour-worker.service /etc/systemd/system/
   systemctl daemon-reload && systemctl enable golden-hour-web golden-hour-worker
   ```
5. Get the certificate with only the first half of the site file, because the second half needs it. Then put the whole file there:
   ```bash
   mkdir -p /var/www/golden-acme
   sed '/^}/q' deploy/nginx-golden-hour.conf > /etc/nginx/sites-available/zz-golden-hour
   ln -s /etc/nginx/sites-available/zz-golden-hour /etc/nginx/sites-enabled/ && systemctl reload nginx
   certbot certonly --webroot -w /var/www/golden-acme -d golden-hour.160-236-58-81.sslip.io --deploy-hook "systemctl reload nginx"
   cp deploy/nginx-golden-hour.conf /etc/nginx/sites-available/zz-golden-hour && nginx -t && systemctl reload nginx
   ```
6. Install the deploy script, and let GitHub's key run only that script:
   ```bash
   install -m 755 deploy/deploy.sh /usr/local/sbin/golden-hour-deploy
   echo 'command="/usr/local/sbin/golden-hour-deploy",restrict <the public deploy key>' >> /root/.ssh/authorized_keys
   ```
   In GitHub, set the secrets `VPS_HOST`, `VPS_KNOWN_HOSTS` (from `ssh-keyscan <host>`) and `VPS_SSH_KEY` (the private key).
7. In GitHub, open Actions, choose "Test and deploy" and press "Run workflow". It makes the tables and the admin, and starts both services.

## Switch to the Evaluator

Do this once, when the organisers email the address and key, and only when no test run is active. Never put the key in chat or in git.

1. On your own computer, in the folder of this repository, copy the script to the server and start it:
   ```bash
   scp deploy/use-evaluator.sh bdix-vps:/root/
   ssh -t bdix-vps bash /root/use-evaluator.sh
   ```
2. Paste the address, press Enter, paste the key, press Enter. The key stays hidden.
3. The script tests both first. If they are wrong, it changes nothing and says why. If they work, it saves them, restarts both services and shows our health check. `"ok":true` means ready.

To go back to the Test Runner:

```bash
ssh bdix-vps 'cp -p /opt/golden-hour/.env.test-runner /opt/golden-hour/.env && systemctl restart golden-hour-web golden-hour-worker'
```

`401` means the key is wrong. Old runs stay in the database and do not mix with new ones, because each run is saved with its city address and our own id. The worker only works on runs of the address in `CITY_URL`.

## What we checked

| Check, 1 January | Result |
| --- | --- |
| `/health` and `/login` over https | `200` |
| `/events` with a wrong key | `401`, no redirect |
| `GET /v1/documents` with the Test Runner key | `200` |
| Services start again after a deploy | Yes, seen at 9:44 |
| `deploy.sh` on the server is the same as in the repo | Yes |
| Restart in the middle of a run | A deploy restarted both services during R-4 and R-5. Both runs ended with every event saved and handled |
| Both services stopped for 2 minutes during a run | Done at 11:02, while R-36 and R-37 were playing. After the start, 8 missed events were fetched within 5 seconds. Both runs ended with every event handled and no account frozen twice |
| Open browser tabs during a deployment | Tried on our own computer: old pages to new ones, new ones to a next version, and back. Each tab went on, and a half-written form kept its text |
| Automatic rollback | Done at 10:39 with a version that crashes on purpose. The old version was back after 25 seconds |
| Backup and restore | Done at 12:07 on the server, into a spare database: 5 seconds, 7 tables equal. Also on a local copy, over existing data. At 12:47 on an empty machine: under a second, 7 tables equal (157 cases, 1,715 steps, 1,258 events) |
| Setup of a new server | Done at 12:46 on an empty Ubuntu 24.04 on our own computer, with the steps above and our deploy script: 15 seconds for the deployment, `/health` ok. Different there: a certificate made by hand, and the Python packages copied from our server, because the download was too slow. Steps 5 (certbot) and 7 (GitHub) were not tried |
| Switch to the Evaluator | The script was tried at 14:50 with a copy of the settings and the Test Runner key: a wrong key and a wrong address change nothing, the right ones are saved. Done for real at 15:40: the Evaluator answers our key with 200, and our event address answers with 200 |
