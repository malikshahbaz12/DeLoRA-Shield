#!/bin/sh
# Starts Anvil and puts the contracts on it. Every start is a new chain; the addresses are the same
# each time, because the deployer and the order are. They are written to /srv/chain/31337.json,
# where the API reads them (api-entrypoint.sh).
set -eu
file=/srv/chain/31337.json
rm -f "$file"
anvil --host 0.0.0.0 --silent &
anvil=$!
trap 'rm -f "$file"; kill "$anvil" 2>/dev/null; wait "$anvil"; exit 0' TERM INT
until cast block-number --rpc-url http://127.0.0.1:8545 >/dev/null 2>&1; do
  kill -0 "$anvil" 2>/dev/null || { echo "delora-chain: anvil did not start" >&2; exit 1; }
  sleep 1
done
forge script script/DeployLocal.s.sol --rpc-url http://127.0.0.1:8545 --broadcast --offline
cp deployments/31337.json "$file"
echo "delora-chain: contracts deployed, addresses in $file"
wait "$anvil"
