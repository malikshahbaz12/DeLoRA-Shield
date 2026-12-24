/** The words for the attacks and for the ways of merging that the runs use. */
const ATTACKS: Record<string, string> = {
  none: "No attack",
  backdoor: "Backdoor",
  noise: "Random noise",
  sign_flip: "Sign flip",
  adaptive_sybil: "Adaptive Sybil backdoor",
  sybil_ring: "Sybil ring",
};

const METHODS: Record<string, string> = {
  fedavg: "FedAvg",
  median: "Coordinate median",
  trimmed_mean: "Trimmed mean",
};

/** The attack in words, or its name as it is written when it is not known here. */
export function attackLabel(name: string): string {
  return ATTACKS[name] ?? name;
}

export function isMethod(name: string): boolean {
  return Object.hasOwn(METHODS, name);
}

export function methodLabel(name: string): string {
  return METHODS[name] ?? name;
}
