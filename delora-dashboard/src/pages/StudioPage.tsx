/**
 * Studio (I-30): build a network node by node and run it round by round.
 *
 * Tabs (?mode=): Scenarios (your scenarios, the presets gallery, and import of a scenario file),
 * Sessions (runs of a scenario; each opens the live run console), Comparisons (one scenario run
 * through several aggregators, I-32) and Quick run (the Detection Lab of I-21; /lab redirects
 * here).
 * The Studio shares the lab switch: with DELORA_LAB_ENABLED off the API answers 403 and this page
 * says how to turn it on. Designated roles are kept by the Studio only; the firewall never sees
 * them, and every Studio run is labelled simulated.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { FileUp, GitCompare, Layers, ListVideo, Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

import type { Schemas } from "../api/client";
import {
  LIST_MOST,
  LIST_STEP,
  STUDIO_API,
  type ListLength,
  useCapabilities,
  useComparisons,
  useCreateScenario,
  useInstantiatePreset,
  useScenarios,
  useStudioPresets,
  useStudioSessions,
} from "../api/queries";
import { PageHeader } from "../components/shell/PageHeader";
import { Banner } from "../components/shared/Banner";
import { CopyCommand } from "../components/shared/CopyCommand";
import { EmptyState } from "../components/shared/EmptyState";
import { ErrorState } from "../components/shared/ErrorState";
import { QueryState } from "../components/shared/QueryState";
import { SimulatedTag } from "../components/shared/SimulatedTag";
import { SourceLine } from "../components/shared/SourceLine";
import { Can } from "../components/account/Can";
import { defaultMode } from "../components/lab/labDefaults";
import { ImportDialog } from "../components/studio/ImportDialog";
import { MoreRows } from "../components/studio/MoreRows";
import { RoleMix } from "../components/studio/RoleMix";
import { RoundTicks } from "../components/studio/RoundTicks";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { TabPanel, Tabs } from "../design/primitives/Tabs";
import { formatCount, formatDate, formatMoment, formatTime, plural } from "../lib/format";
import { QuickRun } from "./LabPage";

type ScenarioSummary = Schemas["ScenarioSummary"];
type Session = Schemas["Session"];
type Preset = Schemas["Preset"];
type Comparison = Schemas["Comparison"];

const TABS = [
  { value: "scenarios", label: "Scenarios" },
  { value: "sessions", label: "Sessions" },
  { value: "comparisons", label: "Comparisons" },
  { value: "quick", label: "Quick run" },
] as const;
type Tab = (typeof TABS)[number]["value"];

export const SESSION_STATUS: Record<Session["status"], string> = {
  ready: "Ready",
  queued: "Queued",
  running: "Running",
  pausing: "Pausing",
  paused: "Paused",
  stopping: "Stopping",
  stopped: "Stopped",
  finished: "Finished",
  failed: "Failed",
};

export const MODE_LABEL: Record<ScenarioSummary["mode"], string> = {
  real: "Real (LoRA training)",
  synthetic: "Fast preview (synthetic)",
};

/** The same in a table, where the column's name is "Mode". */
export const MODE_SHORT: Record<ScenarioSummary["mode"], string> = {
  real: "Real training",
  synthetic: "Fast preview",
};

/** A session that a worker is on, or that waits for one. */
export const SESSION_ACTIVE: ReadonlySet<Session["status"]> = new Set([
  "queued",
  "running",
  "pausing",
  "stopping",
] as const);

/** A date and time in the reader's zone, to the minute; with seconds and in UTC on hover. */
function When({ utc }: { utc: string }) {
  return <span title={formatTime(utc).utc}>{formatMoment(utc)}</span>;
}

const sc = createColumnHelper<ScenarioSummary>();
const scenarioColumns = [
  sc.accessor("name", {
    header: "Scenario",
    // Beside the presets the name gives way, so that the last column stays on screen.
    meta: { name: true, className: "min-[1400px]:max-[1599px]:max-w-44" },
  }),
  sc.accessor("mode", { header: "Mode", cell: (c) => MODE_SHORT[c.getValue()] }),
  sc.accessor("n_nodes", { header: "Nodes", meta: { numeric: true } }),
  sc.accessor("n_malicious", { header: "Malicious", meta: { numeric: true } }),
  sc.accessor((s) => Object.keys(s.rings).length, {
    id: "rings",
    header: "Rings",
    meta: { numeric: true },
  }),
  sc.accessor("rounds", { header: "Rounds", meta: { numeric: true } }),
  sc.accessor("updated_utc", {
    header: "Updated",
    // Beside the presets there is room for the date alone; the hover text has the time.
    cell: (c) => (
      <>
        <span className="min-[1400px]:max-[1599px]:hidden">
          <When utc={c.getValue()} />
        </span>
        <span
          className="hidden min-[1400px]:max-[1599px]:inline"
          title={formatTime(c.getValue()).local}
        >
          {formatDate(c.getValue())}
        </span>
      </>
    ),
  }),
];

const ss = createColumnHelper<Session>();
const sessionColumns = [
  ss.accessor("name", { header: "Scenario", meta: { name: true } }),
  ss.accessor("id", { header: "Session", meta: { mono: true } }),
  ss.accessor("status", { header: "Status", cell: (c) => SESSION_STATUS[c.getValue()] }),
  ss.accessor((s) => (s.rounds === 0 ? 0 : s.current_round / s.rounds), {
    id: "progress",
    header: "Rounds run",
    cell: (c) => {
      const s = c.row.original;
      return (
        <span className="flex items-center gap-3">
          <RoundTicks
            className="w-24"
            done={s.current_round}
            total={s.rounds}
            running={SESSION_ACTIVE.has(s.status)}
          />
          <span className="font-mono text-sm">{`${String(s.current_round)} / ${String(s.rounds)}`}</span>
        </span>
      );
    },
  }),
  ss.accessor((s) => s.nodes.length, { id: "nodes", header: "Nodes", meta: { numeric: true } }),
  ss.accessor((s) => s.comparison?.arm ?? "", {
    id: "arm",
    header: "Comparison arm",
    meta: { mono: true },
    cell: (c) => (c.getValue() === "" ? <span className="text-ink-subtle">—</span> : c.getValue()),
  }),
  ss.accessor("created_utc", { header: "Started", cell: (c) => <When utc={c.getValue()} /> }),
];

export const COMPARISON_STATUS: Record<Comparison["status"], string> = {
  running: "Running",
  finished: "Finished",
  stopped: "Stopped",
  failed: "Failed",
  partial: "Partly run",
};

const cc = createColumnHelper<Comparison>();
const comparisonColumns = [
  cc.accessor("name", { header: "Scenario", meta: { name: true } }),
  cc.accessor("id", { header: "Comparison", meta: { mono: true } }),
  cc.accessor("status", { header: "Status", cell: (c) => COMPARISON_STATUS[c.getValue()] }),
  cc.accessor("mode", { header: "Mode", cell: (c) => MODE_SHORT[c.getValue()] }),
  cc.accessor((c) => c.arms.length, { id: "arms", header: "Arms", meta: { numeric: true } }),
  cc.accessor("n_nodes", { header: "Nodes", meta: { numeric: true } }),
  cc.accessor("created_utc", { header: "Started", cell: (c) => <When utc={c.getValue()} /> }),
];

/** One preset: what it is, the network drawn node by node, and the button that copies it. */
function PresetCell({ preset, mode }: { preset: Preset; mode: "real" | "synthetic" }) {
  const create = useInstantiatePreset();
  const navigate = useNavigate();
  return (
    <li className="flex flex-col border-t border-l border-border px-4 py-3 min-[1400px]:py-2.5">
      <h3 className="text-base font-medium">{preset.name}</h3>
      <p className="mb-3 flex-1 text-sm text-ink-muted min-[1400px]:mb-1.5">
        {preset.description}
        {!preset.available && preset.milestone !== null && (
          <> Not available: {preset.milestone.replace(/\.$/, "")}.</>
        )}
      </p>
      <div className="flex items-end justify-between gap-x-4 gap-y-3 max-sm:flex-wrap">
        <div>
          <RoleMix
            className="-ml-0.5"
            honest={preset.n_nodes - preset.n_malicious}
            malicious={preset.n_malicious}
          />
          <p className="mt-1.5 text-xs text-ink-muted">
            {plural(preset.n_nodes, "node")}, {formatCount(preset.n_malicious)} malicious,{" "}
            {plural(preset.rounds, "round")}
          </p>
        </div>
        <Can op="instantiateStudioPreset">
          <Button
            size="sm"
            className="shrink-0"
            disabled={!preset.available}
            loading={create.isPending}
            aria-label={`Use preset ${preset.name}`}
            onClick={() => {
              create.mutate(
                { preset: preset.id, mode },
                {
                  onSuccess: (s) => {
                    void navigate(`/studio/scenarios/${s.id}`);
                  },
                },
              );
            }}
          >
            Use preset
          </Button>
        </Can>
      </div>
      {create.error !== null && <ErrorState error={create.error} />}
    </li>
  );
}

/**
 * The header and ten and a half rows: a longer list scrolls inside the table, so that the presets
 * below it stay in reach, and the half row shows that there is more.
 */
const SCENARIO_BOX_PX = 414;

function Source({ path }: { path: string }) {
  return <SourceLine source={{ endpoint: `GET ${STUDIO_API}/${path}` }} />;
}

/** The length of the open list, kept in the address: Back from an entry finds its row again. */
function useListLength(): [ListLength, (rows: ListLength) => void] {
  const [params, setParams] = useSearchParams();
  const raw = params.get("rows");
  const n = Number(raw);
  const known =
    raw === "all" ? raw : n > 0 && n <= LIST_MOST && n % LIST_STEP === 0 ? n : LIST_STEP;
  const set = (rows: ListLength) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set("rows", String(rows));
        return next;
      },
      { replace: true },
    );
  };
  return [known, set];
}

function ScenariosTab() {
  const caps = useCapabilities();
  // Real LoRA training unless this host cannot train the configured model (decision 2026-12-17).
  const mode = defaultMode(caps.data);
  const [rows, setRows] = useListLength();
  const scenarios = useScenarios(rows);
  const presets = useStudioPresets();
  const create = useCreateScenario();
  const navigate = useNavigate();
  const [importing, setImporting] = useState(false);
  const open = (id: string) => {
    void navigate(`/studio/scenarios/${id}`);
  };
  return (
    // Beside each other where both fit, so that a preset is in reach without scrolling.
    <div className="grid grid-cols-1 items-start gap-5 min-[1400px]:grid-cols-[minmax(0,1fr)_376px]">
      <Panel
        className="min-w-0"
        title="Your scenarios"
        description="A scenario is a network you build node by node. Open one to edit it or start a session."
        actions={
          <Can op="createScenario">
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                onClick={() => {
                  setImporting(true);
                }}
              >
                <FileUp aria-hidden className="size-4" />
                Import scenario
              </Button>
              <Button
                size="sm"
                variant="primary"
                loading={create.isPending}
                onClick={() => {
                  create.mutate(
                    { name: "Untitled scenario", mode },
                    {
                      onSuccess: (s) => {
                        open(s.id);
                      },
                    },
                  );
                }}
              >
                <Plus aria-hidden className="size-4" />
                New scenario
              </Button>
            </div>
          </Can>
        }
      >
        <ImportDialog
          open={importing}
          onOpenChange={setImporting}
          onDone={(s) => {
            open(s.id);
          }}
        />
        {create.error !== null && <ErrorState error={create.error} />}
        <QueryState
          query={scenarios}
          loadingView={<TableSkeleton className="-mx-4" rows={4} columns={5} />}
          empty={(d) => d.items.length === 0}
          emptyView={
            <EmptyState
              icon={Layers}
              message="No scenarios yet: start from a preset, or create an empty one."
            />
          }
        >
          {(d) => (
            <div className="space-y-3">
              <DataTable
                className="-mx-4"
                label="Scenarios"
                maxHeight={SCENARIO_BOX_PX}
                data={d.items}
                columns={scenarioColumns}
                getRowId={(s) => s.id}
                onRowActivate={(s) => {
                  open(s.id);
                }}
              />
              <MoreRows query={scenarios} rows={rows} onRows={setRows} />
              <Source path="scenarios" />
            </div>
          )}
        </QueryState>
      </Panel>
      <Panel
        className="min-w-0"
        title="Presets"
        description="Ready-made networks, one ring per node; each creates a scenario you can edit."
        actions={
          mode === "synthetic" ? (
            <SimulatedTag
              label="Preview"
              title="This host cannot train the configured model, so a preset opens as a fast synthetic preview"
            />
          ) : undefined
        }
        bodyClassName="overflow-hidden rounded-b-md pt-2"
      >
        <QueryState
          query={presets}
          loadingView={<TableSkeleton rows={9} columns={3} />}
          frame={(content) => <div className="px-4 pb-4">{content}</div>}
        >
          {(d) => (
            <ul className="-mb-px -ml-px grid grid-cols-1 md:max-[1399px]:grid-cols-2">
              {d.items.map((p) => (
                <PresetCell key={p.id} preset={p} mode={mode} />
              ))}
            </ul>
          )}
        </QueryState>
      </Panel>
    </div>
  );
}

function SessionsTab() {
  const [rows, setRows] = useListLength();
  const sessions = useStudioSessions(rows);
  const navigate = useNavigate();
  return (
    <Panel
      title="Sessions"
      description="Each session runs a frozen copy of a scenario, round by round. Newest first."
    >
      <QueryState
        query={sessions}
        loadingView={<TableSkeleton className="-mx-4" rows={6} columns={7} />}
        empty={(d) => d.items.length === 0}
        emptyView={
          <EmptyState
            icon={ListVideo}
            message="No sessions yet: open a scenario and start a session."
          />
        }
      >
        {(d) => (
          <div className="space-y-3">
            <DataTable
              className="-mx-4"
              label="Studio sessions"
              data={d.items}
              columns={sessionColumns}
              getRowId={(s) => s.id}
              onRowActivate={(s) => {
                void navigate(`/studio/sessions/${s.id}`);
              }}
            />
            <MoreRows query={sessions} rows={rows} onRows={setRows} />
            <Source path="sessions" />
          </div>
        )}
      </QueryState>
    </Panel>
  );
}

function ComparisonsTab() {
  const [rows, setRows] = useListLength();
  const comparisons = useComparisons(rows);
  const navigate = useNavigate();
  return (
    <Panel
      title="Comparisons"
      description="One scenario, one roster and one seed, run through several aggregators side by side. Start one from a scenario. Newest first."
    >
      <QueryState
        query={comparisons}
        loadingView={<TableSkeleton className="-mx-4" rows={6} columns={7} />}
        empty={(d) => d.items.length === 0}
        emptyView={
          <EmptyState
            icon={GitCompare}
            message="No comparisons yet: open a scenario and choose Compare aggregators."
          />
        }
      >
        {(d) => (
          <div className="space-y-3">
            <DataTable
              className="-mx-4"
              label="Comparisons"
              data={d.items}
              columns={comparisonColumns}
              getRowId={(c) => c.id}
              onRowActivate={(c) => {
                void navigate(`/studio/comparisons/${c.id}`);
              }}
            />
            <MoreRows query={comparisons} rows={rows} onRows={setRows} />
            <Source path="comparisons" />
          </div>
        )}
      </QueryState>
    </Panel>
  );
}

function Disabled({ detail, requestId }: { detail: string; requestId: string | null }) {
  return (
    <Panel title="The Studio is disabled">
      <div className="space-y-3">
        <p className="text-base">{detail}</p>
        <CopyCommand command="DELORA_LAB_ENABLED=1 make api" />
        {requestId !== null && (
          <p className="font-mono text-xs text-ink-muted">request {requestId}</p>
        )}
      </div>
    </Panel>
  );
}

export default function StudioPage() {
  const [params, setParams] = useSearchParams();
  const raw = params.get("mode");
  const tab: Tab = TABS.some((t) => t.value === raw) ? (raw as Tab) : "scenarios";
  const [rows] = useListLength();
  const scenarios = useScenarios(tab === "scenarios" ? rows : LIST_STEP);
  const setTab = (value: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.delete("rows");
      if (value === "scenarios") next.delete("mode");
      else next.set("mode", value);
      return next;
    });
  };
  const disabled = scenarios.isError && scenarios.error.status === 403 ? scenarios.error : null;
  return (
    <>
      <PageHeader
        title="Studio"
        description="Build a network node by node, then run it round by round through the real firewall."
      />
      {tab !== "quick" && (
        <Banner tone="simulated" title="Studio runs are not results">
          Every node, role and attack here is one you designated; the simulator produces the
          updates. Roles stay in the Studio database and never reach the firewall.
        </Banner>
      )}
      <Tabs label="Studio" value={tab} onValueChange={setTab} items={TABS}>
        <TabPanel value="scenarios">
          {disabled ? (
            <Disabled detail={disabled.detail} requestId={disabled.requestId} />
          ) : (
            <ScenariosTab />
          )}
        </TabPanel>
        <TabPanel value="sessions">
          {disabled ? (
            <Disabled detail={disabled.detail} requestId={disabled.requestId} />
          ) : (
            <SessionsTab />
          )}
        </TabPanel>
        <TabPanel value="comparisons">
          {disabled ? (
            <Disabled detail={disabled.detail} requestId={disabled.requestId} />
          ) : (
            <ComparisonsTab />
          )}
        </TabPanel>
        <TabPanel value="quick">
          <QuickRun />
        </TabPanel>
      </Tabs>
    </>
  );
}
