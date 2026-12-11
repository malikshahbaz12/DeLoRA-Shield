/**
 * 48 px top bar, left to right: product name, experiment/round picker, environment badge (from
 * the manifests via /system), run-mode badge, policy chip (links to /policy), chain chip, live
 * indicator, theme toggle. Every value comes from /system, /experiments or /chain/status.
 */
import { Moon, Sun } from "lucide-react";
import { Link } from "react-router";

import { useChainStatus, useSystem } from "../../api/queries";
import { runModeOf, useRunSelection, useSelectionSearch } from "../../app/useRunSelection";
import { IconButton } from "../../design/primitives/IconButton";
import { useTheme } from "../../design/theme";
import { cn } from "../../lib/cn";
import { ExperimentRoundPicker } from "./ExperimentRoundPicker";
import { LiveIndicator } from "./LiveIndicator";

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
  const [theme, toggleTheme] = useTheme();
  const mode = runModeOf(sel.experiment);
  const policy = system.data?.active_policy;
  const chainMode = chain.data?.mode ?? system.data?.chain.status;

  return (
    <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-border bg-surface px-4">
      <Link
        to={{ pathname: "/", search }}
        className="shrink-0 text-md font-semibold text-text no-underline"
      >
        DeLoRA-Shield
      </Link>
      <ExperimentRoundPicker />
      <div className="ml-auto flex items-center gap-2">
        {system.data && (
          <span
            className={cn(chip, "hidden font-mono text-muted xl:inline-flex")}
            title="Run environment, from the round manifests"
          >
            {system.data.run_mode}
          </span>
        )}
        {mode !== null && (
          <span
            className={cn(
              chip,
              mode === "Trained" ? "text-text" : "border-simulated text-simulated",
            )}
            title="Run mode of the selected experiment"
          >
            {mode}
          </span>
        )}
        {policy && (
          <Link
            to={{ pathname: "/policy", search }}
            className={cn(
              chip,
              "hidden font-mono text-text no-underline hover:bg-surface-muted lg:inline-flex",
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
              "hidden text-text no-underline hover:bg-surface-muted lg:inline-flex",
            )}
          >
            Chain: {CHAIN_LABEL[chainMode] ?? chainMode}
          </Link>
        )}
        <LiveIndicator />
        <IconButton
          label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          icon={theme === "dark" ? Sun : Moon}
          size="sm"
          onClick={toggleTheme}
        />
      </div>
    </header>
  );
}
