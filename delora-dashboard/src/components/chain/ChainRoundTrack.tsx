/**
 * The life of a round on the chain: the four phases of RoundCoordinator.sol in order, with what
 * happens in each (docs/architecture/CONTRACTS.md). Drawn like the round's own phase track; the
 * marks are dashed because nothing is deployed yet. It explains, it does not report: no numbers.
 */
const PHASES = [
  {
    name: "COMMIT",
    text: "A client with enough stake commits the hash of its update. Its stake is locked.",
  },
  { name: "REVEAL", text: "The client reveals the update that the hash belongs to." },
  {
    name: "VERIFYING",
    text: "Blocked clients are reported to the contract. Each of them may appeal.",
  },
  {
    name: "FINALIZED",
    text: "The round is closed. Half of a slashed stake is burned, half goes to the honest clients.",
  },
] as const;

export function ChainRoundTrack() {
  return (
    <ol
      aria-label="Phases of a round on the chain"
      className="grid grid-cols-1 gap-y-5 sm:grid-cols-2 lg:grid-cols-4"
    >
      {PHASES.map((p, i) => (
        <li key={p.name} className="relative pr-6">
          {i < PHASES.length - 1 && (
            <span
              aria-hidden
              className="absolute top-2 right-0 left-4 hidden border-t border-dashed border-border-strong lg:block"
            />
          )}
          <svg width="16" height="16" aria-hidden className="relative block bg-surface">
            <circle
              cx={8}
              cy={8}
              r={5}
              strokeWidth={1.5}
              strokeDasharray="2.4 2"
              className="fill-surface stroke-ink-subtle"
            />
          </svg>
          <span className="mt-1.5 block font-mono text-sm font-medium">{p.name}</span>
          <span className="mt-0.5 block text-sm text-ink-muted">{p.text}</span>
        </li>
      ))}
    </ol>
  );
}
