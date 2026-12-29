/**
 * Design reference (I-17, single theme since I-25, rebuilt in the refinement): the foundations and
 * every shared component in every state, on the same panels the pages use. The data is the live
 * API's (the selected round, and a real 404 for the error state): fixtures stay in src/test/
 * (ADR-008), so nothing here is invented.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { ChevronRight, Filter, Minus, Plus, RotateCcw, Settings2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { ClientRow } from "../../api/client";
import { useClientHistory, usePolicies, usePolicy, useResults, useRound } from "../../api/queries";
import { useRoundData } from "../../app/useRoundData";
import { Can } from "../account/Can";
import { Mark, Wordmark } from "../../design/brand/Mark";
import { Button } from "../../design/primitives/Button";
import { ButtonGroup } from "../../design/primitives/ButtonGroup";
import { DataTable } from "../../design/primitives/DataTable";
import { Dialog } from "../../design/primitives/Dialog";
import { Drawer } from "../../design/primitives/Drawer";
import { IconButton } from "../../design/primitives/IconButton";
import { Input } from "../../design/primitives/Input";
import { Panel } from "../../design/primitives/Panel";
import { Popover } from "../../design/primitives/Popover";
import { SegmentedControl } from "../../design/primitives/SegmentedControl";
import { Select } from "../../design/primitives/Select";
import {
  ChartSkeleton,
  FactsSkeleton,
  Skeleton,
  TableSkeleton,
} from "../../design/primitives/Skeleton";
import { Switch } from "../../design/primitives/Switch";
import { TabPanel, Tabs } from "../../design/primitives/Tabs";
import { Tooltip } from "../../design/primitives/Tooltip";
import {
  formatCount,
  formatDurationMs,
  formatHash,
  formatRate,
  formatScore,
  formatTime,
} from "../../lib/format";
import { scoreField } from "../../lib/scoreFields";
import { toast } from "../../lib/toast";
import { VERDICTS, VERDICT_ORDER } from "../../lib/verdicts";
import { EigenScreeChart } from "../charts/EigenScreeChart";
import { RoundTrace } from "../charts/RoundTrace";
import { HistoryTrace } from "../charts/HistoryTrace";
import { IntervalLine } from "../charts/Interval";
import { Ruler, ScoreCell, ScoreScale } from "../charts/ScoreScale";
import { leadScore, statisticData } from "../charts/statistic";
import { GateMarks, GateScale } from "../benchmarks/GateScale";
import { ClientDetails } from "../clients/ClientDrawer";
import { policyDoc } from "../policy/policyParams";
import { policyRules } from "../policy/policyRules";
import { RuleList } from "../policy/RuleList";
import { Banner } from "../shared/Banner";
import { CopyableHash } from "../shared/CopyableHash";
import { CopyCommand } from "../shared/CopyCommand";
import { EmptyState } from "../shared/EmptyState";
import { ErrorState } from "../shared/ErrorState";
import { NotYetAvailable } from "../shared/NotYetAvailable";
import { ProvenanceTooltip } from "../shared/ProvenanceTooltip";
import { Reading, Readings } from "../shared/Readings";
import { ReplayTag } from "../shared/ReplayTag";
import { SimulatedTag } from "../shared/SimulatedTag";
import { SourceLine } from "../shared/SourceLine";
import { StageFlag } from "../shared/StageFlag";
import { StatStrip, StatTile } from "../shared/StatTile";
import { Station, type PhaseState } from "../shared/Station";
import { VerdictBadge } from "../shared/VerdictBadge";
import { VerdictBar } from "../shared/VerdictBar";
import { Mark2D } from "../spectral/Shapes2D";
import { RoleRing } from "../studio/RoleRing";
import { Colours, SpaceAndCorners, TypeScale } from "./Foundations";

const MISSING_ROUND = "round-does-not-exist";

/** One line of the reference: what it is, and the thing itself. */
function Row({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-x-6 gap-y-2 border-b border-border py-4 first:pt-1 last:border-0 last:pb-0 md:grid-cols-[168px_minmax(0,1fr)]">
      <div>
        <h3 className="text-sm font-medium">{label}</h3>
        {note !== undefined && <p className="text-xs text-ink-muted">{note}</p>}
      </div>
      <div className="flex min-w-0 flex-wrap items-center gap-3">{children}</div>
    </div>
  );
}

const col = createColumnHelper<ClientRow>();
const columns = [
  col.accessor("client_id", { header: "Client", meta: { mono: true } }),
  col.accessor("verdict", {
    header: "Verdict",
    cell: (c) => <VerdictBadge verdict={c.getValue()} size="sm" quiet />,
  }),
  col.accessor((c) => (c.scores as Record<string, number>).combined ?? null, {
    id: "combined",
    header: "Combined",
    meta: { numeric: true },
    cell: (c) => formatScore(c.getValue()),
  }),
];

const PHASES: readonly (readonly [PhaseState, string])[] = [
  ["done", "Passed"],
  ["active", "The round is here"],
  ["pending", "Still to come"],
  ["skipped", "Skipped"],
  ["not-available", "Not built or not deployed"],
];

function Marks() {
  return (
    <Panel title="Marks" description="Drawn in code, in ink. A mark always has its word beside it.">
      <Row label="Project" note="Five bars of a spectrum; one is cut by the threshold.">
        <Mark height={40} />
        <Wordmark />
      </Row>
      <Row label="Verdicts" note="Colour, icon and word. Allowed is quiet in dense tables.">
        {VERDICT_ORDER.map((v) => (
          <VerdictBadge key={v} verdict={v} />
        ))}
        {VERDICT_ORDER.map((v) => (
          <VerdictBadge key={`${v}-quiet`} verdict={v} size="sm" quiet />
        ))}
      </Row>
      <Row label="Verdict without its word" note="Only where a key names the icons.">
        {VERDICT_ORDER.map((v) => (
          <VerdictBadge key={`${v}-icon`} verdict={v} word={false} />
        ))}
      </Row>
      <Row label="Verdicts in plots" note="The same shapes as in the 3D view.">
        {VERDICT_ORDER.map((v) => (
          <span key={v} className="inline-flex items-center gap-1.5 text-sm">
            <svg width="18" height="18" aria-hidden>
              <Mark2D
                verdict={v}
                x={9}
                y={9}
                r={5.5}
                fill={`var(${VERDICTS[v].cssVar})`}
                stroke="var(--ds-surface)"
              />
            </svg>
            {VERDICTS[v].label}
            <span className="text-ink-muted">{VERDICTS[v].shape}</span>
          </span>
        ))}
      </Row>
      <Row label="Assigned role" note="Never a verdict colour: the firewall does not see it.">
        <RoleRing kind="honest" showLabel />
        <RoleRing kind="malicious" showLabel />
      </Row>
      <Row label="Simulated and replayed" note="One neutral outline, no colour of its own.">
        <SimulatedTag />
        <SimulatedTag label="Synthetic" />
        <ReplayTag />
      </Row>
      <Row label="Phases" note="Ink only: a phase is not a verdict.">
        {PHASES.map(([state, word]) => (
          <span key={state} className="inline-flex items-center gap-1.5 text-sm">
            <Station state={state} />
            {word}
          </span>
        ))}
      </Row>
      <Row label="Stage flags">
        <StageFlag label="Spectral" state="on" />
        <StageFlag label="Spectral" state="off" />
        <StageFlag label="Temporal" state="not-run" />
        <StageFlag label="Sepolia" state="not-available" milestone="M6" />
      </Row>
    </Panel>
  );
}

const nothing = () => undefined;

function Controls() {
  const [tab, setTab] = useState("one");
  const [on, setOn] = useState(true);
  const [view, setView] = useState<"chart" | "table">("chart");
  const [choice, setChoice] = useState<string | undefined>(undefined);
  return (
    <Panel
      title="Controls"
      description="One primary button per view; everything works by keyboard."
    >
      <Row label="Buttons">
        <Button variant="primary">Primary</Button>
        <Button>Secondary</Button>
        <Button variant="ghost">Ghost</Button>
        <Button variant="danger">Danger</Button>
        <Button aria-pressed>Selected</Button>
        <Button loading>Loading</Button>
        <Button disabled>Disabled</Button>
        <Button variant="primary" disabled>
          Primary, disabled
        </Button>
        <Button size="sm">Small</Button>
        <IconButton label="Next round" icon={ChevronRight} />
        <IconButton label="Settings" icon={Settings2} variant="secondary" size="sm" />
      </Row>
      <Row label="Buttons that belong together">
        <ButtonGroup
          label="Example view of a plot"
          actions={[
            {
              key: "in",
              label: <Plus aria-hidden className="size-4" />,
              name: "Closer",
              onClick: nothing,
            },
            {
              key: "out",
              label: <Minus aria-hidden className="size-4" />,
              name: "Farther",
              onClick: nothing,
            },
            { key: "reset", label: "Reset", icon: RotateCcw, onClick: nothing },
            { key: "off", label: "Disabled", disabled: true, onClick: nothing },
          ]}
        />
      </Row>
      <Row label="Choice of view">
        <SegmentedControl
          label="Example view"
          value={view}
          onChange={setView}
          segments={[
            { value: "chart", label: "Chart" },
            { value: "table", label: "Table" },
          ]}
        />
        <Switch
          label="Evaluation overlay"
          description="Off by default"
          checked={on}
          onCheckedChange={setOn}
        />
      </Row>
      <Row label="Fields">
        <Select
          label="Verdict"
          showLabel
          value={choice}
          onValueChange={setChoice}
          options={VERDICT_ORDER.map((v) => ({ value: v, label: VERDICTS[v].label, hint: v }))}
          placeholder="Any verdict"
        />
        <Input aria-label="Example field" placeholder="e.g. client id" widthClass="w-40" mono />
        <Input
          aria-label="Example field with an error"
          defaultValue="not valid"
          invalid
          widthClass="w-32"
        />
        <Input aria-label="Example disabled field" value="Disabled" disabled widthClass="w-32" />
      </Row>
      <Row label="Tabs">
        <Tabs
          label="Example tabs"
          value={tab}
          onValueChange={setTab}
          items={[
            { value: "one", label: "Scores" },
            { value: "two", label: "History" },
            { value: "three", label: "Audit", disabled: true },
          ]}
          className="w-full"
        >
          <TabPanel value="one">
            <p className="text-sm text-ink-muted">First tab.</p>
          </TabPanel>
          <TabPanel value="two">
            <p className="text-sm text-ink-muted">Second tab.</p>
          </TabPanel>
        </Tabs>
      </Row>
    </Panel>
  );
}

function States() {
  const { sel } = useRoundData();
  const missing = useRound(sel.exp, sel.exp !== null ? MISSING_ROUND : null);
  return (
    <Panel
      title="States"
      description="What every panel shows when it has no data: what happened and what to do next."
    >
      <Row label="Loading" note="The final layout, so nothing jumps.">
        <div className="grid w-full grid-cols-1 gap-6 lg:grid-cols-2">
          <TableSkeleton rows={3} columns={3} />
          <ChartSkeleton height={96} />
          <FactsSkeleton rows={3} />
        </div>
      </Row>
      <Row label="Empty">
        <EmptyState message="Nothing recorded yet; run E-2 to fill this view." command="make e2" />
      </Row>
      <Row label="Error" note="A real 404 from the API.">
        {missing.isError ? (
          <ErrorState
            error={missing.error}
            onRetry={() => void missing.refetch()}
            title="Error (a real 404 from the API)"
          />
        ) : (
          <Skeleton className="my-3 h-5 w-1/2" />
        )}
      </Row>
      <Row label="Not yet available">
        <NotYetAvailable
          feature="settle"
          detail="The not-yet-available state names the milestone."
        />
      </Row>
      <Row label="Notices">
        <div className="w-full space-y-3">
          <Banner tone="info" title="Info">
            A neutral notice.
          </Banner>
          <Banner tone="warning" title="Warning">
            Something needs attention.
          </Banner>
          <Banner tone="not-available" title="Not yet available">
            Names the milestone that brings it.
          </Banner>
          <Banner tone="simulated" title="Simulator run">
            Clients trained sequentially on one host.
          </Banner>
        </div>
      </Row>
    </Panel>
  );
}

function Overlays() {
  const { clients, source } = useRoundData();
  const [dialog, setDialog] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const items = clients.data?.items ?? [];
  const sample = items.find((c) => c.verdict === "QUARANTINE") ?? items[0];
  return (
    <Panel title="Overlays" description="The only things with a shadow. Esc closes each of them.">
      <Row label="Open one">
        <Tooltip content="Tooltip text">
          <Button size="sm">Hover or focus</Button>
        </Tooltip>
        <Popover
          label="Filters"
          trigger={
            <Button size="sm">
              <Filter aria-hidden className="size-4" />
              Popover
            </Button>
          }
        >
          <p className="text-sm">Small interactive content.</p>
        </Popover>
        <Button
          size="sm"
          onClick={() => {
            setDialog(true);
          }}
        >
          Dialog
        </Button>
        <Button
          size="sm"
          onClick={() => {
            setDrawer(true);
          }}
        >
          Drawer
        </Button>
        <Button
          size="sm"
          onClick={() => {
            toast("A job finished.", { tone: "success" });
          }}
        >
          Toast
        </Button>
        <Dialog
          open={dialog}
          onOpenChange={setDialog}
          title="Dialog title"
          description="Focus is trapped; Esc closes."
          footer={
            <Button
              onClick={() => {
                setDialog(false);
              }}
            >
              Close
            </Button>
          }
        >
          <p className="text-base">Dialog body.</p>
        </Dialog>
        <Drawer
          open={drawer}
          onOpenChange={setDrawer}
          title={<span className="font-mono">{sample?.client_id ?? "Client"}</span>}
        >
          {sample ? (
            <ClientDetails client={sample} source={source.clients} />
          ) : (
            <Skeleton className="h-5 w-1/2" />
          )}
        </Drawer>
      </Row>
    </Panel>
  );
}

/** Numbers, tables and charts, all from the selected round. */
function RoundSpecimens() {
  const { sel, round, clients, source } = useRoundData();
  const [density, setDensity] = useState<"comfortable" | "compact">("comfortable");
  const [marked, setMarked] = useState<Set<string>>(() => new Set());
  const items = clients.data?.items ?? [];
  const sample = items.find((c) => c.verdict === "QUARANTINE") ?? items[0];
  const result = round.data?.result;
  const counts = result?.verdict_counts ?? {};
  const lead = result && items.length > 0 ? leadScore({ result, clients: items }) : null;
  const scores = lead === null ? [] : statisticData(items, lead.key);
  const at = scores.find((d) => d.client_id === sample?.client_id);
  const written = formatTime(sel.rounds.find((r) => r.round_id === sel.round)?.created_utc);
  return (
    <>
      <Panel
        title="Numbers"
        description="From the selected round. Hover or focus a number to see the file it came from."
      >
        <Row label="Headline numbers" note="One surface, divided by hairlines.">
          <StatStrip footer={<VerdictBar counts={counts} />}>
            <StatTile
              label="Quarantined"
              icon={VERDICTS.QUARANTINE.icon}
              tone="quarantine"
              value={formatCount(counts.QUARANTINE)}
              source={source.round}
            />
            <StatTile
              label="Allowed"
              icon={VERDICTS.ALLOW.icon}
              tone="allow"
              value={formatCount(counts.ALLOW)}
              source={source.round}
              status={{ kind: "pass", text: "Status line" }}
            />
            <StatTile label="Settled" value="—" notAvailable="M5" />
            <StatTile label="Loading" value="—" loading />
          </StatStrip>
        </Row>
        <Row label="Readings" note="Values read together with what stands beside them.">
          <Readings>
            <Reading name="Round" mono>
              {sel.round ?? "—"}
            </Reading>
            <Reading name="Quarantined" mono>
              {formatCount(counts.QUARANTINE)}
            </Reading>
            <Reading name="Allowed" mono>
              {formatCount(counts.ALLOW)}
            </Reading>
          </Readings>
        </Row>
        <Row label="Formats" note="The same everywhere.">
          <dl className="grid grid-cols-[auto_auto] gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_auto_auto_auto]">
            <dt className="text-ink-muted">Score</dt>
            <dd className="font-mono">{formatScore(at?.value)}</dd>
            <dt className="text-ink-muted">Share</dt>
            <dd className="font-mono">{formatRate(result?.spectral_ratio)}</dd>
            <dt className="text-ink-muted">Duration</dt>
            <dd className="font-mono">{formatDurationMs(result?.stage1_ms)}</dd>
            <dt className="text-ink-muted">Time</dt>
            <dd title={written.utc}>{written.local}</dd>
            <dt className="text-ink-muted">Hash</dt>
            <dd className="font-mono">{formatHash(sample?.evidence_hash)}</dd>
          </dl>
        </Row>
        <Row label="Hash and provenance">
          {sample ? (
            <>
              <CopyableHash value={sample.evidence_hash} label="evidence hash" />
              <ProvenanceTooltip source={source.clients}>
                <span className="font-mono text-sm">
                  {formatScore((sample.scores as Record<string, number>).combined)}
                </span>
              </ProvenanceTooltip>
            </>
          ) : (
            <Skeleton className="h-5 w-40" />
          )}
          <SourceLine source={source.round} />
        </Row>
        <Row label="Command">
          <CopyCommand command="make api" />
        </Row>
      </Panel>
      <Panel
        title="Tables"
        description="Rows are 36 px, or 28 px when compact."
        bodyClassName="p-0"
      >
        <div className="px-4 pt-2 pb-3">
          <SegmentedControl
            label="Row height"
            value={density}
            onChange={setDensity}
            segments={[
              { value: "comfortable", label: "Comfortable" },
              { value: "compact", label: "Compact" },
            ]}
          />
        </div>
        <DataTable
          className="mb-2"
          label="Design reference clients"
          data={items.slice(0, 6)}
          columns={[
            ...columns,
            ...(lead === null
              ? []
              : [
                  col.accessor((c) => (c.scores as Record<string, number>)[lead.key] ?? null, {
                    id: "lead",
                    header: scoreField(lead.key).label,
                    meta: { numeric: true },
                    cell: (c) => (
                      <ScoreCell
                        value={c.getValue()}
                        threshold={lead.threshold}
                        max={lead.max}
                        verdict={c.row.original.verdict}
                      />
                    ),
                  }),
                ]),
          ]}
          getRowId={(c) => c.client_id}
          density={density}
          selectedId={sample?.client_id ?? null}
          multiSelect={{
            selected: marked,
            onChange: setMarked,
            actions: (ids) => <span className="text-sm text-ink-muted">{ids.join(", ")}</span>,
          }}
          empty="No clients loaded."
        />
        <p className="border-t border-border px-4 py-3 text-sm text-ink-muted">
          The accent marks the open row. Space, Shift and Ctrl mark several rows; the bar above them
          then offers what can be done with them.
        </p>
      </Panel>
      <Panel
        title="Grouped and empty tables"
        description="A heading stands above each group; an empty table says why."
        bodyClassName="p-0"
      >
        <DataTable
          label="Design reference groups"
          data={[...items].sort((a, b) => a.verdict.localeCompare(b.verdict)).slice(-6)}
          columns={columns}
          getRowId={(c) => c.client_id}
          density={density}
          groupOf={(c) => VERDICTS[c.verdict].label}
          empty="No clients loaded."
        />
        <DataTable
          className="mb-2 border-t border-border"
          label="Design reference empty table"
          data={[]}
          columns={columns}
          getRowId={(c) => c.client_id}
          density={density}
          empty={<EmptyState message="No client matches these filters." />}
        />
      </Panel>
      {result && items.length > 0 ? (
        <>
          <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-2">
            <RoundTrace
              panel
              title="Round trace"
              result={result}
              clients={items}
              source={source.clients}
              onSelect={() => undefined}
            />
            <EigenScreeChart panel result={result} source={source.round} compact />
          </div>
          {lead !== null && at !== undefined && (
            <Panel
              title="Score ruler"
              description="One client among the others of its round, and the threshold it is held against."
            >
              <ScoreScale
                label={scoreField(lead.key).label}
                value={at.value}
                others={scores.map((s) => s.value)}
                threshold={lead.threshold}
                verdict={at.verdict}
              />
            </Panel>
          )}
        </>
      ) : (
        <Panel title="Charts">
          <ChartSkeleton height={232} />
        </Panel>
      )}
    </>
  );
}

/** Everything that measures a value against a threshold, a target or an interval. */
function Rulers() {
  const { sel, clients } = useRoundData();
  const items = clients.data?.items ?? [];
  const sample = items.find((c) => c.verdict === "QUARANTINE") ?? items[0];
  const history = useClientHistory(sel.exp, sample?.client_id);
  const results = useResults();
  const gate = results.data?.gates.find((g) => g.count != null) ?? results.data?.gates[0];
  const count = gate?.count ?? null;
  const rounds = history.data?.items ?? [];
  return (
    <Panel
      title="Rulers"
      description="One idea everywhere: a value on a line, and a tick at what it is held against."
    >
      <Row label="In a table cell">
        <span className="inline-flex items-center gap-2 font-mono text-sm">
          <Ruler value={0.4} max={1} threshold={0.6} color="var(--ds-allow)" className="w-24" />
          below
        </span>
        <span className="inline-flex items-center gap-2 font-mono text-sm">
          <Ruler
            value={0.8}
            max={1}
            threshold={0.6}
            color="var(--ds-quarantine)"
            className="w-24"
          />
          above
        </span>
        <span className="inline-flex items-center gap-2 font-mono text-sm">
          <Ruler value={null} max={1} threshold={0.6} color="var(--ds-allow)" className="w-24" />
          not scored
        </span>
      </Row>
      <Row label="Target of a gate" note="From the results of this installation.">
        {gate === undefined ? (
          <Skeleton className="h-5 w-40" />
        ) : (
          <div className="w-full max-w-sm space-y-2">
            <p className="text-sm">{gate.name}</p>
            <GateScale gate={gate} />
            <GateMarks />
          </div>
        )}
      </Row>
      {count !== null && (
        <Row label="95% interval" note="How far a counted rate can be trusted.">
          <span className="relative block h-3 w-48">
            <IntervalLine low={count.low} high={count.high} max={100} />
          </span>
        </Row>
      )}
      <Row label="One client over the rounds">
        {rounds.length === 0 ? (
          <Skeleton className="h-28 w-full" />
        ) : (
          <div className="w-full max-w-xl">
            <HistoryTrace rounds={rounds} currentRound={sel.round} />
          </div>
        )}
      </Row>
    </Panel>
  );
}

/** A policy read as rules, beside another version. Only an Admin may read policies. */
function Rules() {
  const catalogue = usePolicies();
  const versions = catalogue.data?.items ?? [];
  const active = versions.find((p) => p.active) ?? versions[0];
  const before = versions.find((p) => p.version !== active?.version);
  const one = usePolicy(active?.version);
  const other = usePolicy(before?.version);
  if (one.data === undefined || active === undefined) return null;
  return (
    <Panel
      title="Rules of a policy"
      description="In the order the firewall asks them; a difference to another version stands beside the rule."
    >
      <RuleList
        rules={policyRules(policyDoc(one.data))}
        {...(other.data !== undefined && before !== undefined
          ? { other: { version: before.version, rules: policyRules(policyDoc(other.data)) } }
          : {})}
      />
    </Panel>
  );
}

const SECTIONS = [
  ["colour", "Colour"],
  ["type", "Type and space"],
  ["marks", "Marks"],
  ["controls", "Controls"],
  ["round", "Numbers, tables, charts"],
  ["rulers", "Rulers"],
  ["states", "States"],
  ["overlays", "Overlays"],
] as const;

/** A place the index leads to; the margin keeps its title clear of the top bar. */
function Section({ id, children }: { id: string; children: ReactNode }) {
  return (
    <section id={`design-${id}`} tabIndex={-1} className="space-y-6 outline-none">
      {children}
    </section>
  );
}

export function DesignReference() {
  return (
    <>
      <header>
        <h2 id="design-reference" className="text-lg font-semibold tracking-heading">
          Design reference
        </h2>
        <p className="text-base text-ink-muted">
          Every component in every state, with the selected round&apos;s data.
        </p>
        <nav aria-label="Design reference" className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {SECTIONS.map(([id, label]) => (
            <button
              key={id}
              type="button"
              className="rounded-sm text-accent underline-offset-2 hover:underline"
              onClick={() => {
                const place = document.getElementById(`design-${id}`);
                place?.scrollIntoView();
                place?.focus({ preventScroll: true });
              }}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>
      <Section id="colour">
        <Panel
          title="Colour"
          description="One light theme. The ratio is the contrast on the ground shown; text needs at least 4.5 to 1."
        >
          <Colours />
        </Panel>
      </Section>
      <Section id="type">
        <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-2">
          <Panel
            title="Type"
            description="IBM Plex Sans for the interface, IBM Plex Mono for ids, hashes and table numbers."
          >
            <TypeScale />
          </Panel>
          <Panel
            title="Space and corners"
            description="Everything stands on a grid of small steps."
          >
            <SpaceAndCorners />
          </Panel>
        </div>
      </Section>
      <Section id="marks">
        <Marks />
      </Section>
      <Section id="controls">
        <Controls />
      </Section>
      <Section id="round">
        <RoundSpecimens />
      </Section>
      <Section id="rulers">
        <Rulers />
        <Can op="getPolicy">
          <Rules />
        </Can>
      </Section>
      <Section id="states">
        <States />
      </Section>
      <Section id="overlays">
        <Overlays />
      </Section>
    </>
  );
}
