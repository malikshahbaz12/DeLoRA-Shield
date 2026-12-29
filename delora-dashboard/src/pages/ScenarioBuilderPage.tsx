/**
 * Scenario builder (I-30), two columns:
 *   left   the scenario (name, mode, seed, rounds; start, compare, file, duplicate, delete);
 *   right  its composition: designated roles (rings: solid = honest, dashed = malicious), rings;
 *          under it the nodes, with "Add node", "Add honest nodes" and "Add Sybil ring".
 * Warnings from the API (more than 60% malicious, a one-node ring, ...) sit above the columns.
 * Every write goes to /api/v1/studio and the page shows the scenario the API returns.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { GitCompare, Play, Plus, Users } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router";

import type { ApiError, Schemas } from "../api/client";
import {
  STUDIO_API,
  scenarioExportUrl,
  useAddNode,
  useBulkNodes,
  useCreateComparison,
  useCapabilities,
  useDeleteNode,
  useDeleteScenario,
  useDuplicateScenario,
  usePatchNode,
  usePatchScenario,
  useScenario,
  useStartSession,
  type RosterNode,
  type ScenarioPatch,
} from "../api/queries";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { QueryState } from "../components/shared/QueryState";
import { Reading, Readings } from "../components/shared/Readings";
import { SourceLine } from "../components/shared/SourceLine";
import { BulkNodesDialog } from "../components/studio/BulkNodesDialog";
import { ChoiceField, NumberField, TextField } from "../components/studio/fields";
import { useCan } from "../api/account";
import { Can } from "../components/account/Can";
import { DeleteScenarioDialog } from "../components/studio/DeleteScenarioDialog";
import { ImportDialog } from "../components/studio/ImportDialog";
import { NodeDrawer } from "../components/studio/NodeDrawer";
import { RoleMix } from "../components/studio/RoleMix";
import { RoleRing } from "../components/studio/RoleRing";
import { SaveConflict } from "../components/studio/SaveConflict";
import {
  maxNodes,
  nextRingId,
  type Role,
  type StudioOptions,
} from "../components/studio/studioForm";
import { Button, buttonClass } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { formatCount, formatRate, plural } from "../lib/format";
import { toast } from "../lib/toast";
import { MODE_LABEL } from "./StudioPage";

type Scenario = Schemas["Scenario"];
type Capabilities = Schemas["Capabilities"];

const col = createColumnHelper<RosterNode>();
/** Does not apply to this node. */
const NONE = "—";
const roundsText = (n: RosterNode) =>
  n.leave_round !== null && n.leave_round !== undefined
    ? `${String(n.join_round)}–${String(n.leave_round - 1)}`
    : n.join_round > 0
      ? `from ${String(n.join_round)}`
      : "all";

function nodeColumns(caps: Capabilities) {
  const label = (id: string | null | undefined) =>
    id ? (caps.attacks.find((a) => a.id === id)?.label ?? id) : NONE;
  const quiet = (v: string) => (v === NONE ? <span className="text-ink-subtle">{NONE}</span> : v);
  return [
    col.accessor("designated_role", {
      header: "Role",
      cell: (c) => <RoleRing kind={c.getValue()} showLabel />,
    }),
    col.accessor("node_id", { header: "Node", meta: { mono: true, name: true } }),
    col.accessor((n) => label(n.profile?.attack), {
      id: "attack",
      header: "Attack",
      cell: (c) => quiet(c.getValue()),
    }),
    col.accessor((n) => n.profile?.ring_id ?? NONE, {
      id: "ring",
      header: "Ring",
      meta: { mono: true },
      cell: (c) => quiet(c.getValue()),
    }),
    col.accessor(roundsText, { id: "rounds", header: "Rounds" }),
    col.accessor(
      (n) => (n.designated_role === "malicious" ? String(n.profile?.start_round ?? 0) : NONE),
      {
        id: "start",
        header: "Attacks from",
        meta: { numeric: true },
        cell: (c) => quiet(c.getValue()),
      },
    ),
    col.accessor((n) => n.profile?.sample_count ?? null, {
      id: "samples",
      header: "Samples",
      meta: { numeric: true },
      cell: (c) => formatCount(c.getValue()),
    }),
    col.accessor(
      (n) =>
        n.profile?.data_profile?.kind === "dirichlet"
          ? `skew α ${String(n.profile.data_profile.alpha)}`
          : "IID",
      { id: "data", header: "Data" },
    ),
  ];
}

/** The settings that the form holds; the mode is saved at once. */
interface Fields {
  name: string;
  rounds: number | null;
  seed: number | null;
}
const sameSettings = (a: Fields, b: Fields) =>
  a.name === b.name && a.rounds === b.rounds && a.seed === b.seed;

function SettingsPanel({ scenario, caps }: { scenario: Scenario; caps: Capabilities }) {
  const patch = usePatchScenario(scenario.id);
  const dup = useDuplicateScenario();
  const del = useDeleteScenario();
  const start = useStartSession();
  const compare = useCreateComparison();
  const navigate = useNavigate();
  const can = useCan();
  const editable = can("patchScenario");
  const [importing, setImporting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  /** The scenario that the fields below were filled from; a save says that it changes this one. */
  const [read, setRead] = useState(scenario);
  /** The scenario as it was read before the last save. */
  const [before, setBefore] = useState(scenario);
  const [name, setName] = useState(scenario.name);
  const [rounds, setRounds] = useState<number | null>(scenario.rounds);
  const [seed, setSeed] = useState<number | null>(scenario.seed);
  const { rounds: maxRounds, seed: seeds, name_chars: maxName } = caps.studio.limits;
  const roundsError =
    rounds === null || Number.isNaN(rounds) || !Number.isInteger(rounds)
      ? "Enter a whole number"
      : rounds < 1 || rounds > maxRounds
        ? `1 to ${String(maxRounds)}`
        : undefined;
  const seedError =
    seed === null || !Number.isInteger(seed) || seed < seeds.min || seed > seeds.max
      ? `A whole number, ${String(seeds.min)} to ${String(seeds.max)}`
      : undefined;
  const dirty = !sameSettings({ name, rounds, seed }, read);
  const fill = (sc: Scenario) => {
    setRead(sc);
    setName(sc.name);
    setRounds(sc.rounds);
    setSeed(sc.seed);
  };
  // The scenario moved on: by a node, by this form, or by somebody else. What is typed here and not
  // saved stays; the API refuses it if somebody changed the settings meanwhile.
  if (scenario.revision !== read.revision) {
    if (!dirty || sameSettings({ name: name.trim(), rounds, seed }, scenario)) fill(scenario);
    else if (sameSettings(scenario, read)) setRead(scenario);
  }
  const save = (change: ScenarioPatch, of: Scenario = read) => {
    setBefore(of);
    patch.mutate({ ...change, expected_revision: of.revision });
  };
  const conflict = patch.error?.slug === "scenario-changed";
  const err: ApiError | null =
    (conflict ? null : patch.error) ?? dup.error ?? start.error ?? compare.error;
  const fileLink = buttonClass("secondary", "sm");
  return (
    <Panel title="Scenario">
      <form
        aria-label="Scenario settings"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (roundsError || seedError || name.trim() === "") return;
          save({ name: name.trim(), rounds: rounds ?? 1, seed: seed ?? 0 });
        }}
      >
        <fieldset disabled={!editable} className="space-y-4">
          <TextField
            label="Name"
            mono={false}
            maxLength={maxName}
            value={name}
            onChange={setName}
            error={name.trim() === "" ? "Required" : undefined}
          />
          <ChoiceField
            label="Mode"
            hint={
              scenario.mode === "synthetic"
                ? `Generated updates. A round takes well under a second. Up to ${String(caps.studio.limits.synthetic_nodes)} nodes.`
                : `Trains a LoRA adapter per node, minutes per round. Up to ${String(caps.studio.limits.real_nodes)} nodes.`
            }
            value={scenario.mode}
            onChange={(v) => {
              save({ mode: v as Scenario["mode"] });
            }}
            options={caps.studio.modes.map((m) => ({ value: m, label: MODE_LABEL[m] }))}
          />
          <div className="grid grid-cols-2 gap-3">
            <NumberField
              label="Rounds"
              value={rounds}
              onChange={setRounds}
              min={1}
              max={maxRounds}
              step={1}
              error={roundsError}
            />
            <NumberField
              label="Seed"
              value={seed}
              onChange={setSeed}
              min={seeds.min}
              max={seeds.max}
              step={1}
              error={seedError}
            />
          </div>
          {editable && (
            <Button
              type="submit"
              size="sm"
              className="w-full"
              disabled={!dirty}
              loading={patch.isPending}
            >
              Save
            </Button>
          )}
        </fieldset>
      </form>
      {conflict && (
        <SaveConflict
          read={before}
          now={scenario}
          onLoad={() => {
            fill(scenario);
            patch.reset();
          }}
          onSave={() => {
            save(patch.variables ?? {}, scenario);
          }}
        />
      )}
      <Can op="startStudioSession">
        <div className="mt-4 space-y-2 border-t border-border pt-4">
          <Button
            variant="primary"
            className="w-full"
            disabled={scenario.n_nodes === 0}
            loading={start.isPending}
            onClick={() => {
              start.mutate(scenario.id, {
                onSuccess: (s) => {
                  void navigate(`/studio/sessions/${s.id}`);
                },
              });
            }}
          >
            <Play aria-hidden className="size-4" />
            Start session
          </Button>
          <Button
            className="w-full"
            disabled={scenario.n_nodes === 0}
            loading={compare.isPending}
            title="Run this scenario through FedAvg, median, trimmed mean and the firewall with trimmed mean, on the identical roster and seed"
            onClick={() => {
              compare.mutate(
                { scenario_id: scenario.id },
                {
                  onSuccess: (c) => {
                    void navigate(`/studio/comparisons/${c.id}`);
                  },
                },
              );
            }}
          >
            <GitCompare aria-hidden className="size-4" />
            Compare aggregators
          </Button>
          {scenario.n_nodes === 0 && (
            <p className="text-xs text-ink-muted">Add at least one node to start a session.</p>
          )}
        </div>
      </Can>
      <div className="mt-4 grid grid-cols-2 gap-2 border-t border-border pt-4">
        <p className="col-span-2 text-sm text-ink-muted">Scenario file</p>
        <Can
          op="exportScenario"
          fallback={
            <span className="col-span-2 text-sm text-ink-muted">Analyst role or higher</span>
          }
        >
          <a className={fileLink} href={scenarioExportUrl(scenario.id)} download>
            Export YAML
          </a>
        </Can>
        <Can op="reimportScenario">
          <Button
            size="sm"
            onClick={() => {
              setImporting(true);
            }}
          >
            Re-import…
          </Button>
        </Can>
        <Can op="startStudioSession">
          <Button
            size="sm"
            loading={dup.isPending}
            onClick={() => {
              dup.mutate(scenario.id, {
                onSuccess: (s) => {
                  void navigate(`/studio/scenarios/${s.id}`);
                },
              });
            }}
          >
            Duplicate
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={() => {
              del.reset();
              setDeleting(true);
            }}
          >
            Delete
          </Button>
        </Can>
        <DeleteScenarioDialog
          scenario={scenario}
          open={deleting}
          onOpenChange={setDeleting}
          pending={del.isPending}
          error={del.error}
          onDelete={() => {
            del.mutate(scenario.id, {
              onSuccess: () => {
                void navigate("/studio");
                toast(`Scenario “${scenario.name}” deleted.`);
              },
            });
          }}
        />
        <ImportDialog
          open={importing}
          onOpenChange={setImporting}
          scenarioId={scenario.id}
          onDone={fill}
        />
      </div>
      {err !== null && (
        <div className="mt-3">
          <ErrorState error={err} />
        </div>
      )}
    </Panel>
  );
}

/** The network at a glance, above its roster: drawn node by node, with its counts beside it. */
function CompositionPanel({ scenario }: { scenario: Scenario }) {
  const honest = scenario.n_nodes - scenario.n_malicious;
  const share = scenario.n_nodes === 0 ? null : scenario.n_malicious / scenario.n_nodes;
  const rings = Object.entries(scenario.rings).sort(([a], [b]) => a.localeCompare(b));
  const loners = scenario.nodes.filter(
    (n) => n.designated_role === "malicious" && !n.profile?.ring_id,
  ).length;
  return (
    <Panel
      title="Composition"
      description="Designated role (you assigned). The firewall never sees it: it gets each node's update and id only."
    >
      <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
        <RoleMix honest={honest} malicious={scenario.n_malicious} />
        <Readings>
          <Reading name="Nodes" mono>
            <span data-testid="n-nodes">{formatCount(scenario.n_nodes)}</span>
          </Reading>
          <Reading name={<RoleRing kind="honest" showLabel size={12} />} mono>
            {formatCount(honest)}
          </Reading>
          <Reading name={<RoleRing kind="malicious" showLabel size={12} />} mono>
            <span data-testid="n-malicious">{formatCount(scenario.n_malicious)}</span>
          </Reading>
          <Reading name="Malicious share" mono>
            {share === null ? "—" : formatRate(share)}
          </Reading>
          {rings.map(([ring, n]) => (
            <Reading key={ring} name={<span className="font-mono">{ring}</span>} mono>
              {plural(n, "member")}
            </Reading>
          ))}
          {loners > 0 && (
            <Reading name="Acting alone" mono>
              {formatCount(loners)}
            </Reading>
          )}
        </Readings>
      </div>
    </Panel>
  );
}

function suggestId(nodes: readonly RosterNode[]): string {
  const used = new Set(nodes.map((n) => n.node_id));
  for (let i = nodes.length + 1; ; i++) {
    const id = `node-${String(i).padStart(2, "0")}`;
    if (!used.has(id)) return id;
  }
}

function NodesPanel({ scenario, caps }: { scenario: Scenario; caps: Capabilities }) {
  const add = useAddNode(scenario.id);
  const bulk = useBulkNodes(scenario.id);
  const patch = usePatchNode(scenario.id);
  const del = useDeleteNode(scenario.id);
  const [drawer, setDrawer] = useState<{ editing: RosterNode | null } | null>(null);
  const [bulkRole, setBulkRole] = useState<Role | null>(null);
  const editable = useCan()("patchScenarioNode");
  const options: StudioOptions = {
    caps,
    mode: scenario.mode,
    rounds: scenario.rounds,
    takenIds: scenario.nodes.map((n) => n.node_id),
    editing: drawer?.editing?.node_id,
  };
  const columns = useMemo(() => nodeColumns(caps), [caps]);
  const full = scenario.n_nodes >= maxNodes(caps, scenario.mode);
  const nodeError: ApiError | null = drawer?.editing ? (patch.error ?? del.error) : add.error;
  return (
    <Panel
      title="Nodes"
      description={`${formatCount(scenario.n_nodes)} of at most ${formatCount(maxNodes(caps, scenario.mode))}.${editable ? " Select a node to edit it." : ""}`}
      actions={
        editable && (
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              disabled={full}
              onClick={() => {
                add.reset();
                setDrawer({ editing: null });
              }}
            >
              <Plus aria-hidden className="size-4" />
              Add node
            </Button>
            <Button
              size="sm"
              disabled={full}
              onClick={() => {
                bulk.reset();
                setBulkRole("honest");
              }}
            >
              <Users aria-hidden className="size-4" />
              Add honest nodes
            </Button>
            <Button
              size="sm"
              disabled={full}
              onClick={() => {
                bulk.reset();
                setBulkRole("malicious");
              }}
            >
              <Users aria-hidden className="size-4" />
              Add Sybil ring
            </Button>
          </div>
        )
      }
    >
      {scenario.nodes.length === 0 ? (
        <EmptyState
          icon={Users}
          message="No nodes yet: add honest nodes, then a Sybil ring, or add nodes one by one."
        />
      ) : (
        <div className="space-y-3">
          <DataTable
            className="-mx-4"
            label="Scenario nodes"
            data={scenario.nodes}
            columns={columns}
            getRowId={(n) => n.node_id}
            selectedId={drawer?.editing?.node_id ?? null}
            {...(editable
              ? {
                  onRowActivate: (n: RosterNode) => {
                    patch.reset();
                    del.reset();
                    setDrawer({ editing: n });
                  },
                }
              : {})}
            density="compact"
          />
          <SourceLine source={{ endpoint: `GET ${STUDIO_API}/scenarios/${scenario.id}` }} />
        </div>
      )}
      <NodeDrawer
        open={drawer !== null}
        onOpenChange={(o) => {
          if (!o) setDrawer(null);
        }}
        options={options}
        nodes={scenario.nodes}
        editing={drawer?.editing ?? null}
        suggestedId={suggestId(scenario.nodes)}
        pending={add.isPending || patch.isPending}
        error={nodeError}
        onSubmit={(node) => {
          const done = {
            onSuccess: () => {
              setDrawer(null);
            },
          };
          if (drawer?.editing) {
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
              done,
            );
          } else {
            add.mutate(node, done);
          }
        }}
        {...(drawer?.editing
          ? {
              onDelete: () => {
                const id = drawer.editing?.node_id;
                if (id)
                  del.mutate(id, {
                    onSuccess: () => {
                      setDrawer(null);
                    },
                  });
              },
            }
          : {})}
      />
      <BulkNodesDialog
        open={bulkRole !== null}
        onOpenChange={(o) => {
          if (!o) setBulkRole(null);
        }}
        kind={bulkRole ?? "honest"}
        options={options}
        existing={scenario.n_nodes}
        ringId={nextRingId(scenario.nodes)}
        pending={bulk.isPending}
        error={bulk.error}
        onSubmit={(body) => {
          bulk.mutate(body, {
            onSuccess: () => {
              setBulkRole(null);
            },
          });
        }}
      />
    </Panel>
  );
}

export default function ScenarioBuilderPage() {
  const { scenarioId = "" } = useParams();
  const scenario = useScenario(scenarioId);
  const caps = useCapabilities();
  const title = scenario.data?.name ?? "Scenario";
  return (
    <>
      <PageHeader
        kind="Scenario"
        title={title}
        description="Build the network: who takes part, which nodes you designate malicious, and how they attack."
        trail={[{ label: "Studio", to: "/studio" }]}
      />
      <QueryState query={scenario}>
        {(sc) => (
          <QueryState query={caps}>
            {(c) => (
              <div className="space-y-6">
                {sc.warnings.length > 0 && (
                  <Banner tone="warning" title="Check this scenario">
                    {sc.warnings.map((w) => (
                      <span key={w} className="block">
                        {w}
                      </span>
                    ))}
                  </Banner>
                )}
                <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
                  <div className="xl:col-span-3">
                    <SettingsPanel key={sc.id} scenario={sc} caps={c} />
                  </div>
                  <div className="min-w-0 space-y-6 xl:col-span-9">
                    <CompositionPanel scenario={sc} />
                    <NodesPanel scenario={sc} caps={c} />
                  </div>
                </div>
              </div>
            )}
          </QueryState>
        )}
      </QueryState>
    </>
  );
}
