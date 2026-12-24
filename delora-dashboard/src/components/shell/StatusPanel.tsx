/**
 * Everything the top bar knows, in one list: how the run on screen was made and scored, whether
 * the console's parts are ready, and in what environment the runs were made. The bar shows as much
 * of it as fits (TopTelemetryBar.tsx); this panel always shows all, with the reasons. Every value
 * comes from /experiments, /readyz, /system, /chain/status or /auth/me.
 */
import { Info } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { ROLE_LABEL, useCan, useMe } from "../../api/account";
import type { Schemas } from "../../api/client";
import { useChainStatus, useReadiness, useRounds, useSystem } from "../../api/queries";
import { runModeOf } from "../../app/useRunSelection";
import type { ShellRun } from "../../app/useShellRun";
import { IconButton } from "../../design/primitives/IconButton";
import { Popover } from "../../design/primitives/Popover";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { Fact, Facts } from "../shared/Facts";
import { ReplayTag } from "../shared/ReplayTag";
import { SimulatedTag } from "../shared/SimulatedTag";
import { chainText } from "./chainText";
import { useLiveState } from "./LiveIndicator";
import { CHECK_LABEL } from "./ServiceStatus";

/** The environment in words; the API's own code stands under it. */
const ENVIRONMENT: Record<string, string> = {
  SINGLE_HOST_SEQUENTIAL_SIMULATION: "Single-host simulation",
  MIXED: "Mixed environments",
  NO_RUNS: "No runs yet",
};
const UPDATES = {
  Trained: "Trained",
  Lab: "Trained in the Detection Lab",
  Synthetic: "Synthetic, not trained",
} as const;
const CHECK: Record<string, string> = {
  ok: "Ready",
  fail: "Not ready",
  not_required: "Not needed",
};

const plural = (n: number, one: string) => `${formatCount(n)} ${one}${n === 1 ? "" : "s"}`;

/** "717 rounds, all simulated, 1 host": what the environment's name rests on. */
function evidenceText(e: Schemas["SystemInfo"]["run_mode_evidence"]): string {
  const simulated =
    e.simulated_rounds === e.rounds_scanned
      ? "all simulated"
      : `${formatCount(e.simulated_rounds)} simulated`;
  return `${plural(e.rounds_scanned, "round")}, ${simulated}, ${plural(e.distinct_hosts, "host")}`;
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="px-4 py-3">
      <p className="text-base font-medium">{title}</p>
      <Facts className="mt-1">{children}</Facts>
    </section>
  );
}

export function StatusPanel({ shell }: { shell: ShellRun }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover
      label="Status and environment"
      align="end"
      flush
      open={open}
      onOpenChange={setOpen}
      trigger={<IconButton size="sm" icon={Info} label="Status and environment" />}
    >
      <div className="max-h-[calc(100vh-72px)] w-[min(360px,calc(100vw-16px))] divide-y divide-border overflow-y-auto">
        <StatusFacts
          shell={shell}
          onLeave={() => {
            setOpen(false);
          }}
        />
      </div>
    </Popover>
  );
}

function StatusFacts({ shell, onLeave }: { shell: ShellRun; onLeave: () => void }) {
  const system = useSystem();
  const ready = useReadiness();
  const chain = useChainStatus();
  const me = useMe();
  const live = useLiveState();
  const can = useCan();
  const round = useRounds(shell.recorded).data?.items.find((r) => r.round_id === shell.round);
  const mode = runModeOf(shell.experiment);
  const { search } = shell;
  const policy = system.data?.active_policy;
  return (
    <>
      {mode !== null && (
        <Group title="This run">
          <Fact name="Updates">
            <span className="flex flex-wrap items-center justify-end gap-2">
              {shell.experiment?.source === "imported" && <ReplayTag />}
              {shell.experiment?.simulated === true && <SimulatedTag />}
              {UPDATES[mode]}
            </span>
          </Fact>
          {round?.policy_version != null && (
            <Fact name="Scored with">
              Policy {round.policy_version}
              {round.decision_rule != null && `, rule ${round.decision_rule}`}
            </Fact>
          )}
        </Group>
      )}
      <Group title="Console">
        <Fact name="API">
          {ready.isError
            ? "Unreachable. Start it with make api."
            : `Answers${system.data ? `, version ${system.data.api_version}` : ""}`}
        </Fact>
        {!ready.isError &&
          Object.entries(ready.data?.checks ?? {}).map(([name, c]) => (
            <Fact key={name} name={CHECK_LABEL[name] ?? name}>
              <span className={cn(c.status === "fail" && "font-medium")}>
                {CHECK[c.status] ?? c.status}
              </span>
              {c.detail != null && `, ${c.detail}`}
            </Fact>
          ))}
        <Fact name="Live updates">
          {live.label}
          {live.clock !== "" && `, last answer ${live.clock}`}
        </Fact>
        {me.data && (
          <Fact name="Access">
            {me.data.auth === "none"
              ? "Local mode, this machine only"
              : me.data.user && `${me.data.user.username}, ${ROLE_LABEL[me.data.user.role]}`}
          </Fact>
        )}
      </Group>
      <Group title="Project">
        {system.data && (
          <Fact name="Environment">
            {ENVIRONMENT[system.data.run_mode] ?? system.data.run_mode}
            <span className="block text-xs text-ink-muted">
              {evidenceText(system.data.run_mode_evidence)}
            </span>
            <span className="block font-mono text-xs text-ink-muted">{system.data.run_mode}</span>
          </Fact>
        )}
        {policy && (
          <Fact name="Active policy">
            {can("listPolicies") ? (
              <Link to={{ pathname: "/policy", search }} onClick={onLeave}>
                {policy.version}
              </Link>
            ) : (
              policy.version
            )}
            <span className="block text-xs text-ink-muted">
              Rule {policy.decision_rule}, {policy.file}
            </span>
          </Fact>
        )}
        {chain.data && (
          <Fact name="Chain">
            <Link to={{ pathname: "/chain", search }} onClick={onLeave}>
              {chainText(chain.data.mode).long}
            </Link>
          </Fact>
        )}
      </Group>
    </>
  );
}
