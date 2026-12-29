/**
 * Attack monitor (P5-10): "What was attempted, and did the firewall see it?" for a whole run.
 * Everything comes from GET /runs/{run_id}/attacks. The ground truth exists only for simulated runs
 * and is an overlay that can be hidden (?truth=hidden): the firewall never sees it (ADR-006).
 * Without it the page answers with what the firewall saw. A run that no firewall judged still
 * shows what the attack did to the model.
 */
import { useCallback, useMemo } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { useRound, useRunAttacks } from "../api/queries";
import { prov } from "../app/provenance";
import { missingFor } from "../app/missingRun";
import { useRunSelection, type RunSelection } from "../app/useRunSelection";
import { useWhyNoVerdicts } from "../app/useWhyNoVerdicts";
import { matrixRows, type AttackRound, type RunAttacks } from "../components/attacks/attackModel";
import { AttackMatrix } from "../components/attacks/AttackMatrix";
import {
  AttackConfigList,
  SlashedStake,
  SuspectedVersusActual,
} from "../components/attacks/AttackPanels";
import { AttackReadings, wasJudged } from "../components/attacks/AttackReadings";
import { notJudged, type NoVerdicts } from "../components/model/lineageText";
import { RoundNotice } from "../components/round/RoundNotice";
import { NotJudged } from "../components/round/NoVerdicts";
import { RunPage } from "../components/round/RunPage";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { cn } from "../lib/cn";
import { formatCount, formatOf, formatRate } from "../lib/format";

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

/** What the shown round's display says first; `why`: the reason when it has no verdicts. */
export function attackAnswer(
  round: AttackRound,
  showTruth: boolean,
  why: NoVerdicts | null = null,
): string {
  const all = round.clients.length;
  if (all === 0) return notJudged(why, "round");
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

function Monitor({ data, sel }: { data: RunAttacks; sel: RunSelection }) {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const exp = data.experiment_id;
  const hasTruth = data.truth !== "none";
  const showTruth = hasTruth && params.get("truth") !== "hidden";
  const source = prov.attacks(exp);
  const rows = useMemo(() => matrixRows(data.rounds, showTruth), [data.rounds, showTruth]);
  const newest = data.rounds.at(-1);
  const shown = data.rounds.find((r) => r.round_id === sel.round) ?? newest;
  const judged = wasJudged(data);
  // Without verdicts the round says why, and the newest one speaks for a run that has none at all.
  const { why } = useWhyNoVerdicts(exp, shown?.clients.length === 0 ? shown.round_id : null);
  const run = useWhyNoVerdicts(exp, judged ? null : newest?.round_id);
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
  if (shown === undefined)
    return (
      <Panel>
        <EmptyState message="This run has no rounds yet." />
      </Panel>
    );

  const measured = data.rounds.some((r) => r.asr !== null || r.cta !== null);
  const noVerdicts = `${notJudged(run.why, "run")}, so it has no verdicts to show.`;
  const unjudgedRun = <NotJudged lineage={run.lineage} message={noVerdicts} sel={sel} />;
  // Neither verdicts nor rates nor the truth: nothing to put into tiles or a table.
  if (!judged && !measured && !hasTruth) return <Panel>{unjudgedRun}</Panel>;
  const at = columns(data.stake != null, showTruth);
  const onTheChain = `/chain?${new URLSearchParams({ exp, round: shown.round_id }).toString()}`;

  return (
    <>
      {unjudged && <RoundNotice result={record?.result} />}
      <Display
        title={attackAnswer(shown, showTruth, why)}
        lede={
          judged
            ? "Select a round to see it on every page; open a verdict to see that client."
            : measured
              ? noVerdicts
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
            clients={
              // The list of rounds knows their number also without a verdict.
              shown.clients.length > 0
                ? shown.clients.length
                : (sel.roundSummary?.n_clients ?? null)
            }
            showTruth={showTruth}
            source={source}
            onSelectRound={sel.setRound}
            onOpenChain={() => void navigate(onTheChain)}
          />
        </div>
        {judged || measured ? (
          <AttackMatrix
            rounds={data.rounds}
            rows={rows}
            selectedRound={shown.round_id}
            showTruth={showTruth}
            onSelectRound={sel.setRound}
            clientHref={clientHref}
            source={source}
            measured={prov.measured(exp)}
          />
        ) : (
          <div className="px-4">{unjudgedRun}</div>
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
            <SuspectedVersusActual round={shown} why={why} showTruth={showTruth} />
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
  return (
    <RunPage
      title="Attack monitor"
      description={ANSWERS}
      strip
      missing={missingFor(sel, attacks)}
      sel={sel}
    >
      <QueryState
        query={attacks}
        loadingView={
          <Panel>
            <TableSkeleton rows={20} columns={3} className="-mx-4" />
          </Panel>
        }
      >
        {(d) => <Monitor data={d} sel={sel} />}
      </QueryState>
    </RunPage>
  );
}
