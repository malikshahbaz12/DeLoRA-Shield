# legacy/ (pre-plan code, reference only)

Everything here predates the 40% implementation plan (Dec 2026) and was moved aside
unchanged so the new layout could use the canonical paths. It is **not maintained, not
tested by CI, and not part of any result**. Several documents here state results that were
never measured (for example "0.00% false positive rate"); per ADR-008 they must not be quoted.

| Path | Was |
|---|---|
| `delora-client-v0/`, `delora-engine-v0/` (incl. the `math/` package, audit A1), `delora_engine_v0/` | earlier Python packages |
| `edge-worker/`, `offchain-engine/` | first prototype |
| `contracts/` | first Solidity prototype (the newer one is `../delora-contracts/`) |
| `frontend/` | first dashboard |
| `delora-dashboard-v0/` | second prototype dashboard, moved aside at I-16 (Dec 2026); the new one is `../delora-dashboard/` |
| `tests-v0/`, `scripts-v0/` | old tests and scripts |
| `docs-v0/`, `notes/`, `README_v0.md` | old documents and session notes |
| `data-v0/` | generated adapters and logs (gitignored) |

To restore a file, `git mv legacy/<path> <path>` (tracked) or `mv` (untracked).
