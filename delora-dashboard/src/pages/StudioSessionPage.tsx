/**
 * Live run console (I-31) for one Studio session.
 *
 * Control bar: Run round, Run 5, Run to end, Pause, Stop and the speed; beside them the readings
 * (state, round, time of the last round) and the Simulated mark. The readings are there for every role.
 * At "Fast" the worker runs the remaining rounds back to back; at a paced speed the console
 * queues one round at a time and waits that long between rounds, so each move can be followed.
 * Network view: a tile per node grouped by verdict in the viewed round (FLIP move, 150 ms), with
 * its designated role as a ring and a verdict history strip. Tabs: Spectral (the round's
 * projection with the role overlay, and beside it who was excluded and why), Scoreboard (role x
 * merged/excluded from the API) and Timeline (scrub to any finished round). One round is on view at a
 * time (?view=), and everything on the page shows that round. Roster edits (add, change, remove
 * nodes, add a Sybil ring) apply from the next round.
 */
import {
  Download,
  FastForward,
  FileText,
  Pause,
  Play,
  Plus,
  SkipForward,
  Square,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { apiBaseUrl, type ApiError, type Schemas } from "../api/client";
import {
  useAddSessionNode,
  useBulkSessionNodes,
  useCapabilities,
  useDeleteSessionNode,
  usePatchSessionNode,
  useProjection,
  useRound,
  useScoreboard,
  useSessionControl,
  useSessionRounds,
  useStudioSession,
  useTimeline,
  type RosterNode,
  type SessionControl,
} from "../api/queries";
import { viewedRound } from "../app/studioPage";
import { RoundNotice } from "../components/round/RoundNotice";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { Fact, Facts } from "../components/shared/Facts";
import { QueryState } from "../components/shared/QueryState";
import { Reading, Readings } from "../components/shared/Readings";
import { SimulatedTag } from "../components/shared/SimulatedTag";
import { VerdictBadge } from "../components/shared/VerdictBadge";
import { ClusterScatter2D } from "../components/spectral/ClusterScatter2D";
import { NoUpdateFiles } from "../components/spectral/NoUpdateFiles";
import { BulkNodesDialog } from "../components/studio/BulkNodesDialog";
import { tilesAt, type Tile } from "../components/studio/network";
import { NetworkView } from "../components/studio/NetworkView";
import { NodeDrawer } from "../components/studio/NodeDrawer";
import { RoleMix } from "../components/studio/RoleMix";
import { RoleRing } from "../components/studio/RoleRing";
import { RoundTicks } from "../components/studio/RoundTicks";
import { ScoreboardPanel, TimelinePanel } from "../components/studio/SessionPanels";
import { maxNodes, nextRingId, type StudioOptions } from "../components/studio/studioForm";
import { Button, buttonClass } from "../design/primitives/Button";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { ChartSkeleton } from "../design/primitives/Skeleton";
import { TabPanel, Tabs } from "../design/primitives/Tabs";
import { useCan } from "../api/account";
import { Can } from "../components/account/Can";
import { cn } from "../lib/cn";
import { formatCount, formatDurationMs, plural } from "../lib/format";
import { reasonSentence } from "../lib/reasons";
import { SESSION_STATUS } from "./StudioPage";

type Session = Schemas["Session"];
type SessionRound = Schemas["SessionRound"];
type Capabilities = Schemas["Capabilities"];

const IDLE = new Set<Session["status"]>(["ready", "paused"]);
/** Rounds queued by the "Run N" button (the I-31 control bar). */
const RUN_BATCH = 5;
const ACTIVE = new Set<Session["status"]>(["queued", "running", "pausing", "stopping"]);
const ENDED = new Set<Session["status"]>(["finished", "stopped", "failed"]);

/** Pause between rounds at a paced speed; "fast" queues every remaining round at once. */
export const SPEEDS = [
  { value: "fast", label: "Fast (back to back)" },
  { value: "1000", label: "1 round per second" },
  { value: "3000", label: "1 round per 3 seconds" },
] as const;
type Speed = (typeof SPEEDS)[number]["value"];

const roundId = (i: number) => `round-${String(i).padStart(3, "0")}`;

function ControlBar({ session, lastMs }: { session: Session; lastMs: number | null }) {
  const control = useSessionControl(session.id);
  const mayRun = useCan()("stepStudioSession");
  const [speed, setSpeed] = useState<Speed>("fast");
  const [auto, setAuto] = useState(false);
  const left = session.rounds - session.current_round;
  const idle = IDLE.has(session.status);
  const ended = ENDED.has(session.status);
  const act = useCallback(
    (action: SessionControl, rounds?: number) => {
      control.mutate(rounds === undefined ? { action } : { action, rounds });
    },
    [control],
  );

  // Paced "Run to end": one round at a time, waiting `speed` ms after each.
  const { status, current_round: done } = session;
  const pending = control.isPending;
  // Paced running ends by itself when the session ends or every round has run.
  const paced = auto && !ENDED.has(status) && done < session.rounds;
  useEffect(() => {
    if (!paced || !IDLE.has(status) || pending) return;
    const t = window.setTimeout(
      () => {
        act("step");
      },
      done === 0 ? 0 : Number(speed),
    );
    return () => {
      window.clearTimeout(t);
    };
  }, [paced, status, done, pending, speed, act]);

  const err: ApiError | null = control.error;
  return (
    <div className="border-t border-border bg-surface-sunken">
      <RoundTicks
        done={session.current_round}
        total={session.rounds}
        running={ACTIVE.has(session.status)}
      />
      <div>
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 py-3">
          {mayRun ? (
            <div
              role="toolbar"
              aria-label="Run controls"
              className="flex flex-wrap items-center gap-2"
            >
              <Button
                size="sm"
                variant="primary"
                disabled={!idle || left <= 0 || paced}
                onClick={() => {
                  act("step");
                }}
              >
                <Play aria-hidden className="size-4" />
                Run round
              </Button>
              <Button
                size="sm"
                disabled={!idle || left <= 0 || paced}
                onClick={() => {
                  act("run", RUN_BATCH);
                }}
              >
                <SkipForward aria-hidden className="size-4" />
                Run {RUN_BATCH}
              </Button>
              <Button
                size="sm"
                disabled={!idle || left <= 0 || paced}
                onClick={() => {
                  if (speed === "fast") act("resume");
                  else setAuto(true);
                }}
              >
                <FastForward aria-hidden className="size-4" />
                Run to end
              </Button>
              <Button
                size="sm"
                disabled={!(paced || session.status === "queued" || session.status === "running")}
                onClick={() => {
                  setAuto(false);
                  if (ACTIVE.has(session.status)) act("pause");
                }}
              >
                <Pause aria-hidden className="size-4" />
                Pause
              </Button>
              <Button
                size="sm"
                variant="danger"
                disabled={ended || session.status === "stopping"}
                onClick={() => {
                  setAuto(false);
                  act("stop");
                }}
              >
                <Square aria-hidden className="size-4" />
                Stop
              </Button>
              <Select
                label="Speed"
                value={speed}
                onValueChange={(v) => {
                  setSpeed(v as Speed);
                }}
                options={SPEEDS}
                disabled={paced}
              />
            </div>
          ) : (
            <p className="text-sm text-ink-muted">
              Running and changing sessions needs the Operator role; you can watch this one.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <Readings>
              <Reading name="State">
                <span aria-live="polite" data-testid="session-status" className="font-medium">
                  {paced && IDLE.has(session.status)
                    ? "Running (paced)"
                    : SESSION_STATUS[session.status]}
                </span>
              </Reading>
              <Reading name="Progress" mono>
                <span data-testid="round-counter">
                  Round {session.current_round} of {session.rounds}
                </span>
              </Reading>
              <Reading name="Last round took" mono>
                {formatDurationMs(lastMs)}
              </Reading>
            </Readings>
          </div>
        </div>
      </div>
      {err !== null && <ErrorState error={err} />}
      {session.status === "failed" && session.error !== null && (
        <Banner tone="warning" title="The session failed">
          {session.error}
        </Banner>
      )}
    </div>
  );
}

function NodeDetail({ tile, evidence }: { tile: Tile; evidence: string | null }) {
  const r = tile.result;
  return (
    <div className="space-y-3 text-sm" data-testid="node-detail">
      <p className="flex flex-wrap items-center gap-3">
        <span className="font-mono text-base font-medium">{tile.nodeId}</span>
        {r?.verdict && <VerdictBadge verdict={r.verdict} size="sm" />}
      </p>
      <Facts>
        <Fact name="Designated role (you assigned)">
          <RoleRing kind={tile.role} showLabel />
        </Fact>
        {r && (
          <>
            <Fact name="Update">{r.merged ? "Merged" : "Excluded"}</Fact>
            <Fact name="Decided by">
              {r.verdict === null
                ? "No firewall in this comparison arm"
                : r.stage === null
                  ? "—"
                  : r.stage.replace(/^stage(\d)$/, "Stage $1")}
            </Fact>
            {tile.role === "malicious" && (
              <Fact name="Attack">
                {r.attacking ? "Attacking this round" : "Not attacking yet"}
              </Fact>
            )}
            {r.submitted_id !== tile.nodeId && (
              <Fact name="Submitted as" mono>
                {r.submitted_id}
              </Fact>
            )}
          </>
        )}
      </Facts>
      {r === null && <p className="text-ink-muted">Not in the viewed round.</p>}
      {r !== null && r.reasons.length > 0 && (
        <div>
          <h3 className="mb-1 text-xs font-medium text-ink-muted">Reasons</h3>
          <ul className="space-y-1">
            {r.reasons.map((x) => (
              <li key={x} title={x}>
                {reasonSentence(x)}
              </li>
            ))}
          </ul>
        </div>
      )}
      {r !== null && evidence !== null && (
        <p>
          <Link to={evidence}>Evidence in Clients</Link>
        </p>
      )}
    </div>
  );
}

/** Who the firewall kept out of the round's model, each with the first reason it gave. */
function Excluded({
  round,
  selected,
  onSelect,
}: {
  round: SessionRound;
  selected: string | null;
  onSelect: (nodeId: string) => void;
}) {
  const out = round.nodes.filter((n) => !n.merged);
  return (
    <Panel
      className="min-w-0 xl:col-span-4"
      title="Excluded in this round"
      description={`${formatCount(out.length)} of ${plural(round.nodes.length, "update")}.`}
      bodyClassName="p-0"
    >
      {out.length === 0 ? (
        <p className="px-4 pb-4 text-sm text-ink-muted">
          Every update of this round went into the model.
        </p>
      ) : (
        <ul className="max-h-[27rem] divide-y divide-border overflow-y-auto border-t border-border">
          {out.map((n) => {
            const why = n.reasons[0];
            return (
              <li key={n.node_id}>
                <button
                  type="button"
                  aria-pressed={n.node_id === selected}
                  onClick={() => {
                    onSelect(n.node_id);
                  }}
                  className="block w-full px-4 py-2 text-left hover:bg-surface-sunken focus-visible:-outline-offset-2 aria-pressed:bg-accent-weak"
                >
                  <span className="flex items-center gap-2 text-sm">
                    <RoleRing kind={n.designated_role} size={12} />
                    <span className="min-w-0 flex-1 truncate font-mono">{n.node_id}</span>
                    {n.verdict !== null && <VerdictBadge verdict={n.verdict} size="sm" />}
                  </span>
                  {why !== undefined && (
                    <span className="mt-1 block text-xs text-ink-muted">{reasonSentence(why)}</span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

interface SpectralProps {
  session: Session;
  view: number | null;
  selected: string | null;
  onSelect: (nodeId: string) => void;
}

function SpectralTab({ session, view, selected, onSelect }: SpectralProps) {
  if (session.experiment_id === null) {
    return (
      <Panel title="Projection">
        <EmptyState message="This comparison arm runs no firewall, so there is no spectral projection." />
      </Panel>
    );
  }
  if (view === null) {
    return (
      <Panel title="Projection">
        <EmptyState message="No round has run yet." />
      </Panel>
    );
  }
  return (
    <SpectralView
      session={session}
      experiment={session.experiment_id}
      view={view}
      selected={selected}
      onSelect={onSelect}
    />
  );
}

function SpectralView({
  session,
  experiment,
  view,
  selected,
  onSelect,
}: SpectralProps & { experiment: string; view: number }) {
  const rounds = useSessionRounds(session.id);
  const projection = useProjection(experiment, roundId(view));
  // The firewall knows the id a node submitted under; the console, the node's own id.
  const { roles, nodeOf } = useMemo(() => {
    const roles = new Map<string, "honest" | "malicious">();
    const nodeOf = new Map<string, string>();
    const r = rounds.data?.items.find((x) => x.round_index === view);
    r?.nodes.forEach((n) => {
      roles.set(n.submitted_id, n.designated_role);
      nodeOf.set(n.submitted_id, n.node_id);
    });
    return { roles, nodeOf };
  }, [rounds.data, view]);
  const submitted = [...nodeOf].find(([, node]) => node === selected)?.[0] ?? null;
  const round = rounds.data?.items.find((r) => r.round_index === view);
  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
      <Panel
        className="min-w-0 xl:col-span-8"
        title="Projection"
        description={`Round ${String(view)}, as the firewall saw it. Rings show the designated role (you assigned): solid = honest, dashed = malicious.`}
      >
        <QueryState
          query={projection}
          loadingView={<ChartSkeleton height={452} />}
          errorView={(e) =>
            e.slug === "update-missing" ? (
              <NoUpdateFiles />
            ) : e.status === 404 || e.status === 422 ? (
              <EmptyState message="No projection for this round (fewer than two nodes reached Stage 1)." />
            ) : undefined
          }
        >
          {(p) => (
            <ClusterScatter2D
              projection={p}
              selectedId={submitted}
              onSelect={(id) => {
                onSelect(nodeOf.get(id) ?? id);
              }}
              attackers={null}
              roles={roles}
              topScores={() => ""}
            />
          )}
        </QueryState>
      </Panel>
      {round !== undefined && <Excluded round={round} selected={selected} onSelect={onSelect} />}
    </div>
  );
}

function RosterEditor({
  session,
  caps,
  editing,
  onEdit,
}: {
  session: Session;
  caps: Capabilities;
  editing: RosterNode | null | undefined;
  onEdit: (n: RosterNode | null | undefined) => void;
}) {
  const add = useAddSessionNode(session.id);
  const bulk = useBulkSessionNodes(session.id);
  const patch = usePatchSessionNode(session.id);
  const del = useDeleteSessionNode(session.id);
  const [ring, setRing] = useState(false);
  const ended = ENDED.has(session.status);
  const running = ACTIVE.has(session.status);
  const next = session.current_round + (running ? 1 : 0);
  const options: StudioOptions = {
    caps,
    mode: session.mode,
    rounds: session.rounds,
    takenIds: session.nodes.map((n) => n.node_id),
    editing: editing?.node_id,
  };
  const full = session.nodes.length >= maxNodes(caps, session.mode);
  const err: ApiError | null = editing ? (patch.error ?? del.error) : add.error;
  if (session.comparison) {
    return (
      <p className="text-xs text-ink-muted">
        This session is one arm of an aggregator comparison: its roster stays identical to the other
        arms&apos; and cannot be edited.
      </p>
    );
  }
  const close = {
    onSuccess: () => {
      onEdit(undefined);
    },
  };
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          disabled={ended || full}
          onClick={() => {
            add.reset();
            onEdit(null);
          }}
        >
          <Plus aria-hidden className="size-4" />
          Add node
        </Button>
        <Button
          size="sm"
          disabled={ended || full}
          onClick={() => {
            bulk.reset();
            setRing(true);
          }}
        >
          <Users aria-hidden className="size-4" />
          Add Sybil ring
        </Button>
        <span className="text-xs text-ink-muted">
          {ended
            ? "The session has ended; its roster is final."
            : `Edits apply from the next round (round ${String(next)}). Select a tile to change or remove its node.`}
        </span>
      </div>
      <NodeDrawer
        open={editing !== undefined}
        onOpenChange={(o) => {
          if (!o) onEdit(undefined);
        }}
        options={options}
        nodes={session.nodes}
        editing={editing ?? null}
        suggestedId={`node-${String(session.nodes.length + 1).padStart(2, "0")}`}
        pending={add.isPending || patch.isPending}
        error={err}
        onSubmit={(node) => {
          if (editing) {
            patch.mutate(
              {
                nodeId: node.node_id,
                body: {
                  designated_role: node.designated_role,
                  join_round: node.join_round,
                  leave_round: node.leave_round ?? null,
                  ...(node.profile ? { profile: node.profile } : {}),
                },
              },
              close,
            );
          } else add.mutate(node, close);
        }}
        {...(editing
          ? {
              onDelete: () => {
                del.mutate(editing.node_id, close);
              },
            }
          : {})}
      />
      <BulkNodesDialog
        open={ring}
        onOpenChange={setRing}
        kind="malicious"
        options={{ ...options, editing: undefined }}
        existing={session.nodes.length}
        ringId={nextRingId(session.nodes)}
        pending={bulk.isPending}
        error={bulk.error}
        onSubmit={(body) => {
          bulk.mutate(body, {
            onSuccess: () => {
              setRing(false);
            },
          });
        }}
      />
    </div>
  );
}

const TABS = [
  { value: "spectral", label: "Spectral" },
  { value: "scoreboard", label: "Scoreboard" },
  { value: "timeline", label: "Timeline" },
] as const;

/** What the session's display says first. */
export function networkAnswer(
  tiles: readonly Tile[],
  view: number | null,
  status: Session["status"],
): string {
  if (view === null && ENDED.has(status))
    return `This session ${status === "failed" ? "failed" : "was stopped"} before its first round`;
  if (view === null)
    return `${plural(tiles.length, "node")} ${tiles.length === 1 ? "is" : "are"} waiting for the first round`;
  const took = tiles.filter((t) => t.result !== null);
  if (took.length === 0) return "No node sent an update in this round";
  const stopped = took.filter((t) => t.result?.merged === false).length;
  if (stopped === 0 && took.length === 1) return "The one update was merged";
  return stopped === 0
    ? `All ${plural(took.length, "update")} were merged`
    : `${formatCount(stopped)} of ${plural(took.length, "update")} stopped at the firewall`;
}

function Console({ session, caps }: { session: Session; caps: Capabilities }) {
  const rounds = useSessionRounds(session.id);
  const board = useScoreboard(session.id);
  const timeline = useTimeline(session.id);
  const [params, setParams] = useSearchParams();
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<RosterNode | null | undefined>(undefined);
  const items = rounds.data?.items ?? [];
  const pinned = params.get("view");
  const { view, latest } = viewedRound(items, pinned);
  const tabParam = params.get("tab");
  const tab = tabParam !== null && TABS.some((t) => t.value === tabParam) ? tabParam : "scoreboard";
  const set = (key: string, value: string | null) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value === null) next.delete(key);
      else next.set(key, value);
      return next;
    });
  };
  // Keep the results in step with the session: when its round count moves, refetch them.
  const { refetch: r1 } = rounds;
  const { refetch: r2 } = board;
  const { refetch: r3 } = timeline;
  useEffect(() => {
    void r1();
    void r2();
    void r3();
  }, [session.current_round, session.status, r1, r2, r3]);
  const onView = (round: number) => {
    set("view", round === latest ? null : String(round));
  };
  const shown = items.find((r) => r.round_index === view);
  // Asked only for a round in which nothing was flagged: that can also mean that it was not judged.
  const { QUARANTINE = 0, BLOCK = 0 } = (shown?.verdict_counts ?? {}) as Readonly<
    Record<string, number | undefined>
  >;
  const unflagged = shown !== undefined && QUARANTINE + BLOCK === 0;
  const record = useRound(
    unflagged ? session.experiment_id : null,
    unflagged ? shown.round_id : null,
  );
  const tiles = tilesAt(session, items, view);
  const tile = tiles.find((t) => t.nodeId === selected);
  const roster = session.nodes.find((n) => n.node_id === selected);
  const firewall = session.experiment_id !== null;
  const headline =
    rounds.data !== undefined
      ? networkAnswer(tiles, view, session.status)
      : rounds.isError
        ? "The rounds of this session could not be read"
        : "Reading the session";
  const lede =
    view === null
      ? ENDED.has(session.status)
        ? "No node sent an update, so there is nothing to judge or to merge."
        : "Before the first round: every node in the roster is waiting."
      : `${roundId(view)}${view === latest ? " (latest)" : ""}, ${firewall ? "left of the wall: merged; right of it: stopped." : "no firewall in this arm: every update is merged."}`;
  const malicious = session.nodes.filter((n) => n.designated_role === "malicious").length;
  const honest = session.nodes.length - malicious;
  return (
    <div className="space-y-5">
      {record.data?.result.round_id === shown?.round_id && (
        <RoundNotice result={record.data?.result} />
      )}
      <Display
        title={headline}
        lede={lede}
        actions={
          <>
            {pinned !== null && view !== latest && (
              <Button
                size="sm"
                onClick={() => {
                  set("view", null);
                }}
              >
                Back to latest
              </Button>
            )}
            <SimulatedTag />
          </>
        }
        foot={<ControlBar session={session} lastMs={items.at(-1)?.wall_ms ?? null} />}
      >
        <div className="mt-4 border-t border-border px-6">
          <NetworkView
            tiles={tiles}
            firewall={firewall}
            ended={ENDED.has(session.status)}
            selectedId={selected}
            onSelect={setSelected}
          />
        </div>
      </Display>
      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-12">
        <>
          <Panel title="Node" className="xl:col-span-5">
            {tile ? (
              <div className="space-y-3">
                <NodeDetail
                  tile={tile}
                  evidence={
                    session.experiment_id !== null && view !== null && tile.result !== null
                      ? `/clients?${new URLSearchParams({
                          exp: session.experiment_id,
                          round: roundId(view),
                          client: tile.result.submitted_id,
                        }).toString()}`
                      : null
                  }
                />
                {roster && !ENDED.has(session.status) && !session.comparison && (
                  <Button
                    size="sm"
                    onClick={() => {
                      setEditing(roster);
                    }}
                  >
                    Change {roster.node_id}
                  </Button>
                )}
              </div>
            ) : (
              <p className="text-sm text-ink-muted">
                Select a node to see its verdict and the reasons for it.
              </p>
            )}
          </Panel>
          <Panel
            title="Roster"
            className="xl:col-span-7"
            description={
              ENDED.has(session.status)
                ? `${String(session.nodes.length)} nodes.`
                : `${String(session.nodes.length)} nodes for the next round.`
            }
          >
            <Can op="addSessionNode">
              <RosterEditor session={session} caps={caps} editing={editing} onEdit={setEditing} />
            </Can>
            <RoleMix className="-ml-0.5 mt-4" honest={honest} malicious={malicious} />
            <p className="mt-1.5 text-xs text-ink-muted">
              {`${String(honest)} honest, ${String(malicious)} malicious`}
            </p>
          </Panel>
        </>
      </div>
      <Tabs
        label="Session results"
        value={tab}
        onValueChange={(v) => {
          set("tab", v);
        }}
        items={TABS}
      >
        <TabPanel value="spectral">
          <SpectralTab session={session} view={view} selected={selected} onSelect={setSelected} />
        </TabPanel>
        <TabPanel value="scoreboard">
          <QueryState query={board} frame={(view) => <Panel title="Scoreboard">{view}</Panel>}>
            {(b) => (
              <ScoreboardPanel board={b} total={session.rounds} view={view} onView={onView} />
            )}
          </QueryState>
        </TabPanel>
        <TabPanel value="timeline">
          <QueryState query={timeline} frame={(view) => <Panel title="Timeline">{view}</Panel>}>
            {(t) => <TimelinePanel timeline={t} view={view} onView={onView} />}
          </QueryState>
        </TabPanel>
      </Tabs>
    </div>
  );
}

/** Links to the session's report (printable HTML) and its CSV/JSONL exports (I-32). */
export function ReportLinks({ session }: { session: Session }) {
  const can = useCan();
  if (!can("getSessionReport")) return null;
  const base = `${apiBaseUrl()}/api/v1/studio/sessions/${session.id}`;
  const link = buttonClass("secondary", "sm");
  const files = [
    ["scoreboard", "csv", "Scoreboard CSV"],
    ["scoreboard", "jsonl", "Scoreboard JSONL"],
    ["verdicts", "csv", "Verdicts CSV"],
    ["verdicts", "jsonl", "Verdicts JSONL"],
  ] as const;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <a className={link} href={`${base}/report`} target="_blank" rel="noopener">
        <FileText aria-hidden className="size-4" />
        Report
      </a>
      <details className="relative">
        <summary className={cn(link, "cursor-pointer list-none")}>
          <Download aria-hidden className="size-4" />
          Export
        </summary>
        <ul className="absolute right-0 z-20 mt-1 w-48 rounded-md border border-border bg-surface p-1 shadow-overlay">
          {files.map(([table, format, label]) => (
            <li key={label}>
              <a
                className="block rounded-sm px-2 py-1.5 text-sm hover:bg-surface-sunken"
                href={`${base}/export?table=${table}&format=${format}`}
                download
              >
                {label}
              </a>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export default function StudioSessionPage() {
  const { sessionId = "" } = useParams();
  const session = useStudioSession(sessionId);
  const caps = useCapabilities();
  const s = session.data;
  const arm = s?.comparison
    ? caps.data?.studio.comparison_arms.find((a) => a.id === s.comparison?.arm)
    : undefined;
  return (
    <>
      <PageHeader
        kind="Session"
        title={s?.name ?? "Session"}
        description={
          s ? (
            <>
              Session {s.id}, {s.experiment_id ? `run ${s.experiment_id}` : "no run (no firewall)"},{" "}
              {s.mode} mode
              {s.comparison && (
                <>
                  , arm{" "}
                  <Link
                    className="text-accent underline"
                    to={`/studio/comparisons/${s.comparison.id}`}
                  >
                    {arm?.label ?? s.comparison.arm}
                  </Link>{" "}
                  of a comparison
                </>
              )}
            </>
          ) : (
            "A Studio session."
          )
        }
        trail={[{ label: "Studio", to: "/studio" }]}
        actions={s ? <ReportLinks session={s} /> : undefined}
      />
      <QueryState query={session}>
        {(s) => <QueryState query={caps}>{(c) => <Console session={s} caps={c} />}</QueryState>}
      </QueryState>
    </>
  );
}
