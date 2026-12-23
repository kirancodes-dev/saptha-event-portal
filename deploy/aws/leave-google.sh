#!/usr/bin/env bash
# Moves the portal from Google Cloud to its Amazon server (UPG-771).
# Run it in Google Cloud Shell, where you are signed in already. First type
# `sudo saptha move-in` on the Amazon server: it shows the address and the
# code this script asks for. See docs/DEPLOY_AWS.md, "Moving the real portal here".
#
#   bash deploy/aws/leave-google.sh check      read everything once and send nothing: would it work?
#   bash deploy/aws/leave-google.sh practice   copy everything, close nothing: try the new portal first
#   bash deploy/aws/leave-google.sh move       close the old portal, move everything, and send visitors on
#   bash deploy/aws/leave-google.sh back       open the old portal again, as it was when it was closed
#
# Nothing at Google Cloud is deleted. No password or key is shown: everything
# goes straight to the Amazon server over https, and the copy made here on the
# way is deleted when the script ends.
set -euo pipefail

SERVICE="${SERVICE:-saptha}"
REGION="${REGION:-asia-south1}"
KEPT="${LEAVING_FILE:-$HOME/.saptha-leaving}"      # how to open the old portal again; no secrets
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGE_IMAGE=docker.io/library/caddy:2-alpine
PORT=6543

say() { printf '%s\n' "$*"; }
die() { printf 'Stopped: %s\n' "$*" >&2; exit 1; }
run_g() { gcloud --project "$PROJECT" --quiet "$@"; }
kept() { sed -n "s/^$1=//p" "$KEPT" 2>/dev/null | tail -n 1; }

find_project() {
  PROJECT="${PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
  if [ -z "$PROJECT" ] || [ "$PROJECT" = "(unset)" ]; then
    PROJECT="$(gcloud projects list --format='value(projectId)' 2>/dev/null | grep '^saptha' || true)"
    case "$PROJECT" in ''|*$'\n'*) die "say which project: gcloud config set project <its id>" ;; esac
  fi
  run_g run services describe "$SERVICE" --region "$REGION" --format=json > "$work/service.json" \
    || die "there is no portal called $SERVICE in $PROJECT ($REGION), or you are not signed in."
}

facts() { python3 "$HERE/old_portal.py" "$@" "$work/service.json"; }

# ── The Amazon server ────────────────────────────────────────────────────────

to_new() { # path, more curl options; the code never shows in the list of running programs
  local path="$1"; shift
  curl -sS -m 3600 -H @<(printf 'X-Move-Code: %s\n' "$CODE") "$@" "https://$ADDRESS/move-in/$path"
}

ask_where() {
  say "On the Amazon server, 'sudo saptha move-in' shows an address and a code."
  read -r -p "Address: " ADDRESS || die "no answer."
  ADDRESS="${ADDRESS#http*://}"; ADDRESS="${ADDRESS%%/*}"; ADDRESS="${ADDRESS// /}"
  case "$ADDRESS" in *.*) ;; *) die "that isn't a web address." ;; esac
  read -r -p "Code: " CODE || die "no answer."
  CODE="$(printf '%s' "$CODE" | tr '[:lower:]' '[:upper:]' | tr -d ' ')"
  local answer
  answer="$(to_new ready 2>&1 || true)"
  [ "$answer" = ready ] || die "the Amazon server did not say it is ready. ${answer:-Check the address, and that its window is still open.}"
  say "The Amazon server is ready."
}

# ── The old address: closed, forwarding, or the old portal again ─────────────

page_revision() { # name, Caddy settings → a version that takes no visitors yet
  local settings
  settings="$(printf '%s' "$2" | base64 | tr -d '\n')"
  run_g run deploy "$SERVICE" --region "$REGION" --image "$PAGE_IMAGE" --no-traffic --tag "$1" \
    --revision-suffix "$1-$stamp" --command=/bin/sh \
    --args="^@^-c@echo $settings | base64 -d | caddy run --config - --adapter caddyfile" > "$work/$1.log" 2>&1 \
    || { tail -n 15 "$work/$1.log" >&2; die "Google Cloud could not start the '$1' page. Nothing has changed."; }
}

show() { # version → it gets every visitor
  run_g run services update-traffic "$SERVICE" --region "$REGION" --to-revisions "$1=100" > "$work/traffic.log" 2>&1 \
    || { tail -n 15 "$work/traffic.log" >&2; return 1; }
}

answers() { # address, the code it must answer with, the address it must send to
  local got tries=0
  until got="$(curl -sS -m 20 -o /dev/null -w '%{http_code} %{redirect_url}' "$1" 2>/dev/null || true)"; [ "$got" = "$2 $3" ]; do
    tries=$((tries + 1)); [ "$tries" -lt 12 ] || return 1
    sleep 5
  done
}

# The next version made at Google Cloud starts from the newest one's settings, so
# the portal's own image goes back into them. No visitor sees this version.
reset_newest() {
  run_g run services update "$SERVICE" --region "$REGION" --image "$(kept IMAGE)" --command= --args= --no-traffic \
    --revision-suffix "again-$(date -u +%m%d%H%M%S)" > "$work/reset.log" 2>&1 \
    || say "(Before anyone deploys at Google Cloud again, run: gcloud run services update $SERVICE --region $REGION --image $(kept IMAGE) --command= --args= --no-traffic)"
}

make_pages() {
  local closed forward tagged
  closed=":{\$PORT:8080} {
	respond /health* 200
	header Content-Type \"text/html; charset=utf-8\"
	header Retry-After 1800
	header Cache-Control no-store
	respond \`$(cat "$HERE/closed.html")\` 503
}
"
  forward=":{\$PORT:8080} {
	redir https://$ADDRESS{uri} 307
}
"
  say "Getting the 'moving' page and the forwarding ready (nobody sees them yet)..."
  pages_made=yes
  page_revision closed "$closed"
  page_revision forward "$forward"
  run_g run services describe "$SERVICE" --region "$REGION" --format=json > "$work/tagged.json" \
    || die "Google Cloud did not answer. No visitor saw a change."
  tagged="$(python3 "$HERE/old_portal.py" tag closed "$work/tagged.json")"
  answers "$tagged/events" 503 "" || die "the 'moving' page does not answer as it should. Nothing has changed."
  tagged="$(python3 "$HERE/old_portal.py" tag forward "$work/tagged.json")"
  answers "$tagged/login?next=%2Fevents" 307 "https://$ADDRESS/login?next=%2Fevents" \
    || die "the forwarding does not answer as it should. Nothing has changed."
}

jobs_of_portal() { # the timed jobs that call this portal
  run_g scheduler jobs list --location "$REGION" --format='value(name.basename(),httpTarget.uri)' 2>/dev/null \
    | grep "$SERVICE" | cut -f1 || true
}

close_old() {
  local job
  for job in $(jobs_of_portal); do run_g scheduler jobs pause "$job" --location "$REGION" > /dev/null 2>&1 || true; done
  closed_now=yes
  show "$SERVICE-closed-$stamp" || die "the old portal could not be closed."
  answers "$OLD_URL/events" 503 "" || die "the old portal is still open."
  sleep "${SETTLE_SECONDS:-30}"      # what was being saved at that moment is saved
}

open_old() {
  local job revision
  revision="$(kept REVISION)"
  [ -n "$revision" ] || die "there is no note here of a portal that was closed ($KEPT)."
  show "$revision" || die "Google Cloud did not take the change. Try again: bash deploy/aws/leave-google.sh back"
  for job in $(jobs_of_portal); do run_g scheduler jobs resume "$job" --location "$REGION" > /dev/null 2>&1 || true; done
  reset_newest
}

# ── What moves ───────────────────────────────────────────────────────────────

check_programs() { # Cloud Shell has them all, so nothing is downloaded
  local tool version
  for tool in cloud-sql-proxy pg_dump psql python3 curl sha256sum tar base64; do
    command -v "$tool" > /dev/null || die "$tool is missing. Run this in Google Cloud Shell."
  done
  version="$(pg_dump --version)"
  case "$version" in *" 16."*) ;; *) die "the new server reads copies made by version 16, and this is $version. Nothing has changed." ;; esac
}

in_old() { # a PostgreSQL program and its options, against the old database
  local program="$1"; shift
  PGPASSWORD="$password" PGCONNECT_TIMEOUT=20 "$program" -h 127.0.0.1 -p "$PORT" -U "${user:-postgres}" "$@"
}

hang_up() { # the connection to the old database
  [ -n "$proxy" ] || return 0
  kill "$proxy" 2> /dev/null || true
  wait "$proxy" 2> /dev/null || true
  proxy=""
}

# Before anyone is asked for a code, and before anything closes: a setting that
# can't be read stops it here (UPG-790).
read_settings() {
  local name secret version engine
  mkdir -p "$work/package/files"
  chmod 700 "$work/package"
  say "1 of 4  Reading the settings (none is shown)..."
  while IFS=$'\t' read -r name secret version; do
    [ -n "$name" ] || continue
    ( umask 077; run_g secrets versions access "$version" --secret "$secret" < /dev/null > "$work/secret.$name" ) \
      || die "the setting $name could not be read."
  done < <(facts secrets)
  ( umask 077; facts settings "$work" > "$work/package/settings.json" )
  facts about > "$work/package/about.json" || die "the old portal's addresses could not be read."

  instance="$(facts database instance "$work")"
  [ -n "$instance" ] || die "the old portal's settings don't say which Cloud SQL database it uses."
  engine="$(run_g sql instances describe "${instance##*:}" --format='value(databaseVersion)')"
  [ "$engine" = POSTGRES_16 ] || die "the old database is $engine; this script is made for POSTGRES_16."
  password="$(facts database password "$work")"
  user="$(facts database user "$work")"; base="$(facts database name "$work")"
}

collect() { # practice|real
  local bucket token tries=0
  printf '%s\n' "$1" > "$work/package/kind"

  say "2 of 4  Saving the database..."
  token="$(gcloud auth print-access-token)"
  CSQL_PROXY_TOKEN="$token" cloud-sql-proxy --port "$PORT" "$instance" > "$work/proxy.log" 2>&1 &
  proxy=$!
  until in_old psql -X "${base:-saptha}" -Atc 'select 1' < /dev/null > /dev/null 2>"$work/db.log"; do
    tries=$((tries + 1))
    [ "$tries" -lt 15 ] || { tail -n 5 "$work/db.log" >&2; tail -n 10 "$work/proxy.log" >&2; die "the old database did not answer."; }
    sleep 3
  done
  # Google's own extensions exist nowhere else, so none is asked for.
  in_old pg_dump --format=custom --no-owner --no-privileges \
    --extension=plpgsql "${base:-saptha}" > "$work/package/database.dump" \
    || die "the old database could not be saved."
  in_old psql -X "${base:-saptha}" -At < "$HERE/counts.psql" > "$work/package/counts.txt" \
    || die "the records of the old database could not be counted."
  hang_up
  [ -s "$work/package/counts.txt" ] || die "the old database looks empty."

  say "3 of 4  Copying the pictures and files..."
  bucket="$(facts value GCS_BUCKET_NAME)"
  if [ -n "$bucket" ]; then
    run_g storage rsync --recursive --exclude='^backups/' "gs://$bucket" "$work/package/files" > "$work/files.log" 2>&1 \
      || { tail -n 5 "$work/files.log" >&2; die "the files could not be copied."; }
  fi
  tar -cf "$work/package.tar" -C "$work/package" .
  say "        $(wc -l < "$work/package/counts.txt" | tr -d ' ') tables, $(find "$work/package/files" -type f | wc -l | tr -d ' ') files, $(du -h "$work/package.tar" | cut -f1)"
}

deliver() { # → 0 once the new server says it is done
  local answer state last="" tries=0
  say "4 of 4  Sending it to the Amazon server..."
  answer="$(to_new package -T "$work/package.tar" -H "X-Package-Sha256: $(sha256sum "$work/package.tar" | cut -d' ' -f1)" || true)"
  [ "$answer" = received ] || { say "The Amazon server did not take it. ${answer:-It did not answer.}"; return 1; }
  while :; do
    state="$(to_new status || true)"
    case "$state" in
      done*)    return 0 ;;
      failed*)  say "${state#failed }"; return 1 ;;
      working*) [ "$state" = "$last" ] || say "        ${state#working }..."; last="$state" ;;
    esac
    tries=$((tries + 1))
    [ "$tries" -lt "${STATUS_TRIES:-600}" ] || { say "The Amazon server did not say how it went."; return 1; }
    sleep 3
  done
}

tidy() {
  local code=$?
  trap - EXIT
  hang_up
  if [ "$code" != 0 ] && [ "$closed_now" = no ] && [ "$pages_made" = yes ]; then reset_newest; fi
  if [ "$code" != 0 ] && [ "$closed_now" = yes ]; then
    say ""
    if (open_old); then say "The old portal is open again, just as it was. Nothing was lost."
    else say "THE OLD PORTAL IS STILL CLOSED. Open it with: bash deploy/aws/leave-google.sh back"; fi
  fi
  rm -rf "$work"
  exit "$code"
}

main() {
  local what="${1:-}"
  case "$what" in check|practice|move|back) ;; *) sed -n '7,10s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 1 ;; esac
  closed_now=no pages_made=no proxy=""
  work="$(mktemp -d)"
  trap tidy EXIT
  trap 'exit 1' INT TERM HUP
  find_project

  if [ "$what" = back ]; then
    say "This opens the old portal at Google Cloud again, as it was when it was closed."
    say "What people have done in the new portal since then is NOT in it."
    read -r -p "Type yes to go on: " REPLY || true
    [ "${REPLY:-}" = yes ] || die "nothing was changed."
    open_old
    say "The old portal is open again. Close the new one too, or people will use both: on the Amazon server, sudo saptha stop"
    return
  fi

  check_programs
  read_settings
  if [ "$what" = check ]; then
    collect practice
    say ""
    say "Everything could be read. Nothing was sent, closed or changed, and the copy made here is deleted."
    return
  fi
  ask_where

  if [ "$what" = practice ]; then
    collect practice
    deliver || die "the practice copy is not ready. The Amazon window says why. The real portal was not touched."
    say ""
    say "The practice copy is ready: https://$ADDRESS"
    say "The real portal was not touched, and is still the one people use."
    return
  fi

  OLD_URL="$(facts url)"
  stamp="$(date -u +%m%d%H%M)"
  revision="$(facts serving)"
  case "$revision" in
    ''|*-closed-*|*-forward-*) die "the old portal is closed or moved already. To open it again: bash deploy/aws/leave-google.sh back" ;;
  esac
  printf 'REVISION=%s\nPROJECT=%s\nIMAGE=%s\n' "$revision" "$PROJECT" "$(facts image)" > "$KEPT"
  make_pages
  say ""
  say "This closes the portal at $OLD_URL for some minutes, moves everything to"
  say "https://$ADDRESS, and then sends every visitor there. If anything goes wrong,"
  say "the old portal opens again by itself."
  read -r -p "Type yes to close it and move: " REPLY || true
  [ "${REPLY:-}" = yes ] || die "nothing was changed."
  say "Closing the old portal..."
  close_old
  collect real
  deliver || die "the move did not finish."
  closed_now=moved      # from here on the new portal is the real one
  show "$SERVICE-forward-$stamp" \
    || die "the portal has moved, but the old address does not send visitors on yet. Run: gcloud run services update-traffic $SERVICE --region $REGION --to-revisions $SERVICE-forward-$stamp=100"
  answers "$OLD_URL/events" 307 "https://$ADDRESS/events" || say "The old address may need a minute before it sends visitors on."
  say ""
  say "The portal has moved: https://$ADDRESS"
  say "The old address sends every visitor, link and QR code there. Keep it until you decide to close Google Cloud."
}

main "$@"; exit
