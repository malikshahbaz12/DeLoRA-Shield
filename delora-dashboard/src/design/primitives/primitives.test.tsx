import { createColumnHelper } from "@tanstack/react-table";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { ButtonGroup } from "./ButtonGroup";
import { DataTable } from "./DataTable";
import { Input } from "./Input";
import { SegmentedControl } from "./SegmentedControl";
import { Select } from "./Select";
import { ChartSkeleton, TableSkeleton, TextSkeleton } from "./Skeleton";
import { Slider } from "./Slider";

describe("SegmentedControl", () => {
  function View({ onChange }: { onChange: (v: string) => void }) {
    const [value, setValue] = useState<"chart" | "table">("chart");
    return (
      <SegmentedControl
        label="View"
        value={value}
        onChange={(v) => {
          setValue(v);
          onChange(v);
        }}
        segments={[
          { value: "chart", label: "Chart", name: "Chart view" },
          { value: "table", label: "Table", name: "Table view" },
        ]}
      />
    );
  }

  it("is a named group of toggles with one pressed, usable from the keyboard", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<View onChange={onChange} />);
    expect(screen.getByRole("group", { name: "View" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chart view", pressed: true })).toBeInTheDocument();
    await user.tab();
    await user.tab();
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenCalledExactlyOnceWith("table");
    expect(screen.getByRole("button", { name: "Table view", pressed: true })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chart view", pressed: false })).toBeInTheDocument();
  });
});

describe("ButtonGroup", () => {
  it("is a named group of actions: each does its own thing and none stays pressed", async () => {
    const user = userEvent.setup();
    const top = vi.fn();
    const side = vi.fn();
    render(
      <ButtonGroup
        label="Camera"
        actions={[
          { key: "top", label: "Top", onClick: top },
          { key: "side", label: "Side", name: "Side view", onClick: side, disabled: true },
        ]}
      />,
    );
    const group = within(screen.getByRole("group", { name: "Camera" }));
    await user.click(group.getByRole("button", { name: "Top" }));
    expect(top).toHaveBeenCalledOnce();
    expect(group.getByRole("button", { name: "Top" })).not.toHaveAttribute("aria-pressed");
    await user.click(group.getByRole("button", { name: "Side view" }));
    expect(side).not.toHaveBeenCalled();
  });
});

describe("Input", () => {
  it("says that it is invalid, not only with a red border", () => {
    const { rerender } = render(<Input aria-label="Client id" invalid />);
    expect(screen.getByRole("textbox", { name: "Client id" })).toBeInvalid();
    rerender(<Input aria-label="Client id" />);
    expect(screen.getByRole("textbox", { name: "Client id" })).toBeValid();
  });
});

describe("Slider", () => {
  it("is the native control: a name, a value in words, whole steps", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <Slider
        label="Viewing round"
        value={3}
        min={0}
        max={5}
        valueText="round 3 of 5"
        onChange={onChange}
      />,
    );
    const slider = screen.getByRole("slider", { name: "Viewing round" });
    expect(slider).toHaveAttribute("aria-valuetext", "round 3 of 5");
    expect(slider).toHaveAttribute("step", "1");
    await user.tab();
    expect(slider).toHaveFocus();
  });
});

describe("Select", () => {
  it("shows a code beside the words in the open list, and only the words when closed", async () => {
    const user = userEvent.setup();
    const onValueChange = vi.fn();
    render(
      <Select
        label="Reason"
        value="all"
        onValueChange={onValueChange}
        options={[
          { value: "all", label: "Any reason" },
          { value: "S1:PEER", label: "Similar to its peers", hint: "S1:PEER" },
        ]}
      />,
    );
    const closed = screen.getByRole("combobox", { name: "Reason" });
    expect(closed).toHaveTextContent(/^Any reason$/);
    closed.focus();
    await user.keyboard("{ArrowDown}");
    const option = await screen.findByRole("option", { name: /Similar to its peers/ });
    expect(option).toHaveTextContent("S1:PEER");
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onValueChange).toHaveBeenCalledWith("S1:PEER");
  });
});

describe("skeletons", () => {
  it("announce that something loads, once", () => {
    render(
      <>
        <TextSkeleton />
        <TableSkeleton rows={3} columns={2} />
        <ChartSkeleton height={200} />
      </>,
    );
    expect(screen.getAllByRole("status", { name: "Loading" })).toHaveLength(3);
  });
});

describe("DataTable", () => {
  interface Row {
    id: string;
    group: string;
  }
  const rows: Row[] = [
    { id: "a", group: "Stage 0" },
    { id: "b", group: "Stage 1" },
    { id: "c", group: "Stage 1" },
  ];
  const col = createColumnHelper<Row>();
  const columns = [col.accessor("id", { header: "Name" })];

  it("puts one heading over each run of rows, and none once the table is sorted", async () => {
    const user = userEvent.setup();
    render(
      <DataTable
        label="Parameters"
        data={rows}
        columns={columns}
        getRowId={(r) => r.id}
        groupOf={(r) => r.group}
      />,
    );
    const grid = screen.getByRole("grid", { name: "Parameters" });
    expect(within(grid).getAllByText("Stage 1")).toHaveLength(1);
    expect(within(grid).getAllByText("Stage 0")).toHaveLength(1);
    await user.click(within(grid).getByRole("button", { name: /Name/ }));
    expect(within(grid).queryByText("Stage 1")).not.toBeInTheDocument();
  });

  it("draws every row of a long list and scrolls inside a box of limited height", () => {
    const many = Array.from({ length: 40 }, (_, i) => ({ id: String(i), group: "" }));
    render(
      <DataTable
        label="Scenarios"
        data={many}
        columns={columns}
        getRowId={(r) => r.id}
        maxHeight={400}
      />,
    );
    const grid = screen.getByRole("grid", { name: "Scenarios" });
    expect(within(grid).getAllByRole("row")).toHaveLength(41);
    expect(grid.parentElement).toHaveStyle({ maxHeight: "400px" });
  });

  it("tints the selected row, and only that one", () => {
    render(
      <DataTable
        label="Runs"
        data={rows}
        columns={columns}
        getRowId={(r) => r.id}
        selectedId="b"
        onRowActivate={vi.fn()}
      />,
    );
    const tint = within(screen.getByRole("grid", { name: "Runs" }))
      .getAllByRole("row")
      .slice(1)
      .map((r) => [r.classList.contains("bg-accent-weak"), r.classList.contains("bg-surface")]);
    expect(tint).toEqual([
      [false, true],
      [true, false], // never both: the later rule of the stylesheet would hide the tint
      [false, true],
    ]);
  });
});
