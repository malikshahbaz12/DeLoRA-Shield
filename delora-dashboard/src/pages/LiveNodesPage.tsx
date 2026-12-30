/**
 * Live nodes (ADR-023): people on other computers train the model on their own data and send only
 * the update. An Operator creates a run, adds nodes and gives each its key; this page shows who is
 * connected and whose update has arrived. The round itself, once judged, is on every other page
 * like any run. A node's program is never told its verdict; it is shown here, not there.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { MonitorUp, SearchX } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";

import {
  isRunning,
  LIVE_API,
  useCloseLiveRound,
  useLiveRun,
  useLiveRuns,
  useRevokeLiveNode,
  type LiveNode,
  type LiveRun,
  type LiveRunDetail,
} from "../api/live";
import { useCan } from "../api/account";
import { useClients } from "../api/queries";
import { Can } from "../components/account/Can";
import { AddLiveNode, NewLiveRun, StopLiveRun } from "../components/live/LiveDialogs";
import { ArrivalWall, WallSkeleton } from "../components/live/ArrivalWall";
import {
  judgedRound,
  LIVE_STATUS,
  liveAnswer,
  MODEL_NAME,
  NODE_STATE,
  nodeState,
  shownRound,
  standing,
  WALLET_STATE,
} from "../components/live/liveText";
import { Banner } from "../components/shared/Banner";
import { CopyableHash } from "../components/shared/CopyableHash";
import { CopyCommand } from "../components/shared/CopyCommand";
import { ButtonLink } from "../components/shared/ButtonLink";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { PageHeader } from "../components/shell/PageHeader";
import { RoundTicks } from "../components/studio/RoundTicks";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import type { Verdict } from "../lib/verdicts";
import { LineSkeleton, TableSkeleton } from "../design/primitives/Skeleton";
import {
  formatClock,
  formatCount,
  formatDurationS,
  formatMoment,
  formatTime,
  plural,
} from "../lib/format";

/** Read anew this often, so that "not heard from" turns true by itself. */
const CLOCK_MS = 15_000;

function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => {
      setNow(Date.now());
    }, CLOCK_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, []);
  return now;
}

function When({ iso }: { iso: string | null }) {
  if (iso === null) return <span className="text-ink-muted">—</span>;
  const t = formatTime(iso);
  return <span title={t.utc}>{t.local}</span>;
}

/** Today's times without the date, so that the nodes' table keeps its button in view. */
function Clock({ iso, now }: { iso: string | null; now: number }) {
  if (iso === null) return <span className="text-ink-muted">—</span>;
  const at = new Date(iso);
  const today = at.toDateString() === new Date(now).toDateString();
  return (
    <span title={formatTime(iso).utc}>{today ? formatClock(at.getTime()) : formatMoment(iso)}</span>
  );
}

const rc = createColumnHelper<LiveRun>();
const runColumns = [
  rc.accessor("name", { header: "Run", meta: { name: true } }),
  rc.accessor("model", { header: "Model", cell: (c) => MODEL_NAME[c.getValue()] }),
  rc.accessor("status", { header: "Status", cell: (c) => LIVE_STATUS[c.getValue()] }),
  rc.accessor("current_round", {
    header: "Rounds judged",
    cell: (c) => {
      const r = c.row.original;
      return (
        <span className="flex items-center gap-3">
          <RoundTicks
            className="w-24"
            done={r.current_round}
            total={r.rounds}
            running={isRunning(r)}
          />
          <span className="font-mono text-sm">{`${String(r.current_round)} / ${String(r.rounds)}`}</span>
        </span>
      );
    },
  }),
  rc.accessor("nodes", { header: "Nodes", meta: { numeric: true } }),
  rc.accessor("created_utc", { header: "Created", cell: (c) => <When iso={c.getValue()} /> }),
];

/** What the firewall decided about each node in the last round it judged. */
interface Judged {
  exp: string;
  round: string;
  verdicts: ReadonlyMap<string, Verdict>;
}

const nc = createColumnHelper<LiveNode>();

function verdictColumn({ exp, round, verdicts }: Judged) {
  return nc.accessor((n) => verdicts.get(n.node_id) ?? "", {
    id: "verdict",
    header: "Last verdict",
    cell: (c) => {
      const verdict = c.getValue();
      const client = c.row.original.node_id;
      if (verdict === "")
        return (
          <span className="text-ink-muted" title={`Sent nothing in ${round}`}>
            —
          </span>
        );
      return (
        <Link
          to={{
            pathname: "/clients",
            search: `?${new URLSearchParams({ exp, round, client }).toString()}`,
          }}
          title={`${client} in ${round}`}
          className="no-underline"
        >
          <VerdictBadge verdict={verdict} size="sm" quiet />
        </Link>
      );
    },
  });
}

/** What the node did in the round that is open. Empty once a run is over, so it is left out there. */
function openRoundColumns(now: number) {
  return [
    nc.accessor((n) => NODE_STATE[nodeState(n, now)], {
      id: "state",
      header: "This round",
      cell: (c) => {
        const state = nodeState(c.row.original, now);
        return (
          <span className={state === "sent" ? undefined : "text-ink-muted"}>
            {NODE_STATE[state]}
          </span>
        );
      },
    }),
    nc.accessor("received_utc", {
      header: "Arrived",
      cell: (c) => <Clock iso={c.getValue()} now={now} />,
    }),
    nc.accessor("n_samples", {
      header: "Examples",
      meta: { numeric: true },
      cell: (c) => formatCount(c.getValue()),
    }),
    nc.accessor("train_seconds", {
      header: "Training",
      meta: { numeric: true },
      cell: (c) => {
        const v = c.getValue();
        return v === null ? "—" : formatDurationS(v);
      },
    }),
    nc.accessor("update_sha256", {
      header: "Update",
      cell: (c) => {
        const v = c.getValue();
        return v === null ? (
          <span className="text-ink-muted">—</span>
        ) : (
          <CopyableHash value={v} label={`sha256 of the update of ${c.row.original.node_id}`} />
        );
      },
    }),
  ];
}

function walletColumn() {
  return nc.accessor((n) => (n.wallet === null ? "" : WALLET_STATE[n.wallet.state]), {
    id: "wallet",
    header: "On the chain",
    cell: (c) => {
      const w = c.row.original.wallet;
      if (w === null) return null;
      return (
        <span className="flex flex-col">
          <span className={w.state === "slashed" ? "text-block" : undefined}>
            {w.stake === null ? c.getValue() : `${c.getValue()}, ${w.stake} DLORA`}
          </span>
          {w.address !== null && (
            <CopyableHash value={w.address} label={`wallet of ${c.row.original.node_id}`} />
          )}
        </span>
      );
    },
  });
}

function nodeColumns(
  open: boolean,
  onChain: boolean,
  now: number,
  judged: Judged | null,
  withdraw: ((id: string) => void) | null,
) {
  return [
    nc.accessor("node_id", { header: "Node", meta: { mono: true, name: true } }),
    ...(open ? openRoundColumns(now) : []),
    ...(onChain ? [walletColumn()] : []),
    ...(judged === null ? [] : [verdictColumn(judged)]),
    nc.accessor("rounds_sent", { header: "Rounds sent", meta: { numeric: true } }),
    nc.accessor("last_seen_utc", {
      header: "Last heard",
      cell: (c) => <Clock iso={c.getValue()} now={now} />,
    }),
    ...(withdraw === null
      ? []
      : [
          nc.display({
            id: "withdraw",
            header: () => <span className="sr-only">Withdraw key</span>,
            cell: (c) =>
              c.row.original.revoked ? null : (
                <Button
                  size="sm"
                  aria-label={`Withdraw key of ${c.row.original.node_id}`}
                  title="The key stops working and its update leaves the open round"
                  onClick={() => {
                    withdraw(c.row.original.node_id);
                  }}
                >
                  Withdraw key
                </Button>
              ),
          }),
        ]),
  ];
}

const DESCRIPTION =
  "Other people's computers train the model on their own data and send only their update. The firewall judges every update before it is merged.";

export default function LiveNodesPage() {
  const runs = useLiveRuns();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const items = runs.data?.items ?? [];
  const asked = params.get("live");
  // A link names its run: when that one is gone, the page says so and does not show another.
  const chosen =
    asked === null
      ? (items.find(isRunning) ?? items[0])
      : (items.find((r) => r.id === asked) ?? { id: asked, nodes: undefined });
  const show = (id: string) => {
    setParams(
      (old) => {
        const next = new URLSearchParams(old);
        next.set("live", id);
        return next;
      },
      { replace: true },
    );
  };
  const off = runs.isError && runs.error.status === 403;
  return (
    <>
      <PageHeader
        title="Live nodes"
        description={DESCRIPTION}
        actions={
          off ? undefined : (
            <Can op="createLiveRun">
              <Button
                variant="primary"
                onClick={() => {
                  setCreating(true);
                }}
              >
                New live run
              </Button>
            </Can>
          )
        }
      />
      {off ? (
        <Panel title="Live nodes are off on this server">
          <div className="flex flex-col items-start gap-3 text-base">
            <p>
              They open a way in from other computers, so somebody has to switch them on. Nodes on
              other computers also need server mode with an https:// address.
            </p>
            <CopyCommand command="DELORA_LIVE_ENABLED=1 make dev" />
            <p>In containers, add this line to deploy/.env and start them again (INSTALL.md).</p>
            <CopyCommand command="DELORA_LIVE_ENABLED=1" />
          </div>
        </Panel>
      ) : runs.isPending ? (
        // Which run comes first is not known yet, and so neither where the list of runs begins.
        <Reading />
      ) : (
        <>
          {chosen !== undefined && <Run key={chosen.id} id={chosen.id} nodes={chosen.nodes} />}
          <Panel title="Live runs" bodyClassName="p-0">
            <QueryState query={runs} frame={(content) => <div className="p-4 pt-2">{content}</div>}>
              {(d) =>
                d.items.length === 0 ? (
                  <div className="px-4">
                    <EmptyState
                      icon={MonitorUp}
                      message="No live run yet. Create one, add a node for each computer, and start the node program there."
                    />
                  </div>
                ) : (
                  <>
                    <DataTable
                      label="Live runs"
                      data={d.items}
                      columns={runColumns}
                      getRowId={(r) => r.id}
                      selectedId={chosen?.id ?? null}
                      onRowActivate={(r) => {
                        show(r.id);
                      }}
                    />
                    <SourceLine
                      source={{ endpoint: `GET ${LIVE_API}` }}
                      className="border-t border-border px-4 py-3"
                    />
                  </>
                )
              }
            </QueryState>
          </Panel>
        </>
      )}
      <NewLiveRun open={creating} onOpenChange={setCreating} onCreated={show} />
    </>
  );
}

/**
 * A run on its way: its headline, the wall with a place for each node, the tiles, and the table of
 * the nodes. The list of runs knows how many nodes there are before the run itself is read.
 */
function Reading({ nodes = 8 }: { nodes?: number | undefined }) {
  return (
    <>
      <Display
        title="Reading the live run"
        lede={<LineSkeleton />}
        foot={
          <StatStrip onDisplay label="Live run">
            {["Rounds", "Updates arrived", "Needed to judge", "Policy"].map((label) => (
              <StatTile key={label} label={label} value="" loading />
            ))}
          </StatStrip>
        }
      >
        <WallSkeleton nodes={nodes} />
      </Display>
      <Panel title="Nodes" description={<LineSkeleton />} bodyClassName="p-0">
        <TableSkeleton rows={nodes} columns={6} />
      </Panel>
    </>
  );
}

function Run({ id, nodes }: { id: string; nodes: number | undefined }) {
  const run = useLiveRun(id);
  return (
    <QueryState
      query={run}
      loadingView={<Reading nodes={nodes} />}
      errorView={(e) =>
        e.status === 404 || e.status === 422 ? (
          <Panel>
            <EmptyState
              icon={SearchX}
              message={`No live run is named “${id}”. It may have been removed, or the link is incomplete.`}
              action={<ButtonLink to="/live">Show the newest live run</ButtonLink>}
            />
          </Panel>
        ) : undefined
      }
    >
      {(d) => <RunView run={d} />}
    </QueryState>
  );
}

function RunView({ run }: { run: LiveRunDetail }) {
  const now = useNow();
  const can = useCan();
  const close = useCloseLiveRound(run.id);
  const revoke = useRevokeLiveNode(run.id);
  const [adding, setAdding] = useState(false);
  const [stopping, setStopping] = useState(false);
  const running = isRunning(run);
  const mayWithdraw = can("revokeLiveNode") && running;
  const { mutate: withdraw } = revoke;
  const last = judgedRound(run);
  const clients = useClients(last === null ? null : run.experiment_id, last).data;
  const judged = useMemo<Judged | null>(
    () =>
      last === null || clients?.round_id !== last
        ? null
        : {
            exp: run.experiment_id,
            round: last,
            verdicts: new Map(clients.items.map((c) => [c.client_id, c.verdict])),
          },
    [last, clients, run.experiment_id],
  );
  const allowed = [...(judged?.verdicts.values() ?? [])].filter((v) => v === "ALLOW").length;
  const columns = useMemo(
    () => nodeColumns(running, run.own_wallets, now, judged, mayWithdraw ? withdraw : null),
    [running, run.own_wallets, now, judged, mayWithdraw, withdraw],
  );
  const round = shownRound(run);
  const search = new URLSearchParams({
    exp: run.experiment_id,
    ...(round === null ? {} : { round }),
  }).toString();
  const stuck = run.error !== null && (run.status === "preparing" || run.status === "judging");
  // the windows on the chain close a round of nodes with wallets; a person only repeats a failure
  const byChain = run.own_wallets && run.error === null;
  const enough = run.status === "open" && run.sent >= run.min_nodes && !byChain;
  const source = { endpoint: `GET ${LIVE_API}/${run.id}` };
  return (
    <>
      {!run.detects && (
        <Banner tone="warning" title={`Policy ${run.policy_version} only measures.`}>
          Its thresholds can never be passed, so every valid update is merged, an attacker's too.
          Use it to calibrate, not to protect.
        </Banner>
      )}
      {run.error !== null && (
        <Banner tone="warning" title="The last step did not finish.">
          {run.error}
        </Banner>
      )}
      <Display
        title={liveAnswer(run, judged === null ? null : { allowed, all: judged.verdicts.size })}
        lede={`${run.name}. ${standing(run)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {round !== null && (
              <Link
                to={{ pathname: "/model", search: `?${search}` }}
                className="text-sm whitespace-nowrap"
              >
                How the model was made
              </Link>
            )}
            {running && (
              <>
                <Can op="stopLiveRun">
                  <Button
                    onClick={() => {
                      setStopping(true);
                    }}
                  >
                    Stop run
                  </Button>
                </Can>
                <Can op="closeLiveRound">
                  <Button
                    disabled={!(enough || stuck) || close.isPending}
                    title={
                      enough || stuck
                        ? undefined
                        : byChain
                          ? "The windows on the chain close this round"
                          : `Possible from ${plural(run.min_nodes, "update")} on, while a round is open`
                    }
                    onClick={() => {
                      close.mutate(undefined);
                    }}
                  >
                    {stuck ? "Start this step again" : "Judge now"}
                  </Button>
                </Can>
                <Can op="addLiveNode">
                  <Button
                    variant="primary"
                    onClick={() => {
                      setAdding(true);
                    }}
                  >
                    Add node
                  </Button>
                </Can>
              </>
            )}
          </div>
        }
        foot={
          <StatStrip onDisplay label={`Live run ${run.name}`}>
            <StatTile
              label={LIVE_STATUS[run.status]}
              value={`${formatCount(run.current_round)} / ${formatCount(run.rounds)}`}
              unit="rounds judged"
              source={source}
              footnote={MODEL_NAME[run.model]}
            />
            {running || judged === null ? (
              <StatTile
                label="Updates arrived"
                value={`${formatCount(run.sent)} / ${formatCount(run.nodes)}`}
                source={source}
                footnote={running ? "In the round that is open" : "No round is open"}
              />
            ) : (
              <StatTile
                label="Allowed"
                value={`${formatCount(allowed)} / ${formatCount(judged.verdicts.size)}`}
                unit="updates"
                source={{
                  endpoint: `GET /api/v1/experiments/${judged.exp}/rounds/${judged.round}/clients`,
                }}
                footnote="In the last round, merged into the model"
              />
            )}
            <StatTile
              label="Needed to judge"
              value={formatCount(run.min_nodes)}
              unit={run.min_nodes === 1 ? "update" : "updates"}
              source={source}
              footnote="With fewer, nodes cannot be compared"
            />
            <StatTile
              label="Policy"
              value={run.policy_version}
              source={source}
              footnote={run.detects ? "Judges every update" : "Only measures"}
            />
          </StatStrip>
        }
      >
        <ArrivalWall
          nodes={run.items}
          verdicts={running ? null : (judged?.verdicts ?? null)}
          now={now}
        />
      </Display>
      <Panel
        title="Nodes"
        description={`Who takes part in ${run.name}, and what each node sent.`}
        bodyClassName="p-0"
      >
        {(close.error ?? revoke.error) !== null && (
          <p role="alert" className="px-4 py-2 text-sm text-block">
            {(close.error ?? revoke.error)?.detail}
          </p>
        )}
        {run.items.length === 0 ? (
          <div className="px-4">
            <EmptyState icon={MonitorUp} message="No nodes yet. Each one gets its own key." />
          </div>
        ) : (
          <DataTable
            label={`Nodes of ${run.name}`}
            data={run.items}
            columns={columns}
            getRowId={(n) => n.node_id}
          />
        )}
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-t border-border px-4 py-3">
          <SourceLine source={source} />
          {running && (
            <p className="text-xs text-ink-muted">
              Examples and training time are what each node says.
            </p>
          )}
        </div>
      </Panel>
      <AddLiveNode
        runId={run.id}
        coordinator={run.chain?.coordinator ?? null}
        open={adding}
        onOpenChange={setAdding}
      />
      <StopLiveRun run={run} open={stopping} onOpenChange={setStopping} />
    </>
  );
}
