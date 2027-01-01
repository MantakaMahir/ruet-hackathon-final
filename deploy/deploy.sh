#!/bin/bash
# Runs on the VPS as root, started by GitHub after the tests pass. The code arrives as a tar on stdin.
# Installed at /usr/local/sbin/golden-hour-deploy. After a change here, copy it there again by hand.
set -euo pipefail
cd /opt/golden-hour
exec 9>/run/golden-hour-deploy.lock; flock 9

# The rules forbid changing the deployed version after 4:00 PM.
if [ "$(date +%s)" -ge "$(date -d '2027-01-01 16:00 +0600' +%s)" ]; then echo "Submission is closed"; exit 1; fi

as_app() { runuser -u golden-hour -- "$@"; }
healthy() { for _ in $(seq 20); do curl -fs -m 3 http://127.0.0.1:8100/health && return; sleep 1; done; return 1; }

rm -rf new; install -d -o golden-hour -g golden-hour new
as_app tar -x -C new
as_app .venv/bin/pip install -q -r new/requirements.txt
rm -rf old; [ -d app ] && mv app old
mv new/app app
as_app .venv/bin/python -m app.db.setup
systemctl restart golden-hour-web golden-hour-worker

if healthy; then echo " deployed"; exit 0; fi
echo "Not healthy, going back to the last version"
journalctl -u golden-hour-web -n 20 --no-pager -o cat
if [ -d old ]; then rm -rf app; mv old app; systemctl restart golden-hour-web golden-hour-worker; fi
exit 1
