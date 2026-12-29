#!/usr/bin/env bash
# Looks at running containers and says whether they do what INSTALL.md promises. CI runs it after
# `make up` and `make up-server`; you can run it on your own installation, it changes nothing except
# that "server" creates and signs in the first Admin when you name one.
#
#   scripts/check_containers.sh local            after: make up          (WITH_CHAIN=1 with the chain)
#   scripts/check_containers.sh server           after: make up-server   (WITH_OBSERVABILITY=1, WITH_CHAIN=1)
#
# To create an Admin as well: CHECK_ADMIN=name CHECK_PASSWORD=... (12 characters or more).
set -euo pipefail
usage() { awk 'NR > 1 { if (!/^#/) exit; if (!/shellcheck/) { sub(/^# ?/, ""); print } }' "$0"; }
case "${1:-}" in
  local | server) ;;
  -h | --help) usage; exit 0 ;;
  *) echo "local or server, not: ${1:-nothing} (try --help)" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/.."

profile=$1
compose() { docker compose -f deploy/compose.yml --profile "*" "$@"; }
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT

fail() { echo "FAILED  $*" >&2; exit 1; }
ok() { echo "ok      $*"; }
# code URL [curl options]: the HTTP status, 000 when nothing answers
code() { local url=$1; shift; curl -s -o "$tmp/body" -D "$tmp/head" -w '%{http_code}' -m 20 "$@" "$url" || true; }
expect() { # expect STATUS "what it means" URL [curl options]
  local want=$1 what=$2 url=$3 got; shift 3
  got=$(code "$url" "$@")
  [ "$got" = "$want" ] || fail "$what: $url answered $got, not $want"
  ok "$what"
}
# A worker needs a moment for its first sign of life.
wait_ready() {
  local url=$1; shift
  for _ in $(seq 60); do [ "$(code "$url" "$@")" = 200 ] && { ok "API, database and worker are ready"; return; }; sleep 1; done
  fail "not ready after 60 s: $(cat "$tmp/body")"
}
headers() { # of the page that was asked for last
  grep -qi "^content-security-policy:.*frame-ancestors 'none'" "$tmp/head" || fail "the console has no Content-Security-Policy"
  grep -qi '^x-content-type-options: nosniff' "$tmp/head" || fail "the console has no nosniff header"
  ok "the console sends its security headers"
}
not_root() {
  local s id
  for s in "$@"; do
    id=$(compose exec -T "$s" id -u)
    [ "$id" != 0 ] || fail "$s runs as root"
  done
  ok "no program of ours runs as root: $*"
}

case $profile in
  local)
    base=http://localhost:${DELORA_PORT:-8080}
    wait_ready "$base/api/v1/readyz"
    expect 200 "the console opens" "$base/"
    headers
    expect 200 "a page address opens the console" "$base/spectral"
    expect 421 "another host name is refused" "$base/" -H "Host: somewhere.example"
    expect 404 "health figures are not public" "$base/metrics"
    expect 200 "the Studio answers" "$base/api/v1/studio/scenarios"
    grep -q '"name"' "$tmp/body" || fail "the Studio is empty: the example scenario is missing"
    ok "the Studio holds a scenario"
    expect 200 "the licences of the console's libraries are served" "$base/licences.txt"
    if [ "${WITH_CHAIN:-}" = 1 ]; then
      expect 200 "the chain page has its data" "$base/api/v1/chain/status"
      grep -q '"mode": *"anvil"' "$tmp/body" || fail "the API does not know the local chain: $(cat "$tmp/body")"
      ok "the contracts are on the local chain"
      # The bridge tells the API what it found on the chain: the rules are there from then on.
      for _ in $(seq 60); do
        code "$base/api/v1/chain/status" >/dev/null
        grep -q '"minimum_stake"' "$tmp/body" && grep -q '"state": *"running"' "$tmp/body" && break
        sleep 1
      done
      grep -q '"state": *"running"' "$tmp/body" || fail "the bridge does not run: $(cat "$tmp/body")"
      ok "the bridge runs and has read the contracts"
      not_root local-bridge
    fi
    not_root local-api local-worker local-web
    ;;
  server)
    site=$(compose exec -T web printenv DELORA_SITE)
    base=https://$site${DELORA_HTTPS_PORT:+:$DELORA_HTTPS_PORT}
    ca=()
    if [ "$(compose exec -T web printenv DELORA_TLS)" = internal ]; then
      compose cp web:/data/caddy/pki/authorities/local/root.crt "$tmp/root.crt" >/dev/null 2>&1
      ca=(--cacert "$tmp/root.crt")
    fi
    wait_ready "$base/api/v1/readyz" "${ca[@]}"
    expect 200 "the console opens over HTTPS" "$base/" "${ca[@]}"
    headers
    expect 308 "plain HTTP is sent to HTTPS" "http://$site${DELORA_HTTP_PORT:+:$DELORA_HTTP_PORT}/"
    expect 401 "nothing is shown without signing in" "$base/api/v1/experiments" "${ca[@]}"
    expect 404 "health figures are not public" "$base/metrics" "${ca[@]}"
    if [ -n "${CHECK_ADMIN:-}" ]; then
      printf '%s\n' "${CHECK_PASSWORD:?}" |
        compose exec -T api delora-admin create-user --username "$CHECK_ADMIN" --role admin --password-stdin
      printf '{"username": "%s", "password": "%s"}' "$CHECK_ADMIN" "$CHECK_PASSWORD" > "$tmp/login"
      expect 200 "the first Admin can sign in" "$base/api/v1/auth/login" "${ca[@]}" \
        -H 'content-type: application/json' --data "@$tmp/login" -c "$tmp/cookies"
      asked=$(compose exec -T api printenv DELORA_REQUIRE_SECOND_FACTOR || true)
      if [ "${asked:-none}" = none ]; then
        expect 200 "and sees the runs" "$base/api/v1/experiments" "${ca[@]}" -b "$tmp/cookies"
      else # make server-env writes "admin"; e2e/auth.spec.ts goes through the set-up
        expect 403 "and sees nothing before the second factor is set up" "$base/api/v1/experiments" "${ca[@]}" -b "$tmp/cookies"
      fi
    fi
    if [ "${WITH_OBSERVABILITY:-}" = 1 ]; then
      for _ in $(seq 40); do
        up=$(compose exec -T prometheus wget -q -O - 'http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22delora-api%22%7D' || true)
        case $up in *'"1"]'*) break ;; esac
        sleep 1
      done
      case $up in *'"1"]'*) ok "Prometheus reads the API's figures" ;; *) fail "Prometheus cannot read the API: $up" ;; esac
      compose exec -T prometheus wget -q -O - http://127.0.0.1:9090/api/v1/rules | grep -q DeloraNoWorker ||
        fail "the alert rules are not loaded"
      ok "the alert rules are loaded"
    fi
    if [ "${WITH_CHAIN:-}" = 1 ]; then # nothing of it is visible without signing in, so the bridge is asked itself
      compose exec -T bridge python -m delora_bridge check > "$tmp/bridge" 2>&1 || fail "the bridge does not run: $(cat "$tmp/bridge")"
      ok "the bridge runs and has read the contracts"
      not_root bridge
    fi
    not_root api worker web
    ;;
  *) fail "unknown profile $profile" ;;
esac
echo "everything looks right"
