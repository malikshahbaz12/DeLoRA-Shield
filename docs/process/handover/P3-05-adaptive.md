---
title: "Hand-over P3-05-adaptive: adaptive Sybil runs on a GPU"
status: blocked
owner: Waqar
version: 1.0.1
last_updated: 2026-12-23
applies_to: PROMPT_PACK 2.0.0
---

# Hand-over P3-05-adaptive: adaptive Sybil runs on a GPU

**Do not start yet.** This step needs the fitted Stage 2 policy `policies/stage2.yaml`, so it comes
after hand-over [P3-05](P3-05.md) is returned and its fit is pushed.

## WP and why you are needed

P3-05 measures the adaptive attacker of ADR-022 (pre-registration
`docs/results/prereg/p3-05-adaptive.md`): 13 attack arms, 3 held-out seeds, 5 federated DistilBERT
rounds each, so 39 runs and 195 rounds. **They need a CUDA GPU.** At the 141 s per round that P2-07
measured on a Colab T4, that is about 7.6 h. Arms with norm matching train the attackers twice, so
the real figure is higher; pass 1 measures it.

## Pass 1: timing (one short run)

Colab: open `notebooks/colab_p3_adaptive.ipynb` in VS Code, select Kernel -> Colab -> GPU (T4),
mount Google Drive, set `PIN` to the head of `main` after the Stage 2 fit was pushed,
leave `TIMING_ONLY = True`, and Run All. Send back the two `TIMING round` lines and the GPU name.

Lab PC instead:

```
git fetch origin && git checkout main && git pull
scripts/lab_pc/setup.sh "$(git rev-parse HEAD)"
n=p3_05_ad_timing-s23
scripts/lab_pc/run_experiment.sh experiments/configs/p3/adaptive/$n.yaml runs/$n
```

The agent then fills the TO FILL lines, freezes the pre-registration and pushes that commit.

## Pass 2: the held-out runs

Colab: set `PIN` to the new commit and `TIMING_ONLY = False`, then Run All. After a disconnect, Run
All again: finished runs and rounds are skipped.

Lab PC instead (after `git pull` and `setup.sh` at the new commit):

```
for a in plain decorr-b0.25 decorr-b0.5 decorr-b1 decorr-b2 norm-b0.25 norm-b0.5 norm-b1 \
         spread2 strength0.5 sleep2 all-b0.5 all-b1; do for s in 30 31 32; do
  n=p3_05_ad_${a}-s${s}
  scripts/lab_pc/run_experiment.sh experiments/configs/p3/adaptive/$n.yaml runs/$n &&
  scripts/lab_pc/pack_bundle.sh runs/$n
done; done
cd runs && zip -qr p3_05_ad_shared_reference.zip _shared/reference && sha256sum p3_05_ad_shared_reference.zip && cd ..
```

Report every run, including one that fails or does not finish.

## Files expected back

- `p3_05_ad_<arm>-s<seed>.zip` for the 39 runs (or the arms kept at the freeze).
- `p3_05_ad_shared_reference.zip` and the sha256 line printed for it.

## Where to put them

`runs/_incoming/` in this repository on the laptop.

## What the agent does on return

1. Imports each bundle with `delora-admin import-run` (sha256 checked) and unpacks the references
   into `runs/_shared/reference/` after checking the sha256.
2. Runs `make p3-05-adaptive-collect`, then `make report`.
3. Reports A1, A2 and the outcome of every arm, including those where the attacker wins, updates
   THREAT_MODEL T2 with the measured residual risk, and marks P3-05 done.

## Changelog

- 1.0.1 (2026-12-23): the work is on `main`; the other branches are gone.
- 1.0.0 (2026-12-22): first version (P3-04 done, P3-05 preparation).
