/**
 * Design reference (I-17): every primitive and shared component in every state, in both themes
 * side by side. Data is the live API's (the selected round, and a real 404 for the error state):
 * fixtures stay in src/test/ (ADR-008), so nothing here is invented.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { ChevronRight, Filter, Settings2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { ClientRow } from "../../api/client";
import { useRound } from "../../api/queries";
import { useRoundData } from "../../app/useRoundData";
import { Button } from "../../design/primitives/Button";
import { DataTable } from "../../design/primitives/DataTable";
import { Dialog } from "../../design/primitives/Dialog";
import { Drawer } from "../../design/primitives/Drawer";
import { IconButton } from "../../design/primitives/IconButton";
import { Popover } from "../../design/primitives/Popover";
import { Select } from "../../design/primitives/Select";
import { Skeleton } from "../../design/primitives/Skeleton";
import { Switch } from "../../design/primitives/Switch";
import { TabPanel, Tabs } from "../../design/primitives/Tabs";
import { Tooltip } from "../../design/primitives/Tooltip";
import { formatCount, formatScore } from "../../lib/format";
import { VERDICT_ORDER } from "../../lib/verdicts";
import { EigenScreeChart } from "../charts/EigenScreeChart";
import { ClientDetails } from "../clients/ClientDrawer";
import { Banner } from "../shared/Banner";
import { CopyableHash } from "../shared/CopyableHash";
import { EmptyState } from "../shared/EmptyState";
import { ErrorState } from "../shared/ErrorState";
import { NotYetAvailable } from "../shared/NotYetAvailable";
import { ProvenanceTooltip } from "../shared/ProvenanceTooltip";
import { StageFlag } from "../shared/StageFlag";
import { StatTile } from "../shared/StatTile";
import { VerdictBadge } from "../shared/VerdictBadge";

const MISSING_ROUND = "round-does-not-exist";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[140px_1fr] items-start gap-3 border-b border-border py-3 last:border-0">
      <span className="pt-1 text-sm text-muted">{label}</span>
      <div className="flex min-w-0 flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

const col = createColumnHelper<ClientRow>();
const columns = [
  col.accessor("client_id", { header: "Client", meta: { mono: true } }),
  col.accessor("verdict", {
    header: "Verdict",
    cell: (c) => <VerdictBadge verdict={c.getValue()} size="sm" />,
  }),
  col.accessor((c) => (c.scores as Record<string, number>).combined ?? null, {
    id: "combined",
    header: "Combined",
    meta: { numeric: true },
    cell: (c) => formatScore(c.getValue()),
  }),
];

function Specimens() {
  const { sel, round, clients, source } = useRoundData();
  const missing = useRound(sel.exp, sel.exp !== null ? MISSING_ROUND : null);
  const [tab, setTab] = useState("one");
  const [on, setOn] = useState(true);
  const [choice, setChoice] = useState<string | undefined>(undefined);
  const [dialog, setDialog] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [density, setDensity] = useState<"comfortable" | "compact">("comfortable");
  const items = clients.data?.items ?? [];
  const sample = items.find((c) => c.verdict === "QUARANTINE") ?? items[0];
  const counts = round.data?.result.verdict_counts ?? {};
  return (
    <div className="space-y-1">
      <Row label="Buttons">
        <Button variant="primary">Primary</Button>
        <Button>Secondary</Button>
        <Button variant="ghost">Ghost</Button>
        <Button variant="danger">Danger</Button>
        <Button size="sm">Small</Button>
        <Button loading>Loading</Button>
        <Button disabled>Disabled</Button>
        <IconButton label="Next round" icon={ChevronRight} />
        <IconButton label="Settings" icon={Settings2} variant="secondary" size="sm" />
      </Row>
      <Row label="Verdicts">
        {VERDICT_ORDER.map((v) => (
          <VerdictBadge key={v} verdict={v} />
        ))}
        {VERDICT_ORDER.map((v) => (
          <VerdictBadge key={`${v}-sm`} verdict={v} size="sm" />
        ))}
      </Row>
      <Row label="Stage flags">
        <StageFlag label="Spectral" state="on" />
        <StageFlag label="Spectral" state="off" />
        <StageFlag label="Temporal" state="not-available" milestone="M4" />
      </Row>
      <Row label="Stat tiles">
        <div className="grid w-full grid-cols-2 gap-2 lg:grid-cols-4">
          <StatTile
            label="Quarantined"
            tone="quarantine"
            value={formatCount(counts.QUARANTINE)}
            source={source.round}
          />
          <StatTile
            label="Allowed"
            tone="allow"
            value={formatCount(counts.ALLOW)}
            source={source.round}
            status={{ kind: "pass", text: "Status line" }}
          />
          <StatTile label="Blocked" tone="block" value="—" notAvailable="M4" />
          <StatTile label="Loading" value="—" loading />
        </div>
      </Row>
      <Row label="Hash and provenance">
        {sample ? (
          <CopyableHash value={sample.evidence_hash} label="evidence hash" />
        ) : (
          <Skeleton className="h-5 w-40" />
        )}
        {sample && (
          <ProvenanceTooltip source={source.clients}>
            <span className="font-mono text-sm">
              {formatScore((sample.scores as Record<string, number>).combined)}
            </span>
          </ProvenanceTooltip>
        )}
      </Row>
      <Row label="Banners">
        <div className="w-full space-y-2">
          <Banner tone="info" title="Info">
            A neutral notice.
          </Banner>
          <Banner tone="warning" title="Warning">
            Something needs attention.
          </Banner>
          <Banner tone="simulated" title="Simulated run">
            Clients trained sequentially on one host.
          </Banner>
          <Banner tone="not-available" title="Not yet available">
            Arrives in M5.
          </Banner>
        </div>
      </Row>
      <Row label="Panel states">
        <div className="grid w-full grid-cols-1 gap-2 lg:grid-cols-2">
          <div
            className="rounded-sm border border-border p-3"
            role="status"
            aria-label="Loading example"
          >
            <Skeleton className="mb-2 h-5 w-1/3" />
            <Skeleton className="h-5 w-2/3" />
          </div>
          <div className="rounded-sm border border-border px-3">
            <EmptyState title="Empty" body="Nothing recorded yet." command="make e2" />
          </div>
          <div className="rounded-sm border border-border px-3">
            {missing.isError ? (
              <ErrorState
                error={missing.error}
                onRetry={() => void missing.refetch()}
                title="Error (a real 404 from the API)"
              />
            ) : (
              <Skeleton className="my-3 h-5 w-1/2" />
            )}
          </div>
          <div className="rounded-sm border border-border px-3">
            <NotYetAvailable
              feature="temporal"
              detail="The not-yet-available state names the milestone."
            />
          </div>
        </div>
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
            <p className="text-sm text-muted">First tab.</p>
          </TabPanel>
          <TabPanel value="two">
            <p className="text-sm text-muted">Second tab.</p>
          </TabPanel>
        </Tabs>
      </Row>
      <Row label="Inputs">
        <Select
          label="Verdict"
          showLabel
          value={choice}
          onValueChange={setChoice}
          options={VERDICT_ORDER.map((v) => ({ value: v, label: v }))}
          placeholder="Any verdict"
        />
        <Switch
          label="Evaluation overlay"
          description="Off by default"
          checked={on}
          onCheckedChange={setOn}
        />
      </Row>
      <Row label="Overlays">
        <Tooltip content="Tooltip text">
          <Button size="sm">Hover or focus</Button>
        </Tooltip>
        <Popover
          label="Filters"
          trigger={
            <Button size="sm">
              <Filter aria-hidden className="size-3.5" />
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
      <Row label="Data table">
        <div className="w-full">
          <div className="mb-2 flex gap-2">
            <Button
              size="sm"
              aria-pressed={density === "comfortable"}
              onClick={() => {
                setDensity("comfortable");
              }}
            >
              Comfortable
            </Button>
            <Button
              size="sm"
              aria-pressed={density === "compact"}
              onClick={() => {
                setDensity("compact");
              }}
            >
              Compact
            </Button>
          </div>
          <DataTable
            label="Design reference clients"
            data={items.slice(0, 6)}
            columns={columns}
            getRowId={(c) => c.client_id}
            density={density}
            empty="No clients loaded."
          />
        </div>
      </Row>
      <Row label="Chart frame">
        <div className="w-full">
          {round.data ? (
            <EigenScreeChart result={round.data.result} source={source.round} compact />
          ) : (
            <Skeleton className="h-40 w-full" />
          )}
        </div>
      </Row>
    </div>
  );
}

export function DesignReference() {
  return (
    <div className="grid grid-cols-1 gap-4 2xl:grid-cols-2">
      <div
        data-theme="light"
        className="rounded-md border border-border bg-bg p-4 text-text"
        aria-label="Light theme"
      >
        <p className="mb-2 text-sm font-semibold">Light</p>
        <Specimens />
      </div>
      <div
        data-theme="dark"
        className="rounded-md border border-border bg-bg p-4 text-text"
        aria-label="Dark theme"
      >
        <p className="mb-2 text-sm font-semibold">Dark</p>
        <Specimens />
      </div>
    </div>
  );
}
