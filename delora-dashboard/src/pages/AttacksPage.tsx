/**
 * Attack monitor (P5-10): "What was attempted, and did the firewall see it?" for a whole run.
 * Everything comes from GET /runs/{run_id}/attacks. The ground truth exists only for simulated runs
 * and is an overlay that can be hidden (?truth=hidden): the firewall never sees it (ADR-006).
 */
import { ShieldAlert } from "lucide-react";
import { useMemo } from "react";
import { useSearchParams } from "react-router";

import { useClients, useRound, useRunAttacks } from "../api/queries";
import { prov } from "../app/provenance";
import { useRunSelection } from "../app/useRunSelection";
import { attackLabel, matrixRows, type RunAttacks } from "../components/attacks/attackModel";
import { AttackMatrix } from "../components/attacks/AttackMatrix";
import { AttackConfigList, SuspectedVersusActual } from "../components/attacks/AttackPanels";
import { leadScore, statisticData } from "../components/charts/statistic";
import { RoundStrip } from "../components/round/RoundStrip";
import { RoundFacts } from "../components/round/RoundFacts";
import { RunBanners } from "../components/round/RunBanners";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { PageHeader } from "../components/shell/PageHeader";
import { Panel } from "../design/primitives/Panel";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { cn } from "../lib/cn";
import { formatCount, formatRate } from "../lib/format";
import { scoreField } from "../lib/scoreFields";

/** A run of so few rounds leaves the matrix narrow; the other panels then stand beside it. */
const NARROW_ROUNDS = 3;

const TRUTH_NOTE = {
  simulator_labels: "The simulator made these clients attack. The firewall never sees this.",
  studio_roles: "You assigned these roles in the Studio. The firewall never sees them.",
} as const;

/** What the firewall measured in one round: the score its verdicts rest on, by client. */
function useRoundScores(exp: string, round: string | null) {
  const result = useRound(exp, round).data;
  const clients = useClients(exp, round).data;
  return useMemo(() => {
    if (result === undefined || clients === undefined) return undefined;
    if (result.round_id !== clients.round_id) return undefined;
    const lead = leadScore({ result: result.result, clients: clients.items });
    if (lead === null) return undefined;
    const values = statisticData(clients.items, lead.key);
    return {
      name: scoreField(lead.key).label,
      lead,
      of: new Map(values.map((v) => [v.client_id, v.value])),
    };
  }, [result, clients]);
}

function Monitor({
  data,
  exp,
  round,
  onSelectRound,
}: {
  data: RunAttacks;
  exp: string;
  round: string | null;
  onSelectRound: (id: string) => void;
}) {
  const [params, setParams] = useSearchParams();
  const hasTruth = data.truth !== "none";
  const showTruth = hasTruth && params.get("truth") !== "hidden";
  const source = prov.attacks(exp);
  const rows = useMemo(() => matrixRows(data.rounds, showTruth), [data.rounds, showTruth]);
  const shown = data.rounds.find((r) => r.round_id === round) ?? data.rounds.at(-1);
  const scores = useRoundScores(exp, shown?.round_id ?? null);
  if (shown === undefined) return <EmptyState message="This run has no rounds yet." />;

  const names = data.attacks.map((a) => attackLabel(a.name));
  const asleep = shown.clients.filter((c) => c.actual !== "honest" && c.attacking === false).length;
  const beside = data.rounds.length <= NARROW_ROUNDS;
  const clientHref = (roundId: string, clientId: string) =>
    `/clients?${new URLSearchParams({ exp, round: roundId, client: clientId }).toString()}`;

  return (
    <>
      {showTruth && (
        <StatStrip label="Attackers and detection">
          <StatTile
            label="Attack"
            value={names.length === 0 ? "None" : names.length === 1 ? names.join("") : "Mixed"}
            source={source}
            footnote={names.length > 1 ? names.join(", ") : undefined}
          />
          <StatTile
            label="Attackers this round"
            value={formatCount(shown.attackers)}
            source={source}
            footnote={asleep > 0 ? `${formatCount(asleep)} not attacking yet` : undefined}
          />
          <StatTile
            label="Attackers caught this round"
            value={formatRate(shown.recall)}
            source={source}
          />
          <StatTile
            label="Honest clients flagged"
            value={formatRate(shown.honest_fpr)}
            source={source}
          />
          <StatTile
            label="First detection"
            value={data.first_detection_round ?? "None"}
            source={source}
            footnote={
              data.rounds_to_detection === null
                ? undefined
                : `Round ${String(data.rounds_to_detection)} of the attack`
            }
          />
        </StatStrip>
      )}
      <div className="grid grid-cols-1 items-start gap-6 min-[1280px]:grid-cols-12">
        <Panel
          title="Verdicts by round"
          description="Select a round to see it on every page; open a verdict to see that client."
          bodyClassName="p-0"
          className={cn("min-w-0", beside ? "min-[1280px]:col-span-7" : "min-[1280px]:col-span-12")}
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
          {rows.length === 0 ? (
            <div className="px-4">
              <EmptyState
                icon={ShieldAlert}
                message="No firewall judged this run, so it has no verdicts to show."
              />
            </div>
          ) : (
            <AttackMatrix
              rounds={data.rounds}
              rows={rows}
              selectedRound={shown.round_id}
              showTruth={showTruth}
              onSelectRound={onSelectRound}
              clientHref={clientHref}
              source={source}
              scores={scores}
            />
          )}
          <div className="space-y-1 border-t border-border px-4 py-3 text-xs text-ink-muted">
            {data.truth === "none" ? (
              <p>This run has no ground truth, so nothing here says who really attacked.</p>
            ) : (
              showTruth && (
                <>
                  <p>{TRUTH_NOTE[data.truth]}</p>
                  {data.definition !== null && <p>{data.definition}</p>}
                </>
              )
            )}
            <SourceLine source={source} />
          </div>
        </Panel>
        <div
          className={cn(
            "grid min-w-0 grid-cols-1 items-start gap-6",
            beside
              ? "min-[1280px]:col-span-5"
              : "min-[1280px]:col-span-12 min-[1280px]:grid-cols-12",
          )}
        >
          <Panel
            title="Suspected attack"
            description={
              <>
                Flagged clients of <span className="font-mono">{shown.round_id}</span>. An inference
                from the update, not proof.
              </>
            }
            className={cn(
              "min-w-0",
              !beside && (showTruth ? "min-[1280px]:col-span-8" : "min-[1280px]:col-span-12"),
            )}
          >
            <SuspectedVersusActual round={shown} showTruth={showTruth} />
          </Panel>
          {showTruth && (
            <Panel
              title="Attack settings"
              className={cn("min-w-0", !beside && "min-[1280px]:col-span-4")}
            >
              <AttackConfigList data={data} />
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}

export default function AttacksPage() {
  const sel = useRunSelection();
  const attacks = useRunAttacks(sel.exp);
  return (
    <>
      <PageHeader
        title="Attack monitor"
        scope="round"
        description="What was attempted in the selected run, and what the firewall saw."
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
          <Monitor data={d} exp={d.experiment_id} round={sel.round} onSelectRound={sel.setRound} />
        )}
      </QueryState>
    </>
  );
}
