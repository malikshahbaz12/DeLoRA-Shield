/**
 * How to run the contracts on this computer and point the console at them: three commands that
 * work as they are copied, from the repository's folder (docs/ui/CHAIN_VIEW.md).
 */
import { CopyCommand } from "../shared/CopyCommand";
import { LOCAL_RPC } from "./useChainReads";

const DEPLOYED = "delora-contracts/deployments/31337.json";

const STEPS = [
  { text: "Start a local chain and leave it running.", command: "anvil" },
  {
    text: "In a second terminal, deploy the contracts to it.",
    command: `(cd delora-contracts && forge script script/DeployLocal.s.sol --rpc-url ${LOCAL_RPC} --broadcast)`,
  },
  {
    text: "Stop the API if it is running, and start it with the addresses of that deployment.",
    command: `DELORA_API_CHAIN_RPC_URL=${LOCAL_RPC} DELORA_API_CHAIN_ID=31337 DELORA_API_CHAIN_CONTRACTS="$(jq -c .contracts ${DEPLOYED})" make api`,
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
