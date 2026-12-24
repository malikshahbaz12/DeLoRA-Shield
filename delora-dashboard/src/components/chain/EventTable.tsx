/**
 * The events of the round and slashing contracts, newest first. The table shows the fields in words
 * and in short; the file ("Export CSV" on the page) holds them exactly as they are on the chain.
 *
 * Whoever sends a transaction chooses some of these texts (the address of a file, the reason of an
 * appeal): they are shown as text and never made into a link.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { Fragment, type Ref } from "react";

import { DataTable, type TableHandle } from "../../design/primitives/DataTable";
import { cn } from "../../lib/cn";
import { CopyableHash } from "../shared/CopyableHash";
import { eventFields } from "./chainEvents";
import type { ChainEventRow } from "./readChain";

/** A hash, a time or an amount stays in one piece; anything longer may break. */
const ONE_PIECE = 24;

function Fields({ event }: { event: ChainEventRow }) {
  const fields = eventFields(event);
  if (fields.length === 0) return <span className="text-ink-muted">—</span>;
  return (
    <span className="flex flex-wrap gap-x-5 whitespace-normal">
      {fields.map((f) => (
        <span key={f.name} className="min-w-0">
          <span className="text-ink-muted">{f.name}</span>{" "}
          <bdi
            title={f.full}
            className={cn(
              "tabular",
              f.text.length <= ONE_PIECE ? "whitespace-nowrap" : "break-words",
            )}
          >
            {f.text}
          </bdi>
        </span>
      ))}
    </span>
  );
}

/** "AnomalyReportProposed" may break between its words where the column is narrow. */
function EventName({ name }: { name: string }) {
  return (
    <span className="font-mono whitespace-normal @5xl:whitespace-nowrap">
      {name.split(/(?<=[a-z])(?=[A-Z])/).map((word) => (
        <Fragment key={word}>
          {word}
          <wbr />
        </Fragment>
      ))}
    </span>
  );
}

const col = createColumnHelper<ChainEventRow>();
const columns = [
  col.accessor("block", { header: "Block", meta: { numeric: true } }),
  col.accessor("contract", { header: "Contract", meta: { onlyWide: true } }),
  col.accessor("event", {
    header: "Event",
    cell: (c) => (
      <>
        <EventName name={c.getValue()} />
        {/* where there is no room for a column of fields, they stand under the name */}
        <span className="block @5xl:hidden">
          <Fields event={c.row.original} />
        </span>
      </>
    ),
  }),
  col.accessor("roundId", {
    header: "Round",
    meta: { numeric: true },
    cell: (c) => c.getValue() ?? "—",
  }),
  col.accessor("detail", {
    header: "Fields",
    meta: { onlyWide: true },
    enableSorting: false,
    cell: (c) => <Fields event={c.row.original} />,
  }),
  col.accessor("tx", {
    header: "Transaction",
    meta: { onlyWide: true },
    enableSorting: false,
    cell: (c) => (
      <CopyableHash
        value={c.getValue()}
        label={`transaction of ${c.row.original.event} in block ${c.row.original.block}`}
      />
    ),
  }),
];

export function EventTable({
  events,
  handle,
  maxHeight,
}: {
  events: readonly ChainEventRow[];
  handle?: Ref<TableHandle>;
  maxHeight?: number;
}) {
  return (
    <div className="@container">
      <DataTable
        className="-mx-4"
        label="Chain events"
        data={events}
        columns={columns}
        getRowId={(e) => e.key}
        density="compact"
        tall
        {...(handle === undefined ? {} : { handle })}
        {...(maxHeight === undefined ? {} : { maxHeight })}
      />
    </div>
  );
}
