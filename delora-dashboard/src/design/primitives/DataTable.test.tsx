import { createColumnHelper } from "@tanstack/react-table";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { describe, expect, it } from "vitest";

import { DataTable, type TableHandle } from "./DataTable";

interface Reading {
  id: string;
  score: number | null;
  flags: string[];
}
const DATA: Reading[] = [
  { id: "a", score: 0.25, flags: ["spectral"] },
  { id: "b", score: 0.5, flags: [] },
  { id: "c", score: null, flags: ["spectral", "temporal"] },
];
const col = createColumnHelper<Reading>();
const columns = [
  col.accessor("id", { header: "Client" }),
  col.accessor("score", {
    header: "Score",
    sortUndefined: "last",
    cell: (c) => (c.getValue() ?? 0).toFixed(1),
  }),
  col.display({
    id: "flags",
    header: "Flags",
    meta: {
      csv: [
        { header: "Spectral flag", value: (r) => String(r.flags.includes("spectral")) },
        { header: "Temporal flag", value: (r) => String(r.flags.includes("temporal")) },
      ],
    },
    cell: (c) => c.row.original.flags.length,
  }),
];

function setup(hidden: Record<string, boolean> = {}) {
  const handle = createRef<TableHandle>();
  render(
    <DataTable
      label="Readings"
      data={DATA}
      columns={columns}
      getRowId={(r) => r.id}
      columnVisibility={hidden}
      handle={handle}
    />,
  );
  return () => handle.current?.read();
}

describe("a table read as data", () => {
  it("gives the exact values under the columns' names, not the rounded text", () => {
    expect(setup()()).toEqual({
      header: ["Client", "Score", "Spectral flag", "Temporal flag"],
      rows: [
        ["a", 0.25, "true", "false"],
        ["b", 0.5, "false", "false"],
        ["c", null, "true", "true"],
      ],
    });
  });

  it("follows the order and the columns on screen", async () => {
    const read = setup({ flags: false });
    await userEvent.click(screen.getByRole("button", { name: "Client" }));
    await userEvent.click(screen.getByRole("button", { name: "Client" }));
    expect(read()).toEqual({
      header: ["Client", "Score"],
      rows: [
        ["c", null],
        ["b", 0.5],
        ["a", 0.25],
      ],
    });
  });
});
