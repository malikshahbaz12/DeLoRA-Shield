/**
 * 48 px top bar. Left: the mark and the experiment/round picker. Right: what the page is about,
 * in fields divided by hairlines: how the run was made (from the manifests via /system), the
 * active policy (links to /policy), the chain, API and worker status (I-34, /readyz), the live
 * state and the account (I-33: "Local mode", or the signed-in user). A simulated run also shows the
 * neutral Simulated tag, an imported run the Replay tag. Every value comes from /system,
 * /experiments, /chain/status, /readyz or /auth/me.
 */
import { Link } from "react-router";

import { useCan } from "../../api/account";
import { useChainStatus, useSystem } from "../../api/queries";
import { runModeOf, useRunSelection, useSelectionSearch } from "../../app/useRunSelection";
import { Wordmark } from "../../design/brand/Mark";
import { cn } from "../../lib/cn";
import { ExperimentRoundPicker } from "./ExperimentRoundPicker";
import { ReplayTag } from "../shared/ReplayTag";
import { SimulatedTag } from "../shared/SimulatedTag";
import { AccountMenu } from "./AccountMenu";
import { barField } from "./barField";
import { LiveIndicator } from "./LiveIndicator";
import { ServiceStatus } from "./ServiceStatus";

const CHAIN_LABEL: Record<string, string> = {
  not_deployed: "not deployed",
  anvil: "Anvil",
  sepolia: "Arbitrum Sepolia",
  simulated: "simulated",
};

const barLink = cn(barField, "text-ink no-underline hover:text-accent hover:underline");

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
    <header className="sticky top-0 z-30 flex h-12 items-center gap-4 border-b border-border bg-surface pr-1 pl-4">
      <Link
        to={{ pathname: "/", search }}
        className="shrink-0 text-ink no-underline hover:text-ink"
        aria-label="DeLoRA-Shield, Overview"
      >
        <Wordmark />
      </Link>
      <ExperimentRoundPicker />
      <div className="ml-auto flex items-center divide-x divide-border">
        <span className={cn(barField, "gap-2")}>
          {sel.experiment?.source === "imported" && <ReplayTag />}
          {sel.experiment?.simulated === true && (
            <SimulatedTag title="Every round of this run was produced by the simulator or the Detection Lab" />
          )}
          {mode !== null && <span title="How the updates of this run were made">{mode}</span>}
          {system.data && (
            <span
              className="hidden font-mono text-xs text-ink-muted 2xl:inline"
              title="Run environment, from the round manifests"
            >
              {system.data.run_mode}
            </span>
          )}
        </span>
        {policy && can("listPolicies") && (
          <Link
            to={{ pathname: "/policy", search }}
            className={cn(barLink, "hidden lg:inline-flex")}
            title={`Active policy ${policy.file} (rule ${policy.decision_rule})`}
          >
            Policy {policy.version}
          </Link>
        )}
        {chainMode !== undefined && (
          <Link
            to={{ pathname: "/chain", search }}
            className={cn(barLink, "hidden xl:inline-flex")}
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
