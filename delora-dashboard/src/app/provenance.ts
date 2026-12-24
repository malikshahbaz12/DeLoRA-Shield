/** Provenance helpers: which endpoint and artifact a number on screen came from (ADR-008). */
import type { Provenance } from "../components/shared/ProvenanceTooltip";

const V1 = "GET /api/v1";

/** What pins a number to one exact run: the policy that scored it and the round's manifest. */
type RunStamp = Pick<Provenance, "policy" | "manifest">;

export const prov = {
  system: (): Provenance => ({ endpoint: `${V1}/system`, artifact: "round manifests under runs/" }),
  round: (exp: string, round: string, run?: RunStamp): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/rounds/${round}`,
    artifact: `${round}/round_result.json`,
    ...run,
  }),
  clients: (exp: string, round: string, run?: RunStamp): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/rounds/${round}/clients`,
    artifact: "audit.jsonl",
    note: "Verdict records, checked against round_result.json",
    ...run,
  }),
  projection: (exp: string, round: string): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/rounds/${round}/projection`,
    artifact: `${round}/projection.json (PCA of the Stage 1 client matrix)`,
  }),
  lineage: (exp: string, round: string): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/rounds/${round}/lineage`,
    artifact: "round manifests, adapters and round_result.json",
    note: "Hashes are worked out from the adapter files",
  }),
  evaluation: (exp: string, round: string): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/rounds/${round}/evaluation`,
    artifact: "_labels (simulation ground truth)",
  }),
  attacks: (exp: string): Provenance => ({
    endpoint: `${V1}/runs/${exp}/attacks`,
    artifact: "audit.jsonl",
    note: "Joined with the ground truth where the run has one",
  }),
  /** Attack success and clean accuracy of the merged model, which no audit log holds. */
  measured: (exp: string): Provenance => ({
    endpoint: `${V1}/runs/${exp}/attacks`,
    artifact: "results.json",
    note: "Measured on the merged model after each round; a Studio session keeps its own evaluation",
  }),
  history: (exp: string, client: string): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/clients/${client}/history`,
    artifact: "round_result.json and audit.jsonl of every round",
  }),
  audit: (exp: string): Provenance => ({
    endpoint: `${V1}/experiments/${exp}/audit`,
    artifact: "audit.jsonl",
  }),
  results: (): Provenance => ({
    endpoint: `${V1}/results`,
    artifact: "run manifests and round results; gates.yaml for targets",
  }),
  policies: (): Provenance => ({ endpoint: `${V1}/policies`, artifact: "policies/*.yaml" }),
  policy: (version: string): Provenance => ({
    endpoint: `${V1}/policies/${version}`,
    artifact: "policies/*.yaml",
  }),
  chain: (): Provenance => ({
    endpoint: `${V1}/chain/status`,
    artifact: "the contracts that the bridge saw, or the API's settings (DELORA_API_CHAIN_*)",
  }),
  chainRounds: (): Provenance => ({
    endpoint: `${V1}/chain/rounds`,
    artifact: "events of the contracts, once the bridge has confirmed them",
  }),
  chainRound: (run: string, round: string): Provenance => ({
    endpoint: `${V1}/chain/rounds/${run}/${round}`,
    artifact: "events of the contracts, once the bridge has confirmed them",
  }),
  chainSlashes: (): Provenance => ({
    endpoint: `${V1}/chain/slashes`,
    artifact: "events of the StakingVault, once the bridge has confirmed them",
  }),
};
