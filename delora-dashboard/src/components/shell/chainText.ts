/** The chain's state in words: `short` stands alone in the top bar, `long` beside its name. */
const TEXT: Record<string, { short: string; long: string }> = {
  not_deployed: { short: "No chain", long: "Not deployed" },
  anvil: { short: "Chain: Anvil", long: "Anvil, on this machine" },
  sepolia: { short: "Chain: Arbitrum Sepolia", long: "Arbitrum Sepolia, a test network" },
  simulated: { short: "Chain: simulated", long: "Simulated" },
};

export const chainText = (mode: string) => TEXT[mode] ?? { short: `Chain: ${mode}`, long: mode };
