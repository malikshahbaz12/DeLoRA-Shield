#!/bin/sh
# Writes deploy/.env with new random secrets for the server profile (make server-env). It prints none
# of them and never replaces a file that exists: a new database password would lock out the
# database that already uses the old one, and a new key signs everybody out
# and makes every second factor useless (delora-admin reset-second-factor).
#
#   deploy/new-env.sh [SITE] [TLS]     SITE: name or address people type (default localhost)
#                                      TLS: internal (default) or an e-mail address (Let's Encrypt)
set -eu
usage() { awk 'NR > 1 { if (!/^#/) exit; if (!/shellcheck/) { sub(/^# ?/, ""); print } }' "$0"; }
case "${1:-}" in
  -h | --help) usage; exit 0 ;;
  -*) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
esac
cd "$(dirname "$0")"
if [ -e .env ]; then
  echo "deploy/.env exists already; nothing changed" >&2
  exit 1
fi
random() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
umask 077
cat > .env <<EOF
# Made by deploy/new-env.sh. Keep it private: it is not in git and must not be sent to anybody.
# Every setting: docs/ops/CONFIGURATION.md

DELORA_SITE=${1:-localhost}
DELORA_TLS=${2:-internal}

# 1 lets nodes on other computers join a run (docs/ops/LIVE_NODES.md)
DELORA_LIVE_ENABLED=0

# who must set up an authenticator app: none, admin or all
DELORA_REQUIRE_SECOND_FACTOR=admin

POSTGRES_PASSWORD=$(random)
DELORA_SECRET_KEY=$(random)
DELORA_METRICS_TOKEN=$(random)
GRAFANA_PASSWORD=$(random)
EOF
echo "wrote deploy/.env for ${1:-localhost}; its secrets are new and random"
