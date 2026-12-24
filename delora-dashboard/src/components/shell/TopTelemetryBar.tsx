/**
 * The 48 px top bar. The mark stands over the navigation and the rest over the page, so the run
 * control begins where the page title begins and the last field ends where the page ends. After the
 * run control: how the run was made (a simulated run shows the neutral Simulated tag, an imported
 * one the Replay tag), the active policy, the chain, the API and the worker, whether the page is
 * live, and the account. With less room, measured on the bar itself, the chain leaves first, then
 * the policy, the mode and the words of the services; the tags, a service that is not ready and
 * the live state stay. The status panel (StatusPanel.tsx) always lists everything.
 *
 * Below 1024 px the navigation opens from the bar and the mark stands without the name; below
 * 768 px the run control has a row of its own and the bar scrolls away with the page.
 */
import { Menu } from "lucide-react";
import { Link } from "react-router";

import { useCan } from "../../api/account";
import { useChainStatus, useRounds, useSystem } from "../../api/queries";
import { runModeOf } from "../../app/useRunSelection";
import { useShellRun } from "../../app/useShellRun";
import { Mark, Wordmark } from "../../design/brand/Mark";
import { IconButton } from "../../design/primitives/IconButton";
import { cn } from "../../lib/cn";
import { ReplayTag } from "../shared/ReplayTag";
import { SimulatedTag } from "../shared/SimulatedTag";
import { AccountMenu } from "./AccountMenu";
import { barField } from "./barField";
import { chainText } from "./chainText";
import { ExperimentRoundPicker } from "./ExperimentRoundPicker";
import { LiveIndicator } from "./LiveIndicator";
import { ServiceStatus } from "./ServiceStatus";
import { StatusPanel } from "./StatusPanel";

const barLink = cn(barField, "text-ink no-underline hover:text-accent hover:underline");

export function TopTelemetryBar({
  navCollapsed,
  onOpenNav,
}: {
  navCollapsed: boolean;
  onOpenNav: () => void;
}) {
  const system = useSystem();
  const chain = useChainStatus();
  const shell = useShellRun();
  const can = useCan();
  const { experiment, search } = shell;
  const mode = runModeOf(experiment);
  const policy = system.data?.active_policy;
  const round = useRounds(shell.recorded).data?.items.find((r) => r.round_id === shell.round);
  // The page header names the policy of the round: two numbers need a word that tells them apart.
  const otherJudged = round?.policy_version != null && round.policy_version !== policy?.version;
  const chainMode = chain.data?.mode ?? system.data?.chain.status;
  const tags = experiment?.source === "imported" || experiment?.simulated === true;

  return (
    <header className="z-30 flex items-center border-b border-border bg-surface max-md:flex-wrap md:sticky md:top-0">
      <div
        className={cn(
          "flex h-topbar shrink-0 items-center gap-1 pl-2",
          "lg:frame lg:-mb-px lg:h-[calc(var(--spacing-topbar)+1px)]",
          navCollapsed ? "lg:w-nav-collapsed lg:justify-center lg:pl-0" : "lg:w-nav lg:pl-5",
        )}
      >
        <IconButton label="Open navigation" icon={Menu} className="lg:hidden" onClick={onOpenNav} />
        <Link
          to={{ pathname: "/", search }}
          className="shrink-0 text-ink no-underline hover:text-ink"
          aria-label="DeLoRA-Shield, Overview"
        >
          {/* The name where there is room for it: over the open navigation, or on two rows. */}
          <span className={cn("max-lg:hidden max-md:block", navCollapsed && "lg:hidden")}>
            <Wordmark />
          </span>
          <Mark className={cn("hidden max-lg:block max-md:hidden", navCollapsed && "lg:block")} />
        </Link>
      </div>
      <div className="@container min-w-0 flex-1 max-md:contents">
        <div className="mx-auto flex h-topbar max-w-page items-center gap-3 px-4 max-md:contents lg:px-6">
          <ExperimentRoundPicker className="max-md:order-1 max-md:w-full max-md:px-4 max-md:pb-3 md:w-140 md:shrink" />
          <div className="-mr-3 ml-auto flex shrink-0 items-center max-md:mr-1 max-md:h-10 max-[440px]:ml-1">
            {(tags || mode !== null) && (
              <span
                className={cn(barField, "gap-2", !tags && "max-md:hidden @max-[1000px]:hidden")}
                data-testid="run-mode"
              >
                {experiment?.source === "imported" && <ReplayTag />}
                {experiment?.simulated === true && (
                  <SimulatedTag title="Every round of this run was produced by the simulator or the Detection Lab" />
                )}
                {mode !== null && (
                  <span
                    title="How the updates of this run were made"
                    className="max-md:hidden @max-[1000px]:hidden"
                  >
                    {mode}
                  </span>
                )}
              </span>
            )}
            {policy && can("listPolicies") && (
              <Link
                to={{ pathname: "/policy", search }}
                className={cn(barLink, "max-md:hidden @max-[1120px]:hidden")}
                title={`Active policy ${policy.file} (rule ${policy.decision_rule})`}
              >
                {otherJudged ? "Active policy" : "Policy"} {policy.version}
              </Link>
            )}
            {chainMode !== undefined && (
              <Link
                to={{ pathname: "/chain", search }}
                className={cn(barLink, "max-md:hidden @max-[1200px]:hidden")}
                title={`Chain: ${chainText(chainMode).long}`}
              >
                {chainText(chainMode).short}
              </Link>
            )}
            <span className="flex h-6 items-center px-1.5">
              <ServiceStatus />
              <StatusPanel shell={shell} />
            </span>
            <LiveIndicator />
            <AccountMenu />
          </div>
        </div>
      </div>
    </header>
  );
}
