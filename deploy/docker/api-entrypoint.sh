#!/bin/sh
# Start-up of the delora-shield-api image. The local chain (compose profile "chain") writes the
# addresses of its contracts to a file; the API takes them from its environment.
set -eu
umask 002
if [ -n "${DELORA_CHAIN_FILE:-}" ] && [ -s "$DELORA_CHAIN_FILE" ]; then
  DELORA_API_CHAIN_CONTRACTS=$(python -c \
    'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))["contracts"]))' \
    "$DELORA_CHAIN_FILE")
  export DELORA_API_CHAIN_CONTRACTS
fi
exec "$@"
