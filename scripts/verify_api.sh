#!/usr/bin/env bash
# Append three events, verify the chain, then edit one row in the database and
# watch verification catch it.
set -euo pipefail
BASE=${BASE:-http://127.0.0.1:8000}
DB=${AUDIT_DB:-audit.sqlite3}

for body in \
  '{"actor":"sara","action":"invoice.create","target":"invoice:1","metadata":{"amount":120}}' \
  '{"actor":"omar","action":"invoice.send","target":"invoice:1"}' \
  '{"actor":"sara","action":"invoice.pay","target":"invoice:1"}'
do
  curl -s -X POST "$BASE/events" -H 'Content-Type: application/json' -d "$body" >/dev/null
done

echo "verify a clean chain"
curl -s "$BASE/verify"; echo

echo "edit entry 2 behind the service's back"
sqlite3 "$DB" "UPDATE events SET target = 'invoice:999' WHERE seq = 2;"

echo "verify again"
curl -s "$BASE/verify"; echo
