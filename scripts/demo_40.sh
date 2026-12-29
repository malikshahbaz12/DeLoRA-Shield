#!/usr/bin/env bash
# DeLoRA-Shield 40% live demo: simulate one 10-client round with 40% backdoor Sybils, add one
# malformed and one pickle file, run the firewall (decision rule v2, ADR-012), print verdicts and
# the audit trail, and draw the scree plot and client scatter.
# Budget: under 15 minutes on an i5-8250U once DistilBERT and AG News are cached.
#
#   scripts/demo_40.sh                              with policies/default.yaml
#   POLICY=policies/v1.yaml scripts/demo_40.sh      with another policy
set -euo pipefail
usage() { awk 'NR > 1 { if (!/^#/) exit; if (!/shellcheck/) { sub(/^# ?/, ""); print } }' "$0"; }
case "${1:-}" in
  "") ;;
  -h | --help) usage; exit 0 ;;
  *) echo "unknown word: $1 (try --help)" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/.."
PY="uv run --frozen python"
CFG=experiments/configs/demo_40.yaml
ROUND=runs/demo_40/round-000
POLICY=${POLICY:-policies/default.yaml}

echo "== 1/6  simulate 10 clients (40% backdoor Sybils, Dirichlet alpha 0.5)"
if [[ ! -f "$ROUND/manifest.json" ]]; then
  $PY -m delora_client.simulate --config "$CFG"
else
  echo "   (round already simulated: $ROUND)"
fi

echo "== 2/6  coordinator class references (cached after the first run; ADR-012)"
$PY -m delora_client.training.reference --config "$CFG" --round "$ROUND"

echo "== 3/6  inject a pickle file and a malformed safetensors file"
$PY - <<'PYEOF'
import pickle
from pathlib import Path
u = Path("runs/demo_40/round-000/updates")
(u / "client-98.bin").write_bytes(pickle.dumps({"weights": [0.1, 0.2]}))
(u / "client-99.safetensors").write_bytes(b"\x10\x00\x00\x00\x00\x00\x00\x00not-json-header!")
print("   wrote client-98.bin (pickle) and client-99.safetensors (malformed)")
PYEOF

echo "== 4/6  run the firewall"
rm -f runs/demo_40/audit.jsonl
$PY -m delora_engine.firewall --round "$ROUND" --policy "$POLICY"

echo "== 5/6  audit log (first 2 lines) and ground truth (read only by the evaluator)"
head -n 2 runs/demo_40/audit.jsonl | $PY -c "import json,sys; [print(json.dumps({k: json.loads(l)[k] for k in ('client_id','verdict','reasons','policy_version','evidence_hash')})) for l in sys.stdin]"
$PY - <<'PYEOF'
import json
from delora_engine.evaluation.detection import evaluate_experiment, rejected_without_label
m = evaluate_experiment("runs/demo_40")["overall"]
lab = json.load(open("runs/demo_40/_labels/round-000.json"))["labels"]
print("   attackers:", sorted(c for c, v in lab.items() if v != "honest"))
print("   precision %.2f  recall %.2f  honest FPR %.2f" % (m["precision"], m["recall"], m["honest_fpr"]))
print("   rejected before scoring: %d of the simulated clients; planted files: %s" % (m["rejected"], ", ".join(rejected_without_label("runs/demo_40")) or "none"))
PYEOF
echo "== 6/6  figures (colour = ground truth, marker = verdict)"
$PY - <<'PYEOF'
import json
from pathlib import Path
from delora_engine.evaluation import plots
rdir = Path("runs/demo_40/round-000")
fw = sorted((rdir / "firewall").iterdir(), key=lambda p: p.stat().st_mtime)[-1]
rep = json.loads((fw / "stage1_report.json").read_text())
verdicts = {v["client_id"]: v["verdict"] for v in json.loads((fw / "verdicts.json").read_text())}
lab = json.load(open("runs/demo_40/_labels/round-000.json"))["labels"]
out = Path("runs/demo_40/figures"); out.mkdir(exist_ok=True)
print("  ", plots.scree_plot(rep, out / "scree.png", "Spectrum: demo round"))
print("  ", plots.pca_scatter(rep, lab, verdicts, out / "pca.png", "Clients: demo round"))
PYEOF
rm -f runs/demo_40/round-000/updates/client-98.bin runs/demo_40/round-000/updates/client-99.safetensors
