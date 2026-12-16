#!/usr/bin/bash

# Step 1: variables
APP=http://127.0.0.1:5001
COMPOSE="docker compose -f docker-compose.yaml -f docker-compose.dast.yaml"
ZAP_IMAGE=ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c
# Step 2: fresh app with an empty database
$COMPOSE down -v
$COMPOSE up -d --build vampi-secure
until curl -fs -o /dev/null "$APP/"; do sleep 2; done
echo "app is up"

# Step 3: create the scan user and get its token
SCAN_PASS="$(openssl rand -hex 16)"

jq -n --arg p "$SCAN_PASS" '{username:"name1",password:$p,email:"zap@example.com"}' \
  | curl -s -X POST "$APP/users/v1/register" -H "Content-Type: application/json" -d @-

TOKEN=$(jq -n --arg p "$SCAN_PASS" '{username:"name1",password:$p}' \
  | curl -s -X POST "$APP/users/v1/login" -H "Content-Type: application/json" -d @- \
  | jq -r '.auth_token')

if [ -z "$TOKEN" ] || [ "$TOKEN" = "null" ]; then echo "LOGIN FAILED"; exit 1; fi

code=$(curl -s -o /dev/null -w '%{http_code}' "$APP/me" -H "Authorization: Bearer $TOKEN")
[ "$code" = "200" ] || { echo "Token rejected (HTTP $code)"; exit 1; }

# Step 4: prove the token works, and add a book for ZAP to find
curl -s -o /dev/null -w 'me: %{http_code}\n' "$APP/me" -H "Authorization: Bearer $TOKEN"

jq -n '{book_title:"bookTitle77",secret:"zap-secret"}' \
  | curl -s -X POST "$APP/books/v1" -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" -d @-

# Step 5: prepare the plan (the spec is no longer copied)
mkdir -p scan-output
rm -f scan-output/zap-report.*
sed "s|__TOKEN__|$TOKEN|" zap/plan.tmpl.yaml > scan-output/plan.yaml
chmod a+w scan-output scan-output/*

# Step 6: run ZAP (about 4 minutes, and it prints nothing in the middle, which is normal)
docker run --rm --network container:vampi-secure \
  -v "$PWD/scan-output:/zap/wrk:rw" \
  -v "$PWD/openapi_specs/openapi3.yml:/zap/spec/openapi3.yml:ro" \
  $ZAP_IMAGE \
  zap.sh -cmd -autorun /zap/wrk/plan.yaml

# AFTER the scan: read the results
# which alerts ZAP found
grep -oE '"alert": "[^"]+"' scan-output/zap-report.json | sort | uniq -c

# did the scan actually reach the API?
$COMPOSE logs vampi-secure | grep -oE '" [0-9]{3}' | sort | uniq -c

# delete the scan user and its book
rm -f $PWD/scan-output/plan.yaml

# open the report
xdg-open $PWD/scan-output/zap-report.html