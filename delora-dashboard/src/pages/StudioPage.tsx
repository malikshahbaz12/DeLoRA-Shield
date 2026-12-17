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
import { FileUp, FlaskConical, GitCompare, Layers, Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

import type { Schemas } from "../api/client";
import {
  STUDIO_API,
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
import { Can } from "../components/account/Can";
import { defaultMode } from "../components/lab/labForm";
import { ImportDialog } from "../components/studio/ImportDialog";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { TabPanel, Tabs } from "../design/primitives/Tabs";
import { formatCount, formatTime } from "../lib/format";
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

const sc = createColumnHelper<ScenarioSummary>();
const scenarioColumns = [
  sc.accessor("name", { header: "Scenario" }),
  sc.accessor("mode", { header: "Mode", cell: (c) => MODE_LABEL[c.getValue()] }),
  sc.accessor("n_nodes", { header: "Nodes", meta: { numeric: true } }),
  sc.accessor("n_malicious", { header: "Malicious", meta: { numeric: true } }),
  sc.accessor((s) => Object.keys(s.rings).length, {
    id: "rings",
    header: "Rings",
    meta: { numeric: true },
  }),
  sc.accessor("rounds", { header: "Rounds", meta: { numeric: true } }),
  sc.accessor("updated_utc", { header: "Updated", cell: (c) => formatTime(c.getValue()).local }),
];

const ss = createColumnHelper<Session>();
const sessionColumns = [
  ss.accessor("id", { header: "Session", meta: { mono: true } }),
  ss.accessor("name", { header: "Scenario" }),
  ss.accessor("status", { header: "Status", cell: (c) => SESSION_STATUS[c.getValue()] }),
  ss.accessor((s) => `${String(s.current_round)} / ${String(s.rounds)}`, {
    id: "progress",
    header: "Rounds run",
    meta: { numeric: true },
  }),
  ss.accessor((s) => s.nodes.length, { id: "nodes", header: "Nodes", meta: { numeric: true } }),
  ss.accessor((s) => s.comparison?.arm ?? "", {
    id: "arm",
    header: "Comparison arm",
    meta: { mono: true },
  }),
  ss.accessor("created_utc", { header: "Started", cell: (c) => formatTime(c.getValue()).local }),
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
  cc.accessor("id", { header: "Comparison", meta: { mono: true } }),
  cc.accessor("name", { header: "Scenario" }),
  cc.accessor("status", { header: "Status", cell: (c) => COMPARISON_STATUS[c.getValue()] }),
  cc.accessor("mode", { header: "Mode", cell: (c) => MODE_LABEL[c.getValue()] }),
  cc.accessor((c) => c.arms.length, { id: "arms", header: "Arms", meta: { numeric: true } }),
  cc.accessor("n_nodes", { header: "Nodes", meta: { numeric: true } }),
  cc.accessor("created_utc", { header: "Started", cell: (c) => formatTime(c.getValue()).local }),
];

function PresetCard({ preset, mode }: { preset: Preset; mode: "real" | "synthetic" }) {
  const create = useInstantiatePreset();
  const navigate = useNavigate();
  return (
    <li className="flex flex-col gap-2 rounded-md border border-border bg-surface p-3">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-base font-medium">{preset.name}</h3>
        {mode === "synthetic" && (
          <SimulatedTag
            label="Preview"
            title="This host cannot train the configured model, so the preset opens as a fast synthetic preview"
          />
        )}
      </div>
      <p className="flex-1 text-sm text-ink-muted">{preset.description}</p>
      <p className="font-mono text-xs text-ink-muted">
        {formatCount(preset.n_nodes)} nodes · {formatCount(preset.n_malicious)} malicious ·{" "}
        {formatCount(preset.rounds)} rounds
      </p>
      {!preset.available && preset.milestone !== null && (
        <p className="text-xs text-ink-muted">{preset.milestone}</p>
      )}
      <Can op="instantiateStudioPreset">
        <Button
          size="sm"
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
      {create.error !== null && <ErrorState error={create.error} />}
    </li>
  );
}

function ScenariosTab() {
  const caps = useCapabilities();
  // Real LoRA training unless this host cannot train the configured model (decision 2026-12-17).
  const mode = defaultMode(caps.data);
  const scenarios = useScenarios();
  const presets = useStudioPresets();
  const create = useCreateScenario();
  const navigate = useNavigate();
  const [importing, setImporting] = useState(false);
  const open = (id: string) => {
    void navigate(`/studio/scenarios/${id}`);
  };
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
      <div className="xl:col-span-7">
        <Panel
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
            empty={(d) => d.items.length === 0}
            emptyView={
              <EmptyState
                icon={Layers}
                message="No scenarios yet: start from a preset, or create an empty one."
              />
            }
          >
            {(d) => (
              <DataTable
                label="Scenarios"
                data={d.items}
                columns={scenarioColumns}
                getRowId={(s) => s.id}
                onRowActivate={(s) => {
                  open(s.id);
                }}
                caption={
                  <span className="text-xs text-ink-muted">Source: GET {STUDIO_API}/scenarios</span>
                }
              />
            )}
          </QueryState>
        </Panel>
      </div>
      <div className="xl:col-span-5">
        <Panel
          title="Presets"
          description="Ready-made networks; each creates a scenario you can edit."
        >
          <QueryState query={presets}>
            {(d) => (
              <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
                {d.items.map((p) => (
                  <PresetCard key={p.id} preset={p} mode={mode} />
                ))}
              </ul>
            )}
          </QueryState>
        </Panel>
      </div>
    </div>
  );
}

function SessionsTab() {
  const sessions = useStudioSessions();
  const navigate = useNavigate();
  return (
    <Panel
      title="Sessions"
      description="Each session runs a frozen copy of a scenario, round by round. Newest first."
    >
      <QueryState
        query={sessions}
        empty={(d) => d.items.length === 0}
        emptyView={
          <EmptyState
            icon={FlaskConical}
            message="No sessions yet: open a scenario and start a session."
          />
        }
      >
        {(d) => (
          <DataTable
            label="Studio sessions"
            data={d.items}
            columns={sessionColumns}
            getRowId={(s) => s.id}
            onRowActivate={(s) => {
              void navigate(`/studio/sessions/${s.id}`);
            }}
            caption={
              <span className="text-xs text-ink-muted">Source: GET {STUDIO_API}/sessions</span>
            }
          />
        )}
      </QueryState>
    </Panel>
  );
}

function ComparisonsTab() {
  const comparisons = useComparisons();
  const navigate = useNavigate();
  return (
    <Panel
      title="Comparisons"
      description="One scenario, one roster and one seed, run through several aggregators side by side. Start one from a scenario. Newest first."
    >
      <QueryState
        query={comparisons}
        empty={(d) => d.items.length === 0}
        emptyView={
          <EmptyState
            icon={GitCompare}
            message="No comparisons yet: open a scenario and choose Compare aggregators."
          />
        }
      >
        {(d) => (
          <DataTable
            label="Comparisons"
            data={d.items}
            columns={comparisonColumns}
            getRowId={(c) => c.id}
            onRowActivate={(c) => {
              void navigate(`/studio/comparisons/${c.id}`);
            }}
            caption={
              <span className="text-xs text-ink-muted">Source: GET {STUDIO_API}/comparisons</span>
            }
          />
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
  const scenarios = useScenarios();
  const setTab = (value: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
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
