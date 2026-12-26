#!/usr/bin/env bash
# Makes the portal's server on Amazon Lightsail (UPG-764). See docs/DEPLOY_AWS.md.
#
#   deploy/aws/create.sh [--profile saptha] [--name saptha-portal]
#                        [--size small_3_1] [--ref <branch>] [--plan] [--yes]
#
# Shows what it will make and the monthly price, then asks. --plan stops there.
# Safe to run again: it keeps what is already there and makes only what's missing.
# Needs the AWS CLI, signed in (aws login --profile saptha). No keys or passwords
# are used or sent: the portal's settings are typed on the server itself.
set -euo pipefail

PROFILE=saptha; NAME=saptha-portal; SIZE=small_3_1; STORAGE=small_1_0; REF=''; YES=no; PLAN=no
REPO=kirancodes-dev/saptha-event-portal

say() { printf '%s\n' "$*"; }
die() { printf 'Stopped: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --profile) PROFILE="$2"; shift 2 ;;
    --name)    NAME="$2"; shift 2 ;;
    --size)    SIZE="$2"; shift 2 ;;
    --ref)     REF="$2"; shift 2 ;;
    --plan)    PLAN=yes; shift ;;
    --yes)     YES=yes; shift ;;
    *) die "I don't know '$1'." ;;
  esac
done

command -v aws > /dev/null || die "the AWS CLI is not installed."
REGION="$(aws configure get region --profile "$PROFILE" || true)"
[ -n "$REGION" ] || die "no region is saved for '$PROFILE'. Run: aws configure set region ap-south-1 --profile $PROFILE"
aws sts get-caller-identity --profile "$PROFILE" > /dev/null 2>&1 \
  || die "you are not signed in to AWS. Run: aws login --profile $PROFILE"

lightsail() { aws lightsail "$@" --region "$REGION" --profile "$PROFILE" --output text; }

REF="${REF:-$(git rev-parse --abbrev-ref HEAD)}"
curl -fsSI -m 20 -o /dev/null "https://raw.githubusercontent.com/$REPO/$REF/deploy/aws/saptha" \
  || die "GitHub has no Amazon setup on '$REF' yet. Push it first; the server gets the portal from there."

# ── What there is, and what it costs ────────────────────────────────────────
server_price="$(lightsail get-bundles --query "bundles[?bundleId=='$SIZE'].price | [0]")"
[ "$server_price" != None ] || die "Amazon has no server size '$SIZE'."
bucket_price="$(lightsail get-bucket-bundles --query "bundles[?bundleId=='$STORAGE'].price | [0]")"
server="$(lightsail get-instances --query "instances[?name=='$NAME'].name | [0]")"
bucket="$(lightsail get-buckets --query "buckets[?starts_with(name, '$NAME-files-')].name | [0]")"
credits="$(aws freetier get-account-plan-state --region us-east-1 --profile "$PROFILE" --output text \
  --query "[accountPlanType, accountPlanRemainingCredits.amount, accountPlanExpirationDate]" 2>/dev/null || true)"

say "Amazon region: $REGION"
say "Your plan, credits left (USD) and the day the plan ends: ${credits:-unknown}"
say ""
say "This makes:"
say "  1. A server, $NAME ($SIZE, Ubuntu 24.04)     USD $server_price a month$([ "$server" = None ] || printf ' (already there)')"
say "  2. A storage bucket for pictures, files and backups  USD $bucket_price a month$([ "$bucket" = None ] || printf ' (already there)')"
say "  3. A fixed address for the server                    free while the server has it"
say "The server gets the portal from GitHub: $REPO, $REF"
say ""
[ "$PLAN" = no ] || exit 0
if [ "$YES" = no ]; then
  read -r -p "Type yes to make them: " answer || answer=''
  [ "$answer" = yes ] || die "nothing was made."
fi

# ── Make it ──────────────────────────────────────────────────────────────────
if [ "$bucket" = None ]; then
  bucket="$NAME-files-$(openssl rand -hex 5)"
  say "Making the storage bucket $bucket..."
  lightsail create-bucket --bucket-name "$bucket" --bundle-id "$STORAGE" > /dev/null
fi
# Everything in it is private except the files the portal itself marks public
# (profile pictures and team logos). Backups never are.
tries=0
until refused="$(lightsail update-bucket --bucket-name "$bucket" \
  --access-rules getObject=private,allowPublicOverrides=true 2>&1 > /dev/null)"; do
  tries=$((tries + 1))      # Amazon refuses the change for some seconds after it made the bucket
  [ "$tries" -lt 12 ] || die "the bucket's access could not be set. $refused"
  sleep 5
done

if [ "$server" = None ]; then
  say "Making the server..."
  # Lightsail runs this once, with sh, on the first start. It holds no secrets.
  # It tries again when a download is cut: that happens when the fixed address
  # below is attached while it runs.
  launch="set -eu
mkdir -p /opt/saptha
printf '%s\n' BUCKET=$bucket REGION=$REGION REF=$REF > /opt/saptha/server.conf
get_ready() {
  apt-get -o DPkg::Lock::Timeout=300 update &&
  apt-get -o DPkg::Lock::Timeout=300 install -y git &&
  { [ -d /opt/saptha/app ] || git clone --depth 1 --branch $REF https://github.com/$REPO /opt/saptha/app; } &&
  bash /opt/saptha/app/deploy/aws/saptha install
}
for try in 1 2 3 4 5 6; do
  if get_ready; then exit 0; fi
  sleep 20
done
exit 1"
  lightsail create-instances --instance-names "$NAME" --availability-zone "${REGION}a" \
    --blueprint-id ubuntu_24_04 --bundle-id "$SIZE" --user-data "$launch" > /dev/null
fi

say "Waiting for the server to start..."
tries=0
until [ "$(lightsail get-instance-state --instance-name "$NAME" --query state.name)" = running ]; do
  tries=$((tries + 1)); [ "$tries" -lt 60 ] || die "the server has not started after 5 minutes. Run this again."
  sleep "${SAPTHA_POLL:-5}"
done

# The web is open to everyone. The terminal is open only to the one inside the
# Lightsail page, which asks for your Amazon sign-in.
lightsail put-instance-public-ports --instance-name "$NAME" --port-infos \
  fromPort=80,toPort=80,protocol=tcp \
  fromPort=443,toPort=443,protocol=tcp \
  fromPort=443,toPort=443,protocol=udp \
  fromPort=22,toPort=22,protocol=tcp,cidrListAliases=lightsail-connect > /dev/null

# The server reads its bucket with the access Amazon gives it, so there are no
# keys to keep. The portal runs in a container, one step further away: 2 hops.
lightsail set-resource-access-for-bucket --resource-name "$NAME" --bucket-name "$bucket" --access allow > /dev/null
lightsail update-instance-metadata-options --instance-name "$NAME" \
  --http-tokens required --http-put-response-hop-limit 2 > /dev/null

if [ "$(lightsail get-static-ips --query "staticIps[?name=='$NAME-ip'].name | [0]")" = None ]; then
  lightsail allocate-static-ip --static-ip-name "$NAME-ip" > /dev/null
fi
if [ "$(lightsail get-static-ip --static-ip-name "$NAME-ip" --query staticIp.attachedTo)" != "$NAME" ]; then
  lightsail attach-static-ip --static-ip-name "$NAME-ip" --instance-name "$NAME" > /dev/null
fi
address="$(lightsail get-static-ip --static-ip-name "$NAME-ip" --query staticIp.ipAddress)"

say ""
say "The server is made. Its address is $address"
say "Next, on the server (it needs about 5 minutes to get ready first):"
say "  1. Open https://lightsail.aws.amazon.com/ls/webapp/$REGION/instances/$NAME/connect"
say "  2. Press 'Connect using SSH'. A black window opens."
say "  3. Type:  sudo saptha setup"
