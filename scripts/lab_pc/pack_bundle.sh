#!/bin/sh
# P1-12: zip a finished run folder for `delora-admin import-run` (P1-09).
#   scripts/lab_pc/pack_bundle.sh RUNDIR [--cpu-smoke]
#
# Writes RUNDIR.zip with bundle.json (sha256 of every file), prints the bundle path and its
# sha256, and lists the zip to verify it. Only the run folder is packed: base-model weights and
# caches live in $HF_HOME, outside it. Send the .zip and the printed sha256 back.
# shellcheck source=scripts/lab_pc/common.sh
. "$(dirname -- "$0")/common.sh"
parse_smoke "$@"
RUNDIR=${1:-}
[ -n "$RUNDIR" ] && [ "$RUNDIR" != "--cpu-smoke" ] || die "usage: pack_bundle.sh RUNDIR [--cpu-smoke]"
[ -d "$RUNDIR" ] || die "not a folder: $RUNDIR"
[ -f "$RUNDIR/manifest.json" ] || die "$RUNDIR has no manifest.json: the run has not finished"
need_venv
RUNDIR=$(CDPATH='' cd -- "$RUNDIR" && pwd)
HOST=$("$PY" - <<'PYEOF'
import json, platform
info = {"python": platform.python_version()}
try:
    import torch
    info["torch"] = torch.__version__
    if torch.cuda.is_available():
        info["gpu"] = torch.cuda.get_device_name(0)
        info["cuda"] = torch.version.cuda
except ImportError:
    pass
print(json.dumps(info))
PYEOF
)
cd "$REPO"
"$PY" -m delora_lab.bundle "$RUNDIR" --out "$RUNDIR.zip" --host-info "$HOST"
"$PY" - "$RUNDIR.zip" <<'PYEOF'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as zf:
    infos = zf.infolist()
    print(f"{len(infos)} files, {sum(i.file_size for i in infos)} bytes uncompressed")
PYEOF
say "OK: send $RUNDIR.zip and the sha256 above"
