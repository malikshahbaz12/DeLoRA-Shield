/**
 * 48 px top bar, left to right: product name, experiment/round picker, environment badge (from
 * the manifests via /system), run-mode badge, policy chip (links to /policy), chain chip, live
 * indicator, API and worker status (I-34, /readyz), account (I-33: "Local mode", or the signed-in user). A simulated run also shows the
 * neutral Simulated tag, an imported run the Replay tag. Every value comes from /system, /experiments, /chain/status or /auth/me.
 */
import { Link } from "react-router";

import { useCan } from "../../api/account";
import { useChainStatus, useSystem } from "../../api/queries";
import { runModeOf, useRunSelection, useSelectionSearch } from "../../app/useRunSelection";
import { cn } from "../../lib/cn";
import { ExperimentRoundPicker } from "./ExperimentRoundPicker";
import { ReplayTag } from "../shared/ReplayTag";
import { SimulatedTag } from "../shared/SimulatedTag";
import { AccountMenu } from "./AccountMenu";
import { LiveIndicator } from "./LiveIndicator";
import { ServiceStatus } from "./ServiceStatus";

const CHAIN_LABEL: Record<string, string> = {
  not_deployed: "not deployed",
  anvil: "Anvil",
  sepolia: "Arbitrum Sepolia",
  simulated: "simulated",
};

const chip =
  "inline-flex h-6 items-center gap-1 rounded-sm border border-border px-2 text-xs whitespace-nowrap";

export function TopTelemetryBar() {
  const system = useSystem();
  const chain = useChainStatus();
  const sel = useRunSelection();
  const search = useSelectionSearch();
  const mode = runModeOf(sel.experiment);
  const policy = system.data?.active_policy;
  const chainMode = chain.data?.mode ?? system.data?.chain.status;
  const can = useCan();

  return (
    <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-border bg-surface px-4">
      <Link
        to={{ pathname: "/", search }}
        className="shrink-0 text-md font-semibold text-ink no-underline"
      >
        DeLoRA-Shield
      </Link>
      <ExperimentRoundPicker />
      <div className="ml-auto flex items-center gap-2">
        {system.data && (
          <span
            className={cn(chip, "hidden font-mono text-ink-muted xl:inline-flex")}
            title="Run environment, from the round manifests"
          >
            {system.data.run_mode}
          </span>
        )}
        {sel.experiment?.source === "imported" && <ReplayTag />}
        {sel.experiment?.simulated === true && (
          <SimulatedTag title="Every round of this run was produced by the simulator or the Detection Lab" />
        )}
        {mode !== null && (
          <span className={cn(chip, "text-ink")} title="How the updates of this run were made">
            {mode}
          </span>
        )}
        {policy && can("listPolicies") && (
          <Link
            to={{ pathname: "/policy", search }}
            className={cn(
              chip,
              "hidden font-mono text-ink no-underline hover:bg-surface-sunken lg:inline-flex",
            )}
            title={`Active policy ${policy.file} (rule ${policy.decision_rule})`}
          >
            Policy {policy.version}
          </Link>
        )}
        {chainMode !== undefined && (
          <Link
            to={{ pathname: "/chain", search }}
            className={cn(
              chip,
              "hidden text-ink no-underline hover:bg-surface-sunken lg:inline-flex",
            )}
          >
            Chain: {CHAIN_LABEL[chainMode] ?? chainMode}
          </Link>
        )}
        <ServiceStatus />
        <LiveIndicator />
        <AccountMenu />
      </div>
    </header>
  );
}
