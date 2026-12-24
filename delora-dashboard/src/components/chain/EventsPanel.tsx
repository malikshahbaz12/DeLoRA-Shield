/**
 * The events of the contracts, newest first, with a file to take away. They are read from the chain
 * itself; where this browser cannot reach it (the endpoint of a server is often not open to its
 * visitors), the events of the round on screen stand here as the bridge has confirmed them.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import { useMemo, useRef } from "react";

import { Button } from "../../design/primitives/Button";
import type { TableHandle } from "../../design/primitives/DataTable";
import { Panel } from "../../design/primitives/Panel";
import { cn } from "../../lib/cn";
import { downloadText, toCsv } from "../../lib/csv";
import { plural } from "../../lib/format";
import { EmptyState } from "../shared/EmptyState";
import { confirmedEvents } from "./chainEvents";
import { EventTable } from "./EventTable";
import type { LedgerDetail } from "./ledger";
import type { ChainSnapshot, ChainStatus } from "./readChain";
import { Watermark } from "./Watermark";

export function EventsPanel({
  status: s,
  reads,
  url,
  round,
  maxHeight,
}: {
  status: ChainStatus;
  reads: UseQueryResult<ChainSnapshot>;
  url: string | null;
  /** The round on screen, as the API has it. */
  round?: LedgerDetail | undefined;
  /** The table scrolls inside itself above this height (px). */
  maxHeight?: number;
}) {
  const table = useRef<TableHandle>(null);
  const read = reads.data;
  const confirmed = useMemo(
    () => (read === undefined && round !== undefined ? confirmedEvents(round) : undefined),
    [read, round],
  );
  const events = read?.events ?? confirmed;
  const exportCsv = () => {
    const shown = table.current?.read();
    if (shown === undefined) return;
    const chain = String(read?.rpcChainId ?? s.chain_id);
    downloadText(`chain-${chain}-events.csv`, toCsv(shown.header, shown.rows));
  };
  return (
    <Panel
      title={confirmed === undefined ? "Recent events" : "Events of this round"}
      description={
        read !== undefined
          ? `From block ${read.fromBlock.toString()} to ${read.blockNumber.toString()}, newest first.`
          : confirmed !== undefined
            ? "As the bridge has confirmed them, newest first. This browser does not reach the chain itself."
            : undefined
      }
      actions={
        <Button size="sm" onClick={exportCsv} disabled={(events?.length ?? 0) === 0}>
          Export CSV
        </Button>
      }
    >
      <div className={cn("relative", s.simulated && "min-h-20")}>
        {events === undefined ? (
          <p className="py-4 text-base text-ink-muted">
            {s.simulated
              ? "A simulated chain has no events to read."
              : url === null
                ? "No RPC endpoint is set, so nothing can be read from the chain."
                : reads.isLoading
                  ? "Reading the chain…"
                  : "Chain not readable."}
          </p>
        ) : events.length === 0 ? (
          <EmptyState icon={Activity} message="No round or slashing events in these blocks yet." />
        ) : (
          <>
            <EventTable
              events={events}
              handle={table}
              {...(maxHeight === undefined ? {} : { maxHeight })}
            />
            <p className="mt-2 text-xs text-ink-muted">
              {plural(events.length, "event")}
              {read !== undefined && <>, read with eth_getLogs from {url}</>}
            </p>
          </>
        )}
        {s.simulated && <Watermark />}
      </div>
    </Panel>
  );
}
