/**
 * Reason codes -> plain sentences. The engine writes reasons like
 * "S1:SKEW_PROJECTED_PEER peer=0.3628>0.2849"; the code is the part before the first space.
 */
const SENTENCES: Record<string, string> = {
  "S0-01:EXT_NOT_ALLOWED": "The file type is not allowed; only .safetensors adapters are accepted.",
  "S0-02:FILE_TOO_LARGE": "The file is larger than the policy's size limit.",
  "S0-03:PARSE_ERROR": "The file could not be parsed as safetensors.",
  "S0-04:METADATA_INVALID": "The adapter's metadata is missing or invalid.",
  "S0-05:ID_MISMATCH": "The client or round id in the file does not match the submission.",
  "S0-06:SPEC_MISMATCH": "The adapter was built for a different model or LoRA configuration.",
  "S0-07:TENSOR_NAMES": "The file contains tensors outside the allowed q/v attention layers.",
  "S0-08:TENSOR_SHAPE": "A tensor has the wrong shape for the declared LoRA rank.",
  "S0-09:DTYPE_NOT_ALLOWED": "A tensor uses a number type the policy does not allow.",
  "S0-10:HASH_MISMATCH": "The file's hash does not match the committed hash.",
  "S0-11:NON_FINITE": "The update contains NaN or infinite values.",
  "S0-12:CONTENT_MISMATCH": "The file's contents do not match its declared description.",
  "S1:SKEW_PROJECTED_PEER":
    "After removing ordinary label skew, this update is unusually similar to its nearest peers': the pattern of a coordinated ring.",
  "S1:CLASS_ENERGY": "Diagnostic: the share of this update explained by ordinary label skew.",
  "S1:ROUND_SPIKE":
    "The round's spectral ratio (leading eigenvalue share) is above the calibrated threshold.",
  "S1:PEER": "This update is unusually similar to its nearest peers' updates.",
  "S1:SPECTRAL": "A large share of this update lies in the round's dominant spectral direction.",
  "S1:NORM_BOUND":
    "This update is much larger than the round's typical update: the pattern of added noise or a boosted update.",
  "S1:REF_ALIGNMENT":
    "This update points away from the coordinator's own reference training more than honest clients do.",
  "S1:COHORT_ALIGNMENT":
    "This update points away from the direction most clients in the round agree on.",
  "S2:PERSISTENT":
    "Stage 1 flagged this update and its direction has persisted for several rounds (temporal memory), so it is blocked.",
  "S2:PROBATION":
    "This identity joined after the first round: its first rounds are kept out of the merge (probation).",
};

/** A few words per code, for tables. The sentence and the raw code stand in the client's details. */
const LABELS: Record<string, string> = {
  "S0-01:EXT_NOT_ALLOWED": "File type not allowed",
  "S0-02:FILE_TOO_LARGE": "File too large",
  "S0-03:PARSE_ERROR": "File not readable",
  "S0-04:METADATA_INVALID": "Metadata invalid",
  "S0-05:ID_MISMATCH": "Wrong client or round",
  "S0-06:SPEC_MISMATCH": "Other model or LoRA setup",
  "S0-07:TENSOR_NAMES": "Tensors not allowed",
  "S0-08:TENSOR_SHAPE": "Wrong tensor shape",
  "S0-09:DTYPE_NOT_ALLOWED": "Number type not allowed",
  "S0-10:HASH_MISMATCH": "Hash does not match",
  "S0-11:NON_FINITE": "NaN or infinite values",
  "S0-12:CONTENT_MISMATCH": "Contents do not match",
  "S1:SKEW_PROJECTED_PEER": "Too similar to its peers",
  "S1:CLASS_ENERGY": "Label skew (diagnostic)",
  "S1:ROUND_SPIKE": "Spike in the round",
  "S1:PEER": "Similar to its peers",
  "S1:SPECTRAL": "In the dominant direction",
  "S1:NORM_BOUND": "Unusually large update",
  "S1:REF_ALIGNMENT": "Away from the reference",
  "S1:COHORT_ALIGNMENT": "Away from the majority",
  "S2:PERSISTENT": "Same direction for rounds",
  "S2:PROBATION": "New client on probation",
};

/** Short text for a table cell; an unknown code is shown as it is. */
export function reasonLabel(reason: string): string {
  const code = reasonCode(reason);
  return LABELS[code] ?? code;
}

export function reasonCode(reason: string): string {
  return reason.split(" ", 1)[0] ?? reason;
}

/** Recorded for the reader's information; it never decides a verdict. */
export function isDiagnostic(reason: string): boolean {
  return reasonCode(reason) === "S1:CLASS_ENERGY";
}

/** The detail after the code, e.g. "peer=0.3628>0.2849" (from the engine, not invented). */
export function reasonDetail(reason: string): string {
  const space = reason.indexOf(" ");
  return space === -1 ? "" : reason.slice(space + 1);
}

/** A plain sentence for a reason; unknown codes fall back to the raw text. */
export function reasonSentence(reason: string): string {
  return SENTENCES[reasonCode(reason)] ?? reason;
}

export const KNOWN_REASON_CODES = Object.keys(SENTENCES);
