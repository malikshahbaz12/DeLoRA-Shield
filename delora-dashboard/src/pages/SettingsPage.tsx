/**
 * Settings, in two parts: this console (its connection, the software behind it, the row height of
 * the tables and the keyboard; I-26: single-key shortcuts can be turned off, WCAG 2.1.4) and the
 * design reference (I-17, single theme since I-25), which has its own address: ?view=design.
 */
import { Copy } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { apiAddress, type Schemas } from "../api/client";
import { useChainStatus, useSystem } from "../api/queries";
import { useLiveEvents } from "../app/EventsProvider";
import { prov } from "../app/provenance";
import {
  setSingleKeyShortcuts,
  showShortcutsHelp,
  singleKeyShortcutsEnabled,
} from "../app/shortcuts";
import { DesignReference } from "../components/settings/DesignReference";
import { Fact, Facts } from "../components/shared/Facts";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { useCopy } from "../components/shared/useCopy";
import { chainText } from "../components/shell/chainText";
import { LIVE_LABEL } from "../components/shell/LiveIndicator";
import { PageHeader } from "../components/shell/PageHeader";
import { Button } from "../design/primitives/Button";
import type { Density } from "../design/primitives/DataTable";
import { Panel } from "../design/primitives/Panel";
import { SegmentedControl } from "../design/primitives/SegmentedControl";
import { FactsSkeleton, LineSkeleton, Skeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { TabPanel, Tabs } from "../design/primitives/Tabs";
import { formatCount, plural } from "../lib/format";
import { rowHeight, setRowHeight } from "../lib/rowHeight";

type System = Schemas["SystemInfo"];

const RUN_MODE: Record<System["run_mode"], string> = {
  SINGLE_HOST_SEQUENTIAL_SIMULATION:
    "All clients of a run train one after the other on one computer.",
  MIXED: "Some runs were made on one computer, others were not.",
  NO_RUNS: "No run is recorded yet.",
};

/** The setting of the API that switches the Studio and the quick runs on. */
const LAB_SWITCH = "DELORA_LAB_ENABLED=1";

/** Name and value of everything whose version decides what this console shows. */
function versions(s: System): [string, string][] {
  return [
    ["Console", __CONSOLE_VERSION__],
    ["API", s.api_version],
    ["Firewall engine", s.engine_version],
    ["round_result schema", s.round_result_schema],
    ...(s.active_policy ? [["Active policy", s.active_policy.version] as [string, string]] : []),
    ...(s.host
      ? ([
          ["Python", s.host.python],
          ["Platform", s.host.platform],
          ["Processor", s.host.processor],
        ] as [string, string][])
      : []),
  ];
}

function Connection({ system: s }: { system: System }) {
  const chain = useChainStatus();
  const { status, paused } = useLiveEvents();
  const read = s.run_mode_evidence;
  return (
    <>
      <Facts>
        <Fact name="Address" mono>
          {apiAddress()}
        </Fact>
        <Fact name="Live updates">{paused ? "Paused" : LIVE_LABEL[status]}</Fact>
        <Fact name="Active policy" mono>
          {s.active_policy
            ? `${s.active_policy.file} ${s.active_policy.version} (${s.active_policy.decision_rule})`
            : "None"}
        </Fact>
        <Fact name="Studio and quick runs">
          {s.lab_enabled ? (
            "On"
          ) : (
            <>
              Off; <code className="text-sm">{LAB_SWITCH}</code> switches them on
            </>
          )}
        </Fact>
        <Fact name="Chain">{chainText(chain.data?.mode ?? s.chain.status).long}</Fact>
        <Fact name="Run mode" mono>
          {s.run_mode}
        </Fact>
      </Facts>
      <p className="mt-2 text-sm text-ink-muted">
        {RUN_MODE[s.run_mode]}
        {read.rounds_scanned > 0 &&
          ` Read from ${plural(read.rounds_scanned, "round manifest")}: ${formatCount(read.simulated_rounds)} simulated, ${plural(read.distinct_hosts, "computer")}.`}
      </p>
      <SourceLine source={{ endpoint: prov.system().endpoint }} className="mt-3" />
    </>
  );
}

function Software({ system }: { system: System }) {
  const list = versions(system);
  const { copy } = useCopy();
  return (
    <>
      <Facts>
        {list.map(([name, value]) => (
          <Fact key={name} name={name} mono>
            {name === "API" ? <span data-testid="api-version">{value}</span> : value}
          </Fact>
        ))}
      </Facts>
      <Button
        size="sm"
        className="mt-3"
        onClick={() => {
          copy(list.map((l) => l.join(": ")).join("\n"), "Versions copied.");
        }}
      >
        <Copy aria-hidden className="size-4" />
        Copy all
      </Button>
    </>
  );
}

/** Where to read on. The console holds no copy of them: they belong to the version installed. */
const GUIDES: [string, string][] = [
  ["What each role can do, task by task", "docs/ops/USER_GUIDE.md"],
  ["Every page and what its numbers mean", "docs/ui/UI_GUIDE.md"],
  ["What the firewall misses", "docs/LIMITATIONS.md"],
];

function ThisConsole() {
  const system = useSystem();
  const [singleKey, setSingleKey] = useState(singleKeyShortcutsEnabled);
  const [height, setHeight] = useState<Density>(() => rowHeight());
  return (
    // Two columns of their own: a short panel leaves no hole beside a long one.
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-2">
      <div className="min-w-0 space-y-5">
        <Panel title="API connection" description="What this console is connected to right now.">
          <QueryState
            query={system}
            loadingView={
              <>
                <FactsSkeleton rows={6} />
                <LineSkeleton className="mt-2" />
                <LineSkeleton width="w-64" />
                <LineSkeleton small className="mt-3" width="w-40" />
              </>
            }
          >
            {(s) => <Connection system={s} />}
          </QueryState>
        </Panel>
        <Panel title="Tables" description="Kept in this browser. Each table can still be changed.">
          <SegmentedControl
            label="Row height"
            value={height}
            onChange={(next: Density) => {
              setRowHeight(next);
              setHeight(next);
            }}
            segments={[
              { value: "comfortable", label: "Comfortable" },
              { value: "compact", label: "Compact" },
            ]}
          />
        </Panel>
        <Panel title="Keyboard" description="Press ? anywhere for the list of shortcuts.">
          <Switch
            label="Single-key shortcuts"
            description="g then a letter to change page, [ and ] for rounds, / for search, ? for help. Ctrl+K (⌘K) always opens the command palette."
            checked={singleKey}
            onCheckedChange={(on) => {
              setSingleKeyShortcuts(on);
              setSingleKey(on);
            }}
          />
          <Button size="sm" className="mt-3" onClick={showShortcutsHelp}>
            List of shortcuts
          </Button>
        </Panel>
      </div>
      <div className="min-w-0 space-y-5">
        <Panel title="Software" description="Quote these versions with a result or a problem.">
          <QueryState
            query={system}
            loadingView={
              <>
                <FactsSkeleton rows={8} />
                <Skeleton className="mt-3 h-control-sm w-24" />
              </>
            }
          >
            {(s) => <Software system={s} />}
          </QueryState>
        </Panel>
        <Panel title="Guides" description="Files in the folder this console was installed from.">
          <Facts>
            {GUIDES.map(([about, file]) => (
              <Fact key={file} name={about} mono>
                {file}
              </Fact>
            ))}
          </Facts>
        </Panel>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const view = params.get("view") === "design" ? "design" : "console";
  return (
    <>
      <PageHeader
        title="Settings"
        description="This console, the software behind it, and the design reference."
      />
      <Tabs
        label="Settings"
        value={view}
        onValueChange={(next) => {
          setParams(
            (prev) => {
              const to = new URLSearchParams(prev);
              if (next === "design") to.set("view", next);
              else to.delete("view");
              return to;
            },
            { replace: true },
          );
        }}
        items={[
          { value: "console", label: "This console" },
          { value: "design", label: "Design reference" },
        ]}
      >
        <TabPanel value="console">
          <ThisConsole />
        </TabPanel>
        <TabPanel value="design">
          <div className="space-y-5">
            <DesignReference />
          </div>
        </TabPanel>
      </Tabs>
    </>
  );
}
