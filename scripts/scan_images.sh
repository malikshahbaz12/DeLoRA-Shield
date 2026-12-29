#!/usr/bin/env bash
# Scans our container images for known vulnerabilities (CI, the release workflow, make scan-images).
# It fails on a high or critical one that has a fix, unless .trivyignore.yaml says why it is accepted.
#
#   scripts/scan_images.sh            scan delora-shield-{api,web,chain}:local
#   SBOM_DIR=out scripts/scan_images.sh    and write a list of everything inside each image (CycloneDX)
#
# The scanner gets the image as a file. It never gets access to Docker itself.
set -euo pipefail
usage() { awk 'NR > 1 { if (!/^#/) exit; if (!/shellcheck/) { sub(/^# ?/, ""); print } }' "$0"; }
case "${1:-}" in
  "") ;;
  -h | --help) usage; exit 0 ;;
  *) echo "unknown word: $1 (try --help)" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/.."
trivy=aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
prefix=${DELORA_IMAGE_PREFIX:-delora-shield}
version=${DELORA_VERSION:-local}
work=$(mktemp -d "${TMPDIR:-/var/tmp}/delora-scan.XXXXXX")
trap 'rm -r -- "$work"' EXIT
mkdir "$work/cache"
cp .trivyignore.yaml "$work/"

run() { docker run --rm --user "$(id -u):$(id -g)" -v "$work:/w" -w /w "$trivy" image --quiet --cache-dir /w/cache "$@"; }

bad=0
for name in api web chain; do
  docker save "$prefix-$name:$version" -o "$work/image.tar"
  echo "== $prefix-$name:$version"
  run --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore.yaml \
    --exit-code 1 --input image.tar || bad=1
  if [ -n "${SBOM_DIR:-}" ]; then
    run --format cyclonedx --output sbom.json --input image.tar
    mkdir -p "$SBOM_DIR"
    cp "$work/sbom.json" "$SBOM_DIR/sbom-$name.cdx.json"
  fi
  rm "$work/image.tar"
done
[ "$bad" = 0 ] || { echo "a vulnerability needs attention" >&2; exit 1; }
echo "no unhandled high or critical vulnerability with a fix"
