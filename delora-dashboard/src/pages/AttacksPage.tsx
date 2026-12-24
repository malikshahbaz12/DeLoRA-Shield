/**
 * Attack monitor (P5-10): "What was attempted, and did the firewall see it?" for a whole run.
 * Everything comes from GET /runs/{run_id}/attacks. The ground truth exists only for simulated runs
 * and is an overlay that can be hidden (?truth=hidden): the firewall never sees it (ADR-006).
 * Without it the page answers with what the firewall saw. A run that no firewall judged still
 * shows what the attack did to the model.
 */
import { ShieldAlert } from "lucide-react";
import { useCallback, useMemo } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { useRound, useRunAttacks } from "../api/queries";
import { prov } from "../app/provenance";
import { useRunSelection } from "../app/useRunSelection";
import { matrixRows, type AttackRound, type RunAttacks } from "../components/attacks/attackModel";
import { AttackMatrix } from "../components/attacks/AttackMatrix";
import {
  AttackConfigList,
  SlashedStake,
  SuspectedVersusActual,
} from "../components/attacks/AttackPanels";
import { AttackReadings, wasJudged } from "../components/attacks/AttackReadings";
import { RoundNotice } from "../components/round/RoundNotice";
import { RoundStrip } from "../components/round/RoundStrip";
import { RoundFacts } from "../components/round/RoundFacts";
import { NoRunsYet } from "../components/round/NoRunsYet";
import { RunBanners } from "../components/round/RunBanners";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { PageHeader } from "../components/shell/PageHeader";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { cn } from "../lib/cn";
import { formatCount, formatOf, formatRate } from "../lib/format";

const NOT_JUDGED = "No firewall judged this run, so it has no verdicts to show.";
const NOBODY_ATTACKS =
  "No client attacks in this run, says the simulator. The firewall never sees this.";
const TRUTH_NOTE = {
  simulator_labels: "The simulator made these clients attack. The firewall never sees this.",
  studio_roles: "You assigned these roles in the Studio. The firewall never sees them.",
} as const;

/** The panels under the display: what is suspected, the settings, and the stake on the chain. */
function columns(stake: boolean, truth: boolean) {
  return {
    suspected:
      !truth && !stake
        ? "xl:col-span-12"
        : stake
          ? truth
            ? "xl:col-span-5"
            : "xl:col-span-8"
          : "xl:col-span-8",
    settings: stake ? "xl:col-span-3" : "xl:col-span-4",
    stake: "xl:col-span-4",
  };
}

/** What the shown round's display says first. */
export function attackAnswer(round: AttackRound, showTruth: boolean): string {
  const all = round.clients.length;
  if (all === 0) return "No firewall judged this round";
  const ring = round.clients.some((c) => c.actual !== null && c.actual !== "honest");
  if (showTruth && ring && !round.clients.some((c) => c.attacking === true))
    return "No attacker is active in this round yet";
  if (showTruth && round.recall !== null) {
    if (round.recall >= 1) return "Every attacker was stopped in this round";
    if (round.recall <= 0) return "No attacker was stopped in this round";
    return round.recall_count === null
      ? `${formatRate(round.recall)} of the attackers were stopped in this round`
      : `${formatOf(round.recall_count, "attacker")} were stopped in this round`;
  }
  const stopped = round.clients.filter((c) => c.verdict !== "ALLOW").length;
  return stopped === 0
    ? "Every update passed the firewall in this round"
    : `${formatCount(stopped)} of ${formatCount(all)} updates stopped in this round`;
}

function Monitor({
  data,
  exp,
  round,
  clients,
  onSelectRound,
}: {
  data: RunAttacks;
  exp: string;
  round: string | null;
  /** Clients of the round as the run's list of rounds has them, also without a verdict. */
  clients: number | null;
  onSelectRound: (id: string) => void;
}) {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const hasTruth = data.truth !== "none";
  const showTruth = hasTruth && params.get("truth") !== "hidden";
  const source = prov.attacks(exp);
  const rows = useMemo(() => matrixRows(data.rounds, showTruth), [data.rounds, showTruth]);
  const shown = data.rounds.find((r) => r.round_id === round) ?? data.rounds.at(-1);
  // Not compared with a threshold: the round's own record says why.
  const unjudged =
    shown !== undefined &&
    shown.clients.length > 0 &&
    (shown.score_key === null || shown.threshold === null);
  const record = useRound(exp, unjudged ? shown.round_id : null).data;
  const clientHref = useCallback(
    (roundId: string, clientId: string) =>
      `/clients?${new URLSearchParams({ exp, round: roundId, client: clientId }).toString()}`,
    [exp],
  );
  if (shown === undefined) return <EmptyState message="This run has no rounds yet." />;

  const judged = wasJudged(data);
  const measured = data.rounds.some((r) => r.asr !== null || r.cta !== null);
  const at = columns(data.stake != null, showTruth);
  const onTheChain = `/chain?${new URLSearchParams({ exp, round: shown.round_id }).toString()}`;

  return (
    <>
      {unjudged && <RoundNotice result={record?.result} />}
      <Display
        title={attackAnswer(shown, showTruth)}
        lede={
          judged
            ? "Select a round to see it on every page; open a verdict to see that client."
            : measured
              ? NOT_JUDGED
              : undefined
        }
        actions={
          hasTruth ? (
            <Switch
              label="Simulation ground truth"
              checked={showTruth}
              onCheckedChange={(on) => {
                setParams(
                  (prev) => {
                    const next = new URLSearchParams(prev);
                    if (on) next.delete("truth");
                    else next.set("truth", "hidden");
                    return next;
                  },
                  { replace: true },
                );
              }}
            />
          ) : undefined
        }
      >
        <div className="mt-4 border-y border-border">
          <AttackReadings
            data={data}
            shown={shown}
            clients={shown.clients.length > 0 ? shown.clients.length : clients}
            showTruth={showTruth}
            source={source}
            onSelectRound={onSelectRound}
            onOpenChain={() => void navigate(onTheChain)}
          />
        </div>
        {judged || measured ? (
          <AttackMatrix
            rounds={data.rounds}
            rows={rows}
            selectedRound={shown.round_id}
            showTruth={showTruth}
            onSelectRound={onSelectRound}
            clientHref={clientHref}
            source={source}
            measured={prov.measured(exp)}
          />
        ) : (
          <div className="px-4">
            <EmptyState icon={ShieldAlert} message={NOT_JUDGED} />
          </div>
        )}
        <div className="space-y-1 border-t border-border px-6 py-3 text-xs text-ink-muted">
          {data.truth === "none" ? (
            <p>This run has no ground truth, so nothing here says who really attacked.</p>
          ) : (
            showTruth && (
              <>
                <p>
                  {data.truth === "simulator_labels" && data.attacks.length === 0
                    ? NOBODY_ATTACKS
                    : TRUTH_NOTE[data.truth]}
                </p>
                {judged && data.definition !== null && <p>{data.definition}</p>}
              </>
            )
          )}
          <SourceLine source={judged ? source : prov.measured(exp)} />
        </div>
      </Display>
      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-12">
        <>
          <Panel
            title="Suspected attack"
            description={
              <>
                Flagged clients of <span className="font-mono">{shown.round_id}</span>. An inference
                from the update, not proof.
              </>
            }
            className={cn("min-w-0", at.suspected)}
          >
            <SuspectedVersusActual round={shown} showTruth={showTruth} />
          </Panel>
          {showTruth && (
            <Panel title="Attack settings" className={cn("min-w-0", at.settings)}>
              <AttackConfigList data={data} />
            </Panel>
          )}
          {data.stake != null && (
            <Panel title="Stake" className={cn("min-w-0", at.stake)}>
              <SlashedStake data={data} stake={data.stake} showTruth={showTruth}>
                <Link to={onTheChain}>See it on the chain</Link>
              </SlashedStake>
            </Panel>
          )}
        </>
      </div>
    </>
  );
}

const ANSWERS = "What was attempted in the selected run, and what the firewall saw.";

export default function AttacksPage() {
  const sel = useRunSelection();
  const attacks = useRunAttacks(sel.exp);
  if (sel.experiments.isSuccess && sel.experiments.data.items.length === 0) {
    return (
      <>
        <PageHeader title="Attack monitor" scope="round" description={ANSWERS} />
        <Panel>
          <NoRunsYet />
        </Panel>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Attack monitor"
        scope="round"
        description={ANSWERS}
        actions={<RoundStrip sel={sel} />}
        facts={<RoundFacts round={sel.roundSummary} />}
      />
      <RunBanners experiment={sel.experiment} />
      <QueryState
        query={attacks}
        loadingView={
          <Panel>
            <TableSkeleton />
          </Panel>
        }
      >
        {(d) => (
          <Monitor
            data={d}
            exp={d.experiment_id}
            round={sel.round}
            clients={sel.roundSummary?.n_clients ?? null}
            onSelectRound={sel.setRound}
          />
        )}
      </QueryState>
    </>
  );
}
