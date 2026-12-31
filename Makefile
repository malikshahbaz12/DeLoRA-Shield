# DeLoRA-Shield developer commands. Requires uv (see docs/process/ENVIRONMENT.md).
UV ?= uv
PY := $(UV) run --frozen python
# scripts/lab_pc/setup.sh puts the CUDA build of torch into the environment. The lock knows the CPU
# build only, so a sync would take the GPU away: on such a machine uv runs without one.
CUDA_TORCH := $(wildcard .venv/lib/python3*/site-packages/torch-*+cu*.dist-info)
ifneq ($(CUDA_TORCH),)
export UV_NO_SYNC := 1
endif
EXP := $(UV) run --frozen python -m delora_lab.runner --config
# Dashboard (Node >= 22, see delora-dashboard/.nvmrc). A local Node 24 in ~/.local/node24 is used when present.
NODE_BIN ?= $(wildcard $(HOME)/.local/node24/bin)
ifneq ($(NODE_BIN),)
export PATH := $(NODE_BIN):$(PATH)
endif
NPM := npm --prefix delora-dashboard

.PHONY: help create-admin backup setup lint format typecheck test test-slow docs-check config-ref \
	untargeted-dev calibrate-norm-alignment p2-03-heldout attribution-fit p2-05-heldout p2-08-compare p2-08-trust p2-09-product aggregation-audit p2-10-ablation p2-07-local p3-05-dev-local p2-07-rescore p3-05-stage2-fit p3-05-stage2-heldout p3-05-adaptive-collect attribution llm-run \
        partitions baseline backdoor-check simulate vulnerability e1 calibrate e2 e3 e4 sanity scaling holdout \
        experiments matrix report thesis demo api worker db-upgrade db-current openapi backfill clean \
        dev dashboard-install api-types api-types-check dashboard-lint dashboard-test dashboard-build \
        dashboard-e2e watch-load drill endurance fixtures contracts-test contracts-lint contracts-gas contracts-coverage \
        chain bridge rehearse abi \
        up up-server server-env down logs images scan-images scan-libraries scan-secrets notices notices-check

help:  ## list targets
	@grep -E '^[a-z0-9-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | sort

setup:  ## install the pinned environment (CPU torch) and pre-commit hooks
	$(if $(CUDA_TORCH),$(error this environment has the CUDA build of torch, update it with scripts/lab_pc/setup.sh COMMIT))
	$(UV) sync --frozen --all-packages
	$(UV) run --frozen pre-commit install

lint:  ## ruff lint + format check
	$(UV) run --frozen ruff check .
	$(UV) run --frozen ruff format --check .

format:  ## auto-format
	$(UV) run --frozen ruff format .
	$(UV) run --frozen ruff check --fix .

typecheck:  ## mypy --strict on every package
	$(UV) run --frozen mypy delora-common/src delora-engine/src delora-client/src delora-lab/src delora-api/src delora-worker/src delora-bridge/src

test:  ## fast CPU tests (no slow marker)
	$(UV) run --frozen pytest -q

test-slow:  ## slow tests (real models / network)
	$(UV) run --frozen pytest -q -m slow

docs-check:  ## markdown links, front matter, the generated API reference, and a manifest behind every figure and table
	$(PY) scripts/check_links.py
	$(PY) scripts/check_doc_versions.py
	$(PY) scripts/api_reference.py --check
	$(PY) -m delora_lab.thesis --check

config-ref:  ## regenerate docs/config/CONFIG_REFERENCE.md tables
	$(PY) -m delora_common.config_reference --write

# ---------------------------------------------------------------- experiments (real runs)
partitions:  ## I-06 heatmaps for alpha 0.1/0.5/1.0
	$(PY) -m delora_client.data.partition --alphas 0.1 0.5 1.0 --out docs/results/figures

baseline:  ## I-04 single-client baseline
	$(PY) -m delora_client.train --config experiments/configs/m1_baseline.yaml

backdoor-check:  ## I-07 backdoor strength
	$(PY) -m delora_lab.backdoor_check --config experiments/configs/i07_backdoor.yaml

simulate:  ## I-08 one 20-client round at 40% Sybils
	$(PY) -m delora_client.simulate --config experiments/configs/m2_round.yaml

vulnerability:  ## V-1 baseline aggregators
	$(EXP) experiments/configs/m2_vulnerability.yaml

e1:  ## E-1 null rounds
	$(EXP) experiments/configs/e1_null.yaml

calibrate:  ## E-1 threshold calibration (seeds 0-2)
	$(PY) -m delora_lab.calibrate --experiment e1_null --seeds 0 1 2

holdout:  ## pre-registered held-out evaluation of decision rule v2 (ADR-012)
	$(EXP) experiments/configs/e1_null_holdout.yaml
	$(EXP) experiments/configs/e2_holdout.yaml
	$(EXP) experiments/configs/e3_holdout.yaml

e2:  ## E-2 detection vs ratio
	$(EXP) experiments/configs/e2_detection.yaml

e3:  ## E-3 Non-IID stress
	$(EXP) experiments/configs/e3_noniid.yaml

e4:  ## E-4 representation x centring (reuses E-2 rounds)
	$(EXP) experiments/configs/e4_representation.yaml

sanity:  ## noise and sign-flip at 40%
	$(EXP) experiments/configs/sanity_untargeted.yaml

untargeted-dev:  ## P2-03/P2-04 development rounds: noise and sign-flip, 20/40/60%, seeds 0-2
	$(EXP) experiments/configs/untargeted_dev.yaml

calibrate-norm-alignment:  ## P2-03 norm bound and alignment thresholds (E-1 seeds 0-2)
	$(PY) -m delora_lab.calibrate --norm-alignment --experiment e1_null --seeds 0 1 2

p2-03-heldout:  ## pre-registered held-out evaluation of the P2-03 checks (ADR-021)
	$(EXP) experiments/configs/p2_03_null_e1.yaml
	$(EXP) experiments/configs/p2_03_null_e1h.yaml
	$(EXP) experiments/configs/p2_03_heldout.yaml

attribution-fit:  ## P2-04 fit the attribution rules on development seeds 0-2
	$(PY) -m delora_lab.attribution_fit

p2-05-heldout:  ## pre-registered held-out attribution scoring (prereg p2-05-attribution), then the matrix
	$(EXP) experiments/configs/p2_05_attr_backdoor.yaml
	$(EXP) experiments/configs/p2_05_attr_untargeted.yaml
	$(PY) -m delora_lab.attribution_eval

p2-08-compare:  ## pre-registered aggregator comparison on the held-out rounds (prereg p2-08-baselines)
	$(EXP) experiments/configs/p2_08_compare_backdoor.yaml
	$(EXP) experiments/configs/p2_08_compare_untargeted.yaml

p2-08-trust:  ## FLTrust scores and FoolsGold weights of the P2-08 rounds, from the stored updates (no training)
	$(PY) -m delora_lab.trust

p2-09-product:  ## pre-registered product-mean SVD arm, with and without the firewall (prereg p2-09-product-arm)
	$(EXP) experiments/configs/p2_09_product_backdoor.yaml
	$(EXP) experiments/configs/p2_09_product_untargeted.yaml

aggregation-audit:  ## P2-09 factor-averaging error on honest DistilBERT (E-1) and llama-tiny rounds
	$(PY) -m delora_lab.aggregation_audit

p2-10-ablation:  ## pre-registered Stage 1 score ablation (prereg p2-10-ablation)
	$(EXP) experiments/configs/p2_10_ablation_e2h.yaml
	$(PY) -m delora_lab.ablation

P2_07_PIN := 1274789add46b518311fa2d6dbfb2644f7c797cf
SEEDS ?= 10 11 12 13 14
p2-07-local:  ## P2-07 runs on this machine (GPU if present, else CPU) at the commit of the other P2-07 runs; SEEDS="10 11"
	scripts/lab_pc/run_queue.sh --detach $(P2_07_PIN) $$(for s in $(SEEDS); do for a in fw off; do for r in 0 0.2 0.4 0.6; do echo experiments/configs/p2/v3/p2_07_v3_$${a}_r$${r}-s$${s}.yaml; done; done; done)

p3-05-dev-local:  ## P3-05 Stage 2 development runs on this machine at PIN (default: this checkout's commit, which must be pushed)
	scripts/lab_pc/run_queue.sh --detach $(or $(PIN),$(shell git rev-parse HEAD)) $$(for s in 20 21 22; do for r in 0 0.2 0.4 0.6; do echo experiments/configs/p3/stage2_dev/p3_05_s2dev_r$${r}-s$${s}.yaml; done; done)

p2-07-rescore:  ## re-score the imported P2-07 firewall-arm rounds with policy 0.4.0 (detection only)
	$(PY) -m delora_lab.v3_protocol --rescore

p3-05-stage2-fit:  ## fit Stage 2 (beta, k, tau_persist) on the imported development runs; writes policies/stage2.yaml 0.9.0 (ADR-019)
	$(PY) -m delora_lab.stage2_fit --write-policy policies/stage2.yaml --version 0.9.0

p3-05-stage2-heldout:  ## score the P2-07 fw runs ONCE with the frozen Stage 2 policy (needs the frozen p3-05-stage2 prereg)
	$(PY) -m delora_lab.stage2_eval --heldout

p3-05-adaptive-collect:  ## collect the imported adaptive-attacker runs p3_05_ad_* (needs the frozen p3-05-adaptive prereg)
	$(PY) -m delora_lab.adaptive_eval --collect

attribution:  ## fit the attribution rules (dev seeds 0-2) and evaluate the already-scored held-out runs (never re-scores)
	$(PY) -m delora_lab.attribution_fit
	$(PY) -m delora_lab.attribution_eval

LLM_CONFIG ?= experiments/configs/p1/p1_tinyllama_calibration.yaml
LLM_OUT ?= runs/$(basename $(notdir $(LLM_CONFIG)))
llm-run:  ## TinyLlama federated run via the lab-PC script (GPU host; refused without CUDA): LLM_CONFIG=..., LLM_OUT=...
	scripts/lab_pc/run_experiment.sh $(LLM_CONFIG) $(LLM_OUT)

scaling:  ## E-5 Stage 1 time at 5/10/20/40/60 clients (timing only)
	$(UV) run --frozen python -m delora_lab.scaling --config experiments/configs/e5_scaling.yaml --clients 5 10 20 40 60

experiments: partitions baseline backdoor-check vulnerability e1 calibrate e2 e3 e4 sanity scaling holdout report  ## everything in RESULTS.md

matrix:  ## every attack against every aggregation method (PROFILE=reduced|full|tiny, DRY_RUN=1, PART=1/2, ONLY=cell)
	$(PY) -m delora_lab.matrix --profile $(or $(PROFILE),reduced) $(if $(DRY_RUN),--dry-run) $(if $(PART),--part $(PART)) $(if $(ONLY),--only $(ONLY))

report:  ## regenerate docs/results/RESULTS.md from runs/
	-$(PY) docs/results/posthoc_peer_z.py > /dev/null
	$(PY) -m delora_lab.report

thesis:  ## draw every figure again and compare it, write the numbered tables and the index of manifests (3 min)
	$(PY) -m delora_lab.thesis

demo:  ## 40% live demo
	bash scripts/demo_40.sh

api:  ## I-13 read API on 127.0.0.1:8000 (docs at /api/docs)
	$(PY) -m delora_api

worker:  ## I-27 job worker (runs Detection Lab jobs from the database queue; Ctrl-C stops it)
	$(PY) -m delora_worker

db-upgrade:  ## apply database migrations (DATABASE_URL, default sqlite:///data/delora.db)
	$(PY) -m delora_api db upgrade

backup:  ## I-34 delora-admin backup into backups/ (database + runs/ manifest index; RUNS_DIR itself is not copied)
	$(PY) -m delora_api.admin_cli backup --out backups

create-admin:  ## I-33 first Admin for server mode (USERNAME=name; the password is prompted, never an argument)
	$(PY) -m delora_api.admin_cli create-user --username $(or $(USERNAME),admin) --role admin

db-current:  ## show the database's migration revision and the code's head
	$(PY) -m delora_api db current

openapi:  ## regenerate delora-api/openapi.json and API_REFERENCE.md (commit them; checks fail when stale)
	$(PY) -m delora_api openapi delora-api/openapi.json
	$(PY) scripts/api_reference.py --write

dev:  ## API on :8000, the job worker and the dashboard on :5173 together (Ctrl-C stops all)
	@trap 'kill 0' INT TERM EXIT; \
	if curl -sf http://127.0.0.1:8000/api/v1/health > /dev/null; then echo "dev: reusing the API already on :8000"; \
	else $(PY) -m delora_api & fi; \
	$(PY) -m delora_worker & \
	$(NPM) run dev; wait

dashboard-install:  ## install the dashboard's locked npm dependencies
	$(NPM) ci

api-types:  ## regenerate delora-dashboard/src/api/schema.d.ts from delora-api/openapi.json
	$(NPM) run api-types

api-types-check:  ## fail when schema.d.ts is stale (CI)
	$(NPM) run api-types:check

dashboard-lint:  ## ESLint + Prettier + rendered-literal check + typecheck
	$(NPM) run lint
	$(NPM) run typecheck

dashboard-test:  ## dashboard unit tests (Vitest, recorded fixtures)
	$(NPM) test

dashboard-build:  ## production build of the dashboard into delora-dashboard/dist
	$(NPM) run build

dashboard-e2e:  ## Playwright end-to-end tests (starts the API and vite preview)
	$(NPM) run e2e

# ---------------------------------------------------------------- a chain on this computer (docs/ops/BRIDGE_RUNBOOK.md)
chain:  ## a local chain with the contracts on it, port 8545 (Ctrl-C stops it; data/chain keeps it for the next start)
	@cd delora-contracts && PATH="$(HOME)/.foundry/bin:$$PATH" DELORA_CHAIN_HOST=127.0.0.1 \
	DELORA_CHAIN_DIR="$(CURDIR)/data/chain" DELORA_CHAIN_ADDRESSES="$(CURDIR)/delora-contracts/deployments/31337.json" \
	sh ../deploy/docker/chain.sh

# Nobody waits an hour for the windows of the contracts here: the clock of the local chain is moved.
# A report stays open for 20 real seconds, so that an appeal can be tried. Your own settings win.
bridge:  ## FR-11 settle every round that finishes from now on, on the chain of `make chain` (Ctrl-C stops it)
	@DELORA_BRIDGE_FAST_FORWARD="$${DELORA_BRIDGE_FAST_FORWARD:-1}" \
	DELORA_BRIDGE_FAST_FORWARD_HOLD_S="$${DELORA_BRIDGE_FAST_FORWARD_HOLD_S:-20}" \
	DELORA_BRIDGE_AUTO_ATTACH="$${DELORA_BRIDGE_AUTO_ATTACH:-new}" $(PY) -m delora_bridge run

rehearse:  ## generated rounds with attackers, judged by the firewall and settled by the bridge, up to a slash (ROUNDS=3)
	@$(PY) -m delora_bridge rehearse --rounds $(or $(ROUNDS),3)

abi:  ## write the contracts' interfaces for the bridge (after a change of a contract; CI fails when they are old)
	cd delora-contracts && $(FORGE) build --skip test
	$(PY) scripts/export_abi.py

# ---------------------------------------------------------------- containers (INSTALL.md, ADR-024)
# WITH adds profiles: `make up WITH=chain`, `make up-server WITH="chain observability"`.
WITH ?=
COMPOSE = DELORA_BUILD_COMMIT="$(shell git rev-parse HEAD 2>/dev/null)" \
	DELORA_BUILD_DIRTY="$(if $(shell git status --porcelain --untracked-files=no 2>/dev/null),1,)" \
	DELORA_CHAIN_FILE="$(if $(filter chain,$(WITH)),/srv/delora/chain/31337.json,)" \
	docker compose -f deploy/compose.yml
# With the chain comes the bridge to it (its service depends on the database, so on the set-up).
PROFILES = $(addprefix --profile ,$(WITH)) $(if $(filter chain,$(WITH)),--profile $(1)-chain)

up:  ## FR-15 the whole product on this computer, in containers: http://localhost:8080 (WITH=chain adds contracts and bridge)
	$(COMPOSE) --profile local $(call PROFILES,local) up --build --detach --wait
	@$(COMPOSE) --profile local exec -T local-api python first_scenario.py
	@echo "DeLoRA-Shield is ready: http://localhost:$${DELORA_PORT:-8080}"

server-env:  ## write deploy/.env with new random secrets for up-server (SITE=name, TLS=internal or an e-mail address)
	deploy/new-env.sh "$(or $(SITE),localhost)" "$(or $(TLS),internal)"

up-server:  ## FR-15 the server set-up: PostgreSQL, accounts, HTTPS (WITH=observability adds Prometheus and Grafana)
	@test -f deploy/.env || { echo "run 'make server-env SITE=your.server.name' first (INSTALL.md)" >&2; exit 1; }
	$(COMPOSE) --profile server $(call PROFILES,server) up --build --detach --wait

down:  ## stop the containers of every profile (the data stays in its volumes)
	$(COMPOSE) --profile "*" down

logs:  ## follow the logs of the containers (Ctrl-C ends it)
	$(COMPOSE) --profile "*" logs --follow --tail 100

images:  ## build the container images without starting them
	$(COMPOSE) --profile "*" build local-api local-net chain

# ---------------------------------------------------------------- scans and licences (P6-04, P6-11)
scan-images:  ## known vulnerabilities in the images of `make images` (Trivy; accepted ones: .trivyignore.yaml)
	scripts/scan_images.sh

# CVE-2026-137940 (medium): Pillow crashes in ImageMath on a hostile TIFF. We open no image files; matplotlib only writes ours.
scan-libraries:  ## known vulnerabilities in the locked Python and npm libraries (pip-audit, npm audit)
	$(UV) export --frozen --no-dev --all-packages --no-emit-workspace --no-hashes --quiet | sed 's/+cpu//' > .requirements-audit.txt
	$(UV)x pip-audit@2.10.1 --requirement .requirements-audit.txt --no-deps --disable-pip --ignore-vuln CVE-2026-137940
	$(NPM) audit --audit-level=high

GITLEAKS := zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f
scan-secrets:  ## secrets in the whole git history (gitleaks; looked at and harmless: .gitleaksignore)
	@test -d .git || { echo "git keeps the history of this folder elsewhere (a worktree): run it in the main folder" >&2; exit 2; }
	docker run --rm -v "$(CURDIR):/repo:ro" $(GITLEAKS) git /repo --no-banner --redact=100 --gitleaks-ignore-path /repo/.gitleaksignore

notices:  ## write THIRD_PARTY_NOTICES.md from the lock files; fails on a licence nobody has accepted
	$(PY) scripts/third_party.py --write

notices-check:  ## fail when THIRD_PARTY_NOTICES.md is out of date (CI)
	$(PY) scripts/third_party.py --check

watch-load:  ## many pages on one run: how fast answers and new rounds arrive (PAGES=10 ROUNDS=10 EVERY=2)
	$(PY) scripts/watch_load.py --pages $(or $(PAGES),10) --rounds $(or $(ROUNDS),10) --every $(or $(EVERY),2)

drill:  ## a server of its own under load, then eight failures on purpose (20 min; ONLY=load,database READERS=10,50 OUT=file.json)
	$(PY) scripts/server_drill.py $(if $(ONLY),--only $(ONLY)) $(if $(READERS),--readers $(READERS)) $(if $(OUT),--out $(OUT))

endurance:  ## a server of its own in light use for 45 min: does its memory level off? (MINUTES=45 OUT=file.json)
	$(PY) scripts/endurance.py $(if $(MINUTES),--minutes $(MINUTES)) $(if $(OUT),--out $(OUT))

fixtures:  ## record real API responses for dashboard tests (needs `make api` running)
	$(NPM) run record-fixtures

backfill:  ## write missing round_result.json files for existing runs (never edits)
	$(PY) -m delora_engine.firewall.round_result --backfill runs/ --primary-policy policies/default.yaml

clean:  ## remove caches (keeps runs/ and the HF cache)
	rm -rf .pytest_cache .mypy_cache .ruff_cache
	find . -name __pycache__ -type d -prune -not -path './.venv/*' -exec rm -rf {} +

# ---------------------------------------------------------------- contracts (Foundry in ~/.foundry/bin)
FORGE ?= $(firstword $(wildcard $(HOME)/.foundry/bin/forge) forge)
SLITHER := uvx --python 3.11 --from slither-analyzer==0.11.6 slither

contracts-test:  ## P4 unit, fuzz and invariant tests
	cd delora-contracts && $(FORGE) build && $(FORGE) test

contracts-lint:  ## P4 forge fmt check and Slither (fails on medium or high findings)
	cd delora-contracts && $(FORGE) fmt --check && PATH="$(dir $(FORGE)):$$PATH" $(SLITHER) . --fail-medium

contracts-gas:  ## P4 gas report and gas at the participant cap
	cd delora-contracts && $(FORGE) test --no-match-contract Invariants --gas-report

contracts-coverage:  ## P4 coverage summary
	cd delora-contracts && $(FORGE) coverage --no-match-contract Invariants --report summary
