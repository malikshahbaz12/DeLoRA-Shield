/**
 * How to run the contracts and the bridge on this computer: three commands that work as they are
 * copied, from the repository's folder (docs/ops/BRIDGE_RUNBOOK.md). The bridge tells the API which
 * contracts it found, so the API needs no setting and no restart.
 */
import { CopyCommand } from "../shared/CopyCommand";

const STEPS = [
  {
    text: "Start a local chain with the contracts on it, and leave it running.",
    command: "make chain",
  },
  { text: "In a second terminal, start the bridge.", command: "make bridge" },
  {
    text: "In a third one, send rounds with attackers through it. Their updates are generated, and the last round ends in a slash.",
    command: "make rehearse",
  },
] as const;

export function LocalChainSteps() {
  return (
    <ol
      aria-label="Steps for a local chain"
      className="list-outside list-decimal space-y-3 pl-5 text-base marker:text-ink-muted"
    >
      {STEPS.map(({ text, command }) => (
        <li key={command} className="pl-1">
          <p className="mb-1">{text}</p>
          <CopyCommand command={command} />
        </li>
      ))}
    </ol>
  );
}
