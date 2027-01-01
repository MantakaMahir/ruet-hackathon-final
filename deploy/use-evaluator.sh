#!/usr/bin/env bash
# Connect the app to the Evaluator. Run on the server, as root, before 4:00 PM: bash use-evaluator.sh
# It asks for the address and the key and tests them first. Only if they work, it saves them and restarts both services.
set -euo pipefail
env=/opt/golden-hour/.env

read -rp "Evaluator address: " url
read -rsp "Key (you will not see it): " key; echo
key=$(tr -d '[:space:]' <<< "$key")
url=$(tr -d '[:space:]' <<< "$url" | sed -E 's#/+$##; s#/v1$##')

# The key goes in through stdin, so that no other program on the server can read it.
code=$(curl -s -m 15 -o /dev/null -w '%{http_code}' -H @- "$url/v1/documents?limit=1" <<< "Authorization: Bearer $key") || true
if [ "$code" != 200 ]; then
  echo "Nothing changed. The Evaluator answered $code (401: wrong key, 000 or 404: wrong address)."
  exit 1
fi

cp -p "$env" "$env.test-runner"   # the way back: copy it over .env and restart both services
new=$(grep -vE '^CITY_(URL|KEY)=' "$env"; printf 'CITY_URL=%s\nCITY_KEY=%s\n' "$url" "$key")
printf '%s\n' "$new" > "$env"
systemctl restart golden-hour-web golden-hour-worker
sleep 5
echo "The Evaluator accepts our key. Our own health check says:"
curl -s -m 10 https://golden-hour.160-236-58-81.sslip.io/health; echo
