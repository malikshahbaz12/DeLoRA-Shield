/**
 * Score registry: how each per-client score is labelled, formatted and explained.
 * Keys not listed here still render, under their raw name with 3 decimals.
 */
export interface ScoreField {
  key: string;
  label: string;
  unit: string;
  decimals: number;
  help: string;
  /** The same in one line, for the heading of a chart. */
  brief: string;
  /** Which direction is more suspicious. */
  direction: "higher-is-riskier" | "lower-is-riskier" | "neutral";
  /** Whether the current engine produces it (false: dossier's future key). */
  available: boolean;
}

const FIELDS: ScoreField[] = [
  {
    key: "spectral_score",
    label: "Spectral score",
    unit: "",
    decimals: 3,
    help: "Share of the client's centred update that lies in the round's leading spectral direction(s), between 0 and 1.",
    brief: "Share of the update in the round's leading spectral direction",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "spectral",
    label: "Spectral score",
    unit: "",
    decimals: 3,
    help: "Share of the client's centred update that lies in the round's leading spectral direction(s), between 0 and 1.",
    brief: "Share of the update in the round's leading spectral direction",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "peer_score",
    label: "Peer score",
    unit: "",
    decimals: 3,
    help: "Mean cosine similarity to the client's most similar peers; a Sybil ring pushes the same direction.",
    brief: "Mean similarity to the client's most similar peers",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "peer",
    label: "Peer score",
    unit: "",
    decimals: 3,
    help: "Mean cosine similarity to the client's most similar peers; a Sybil ring pushes the same direction.",
    brief: "Mean similarity to the client's most similar peers",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "projected_peer",
    label: "Projected peer score",
    unit: "",
    decimals: 3,
    help: "How close the update is to its nearest peers' updates, once the part explained by each client's label mix is removed.",
    brief: "Similarity to the nearest peers, without what ordinary label skew explains",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "class_energy",
    label: "Class energy",
    unit: "",
    decimals: 3,
    help: "Share of the update explained by the coordinator's class references, i.e. ordinary label skew (diagnostic).",
    brief: "Share of the update that ordinary label skew explains",
    direction: "neutral",
    available: true,
  },
  {
    key: "norm_z",
    label: "Update size (robust z)",
    unit: "",
    decimals: 3,
    help: "How far the update's size is from the round's median, in robust standard deviations. Compared with the policy's norm bound.",
    brief: "Distance of the update's size from the round's median",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "align_reference",
    label: "Reference alignment",
    unit: "",
    decimals: 3,
    help: "Cosine between the update and the coordinator's own reference training. Low means it points elsewhere.",
    brief: "Agreement with the coordinator's own reference training",
    direction: "lower-is-riskier",
    available: true,
  },
  {
    key: "align_cohort",
    label: "Cohort alignment",
    unit: "",
    decimals: 3,
    help: "Cosine between the update and the robust average of the round. Low means it points elsewhere.",
    brief: "Agreement with the robust average of the round",
    direction: "lower-is-riskier",
    available: true,
  },
  {
    key: "persistence",
    label: "Persistence",
    unit: "",
    decimals: 3,
    help: "Cosine of this round's label-skew-removed direction to the client's own memory of earlier rounds (Stage 2). Compared with the policy's persistence threshold.",
    brief: "Similarity to the client's own earlier rounds",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "combined",
    label: "Combined score",
    unit: "",
    decimals: 3,
    help: "Weighted sum of the spectral and peer scores; used to rank clients, never to decide verdicts.",
    brief: "Weighted sum of the spectral and peer scores",
    direction: "higher-is-riskier",
    available: true,
  },
  {
    key: "principal_projection_score",
    label: "Principal projection",
    unit: "",
    decimals: 3,
    help: "Squared projection on the leading direction (planned).",
    brief: "Squared projection on the leading direction (planned)",
    direction: "higher-is-riskier",
    available: false,
  },
  {
    key: "residual_distance",
    label: "Residual distance",
    unit: "",
    decimals: 3,
    help: "Distance from the leading direction (planned).",
    brief: "Distance from the leading direction (planned)",
    direction: "higher-is-riskier",
    available: false,
  },
  {
    key: "radial_distance",
    label: "Radial distance",
    unit: "",
    decimals: 3,
    help: "Deviation of the update's length from the median (planned).",
    brief: "Distance of the update's length from the median (planned)",
    direction: "higher-is-riskier",
    available: false,
  },
  {
    key: "max_pairwise_cosine",
    label: "Max pairwise cosine",
    unit: "",
    decimals: 3,
    help: "Highest cosine similarity to another client (planned).",
    brief: "Highest similarity to another client (planned)",
    direction: "higher-is-riskier",
    available: false,
  },
  {
    key: "self_temporal_cosine",
    label: "Self temporal cosine",
    unit: "",
    decimals: 3,
    help: "Similarity of this round's direction to the client's own history (replaced by Persistence).",
    brief: "Similarity to the client's own history (planned)",
    direction: "higher-is-riskier",
    available: false,
  },
];

const BY_KEY = new Map(FIELDS.map((f) => [f.key, f]));

/** The registry entry for a score key; unknown keys get a raw-name entry. */
export function scoreField(key: string): ScoreField {
  return (
    BY_KEY.get(key) ?? {
      key,
      label: key,
      unit: "",
      decimals: 3,
      help: "Score reported by the engine; no description registered.",
      brief: "Score reported by the engine",
      direction: "neutral",
      available: true,
    }
  );
}

/** Preferred display order; keys not listed keep their API order after these. */
export const SCORE_ORDER = ["projected_peer", "peer", "spectral", "combined", "class_energy"];

export function orderedScoreKeys(scores: Record<string, unknown>): string[] {
  const keys = Object.keys(scores);
  const known = SCORE_ORDER.filter((k) => keys.includes(k));
  return [...known, ...keys.filter((k) => !SCORE_ORDER.includes(k))];
}

/** A score's name in the middle of a sentence: "projected peer score". */
export function scoreName(key: string): string {
  return scoreField(key).label.replaceAll("_", " ").toLowerCase();
}
