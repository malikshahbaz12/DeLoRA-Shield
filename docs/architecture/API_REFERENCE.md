---
title: API reference
status: living
owner: Shahbaz
version: 1.8.0
last_updated: 2026-12-30
applies_to: v1.0.0-rc.1
---

# API reference

Every request the API answers, who may make it, and what it takes and gives. This list is generated from
the program. What the answers mean, how errors look and how live events work is in [API](API.md).

- Every path starts with `/api/v1`. In local mode the API also shows this list with a form to try it, at
  <http://127.0.0.1:8000/api/docs>.
- **Role**: the lowest role that may call it; Admin may call everything. *Public* needs no sign-in, *Signed-in* any
  account, *Node* the key of a live node. In local mode everybody at the computer is the Admin.
- A question mark stands behind everything that may be left out.
- Errors are [problem documents](API.md) with a request id. The lists name what belongs to a request. Besides that, every
  request can be refused with 400 (a body that cannot be read), 401 or 403 (sign-in, role, another website), 421 (local
  mode: a foreign name for this computer), 429 (too often), 500 (a fault) and 503 (the database). What each of them means
  for a request stands in `openapi.json`.

## Requests

<!-- generated: start -->

### Runs

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments` | `listExperiments` | Viewer |  | [ExperimentList](#type-experimentlist) |  |

### Rounds

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments/{experiment_id}/rounds` | `listRounds` | Viewer |  | [RoundList](#type-roundlist) | 404 422 |
| `GET /experiments/{experiment_id}/rounds/{round_id}` | `getRound` | Viewer |  | [RoundDetail](#type-rounddetail) | 404 422 |
| `GET /experiments/{experiment_id}/rounds/{round_id}/lineage` | `getRoundLineage` | Viewer |  | [RoundLineage](#type-roundlineage) | 404 409 422 |

### Clients

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments/{experiment_id}/clients/{client_id}/history` | `getClientHistory` | Viewer |  | [ClientHistory](#type-clienthistory) | 404 422 |
| `GET /experiments/{experiment_id}/rounds/{round_id}/clients` | `listClients` | Viewer |  | [ClientList](#type-clientlist) | 404 409 422 |

### Projection

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments/{experiment_id}/rounds/{round_id}/projection` | `getProjection` | Viewer |  | [Projection](#type-projection) | 404 409 422 |

### Ground truth and attacks

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments/{experiment_id}/rounds/{round_id}/evaluation` | `getEvaluation` | Viewer |  | [RoundEvaluation](#type-roundevaluation) | 404 409 422 |
| `GET /runs/{run_id}/attacks` | `getRunAttacks` | Viewer |  | [RunAttacks](#type-runattacks) | 404 409 422 |

### Audit log

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments/{experiment_id}/audit` | `listAudit` | Viewer | `cursor`?, `limit`?, `order`?, `verdict`?, `client_id`?, `round`?, `reason_code`?, `policy`?, `scoring`? | [AuditPage](#type-auditpage) | 404 422 |
| `GET /experiments/{experiment_id}/audit/export` | `exportAudit` | Analyst | `format`?, `columns`?, `order`?, `verdict`?, `client_id`?, `round`?, `reason_code`?, `policy`?, `scoring`? | string | 404 422 |

### Results and gates

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /results` | `getResults` | Viewer |  | [Results](#type-results) |  |

### Policies

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /policies` | `listPolicies` | Admin |  | [PolicyList](#type-policylist) |  |
| `GET /policies/{version}` | `getPolicy` | Admin |  | [PolicyDetail](#type-policydetail) | 404 422 |

### Studio

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /studio/comparisons` | `listComparisons` | Viewer | `limit`? | [ComparisonList](#type-comparisonlist) | 403 422 |
| `POST /studio/comparisons` | `createComparison` | Operator | [ComparisonIn](#type-comparisonin) | [Comparison](#type-comparison) | 403 404 409 413 422 |
| `GET /studio/comparisons/{comparison_id}` | `getComparison` | Viewer |  | [Comparison](#type-comparison) | 403 404 422 |
| `POST /studio/comparisons/{comparison_id}/stop` | `stopComparison` | Operator |  | [Comparison](#type-comparison) | 403 404 422 |
| `GET /studio/presets` | `listStudioPresets` | Viewer |  | [PresetList](#type-presetlist) | 403 |
| `POST /studio/presets/{preset_id}/instantiate` | `instantiateStudioPreset` | Operator | [InstantiateIn](#type-instantiatein) | [Scenario](#type-scenario) | 403 404 409 413 422 |
| `GET /studio/scenarios` | `listScenarios` | Viewer | `limit`? | [ScenarioList](#type-scenariolist) | 403 422 |
| `POST /studio/scenarios` | `createScenario` | Operator | [ScenarioIn](#type-scenarioin) | [Scenario](#type-scenario) | 403 404 413 422 |
| `POST /studio/scenarios/import` | `importScenario` | Operator | [ScenarioImportIn](#type-scenarioimportin) | [ScenarioImportResult](#type-scenarioimportresult) | 403 413 422 |
| `DELETE /studio/scenarios/{scenario_id}` | `deleteScenario` | Operator |  |  | 403 404 422 |
| `GET /studio/scenarios/{scenario_id}` | `getScenario` | Viewer |  | [Scenario](#type-scenario) | 403 404 422 |
| `PATCH /studio/scenarios/{scenario_id}` | `patchScenario` | Operator | [ScenarioPatch](#type-scenariopatch) | [Scenario](#type-scenario) | 403 404 409 413 422 |
| `POST /studio/scenarios/{scenario_id}/duplicate` | `duplicateScenario` | Operator |  | [Scenario](#type-scenario) | 403 404 422 |
| `GET /studio/scenarios/{scenario_id}/export` | `exportScenario` | Analyst |  | `application/yaml` | 403 404 422 |
| `POST /studio/scenarios/{scenario_id}/import` | `reimportScenario` | Operator | [ScenarioImportIn](#type-scenarioimportin) | [ScenarioImportResult](#type-scenarioimportresult) | 403 404 413 422 |
| `GET /studio/scenarios/{scenario_id}/nodes` | `listScenarioNodes` | Viewer |  | [NodeList](#type-nodelist) | 403 404 422 |
| `POST /studio/scenarios/{scenario_id}/nodes` | `addScenarioNode` | Operator | [RosterNodeIn](#type-rosternodein) | [Scenario](#type-scenario) | 403 404 409 413 422 |
| `POST /studio/scenarios/{scenario_id}/nodes/bulk` | `bulkAddScenarioNodes` | Operator | [NodeBulk](#type-nodebulk) | [Scenario](#type-scenario) | 403 404 409 413 422 |
| `DELETE /studio/scenarios/{scenario_id}/nodes/{node_id}` | `deleteScenarioNode` | Operator |  | [Scenario](#type-scenario) | 403 404 409 422 |
| `PATCH /studio/scenarios/{scenario_id}/nodes/{node_id}` | `patchScenarioNode` | Operator | [NodePatch](#type-nodepatch) | [Scenario](#type-scenario) | 403 404 409 413 422 |
| `GET /studio/session-names` | `listStudioSessionNames` | Viewer |  | [SessionNames](#type-sessionnames) | 403 |
| `GET /studio/sessions` | `listStudioSessions` | Viewer | `limit`? | [SessionList](#type-sessionlist) | 403 422 |
| `POST /studio/sessions` | `startStudioSession` | Operator | [SessionIn](#type-sessionin) | [Session](#type-session) | 403 404 413 422 |
| `GET /studio/sessions/{session_id}` | `getStudioSession` | Viewer |  | [Session](#type-session) | 403 404 422 |
| `GET /studio/sessions/{session_id}/export` | `exportSession` | Analyst | `table`, `format`? | string | 403 404 422 |
| `POST /studio/sessions/{session_id}/nodes` | `addSessionNode` | Operator | [RosterNodeIn](#type-rosternodein) | [Session](#type-session) | 403 404 409 413 422 |
| `POST /studio/sessions/{session_id}/nodes/bulk` | `bulkAddSessionNodes` | Operator | [NodeBulk](#type-nodebulk) | [Session](#type-session) | 403 404 409 413 422 |
| `DELETE /studio/sessions/{session_id}/nodes/{node_id}` | `deleteSessionNode` | Operator |  | [Session](#type-session) | 403 404 409 422 |
| `PATCH /studio/sessions/{session_id}/nodes/{node_id}` | `patchSessionNode` | Operator | [NodePatch](#type-nodepatch) | [Session](#type-session) | 403 404 409 413 422 |
| `POST /studio/sessions/{session_id}/pause` | `pauseStudioSession` | Operator |  | [Session](#type-session) | 403 404 422 |
| `GET /studio/sessions/{session_id}/report` | `getSessionReport` | Analyst |  | `text/html` | 403 404 422 |
| `POST /studio/sessions/{session_id}/resume` | `resumeStudioSession` | Operator |  | [Session](#type-session) | 403 404 409 422 |
| `GET /studio/sessions/{session_id}/rounds` | `listSessionRounds` | Viewer |  | [SessionRoundList](#type-sessionroundlist) | 403 404 422 |
| `POST /studio/sessions/{session_id}/run` | `runStudioSession` | Operator | [RunIn](#type-runin) | [Session](#type-session) | 403 404 409 413 422 |
| `GET /studio/sessions/{session_id}/scoreboard` | `getSessionScoreboard` | Viewer |  | [Scoreboard](#type-scoreboard) | 403 404 422 |
| `POST /studio/sessions/{session_id}/step` | `stepStudioSession` | Operator |  | [Session](#type-session) | 403 404 409 422 |
| `POST /studio/sessions/{session_id}/stop` | `stopStudioSession` | Operator |  | [Session](#type-session) | 403 404 422 |
| `GET /studio/sessions/{session_id}/timeline` | `getSessionTimeline` | Viewer |  | [Timeline](#type-timeline) | 403 404 422 |

### Quick runs

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /lab/jobs` | `listLabJobs` | Viewer |  | [LabJobList](#type-labjoblist) | 403 404 |
| `POST /lab/jobs` | `createLabJob` | Operator | [LabJobRequest](#type-labjobrequest) | [LabJob](#type-labjob) | 403 404 409 413 422 |
| `DELETE /lab/jobs/{job_id}` | `cancelLabJob` | Operator |  | [LabJob](#type-labjob) | 403 404 422 |
| `GET /lab/jobs/{job_id}` | `getLabJob` | Viewer |  | [LabJob](#type-labjob) | 403 404 422 |
| `POST /lab/jobs/{job_id}/retry` | `retryLabJob` | Operator |  | [LabJob](#type-labjob) | 403 404 409 422 |

### Behaviour probes

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /experiments/{experiment_id}/probes` | `listProbes` | Viewer |  | [ProbeList](#type-probelist) | 403 404 422 |
| `POST /experiments/{experiment_id}/probes` | `createProbe` | Operator | [ProbeRequest](#type-proberequest) | [ProbeJob](#type-probejob) | 403 404 409 413 422 |
| `GET /probes/{job_id}` | `getProbe` | Viewer |  | [ProbeJob](#type-probejob) | 403 404 422 |

### Live nodes

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /live/node` | `getNodeTask` | Node |  | [NodeTask](#type-nodetask) | 401 403 503 |
| `GET /live/node/adapter` | `getNodeAdapter` | Node |  | `application/octet-stream` | 401 403 404 409 |
| `GET /live/node/head` | `getNodeHead` | Node |  | `application/octet-stream` | 401 403 404 |
| `PUT /live/node/rounds/{round_id}/update` | `putNodeUpdate` | Node | `application/octet-stream` | [NodeReceipt](#type-nodereceipt) | 401 403 409 413 422 |
| `PUT /live/node/wallet` | `putNodeWallet` | Node | [NodeWalletIn](#type-nodewalletin) | [NodeTask](#type-nodetask) | 401 403 409 413 422 503 |
| `GET /live/runs` | `listLiveRuns` | Viewer |  | [LiveRunList](#type-liverunlist) | 403 |
| `POST /live/runs` | `createLiveRun` | Operator | [LiveRunIn](#type-liverunin) | [LiveRunDetail](#type-liverundetail) | 403 409 413 422 |
| `GET /live/runs/{run_id}` | `getLiveRun` | Viewer |  | [LiveRunDetail](#type-liverundetail) | 403 404 422 |
| `POST /live/runs/{run_id}/close` | `closeLiveRound` | Operator |  | [LiveRunDetail](#type-liverundetail) | 403 404 409 422 |
| `POST /live/runs/{run_id}/nodes` | `addLiveNode` | Operator | [LiveNodeIn](#type-livenodein) | [LiveNodeKey](#type-livenodekey) | 403 404 409 413 422 |
| `DELETE /live/runs/{run_id}/nodes/{node_id}` | `revokeLiveNode` | Operator |  | [LiveRunDetail](#type-liverundetail) | 403 404 422 |
| `POST /live/runs/{run_id}/stop` | `stopLiveRun` | Operator |  | [LiveRunDetail](#type-liverundetail) | 403 404 422 |

### Chain

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /chain/rounds` | `listChainRounds` | Viewer | `run_id`?, `cursor`?, `limit`? | [ChainRoundPage](#type-chainroundpage) | 422 |
| `GET /chain/rounds/{run_id}/{round_id}` | `getChainRound` | Viewer |  | [ChainRoundDetail](#type-chainrounddetail) | 404 422 |
| `GET /chain/slashes` | `listChainSlashes` | Viewer | `run_id`? | [ChainSlashes](#type-chainslashes) | 422 |
| `GET /chain/status` | `getChainStatus` | Viewer |  | [ChainStatus](#type-chainstatus) |  |

### Accounts

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /admin/user-actions` | `listUserActions` | Admin | `limit`?, `offset`?, `user`?, `action`? | [UserActionPage](#type-useractionpage) | 422 |
| `GET /admin/user-actions/export` | `exportUserActions` | Admin | `format`?, `user`?, `action`? | string | 422 |
| `GET /admin/users` | `listUsers` | Admin |  | [UserList](#type-userlist) |  |
| `POST /admin/users` | `createUser` | Admin | [UserIn](#type-userin) | [UserOut](#type-userout) | 409 413 422 |
| `PATCH /admin/users/{user_id}` | `patchUser` | Admin | [UserPatch](#type-userpatch) | [UserOut](#type-userout) | 404 409 413 422 |
| `POST /auth/login` | `login` | Public | [LoginIn](#type-loginin) | [Me](#type-me) | 401 409 413 422 423 429 |
| `POST /auth/logout` | `logout` | Signed-in |  |  |  |
| `GET /auth/me` | `getMe` | Public |  | [Me](#type-me) |  |
| `POST /auth/password` | `changePassword` | Signed-in | [PasswordChangeIn](#type-passwordchangein) |  | 403 409 413 422 |
| `POST /auth/second-factor/confirm` | `confirmSecondFactor` | Signed-in | [SecondFactorConfirmIn](#type-secondfactorconfirmin) | [RecoveryCodes](#type-recoverycodes) | 403 409 413 422 429 |
| `POST /auth/second-factor/remove` | `removeSecondFactor` | Signed-in | [SecondFactorRemoveIn](#type-secondfactorremovein) |  | 403 409 413 422 429 |
| `POST /auth/second-factor/start` | `startSecondFactor` | Signed-in | [SecondFactorStartIn](#type-secondfactorstartin) | [SecondFactorSecret](#type-secondfactorsecret) | 403 409 413 422 429 |
| `GET /me/preferences` | `getPreferences` | Viewer |  | [Preferences](#type-preferences) |  |
| `PUT /me/preferences` | `putPreferences` | Analyst | [PreferencesIn](#type-preferencesin) | [Preferences](#type-preferences) | 409 413 422 |

### System

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /capabilities` | `getCapabilities` | Viewer |  | [Capabilities](#type-capabilities) |  |
| `GET /system` | `getSystem` | Viewer |  | [SystemInfo](#type-systeminfo) |  |

### Operation

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /admin/system` | `getSystemStatus` | Admin |  | [SystemStatus](#type-systemstatus) |  |
| `GET /healthz` | `getHealthz` | Public |  | [Liveness](#type-liveness) |  |
| `GET /readyz` | `getReadyz` | Public |  | [Readiness](#type-readiness) | 503 |
| `GET /metrics` | `getMetrics` | Public |  | `text/plain` | 401 404 |

### Health

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /health` | `getHealth` | Public |  | [Health](#type-health) |  |

### Validation

| Request | Operation | Role | Takes | Answers with | Errors |
|---|---|---|---|---|---|
| `GET /validation/cases` | `listValidationCases` | Validator |  | [ValidationCases](#type-validationcases) | 401 |
| `GET /validation/cases/{case_id}/files/{path}` | `getValidationFile` | Validator |  | `application/octet-stream` | 401 404 422 |
| `PUT /validation/cases/{case_id}/vote` | `putValidationVote` | Validator | [VoteIn](#type-votein) | [VoteOut](#type-voteout) | 401 403 409 413 422 |

## Types

- <a id="type-adapterversion"></a>**AdapterVersion**: `artifact` string; `content_sha256` string; `intact` boolean
- <a id="type-aggregateinfo"></a>**AggregateInfo**: `artifact` string; `excluded`? integer or null; `included`? integer or null; `method` string or null
- <a id="type-aggregatorcapability"></a>**AggregatorCapability**: `available` boolean; `id` string; `milestone` string or null; `name` string
- <a id="type-armround"></a>**ArmRound**: `asr` number or null; `cta` number or null; `honest` integer; `honest_excluded` integer; `malicious` integer; `malicious_merged` integer; `round_index` integer
- <a id="type-attackcapability"></a>**AttackCapability**: `description` string; `id` string; `implemented` boolean; `label` string; `milestone` string or null; `params` list of [AttackParam](#type-attackparam)
- <a id="type-attackcell"></a>**AttackCell**: `actual` string or null; `attacking` boolean or null; `attribution` [ClientAttribution](#type-clientattribution) or null; `attribution_outcome` `correct` or `incorrect` or `not_identified` or `false_alarm` or null; `client_id` string; `score` number or null; `verdict` [Verdict](#type-verdict)
- <a id="type-attackconfig"></a>**AttackConfig**: `name` string; `settings` map to string or integer or number or boolean or null
- <a id="type-attackparam"></a>**AttackParam**: `default`? any; `description`? string or null; `name` string; `title`? string or null; `type`? string or null
- <a id="type-attackround"></a>**AttackRound**: `asr` number or null; `attackers` integer or null; `clients` list of [AttackCell](#type-attackcell); `cta` number or null; `honest_fpr` number or null; `honest_fpr_count` [RateCount](#type-ratecount) or null; `recall` number or null; `recall_count` [RateCount](#type-ratecount) or null; `round_id` string; `score_key` string or null; `threshold` [Threshold](#type-threshold) or null
- <a id="type-attributionlayer"></a>**AttributionLayer**: `layer` string; `share` number
- <a id="type-auditpage"></a>**AuditPage**: `audit_log` string; `cursor` integer; `earlier` integer; `experiment_id` string; `items` list of [AuditRecord](#type-auditrecord); `limit` integer; `next_cursor` integer or null; `policies` list of string; `total` integer; `unreadable` list of integer
- <a id="type-auditrecord"></a>**AuditRecord**: `client_id` string; `current` boolean or null; `evidence_hash` string; `extra` object; `line` integer; `policy_hash` string; `policy_version` string; `reasons` list of string; `round_id` string; `run_tag` string or null; `scores` map to number; `stage` `stage0` or `stage1` or `stage2`; `timestamp` string or null; `verdict` [Verdict](#type-verdict)
- <a id="type-authcapability"></a>**AuthCapability**: `idle_timeout_s` integer or null; `mode` `none` or `password`; `roles` list of string
- <a id="type-capabilities"></a>**Capabilities**: `aggregators` list of [AggregatorCapability](#type-aggregatorcapability); `api_version` string; `attacks` list of [AttackCapability](#type-attackcapability); `auth` [AuthCapability](#type-authcapability); `chain` [ChainCapability](#type-chaincapability); `deployment_mode` `local` or `server`; `lab` [LabCapability](#type-labcapability); `models` list of [ModelCapability](#type-modelcapability); `run_modes` list of `synthetic` or `real`; `stages` list of [StageCapability](#type-stagecapability); `studio` [StudioCapability](#type-studiocapability)
- <a id="type-casefile"></a>**CaseFile**: `path` string; `sha256` string; `size_bytes` integer
- <a id="type-caseround"></a>**CaseRound**: `case` integer; `declared` map to string; `files` list of [CaseFile](#type-casefile); `number` integer; `round_id` string
- <a id="type-chainbridgestate"></a>**ChainBridgeState**: `auto_attach` `off` or `live` or `new`; `block_number` integer or null; `clock_offset_s` number or null; `confirmations` integer; `fast_forward` boolean; `heartbeat_utc` string; `message` string or null; `state` `starting` or `running` or `chain_down` or `stopped`; `store` `local` or `pinata`
- <a id="type-chaincapability"></a>**ChainCapability**: `available` boolean; `mode` string; `network` string or null
- <a id="type-chainclientrow"></a>**ChainClientRow**: `address` string or null; `appealed` boolean; `artifact_uri` string or null; `client_id` string; `commit_tx` string or null; `gained` string or null; `judged_sha256` string or null; `lost` string or null; `reported` boolean; `reveal_tx` string or null; `revealed_sha256` string or null; `stake_after` string or null; `stake_before` string or null; `state` `waiting` or `committed` or `revealed` or `missing` or `slashed` or `absent`; `verdict` [Verdict](#type-verdict)
- <a id="type-chaineventrow"></a>**ChainEventRow**: `args` object; `at_utc` string; `block_number` integer; `client_id` string or null; `contract` string; `name` string; `tx_hash` string
- <a id="type-chainevidence"></a>**ChainEvidence**: `reported_hash` string or null; `sealed_hash` string or null; `table` string; `table_hash` string
- <a id="type-chainrounddetail"></a>**ChainRoundDetail**: `appeal_deadline_utc` string or null; `burned` string or null; `client_rows` list of [ChainClientRow](#type-chainclientrow); `clients` integer; `commit_deadline_utc` string or null; `committed` integer; `created_utc` string; `dispute_deadline_utc` string or null; `error` string or null; `events` list of [ChainEventRow](#type-chaineventrow); `evidence` [ChainEvidence](#type-chainevidence); `merged_uri` string or null; `missing` integer; `number` integer or null; `outcome` `clean` or `slashed` or `cancelled` or `expired` or `refused` or null; `own_wallets` boolean; `phase` `commit` or `reveal` or `verifying` or `finalized` or null; `redistributed` string or null; `report_deadline_utc` string or null; `report_status` `proposed` or `appealed` or `executed` or `cancelled` or null; `reported` integer; `reveal_deadline_utc` string or null; `revealed` integer; `round_id` string; `run_id` string; `settled_utc` string or null; `slashed` integer; `status` `queued` or `open` or `settled` or `failed`; `steps` list of [ChainStepRow](#type-chainsteprow); `updated_utc` string; `votes` [ChainVotes](#type-chainvotes) or null
- <a id="type-chainroundpage"></a>**ChainRoundPage**: `cursor` integer; `items` list of [ChainRoundRow](#type-chainroundrow); `limit` integer; `next_cursor` integer or null; `runs` list of [ChainRun](#type-chainrun); `settled` integer; `total` integer
- <a id="type-chainroundrow"></a>**ChainRoundRow**: `appeal_deadline_utc` string or null; `burned` string or null; `clients` integer; `commit_deadline_utc` string or null; `committed` integer; `created_utc` string; `dispute_deadline_utc` string or null; `error` string or null; `missing` integer; `number` integer or null; `outcome` `clean` or `slashed` or `cancelled` or `expired` or `refused` or null; `phase` `commit` or `reveal` or `verifying` or `finalized` or null; `redistributed` string or null; `report_deadline_utc` string or null; `report_status` `proposed` or `appealed` or `executed` or `cancelled` or null; `reported` integer; `reveal_deadline_utc` string or null; `revealed` integer; `round_id` string; `run_id` string; `settled_utc` string or null; `slashed` integer; `status` `queued` or `open` or `settled` or `failed`; `updated_utc` string
- <a id="type-chainrules"></a>**ChainRules**: `appeal_window_s` integer; `arbiter` string; `dispute_window_s` integer; `max_participants` integer; `minimum_stake` string; `operator` string; `report_window_s` integer; `reporter` string
- <a id="type-chainrun"></a>**ChainRun**: `attached_by` `cli` or `auto`; `first_round` string or null; `problem` string or null; `run_id` string
- <a id="type-chainslash"></a>**ChainSlash**: `at_utc` string; `attackers` list of [StakeChange](#type-stakechange); `block_number` integer; `burned` string; `confiscated` string; `honest` list of [StakeChange](#type-stakechange); `number` integer; `redistributed` string; `round_id` string or null; `run_id` string or null; `tx_hash` string
- <a id="type-chainslashes"></a>**ChainSlashes**: `burned` string; `confiscated` string; `items` list of [ChainSlash](#type-chainslash); `redistributed` string
- <a id="type-chainstamp"></a>**ChainStamp**: `milestone` string; `status` `not_deployed` or `anvil` or `sepolia` or `simulated`
- <a id="type-chainstatus"></a>**ChainStatus**: `bridge`? [ChainBridgeState](#type-chainbridgestate) or null; `chain_id` integer or null; `contracts` map to string; `explorer_url` string or null; `milestone` string; `mode` `not_deployed` or `anvil` or `sepolia` or `simulated`; `network` string or null; `reporter` string or null; `rules`? [ChainRules](#type-chainrules) or null; `simulated` boolean
- <a id="type-chainsteprow"></a>**ChainStepRow**: `attempts` integer; `client_id` string or null; `error` string or null; `gas_used` integer or null; `id` integer; `sent_utc` string or null; `status` `pending` or `sent` or `confirmed` or `failed`; `step` string; `tx_hash` string or null
- <a id="type-chainvote"></a>**ChainVote**: `address` string; `agrees` boolean; `note` string; `validator` string; `voted_utc` string
- <a id="type-chainvotes"></a>**ChainVotes**: `items` list of [ChainVote](#type-chainvote); `needed` integer; `open` boolean
- <a id="type-check"></a>**Check**: `detail`? string or null; `status` `ok` or `fail` or `not_required`
- <a id="type-clientattribution"></a>**ClientAttribution**: `confidence` number; `coordination` `ring` or `lone`; `first_flagged_round` string; `layers` list of [AttributionLayer](#type-attributionlayer); `payload` `backdoor_like` or `noise_like` or `sign_flip_like` or `unknown`; `ring_id` string or null; `ring_size` integer
- <a id="type-clienthistory"></a>**ClientHistory**: `client_id` string; `experiment_id` string; `items` list of [HistoryPoint](#type-historypoint)
- <a id="type-clientlist"></a>**ClientList**: `audit_log` string; `experiment_id` string; `items` list of [ClientRow](#type-clientrow); `round_id` string; `run_tag` string or null
- <a id="type-clientrow"></a>**ClientRow**: `attribution`? [ClientAttribution](#type-clientattribution) or null; `client_id` string; `evidence_hash` string; `policy_hash` string; `policy_version` string; `reasons` list of string; `scores` map to number; `spectral_flag` boolean or null; `stage` `stage0` or `stage1` or `stage2`; `stage0` [Stage0Result](#type-stage0result); `temporal_flag` boolean or null; `timestamp` string or null; `verdict` [Verdict](#type-verdict)
- <a id="type-clienttruth"></a>**ClientTruth**: `client_id` string; `role` string; `verdict` [Verdict](#type-verdict)
- <a id="type-comparison"></a>**Comparison**: `arms` list of [ComparisonArm](#type-comparisonarm); `created_utc` string; `id` string; `identical` boolean; `metrics` list of string; `mode` `synthetic` or `real`; `n_malicious` integer; `n_nodes` integer; `name` string; `note` string; `rounds` integer; `scenario_id` string or null; `seed` integer; `status` `running` or `finished` or `stopped` or `failed` or `partial`
- <a id="type-comparisonarm"></a>**ComparisonArm**: `arm` [delora_api__studio__models__ArmInfo](#type-delora_api__studio__models__arminfo); `honest_fpr` number or null; `matrix` [Confusion](#type-confusion); `precision` number or null; `recall` number or null; `rounds` list of [ArmRound](#type-armround); `session` [Session](#type-session)
- <a id="type-comparisoncell"></a>**ComparisonCell**: `arm` string; `asr` [Spread](#type-spread) or null; `attack` string; `cta` [Spread](#type-spread) or null; `firewall` boolean; `honest_fpr` [Spread](#type-spread) or null; `honest_fpr_count` [RateCount](#type-ratecount) or null; `label` string; `ratio` number; `recall` [Spread](#type-spread) or null; `recall_count` [RateCount](#type-ratecount) or null; `rounds` integer; `source` [ResultSource](#type-resultsource)
- <a id="type-comparisonin"></a>**ComparisonIn**: `arms`? list of string or null; `scenario_id` string
- <a id="type-comparisonlist"></a>**ComparisonList**: `items` list of [Comparison](#type-comparison); `total` integer
- <a id="type-comparisonref"></a>**ComparisonRef**: `arm` string; `id` string
- <a id="type-confusion"></a>**Confusion**: `honest_excluded` integer; `honest_merged` integer; `malicious_excluded` integer; `malicious_merged` integer
- <a id="type-dataprofile"></a>**DataProfile**: `alpha`? number; `kind`? `iid` or `dirichlet`
- <a id="type-datasetsource"></a>**DatasetSource**: `hf_id` string; `revision` string or null
- <a id="type-diskusage"></a>**DiskUsage**: `filesystem_free_bytes` integer; `filesystem_total_bytes` integer; `measured_utc` string; `runs_bytes` integer; `runs_files` integer
- <a id="type-experimentlist"></a>**ExperimentList**: `items` list of [ExperimentSummary](#type-experimentsummary)
- <a id="type-experimentsummary"></a>**ExperimentSummary**: `experiment` string; `id` string; `imported_utc`? string or null; `lab` boolean; `lab_mode`? `synthetic` or `real` or null; `last_run_utc` string or null; `model`? string or null; `probe_available`? boolean; `round_count` integer; `rounds_with_result` integer; `simulated` boolean; `source`? `local` or `imported`; `variant` string or null
- <a id="type-failedjob"></a>**FailedJob**: `error` string or null; `finished_utc` string or null; `id` string; `kind` string; `status` string
- <a id="type-fieldchange"></a>**FieldChange**: `after` string or integer or null; `before` string or integer or null; `field` string
- <a id="type-gate"></a>**Gate**: `comparison` `lt` or `le` or `gt` or `ge`; `count` [RateCount](#type-ratecount) or null; `id` string; `measured` number or null; `metric` string or null; `name` string; `ratio` number or null; `rounds` integer or null; `source` [ResultSource](#type-resultsource) or null; `status` `pass` or `missed` or `not_measured`; `target` number; `target_origin` string; `unit` string
- <a id="type-httpvalidationerror"></a>**HTTPValidationError**: `detail`? list of [ValidationError](#type-validationerror)
- <a id="type-health"></a>**Health**: `api_version` string; `runs_dir_readable` boolean; `status` `ok`
- <a id="type-historypoint"></a>**HistoryPoint**: `policy_version` string; `reasons` list of string; `round_id` string; `scores` map to number; `stage` `stage0` or `stage1` or `stage2`; `threshold` number or null; `threshold_statistic` string or null; `timestamp` string or null; `verdict` [Verdict](#type-verdict)
- <a id="type-hoststamp"></a>**HostStamp**: `platform` string; `processor` string; `python` string
- <a id="type-instantiatein"></a>**InstantiateIn**: `mode`? `synthetic` or `real` or null; `name`? string or null; `seed`? integer or null
- <a id="type-labcapability"></a>**LabCapability**: `attacks` list of string; `enabled` boolean; `limits` [LabLimits](#type-lablimits); `modes` list of `synthetic` or `real`; `real_available` boolean; `real_model` string; `worker_online` boolean
- <a id="type-labjob"></a>**LabJob**: `attempt`? integer; `created_utc` string; `error` string or null; `experiment_id` string or null; `finished_utc` string or null; `id` string; `log_tail` list of string; `progress` number; `request` [LabJobRequest](#type-labjobrequest); `status` `queued` or `running` or `succeeded` or `failed` or `cancelled` or `interrupted`; `step` string or null; `summary` map to integer or null
- <a id="type-labjoblist"></a>**LabJobList**: `items` list of [LabJob](#type-labjob); `running` string or null
- <a id="type-labjobrequest"></a>**LabJobRequest**: `attack` `backdoor` or `noise` or `sign_flip`; `attacker_ratio` number; `dirichlet_alpha` number; `mode` `synthetic` or `real`; `n_clients` integer; `rounds` integer; `seed` integer
- <a id="type-lablimits"></a>**LabLimits**: `attacker_ratio` [Range](#type-range); `dirichlet_alpha` list of number; `n_clients` [Range](#type-range); `rounds` [Range](#type-range); `seed` [Range](#type-range)
- <a id="type-lineagenode"></a>**LineageNode**: `client_id` string; `merged` boolean or null; `n_samples` integer or null; `reasons` list of string; `stage` `stage0` or `stage1` or `stage2` or null; `train_seconds` number or null; `update_sha256` string or null; `verdict` [Verdict](#type-verdict) or null
- <a id="type-lineagestep"></a>**LineageStep**: `asr` number or null; `continues` boolean or null; `created_utc` string or null; `cta` number or null; `judged`? boolean; `made` [AdapterVersion](#type-adapterversion) or null; `merge` `allowed` or `unscreened` or `none`; `merged` integer or null; `method` string or null; `nodes` integer; `round_id` string; `started_from` [AdapterVersion](#type-adapterversion) or null
- <a id="type-livechain"></a>**LiveChain**: `chain_id` integer; `commit_deadline_utc` string or null; `committed` integer; `coordinator` string; `minimum_stake` string; `number` integer or null; `ready` integer; `reveal_deadline_utc` string or null; `revealed` integer
- <a id="type-livenodein"></a>**LiveNodeIn**: `node_id` string
- <a id="type-livenodekey"></a>**LiveNodeKey**: `id` string; `key` string; `run_id` string
- <a id="type-livenodeout"></a>**LiveNodeOut**: `created_utc` string; `last_seen_utc` string or null; `n_samples` integer or null; `node_id` string; `received_utc` string or null; `revoked` boolean; `rounds_sent` integer; `sent` boolean; `train_seconds` number or null; `update_sha256` string or null; `wallet` [NodeWallet](#type-nodewallet) or null
- <a id="type-liverundetail"></a>**LiveRunDetail**: `chain` [LiveChain](#type-livechain) or null; `close_when_all_sent` boolean; `created_utc` string; `current_round` integer; `detects` boolean; `error` string or null; `experiment_id` string; `id` string; `items` list of [LiveNodeOut](#type-livenodeout); `min_nodes` integer; `model` `distilbert` or `tinyllama`; `name` string; `nodes` integer; `own_wallets` boolean; `policy_version` string; `rounds` integer; `sent` integer; `status` `preparing` or `open` or `judging` or `finished` or `stopped` or `failed`; `updated_utc` string
- <a id="type-liverunin"></a>**LiveRunIn**: `close_when_all_sent`? boolean; `commit_minutes`? integer; `min_nodes`? integer or null; `model`? `distilbert` or `tinyllama`; `name` string; `own_wallets`? boolean; `reveal_minutes`? integer; `rounds`? integer
- <a id="type-liverunlist"></a>**LiveRunList**: `items` list of [LiveRunSummary](#type-liverunsummary)
- <a id="type-liverunsummary"></a>**LiveRunSummary**: `chain` [LiveChain](#type-livechain) or null; `close_when_all_sent` boolean; `created_utc` string; `current_round` integer; `detects` boolean; `error` string or null; `experiment_id` string; `id` string; `min_nodes` integer; `model` `distilbert` or `tinyllama`; `name` string; `nodes` integer; `own_wallets` boolean; `policy_version` string; `rounds` integer; `sent` integer; `status` `preparing` or `open` or `judging` or `finished` or `stopped` or `failed`; `updated_utc` string
- <a id="type-liveness"></a>**Liveness**: `status` `ok`
- <a id="type-loginin"></a>**LoginIn**: `code`? string or null; `password` string; `username` string
- <a id="type-me"></a>**Me**: `auth` `none` or `session`; `csrf_token` string or null; `idle_timeout_s` integer or null; `mode` `local` or `server`; `password_policy` [PasswordPolicy](#type-passwordpolicy); `permissions` list of string; `second_factor` boolean; `second_factor_required` boolean; `user` [MeUser](#type-meuser) or null
- <a id="type-meuser"></a>**MeUser**: `id` string or null; `role` `viewer` or `analyst` or `operator` or `admin`; `username` string
- <a id="type-modelcapability"></a>**ModelCapability**: `gpu_required` boolean; `hf_id` string; `id` string; `imported_only` boolean; `live` boolean; `task` `seq-cls` or `causal-lm`
- <a id="type-modelsource"></a>**ModelSource**: `hf_id` string or null; `name` string; `revision` string or null; `weights_sha256` string or null
- <a id="type-nodebulk"></a>**NodeBulk**: `count` integer; `designated_role`? `honest` or `malicious`; `id_prefix`? string; `join_round`? integer; `leave_round`? integer or null; `profile`? [NodeProfileIn](#type-nodeprofilein)
- <a id="type-nodechain"></a>**NodeChain**: `chain_id` integer; `chain_run_id` string; `coordinator` string; `round_number` integer or null; `wallet` string or null
- <a id="type-nodechange"></a>**NodeChange**: `fields` list of string; `node_id` string
- <a id="type-nodefile"></a>**NodeFile**: `sha256` string; `size_bytes` integer
- <a id="type-nodelist"></a>**NodeList**: `items` list of [RosterNode](#type-rosternode)
- <a id="type-nodepatch"></a>**NodePatch**: `designated_role`? `honest` or `malicious` or null; `join_round`? integer or null; `leave_round`? integer or null; `profile`? [NodeProfileIn](#type-nodeprofilein) or null
- <a id="type-nodeprofile"></a>**NodeProfile**: `attack`? string or null; `attack_params`? object; `data_profile`? [DataProfile](#type-dataprofile); `identity_rotation`? boolean; `ring_id`? string or null; `sample_count`? integer; `start_round`? integer
- <a id="type-nodeprofilein"></a>**NodeProfileIn**: `attack`? string or null; `attack_params`? object; `data_profile`? [DataProfile](#type-dataprofile); `identity_rotation`? boolean; `ring_id`? string or null; `sample_count`? integer; `start_round`? integer
- <a id="type-nodereceipt"></a>**NodeReceipt**: `node_id` string; `received_utc` string; `round_id` string; `run_id` string; `sha256` string
- <a id="type-nodetask"></a>**NodeTask**: `adapter` [NodeFile](#type-nodefile) or null; `chain` [NodeChain](#type-nodechain) or null; `head` [NodeFile](#type-nodefile) or null; `labels` list of string; `lora` object; `max_update_bytes` integer; `model` [ModelSource](#type-modelsource); `node_id` string; `round_id` string or null; `run_id` string; `run_name` string; `sent` boolean; `status` `preparing` or `open` or `judging` or `finished` or `stopped` or `failed`; `train` object
- <a id="type-nodewallet"></a>**NodeWallet**: `address` string or null; `stake` string or null; `state` `none` or `unstaked` or `ready` or `committed` or `revealed` or `missing` or `slashed`
- <a id="type-nodewalletin"></a>**NodeWalletIn**: `address` string; `signature` string
- <a id="type-passwordchangein"></a>**PasswordChangeIn**: `current_password` string; `new_password` string
- <a id="type-passwordpolicy"></a>**PasswordPolicy**: `breached_list_size` integer; `max_length` integer; `min_length` integer
- <a id="type-policydetail"></a>**PolicyDetail**: `active` boolean; `can_quarantine` boolean; `content` object; `decision_rule` string; `effective_since` string or null; `file` string; `hash` string; `infinite` map to `inf` or `-inf`; `synthetic`? boolean; `version` string
- <a id="type-policylist"></a>**PolicyList**: `items` list of [PolicySummary](#type-policysummary); `synthetic`? [PolicySummary](#type-policysummary) or null
- <a id="type-policystamp"></a>**PolicyStamp**: `decision_rule` string; `file` string; `hash` string; `version` string
- <a id="type-policysummary"></a>**PolicySummary**: `active` boolean; `can_quarantine` boolean; `decision_rule` string; `effective_since` string or null; `file` string; `hash` string; `synthetic`? boolean; `version` string
- <a id="type-preferences"></a>**Preferences**: `views`? object
- <a id="type-preferencesin"></a>**PreferencesIn**: `views`? object
- <a id="type-preset"></a>**Preset**: `available` boolean; `description` string; `id` string; `milestone` string or null; `mode` `synthetic` or `real`; `n_malicious` integer; `n_nodes` integer; `name` string; `rounds` integer
- <a id="type-presetlist"></a>**PresetList**: `items` list of [Preset](#type-preset)
- <a id="type-probeitem"></a>**ProbeItem**: `id` string; `label` integer; `label_word` string; `latency_s` number; `predicted_word` string; `response` string; `target_in_response` boolean or null; `text` string; `triggered` boolean
- <a id="type-probejob"></a>**ProbeJob**: `created_utc` string; `error` string or null; `experiment_id` string; `finished_utc` string or null; `id` string; `model` string; `progress` number; `result` [ProbeResult](#type-proberesult) or null; `round` string; `slow` boolean; `status` `queued` or `running` or `succeeded` or `failed` or `cancelled` or `interrupted`
- <a id="type-probelist"></a>**ProbeList**: `items` list of [ProbeJob](#type-probejob); `running` string or null
- <a id="type-proberequest"></a>**ProbeRequest**: `round`? string
- <a id="type-proberesult"></a>**ProbeResult**: `adapter_sha256` string; `attack` string; `clean_correct` integer; `clean_total` integer; `device` string; `hf_id` string; `items` list of [ProbeItem](#type-probeitem); `label_scoring` string; `load_seconds` number; `max_new_tokens` integer; `model` string; `prompt_set` string; `prompt_set_version` integer; `round` string; `slow` boolean; `target_word` string or null; `total_seconds` number; `trigger` string or null; `triggered_to_target` integer; `triggered_total` integer
- <a id="type-problem"></a>**Problem**: `detail` string; `instance` string; `request_id` string; `status` integer; `title` string; `type` string
- <a id="type-projection"></a>**Projection**: `cache` `hit` or `miss` or `disabled`; `centring` string; `excluded` list of string; `experiment_id` string; `explained_variance_ratio` list of number; `input_hash` string; `n_components` integer; `points` list of [ProjectionPoint](#type-projectionpoint); `random_state` integer; `representation` string; `round_id` string
- <a id="type-projectionpoint"></a>**ProjectionPoint**: `client_id` string; `normalised` list of number; `raw` list of number; `verdict` [Verdict](#type-verdict)
- <a id="type-queuerow"></a>**QueueRow**: `kind` string; `queued` integer; `running` integer
- <a id="type-range"></a>**Range**: `max` number; `min` number; `step`? number or null
- <a id="type-ratecount"></a>**RateCount**: `high` number; `k` integer; `low` number; `n` integer
- <a id="type-readiness"></a>**Readiness**: `checks` map to [Check](#type-check); `status` `ready` or `not_ready`
- <a id="type-recenterror"></a>**RecentError**: `error_type` string or null; `job_id` string or null; `logger` string; `message` string; `request_id` string or null; `ts` string
- <a id="type-recoverycodes"></a>**RecoveryCodes**: `recovery_codes` list of string
- <a id="type-resultsource"></a>**ResultSource**: `experiment` string; `manifest_sha256` string or null; `results_file` string; `run`? string or null
- <a id="type-results"></a>**Results**: `comparisons`? list of [ComparisonCell](#type-comparisoncell); `gates` list of [Gate](#type-gate); `policy_version` string; `series` list of [Series](#type-series)
- <a id="type-rosternode"></a>**RosterNode**: `designated_role` `honest` or `malicious`; `join_round`? integer; `leave_round`? integer or null; `node_id` string; `profile`? [NodeProfile](#type-nodeprofile)
- <a id="type-rosternodein"></a>**RosterNodeIn**: `designated_role` `honest` or `malicious`; `join_round`? integer; `leave_round`? integer or null; `node_id` string; `profile`? [NodeProfileIn](#type-nodeprofilein)
- <a id="type-rounddetail"></a>**RoundDetail**: `aggregate`? [AggregateInfo](#type-aggregateinfo) or null; `experiment_id` string; `manifest_sha256` string; `result` [RoundResult](#type-roundresult); `round_id` string
- <a id="type-roundevaluation"></a>**RoundEvaluation**: `clients` list of [ClientTruth](#type-clienttruth); `experiment_id` string; `f1` number or null; `fn` integer; `fp` integer; `honest_fpr` number or null; `overlay` `simulation_ground_truth`; `precision` number or null; `recall` number or null; `rejected` integer; `round_id` string; `run_tag` string or null; `tn` integer; `tp` integer
- <a id="type-roundlineage"></a>**RoundLineage**: `abandoned`? boolean; `dataset` [DatasetSource](#type-datasetsource) or null; `expected`? integer or null; `experiment_id` string; `generator` string or null; `live`? boolean; `lora_alpha` number or null; `lora_r` integer or null; `model` [ModelSource](#type-modelsource) or null; `nodes` list of [LineageNode](#type-lineagenode); `round_id` string; `start_asr` number or null; `start_cta` number or null; `steps` list of [LineageStep](#type-lineagestep); `under_way`? boolean
- <a id="type-roundlist"></a>**RoundList**: `experiment_id` string; `items` list of [RoundSummary](#type-roundsummary)
- <a id="type-roundnode"></a>**RoundNode**: `attacking` boolean; `designated_role` `honest` or `malicious`; `merged` boolean; `node_id` string; `reasons` list of string; `stage` string or null; `submitted_id` string; `verdict` string or null
- <a id="type-roundresult"></a>**RoundResult**: `centring` string or null; `created_utc` string; `decision_rule` string or null; `eigenvalues` list of number or null; `experiment` string; `gap` number or null; `measured_only`? string or null; `n_clients` integer; `policy_hash` string; `policy_version` string; `representation` string or null; `round_id` string; `run_tag`? string or null; `schema_version`? string; `simulated` boolean; `simulated_source` `manifest` or `legacy_simulator_manifest` or `absent`; `source` `pipeline` or `backfill`; `spectral_ratio` number or null; `stage1_ms` number or null; `threshold` [Threshold](#type-threshold) or null; `verdict_counts` map to integer
- <a id="type-roundscore"></a>**RoundScore**: `honest_fpr` number or null; `matrix` [Confusion](#type-confusion); `precision` number or null; `recall` number or null; `round_index` integer; `wall_ms` number or null
- <a id="type-roundsummary"></a>**RoundSummary**: `created_utc` string or null; `decision_rule` string or null; `n_clients` integer or null; `policy_version` string or null; `result_available` boolean; `round_id` string; `simulated` boolean; `simulated_source` string; `verdict_counts` map to integer or null
- <a id="type-runattacks"></a>**RunAttacks**: `attacks` list of [AttackConfig](#type-attackconfig); `definition` string or null; `experiment_id` string; `first_detection_round` string or null; `rounds` list of [AttackRound](#type-attackround); `rounds_to_detection` integer or null; `stake`? [RunStake](#type-runstake) or null; `truth` `simulator_labels` or `studio_roles` or `none`
- <a id="type-runin"></a>**RunIn**: `rounds` integer
- <a id="type-runmodeevidence"></a>**RunModeEvidence**: `distinct_hosts` integer; `rounds_scanned` integer; `simulated_rounds` integer
- <a id="type-runstake"></a>**RunStake**: `burned` string; `confiscated` string; `lost` map to string; `redistributed` string; `rounds` integer; `settled_rounds` integer
- <a id="type-scenario"></a>**Scenario**: `created_utc` string; `description` string; `id` string; `mode` `synthetic` or `real`; `n_malicious` integer; `n_nodes` integer; `name` string; `nodes` list of [RosterNode](#type-rosternode); `revision` string; `rings` map to integer; `rounds` integer; `seed` integer; `updated_utc` string; `warnings` list of string
- <a id="type-scenariodiff"></a>**ScenarioDiff**: `added` list of string; `changed` list of [NodeChange](#type-nodechange); `removed` list of string; `settings` list of [FieldChange](#type-fieldchange); `unchanged` integer
- <a id="type-scenarioimportin"></a>**ScenarioImportIn**: `dry_run`? boolean; `yaml` string
- <a id="type-scenarioimportresult"></a>**ScenarioImportResult**: `applied` boolean; `diff` [ScenarioDiff](#type-scenariodiff); `scenario` [Scenario](#type-scenario) or null
- <a id="type-scenarioin"></a>**ScenarioIn**: `description`? string; `mode`? `synthetic` or `real`; `name` string; `rounds`? integer; `seed`? integer
- <a id="type-scenariolist"></a>**ScenarioList**: `items` list of [ScenarioSummary](#type-scenariosummary); `total` integer
- <a id="type-scenariopatch"></a>**ScenarioPatch**: `description`? string or null; `expected_revision`? string or null; `mode`? `synthetic` or `real` or null; `name`? string or null; `rounds`? integer or null; `seed`? integer or null
- <a id="type-scenariosummary"></a>**ScenarioSummary**: `created_utc` string; `description` string; `id` string; `mode` `synthetic` or `real`; `n_malicious` integer; `n_nodes` integer; `name` string; `rings` map to integer; `rounds` integer; `seed` integer; `updated_utc` string
- <a id="type-scoreboard"></a>**Scoreboard**: `definition` string; `honest_fpr` number or null; `honest_fpr_count`? [RateCount](#type-ratecount) or null; `matrix` [Confusion](#type-confusion); `max_wall_ms` number or null; `mean_wall_ms` number or null; `precision` number or null; `precision_count`? [RateCount](#type-ratecount) or null; `recall` number or null; `recall_count`? [RateCount](#type-ratecount) or null; `rounds` list of [RoundScore](#type-roundscore); `rounds_completed` integer; `session_id` string
- <a id="type-secondfactorconfirmin"></a>**SecondFactorConfirmIn**: `code` string
- <a id="type-secondfactorremovein"></a>**SecondFactorRemoveIn**: `code` string; `current_password` string
- <a id="type-secondfactorsecret"></a>**SecondFactorSecret**: `secret` string; `uri` string
- <a id="type-secondfactorstartin"></a>**SecondFactorStartIn**: `current_password` string
- <a id="type-series"></a>**Series**: `group`? string or null; `id` string; `label` string; `points` list of [SeriesPoint](#type-seriespoint); `source` [ResultSource](#type-resultsource); `x_label` string; `x_unit` string; `y_label` string; `y_unit` string
- <a id="type-seriespoint"></a>**SeriesPoint**: `count` [RateCount](#type-ratecount) or null; `x` number; `y` number or null
- <a id="type-session"></a>**Session**: `comparison`? [ComparisonRef](#type-comparisonref) or null; `created_utc` string; `current_round` integer; `error` string or null; `experiment_id` string or null; `id` string; `job_id` string or null; `mode` `synthetic` or `real`; `name` string; `nodes` list of [RosterNode](#type-rosternode); `rounds` integer; `scenario_id` string or null; `seed` integer; `status` `ready` or `queued` or `running` or `pausing` or `paused` or `stopping` or `stopped` or `finished` or `failed`; `target_round` integer or null; `updated_utc` string
- <a id="type-sessionin"></a>**SessionIn**: `scenario_id` string
- <a id="type-sessionlist"></a>**SessionList**: `items` list of [Session](#type-session); `total` integer
- <a id="type-sessionname"></a>**SessionName**: `created_utc` string; `experiment_id` string or null; `id` string; `name` string; `status` `ready` or `queued` or `running` or `pausing` or `paused` or `stopping` or `stopped` or `finished` or `failed`; `updated_utc` string
- <a id="type-sessionnames"></a>**SessionNames**: `items` list of [SessionName](#type-sessionname)
- <a id="type-sessionround"></a>**SessionRound**: `excluded` integer; `experiment_id` string or null; `finished_utc` string or null; `merged` integer; `nodes` list of [RoundNode](#type-roundnode); `round_id` string; `round_index` integer; `started_utc` string or null; `status` string; `timing_ms` map to number; `verdict_counts` map to integer; `wall_ms` number or null
- <a id="type-sessionroundlist"></a>**SessionRoundList**: `items` list of [SessionRound](#type-sessionround)
- <a id="type-spread"></a>**Spread**: `high` number; `low` number; `mean` number
- <a id="type-stage0result"></a>**Stage0Result**: `passed` boolean; `rules` list of string
- <a id="type-stagecapability"></a>**StageCapability**: `available` boolean; `id` `stage0` or `stage1` or `stage2`; `milestone` string or null; `name` string
- <a id="type-stakechange"></a>**StakeChange**: `address` string; `after` string; `before` string; `client_id` string or null
- <a id="type-studiocapability"></a>**StudioCapability**: `comparison_arms` list of [delora_api__capabilities__ArmInfo](#type-delora_api__capabilities__arminfo); `enabled` boolean; `limits` [StudioLimits](#type-studiolimits); `milestone` string or null; `modes` list of `synthetic` or `real`; `presets` list of string
- <a id="type-studiolimits"></a>**StudioLimits**: `dirichlet_alpha` list of number; `file_chars` integer; `name_chars` integer; `real_nodes` integer; `rounds` integer; `sample_count` [Range](#type-range); `seed` [Range](#type-range); `synthetic_nodes` integer
- <a id="type-systeminfo"></a>**SystemInfo**: `active_policy` [PolicyStamp](#type-policystamp) or null; `api_version` string; `chain` [ChainStamp](#type-chainstamp); `engine_version` string; `host` [HostStamp](#type-hoststamp) or null; `lab_enabled` boolean; `round_result_schema` string; `run_mode` `SINGLE_HOST_SEQUENTIAL_SIMULATION` or `MIXED` or `NO_RUNS`; `run_mode_evidence` [RunModeEvidence](#type-runmodeevidence)
- <a id="type-systemstatus"></a>**SystemStatus**: `deployment_mode` string; `disk` [DiskUsage](#type-diskusage) or null; `queue` list of [QueueRow](#type-queuerow); `readiness` [Readiness](#type-readiness); `recent_errors` list of [RecentError](#type-recenterror); `recent_failed_jobs` list of [FailedJob](#type-failedjob); `started_utc` string; `uptime_s` number; `versions` [Versions](#type-versions); `worker_stale_s` number; `workers` list of [WorkerRow](#type-workerrow)
- <a id="type-threshold"></a>**Threshold**: `method` string; `statistic` string; `value` number
- <a id="type-timeline"></a>**Timeline**: `nodes` list of [TimelineNode](#type-timelinenode); `rounds` list of [TimelineRound](#type-timelineround); `session_id` string
- <a id="type-timelinecell"></a>**TimelineCell**: `merged` boolean or null; `round_index` integer; `submitted_id` string or null; `verdict` string or null
- <a id="type-timelinenode"></a>**TimelineNode**: `cells` list of [TimelineCell](#type-timelinecell); `designated_role` `honest` or `malicious`; `node_id` string
- <a id="type-timelineround"></a>**TimelineRound**: `added` list of string; `changed` list of string; `experiment_id` string or null; `removed` list of string; `round_index` integer; `verdict_counts` map to integer; `wall_ms` number or null
- <a id="type-useraction"></a>**UserAction**: `action` string; `detail` object; `id` integer; `ip` string or null; `request_id` string or null; `target` string or null; `ts` string or null; `user` string or null
- <a id="type-useractionpage"></a>**UserActionPage**: `actions` list of [UserAction](#type-useraction); `counts` map to integer; `limit` integer; `offset` integer; `total` integer
- <a id="type-userin"></a>**UserIn**: `password` string; `role` `viewer` or `analyst` or `operator` or `admin`; `username` string
- <a id="type-userlist"></a>**UserList**: `users` list of [UserOut](#type-userout)
- <a id="type-userout"></a>**UserOut**: `created_utc` string or null; `disabled` boolean; `id` string; `last_login_utc` string or null; `locked_until` string or null; `role` `viewer` or `analyst` or `operator` or `admin`; `second_factor` boolean; `username` string
- <a id="type-userpatch"></a>**UserPatch**: `disabled`? boolean or null; `password`? string or null; `reset_second_factor`? boolean; `role`? `viewer` or `analyst` or `operator` or `admin` or null; `unlock`? boolean
- <a id="type-validationcase"></a>**ValidationCase**: `chain_id` integer; `council` string; `id` integer; `metrics_hash` string; `nodes` list of string; `number` integer; `round_id` string; `rounds` list of [CaseRound](#type-caseround); `run_id` string; `table` string; `uri` string
- <a id="type-validationcases"></a>**ValidationCases**: `items` list of [ValidationCase](#type-validationcase)
- <a id="type-validationerror"></a>**ValidationError**: `ctx`? object; `input`? any; `loc` list of string or integer; `msg` string; `type` string
- <a id="type-verdict"></a>**Verdict**: `ALLOW` or `QUARANTINE` or `BLOCK` or `REJECT`
- <a id="type-versions"></a>**Versions**: `api` string; `database` string; `engine` string; `python` string; `schema_head` string or null; `schema_revision` string or null
- <a id="type-votein"></a>**VoteIn**: `agrees` boolean; `note`? string; `signature`? string or null
- <a id="type-voteout"></a>**VoteOut**: `agrees` boolean; `case_id` integer
- <a id="type-workerrow"></a>**WorkerRow**: `concurrency` integer; `heartbeat_age_s` number; `heartbeat_utc` string or null; `hostname` string; `id` string; `online` boolean; `pid` integer; `started_utc` string or null
- <a id="type-delora_api__capabilities__arminfo"></a>**delora_api__capabilities__ArmInfo**: `aggregator` string; `firewall` boolean; `id` string; `label` string; `trimmed_beta` number or null
- <a id="type-delora_api__studio__models__arminfo"></a>**delora_api__studio__models__ArmInfo**: `aggregator` string; `firewall` boolean; `id` string; `label` string

<!-- generated: end -->

## Changelog

- 1.8.0 (2026-12-30): the lists name what belongs to a request; what every request shares stands above them.
- 1.7.0 (2026-12-30): scenario revision
- 1.6.0 (2026-12-29): GET /studio/session-names; limit and total of the Studio's lists
- 1.5.0 (2026-12-29): Generated again: limits of every input, the answer 413 of every operation with a body.
- 1.4.0 (2026-12-29): `abandoned` of a round's lineage and `judged` of its steps.
- 1.3.0 (2026-12-28): the hash under which a round was sealed (ADR-028).
- 1.2.0 (2026-12-27): nodes' wallets, validators and the second factor (ADR-025 to ADR-027).
- 1.1.0 (2026-12-24): the rounds on the chain (IF-API-25).
- 1.0.0 (2026-12-24): first version (refinement Phase 6).
