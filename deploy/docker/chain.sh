#!/bin/sh
# A local Anvil chain with the contracts of DeLoRA-Shield on it: `make chain` on your own computer,
# and the container of the compose profile "chain" (ADR-024).
#
#   delora-chain            run the chain
#   delora-chain --check    exit 0 when it answers and the contracts are on it (the container's health)
#
# The chain is kept in a file, so the rounds that were settled are still there after a restart. The
# contracts are deployed when they are missing or when their source has changed, and their addresses
# are written next to the chain, where the bridge and the API read them. For a new chain, stop this
# one and delete its folder (`make chain`: data/chain) or its volume (the container: delora_chain).
#
# Settings: DELORA_CHAIN_DIR (the folder), DELORA_CHAIN_HOST, DELORA_CHAIN_PORT, and
# DELORA_CHAIN_ADDRESSES (a second place for the addresses).
set -eu
usage() { awk 'NR > 1 { if (!/^#/) exit; if (!/shellcheck/) { sub(/^# ?/, ""); print } }' "$0"; }
case "${1:-}" in
  "" | --check) ;;
  -h | --help) usage; exit 0 ;;
  *) echo "delora-chain: unknown word: $1 (try --help)" >&2; exit 2 ;;
esac
dir=${DELORA_CHAIN_DIR:-/srv/chain}
host=${DELORA_CHAIN_HOST:-0.0.0.0}
port=${DELORA_CHAIN_PORT:-8545}
url=http://127.0.0.1:$port
addresses=$dir/31337.json
source=$dir/source.cksum

say() { echo "delora-chain: $*"; }

contracts_are_there() {
  [ -s "$addresses" ] || return 1
  at=$(sed -n 's/.*"RoundCoordinator": *"\(0x[0-9a-fA-F]*\)".*/\1/p' "$addresses")
  [ -n "$at" ] || return 1
  code=$(cast code "$at" --rpc-url "$url" 2>/dev/null) || return 1
  [ "$code" != 0x ]
}
sum() { cat src/*.sol script/*.sol | cksum; }
# Anvil keeps the chain in memory. Its own --state-interval writes the whole file every few seconds,
# also when nobody uses the chain, and over the old one. So the file is written here: only after a new
# block, and beside the old one first, so that a power cut never leaves half a file.
saved=
save() {
  block=$(cast block-number --rpc-url "$url" 2>/dev/null) || return 0
  [ "$block" != "$saved" ] || return 0
  if cast rpc anvil_dumpState --rpc-url "$url" 2>/dev/null | # "0x...", the gzipped file in hex
    perl -e 'read(STDIN, $_, 3); while (read(STDIN, $_, 65536)) { s/[^0-9a-f]//g; print pack("H*", $_) }' |
    gunzip > "$dir/anvil.json.new" 2>/dev/null
  then
    mv "$dir/anvil.json.new" "$dir/anvil.json"
    saved=$block
  fi
}

if [ "${1:-}" = --check ]; then
  contracts_are_there
  exit
fi

if cast chain-id --rpc-url "$url" >/dev/null 2>&1; then
  say "another chain answers on port $port; stop that one first" >&2
  exit 1
fi
mkdir -p "$dir"
# Of old blocks everything stays but the balances of that time: nobody here asks for them, and they
# were a good part of the memory. At the end Anvil writes the file itself.
anvil --host "$host" --port "$port" --silent --state "$dir/anvil.json" --prune-history 64 &
anvil=$!
trap 'kill "$anvil" 2>/dev/null; wait "$anvil" || true; exit 0' TERM INT
until cast block-number --rpc-url "$url" >/dev/null 2>&1; do
  kill -0 "$anvil" 2>/dev/null || { say "anvil did not start" >&2; exit 1; }
  sleep 1
done
# A power cut costs 5 seconds, or a little more on a long chain: writing takes a fifth of the time at
# most. The bridge sends again what was lost.
(
  pause=5
  while sleep "$pause"; do
    began=$(date +%s)
    save
    pause=$((5 + 5 * ($(date +%s) - began)))
  done
) &
saver=$!
trap 'kill "$saver" "$anvil" 2>/dev/null; wait "$anvil" || true; rm -f "$dir/anvil.json.new"; exit 0' TERM INT

if contracts_are_there && [ "$(sum)" = "$(cat "$source" 2>/dev/null)" ]; then
  say "the chain goes on at block $(cast block-number --rpc-url "$url")"
else
  forge script script/DeployLocal.s.sol --rpc-url "$url" --broadcast --offline
  cp deployments/31337.json "$addresses.new"
  mv "$addresses.new" "$addresses"
  sum > "$source"
  say "contracts deployed"
fi
if [ -n "${DELORA_CHAIN_ADDRESSES:-}" ]; then cp "$addresses" "$DELORA_CHAIN_ADDRESSES"; fi
say "ready at $url, addresses in $addresses"
wait "$anvil"
