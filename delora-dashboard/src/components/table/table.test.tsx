/**
 * I-26: fuzzy search, toasts, table refinements (multi-select, resize, sticky first column,
 * column visibility, saved views), last-viewed memory and run breadcrumbs.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RUN } from "../../test/run";
import { readLastViewed, rememberView, restoreTarget, searchFor } from "../../app/lastViewed";
import {
  DataTable,
  MAX_COLUMN_PX,
  MIN_COLUMN_PX,
  RESIZE_STEP_PX,
} from "../../design/primitives/DataTable";
import { fuzzyFilter, fuzzyMatch } from "../../lib/fuzzy";
import { writeSetting } from "../../lib/storage";
import { clearToasts, TOAST_LIMIT, TOAST_MS, toast, toastsSnapshot } from "../../lib/toast";
import { body } from "../../test/fixtures";
import { renderRoute, renderWithClient } from "../../test/render";
import { Toaster } from "../shell/Toaster";
import { scopeCrumbs } from "../shell/PageHeader";
import { TableViewControls, columnChoices } from "./TableViewControls";
import { readViews, useTableView } from "./useTableView";

interface Client {
  client_id: string;
  verdict: string;
  policy_version: string;
}
const clients = (body("clients") as { items: Client[] }).items;
const EXP = "e2_detection--backdoor-r0_4-a0_5-s0";

describe("fuzzy search", () => {
  it("matches characters in order, case-insensitively", () => {
    expect(fuzzyMatch("gtc", "Go to Clients")?.indices).toEqual([0, 3, 6]);
    expect(fuzzyMatch("CLI", "go to clients")).not.toBeNull();
    expect(fuzzyMatch("xyz", "Go to Clients")).toBeNull();
    expect(fuzzyMatch("", "anything")?.score).toBe(0);
  });

  it("ranks consecutive and word-start matches first, keeping order on ties", () => {
    const items = ["Open client client-10", "Open client client-01", "Go to Clients"];
    expect(fuzzyFilter("client-01", items, (s) => s)[0]).toBe("Open client client-01");
    expect(fuzzyFilter("", items, (s) => s)).toEqual(items);
    expect(fuzzyFilter("zz", items, (s) => s)).toEqual([]);
  });

  it("ranks a label match above a match only in the keywords", () => {
    const pages = [
      { label: "Go to Audit log", keywords: "The hash-chained record of every verdict." },
      { label: "Go to Chain and ledger", keywords: "Contract status, stakes and settlements." },
    ];
    const ranked = fuzzyFilter(
      "go to chain",
      pages,
      (p) => p.label,
      (p) => p.keywords,
    );
    expect(ranked.map((p) => p.label)).toEqual(["Go to Chain and ledger", "Go to Audit log"]);
    expect(
      fuzzyFilter(
        "verdict",
        pages,
        (p) => p.label,
        (p) => p.keywords,
      ),
    ).toHaveLength(1);
  });
});

describe("toasts", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("keeps at most three, newest last", () => {
    for (const m of ["one", "two", "three", "four"]) toast(m);
    expect(toastsSnapshot().map((t) => t.message)).toEqual(["two", "three", "four"]);
    expect(TOAST_LIMIT).toBe(3);
  });

  it("render bottom right in a polite live region and dismiss after 5 s", () => {
    vi.useFakeTimers();
    render(<Toaster />);
    act(() => {
      toast("Export ready.", { tone: "success" });
    });
    const region = screen.getByRole("status");
    expect(region).toHaveAttribute("aria-live", "polite");
    expect(within(region).getByText("Export ready.")).toBeInTheDocument();
    const place = screen.getByRole("region", { name: "Notifications" });
    expect(place).toHaveClass("right-4");
    expect(place).toHaveStyle({ bottom: "16px" });
    act(() => {
      vi.advanceTimersByTime(TOAST_MS - 100);
    });
    expect(screen.getByText("Export ready.")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(screen.queryByText("Export ready.")).toBeNull();
  });

  it("do not wait for a pointer that only rests where they appear", () => {
    vi.useFakeTimers();
    render(<Toaster />);
    act(() => {
      toast("Job finished.");
    });
    // The browser says "entered" when a notice comes up under a pointer that did not move.
    fireEvent.mouseEnter(screen.getByRole("status"));
    act(() => {
      vi.advanceTimersByTime(TOAST_MS + 100);
    });
    expect(screen.queryByText("Job finished.")).toBeNull();
  });

  it("go on after one of them was dismissed with its own button", () => {
    vi.useFakeTimers();
    render(<Toaster />);
    act(() => {
      toast("First.");
      toast("Second.");
    });
    const [dismiss] = screen.getAllByRole("button", { name: "Dismiss notification" });
    if (!dismiss) throw new Error("no notice");
    act(() => {
      dismiss.focus();
    });
    fireEvent.click(dismiss);
    expect(screen.queryByText("First.")).toBeNull();
    act(() => {
      vi.advanceTimersByTime(TOAST_MS + 100);
    });
    expect(screen.queryByText("Second.")).toBeNull();
  });

  it("pause while hovered and resume after", () => {
    vi.useFakeTimers();
    render(<Toaster />);
    act(() => {
      toast("Job finished.");
    });
    const region = screen.getByRole("status");
    fireEvent.mouseEnter(region);
    fireEvent.mouseMove(region);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS * 3);
    });
    expect(screen.getByText("Job finished.")).toBeInTheDocument();
    fireEvent.mouseLeave(region);
    act(() => {
      vi.advanceTimersByTime(TOAST_MS + 100);
    });
    expect(screen.queryByText("Job finished.")).toBeNull();
  });

  it("can be dismissed and can carry one action", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(<Toaster />);
    act(() => {
      toast("Run failed; retry?", { tone: "error", action: { label: "Retry", onClick } });
    });
    // 24 px high, like every other control (WCAG 2.5.8).
    expect(screen.getByRole("button", { name: "Retry" })).toHaveClass("min-h-6");
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(onClick).toHaveBeenCalledOnce();
    expect(screen.queryByText("Run failed; retry?")).toBeNull();
    act(() => {
      toast("Copied.");
    });
    await user.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(toastsSnapshot()).toHaveLength(0);
    clearToasts();
  });
});

const col = createColumnHelper<Client>();
const columns = [
  col.accessor("client_id", { header: "Client" }),
  col.accessor("verdict", { header: "Verdict" }),
  col.accessor("policy_version", { header: "Policy" }),
];
const rows = clients.slice(0, 6);

function SelectableTable({ onCopy }: { onCopy?: (ids: string[]) => void }) {
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  return (
    <DataTable
      label="Clients"
      data={rows}
      columns={columns}
      getRowId={(c) => c.client_id}
      multiSelect={{
        selected,
        onChange: setSelected,
        actions: (ids) => (
          <button type="button" onClick={() => onCopy?.(ids)}>
            Copy ids
          </button>
        ),
      }}
    />
  );
}

function dataRows() {
  return within(screen.getByRole("grid", { name: "Clients" }))
    .getAllByRole("row")
    .slice(1);
}

describe("DataTable keyboard multi-select", () => {
  it("Space toggles, Shift+Arrow extends, Ctrl+A selects all, Esc clears", async () => {
    const user = userEvent.setup();
    const onCopy = vi.fn();
    renderWithClient(<SelectableTable onCopy={onCopy} />);
    const grid = screen.getByRole("grid", { name: "Clients" });
    expect(grid).toHaveAttribute("aria-multiselectable", "true");
    dataRows()[0]?.focus();
    await user.keyboard(" ");
    expect(dataRows()[0]).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("1 selected")).toBeInTheDocument();
    await user.keyboard("{Shift>}{ArrowDown}{ArrowDown}{/Shift}");
    expect(dataRows().map((r) => r.getAttribute("aria-selected"))).toEqual([
      "true",
      "true",
      "true",
      "false",
      "false",
      "false",
    ]);
    await user.click(screen.getByRole("button", { name: "Copy ids" }));
    expect(onCopy).toHaveBeenCalledWith(rows.slice(0, 3).map((r) => r.client_id));
    dataRows()[2]?.focus();
    await user.keyboard(" ");
    expect(dataRows()[2]).toHaveAttribute("aria-selected", "false");
    await user.keyboard("{Control>}a{/Control}");
    expect(screen.getByText(`${String(rows.length)} selected`)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region", { name: "Selection" })).toBeNull();
  });

  it("Ctrl+click toggles and Shift+click selects a range", async () => {
    const user = userEvent.setup();
    renderWithClient(<SelectableTable />);
    const [first, , third] = dataRows();
    if (!first || !third) throw new Error("rows missing");
    await user.keyboard("{Control>}");
    await user.click(first);
    await user.keyboard("{/Control}");
    await user.keyboard("{Shift>}");
    await user.click(third);
    await user.keyboard("{/Shift}");
    expect(screen.getByText("3 selected")).toBeInTheDocument();
  });
});

describe("DataTable columns", () => {
  it("the first column is sticky", () => {
    renderWithClient(
      <DataTable label="Clients" data={rows} columns={columns} getRowId={(c) => c.client_id} />,
    );
    const header = screen.getByRole("columnheader", { name: /Client/ });
    expect(header).toHaveClass("sticky", "left-0");
    const firstCell = dataRows()[0]?.querySelector("td");
    expect(firstCell).toHaveClass("sticky", "left-0");
  });

  it("resizes from the keyboard and resets with Enter", async () => {
    const user = userEvent.setup();
    const onSizing = vi.fn();
    const { rerender } = renderWithClient(
      <DataTable
        label="Clients"
        data={rows}
        columns={columns}
        getRowId={(c) => c.client_id}
        columnSizing={{ verdict: 200 }}
        onColumnSizingChange={onSizing}
      />,
    );
    const handle = screen.getByRole("separator", { name: "Resize Verdict column" });
    expect(handle).toHaveAttribute("aria-valuenow", "200");
    expect(handle).toHaveAttribute("aria-valuemin", String(MIN_COLUMN_PX));
    expect(handle).toHaveAttribute("aria-valuemax", String(MAX_COLUMN_PX));
    expect(screen.getByRole("columnheader", { name: /Verdict/ })).toHaveStyle({ width: "200px" });
    handle.focus();
    await user.keyboard("{ArrowRight}");
    expect(onSizing).toHaveBeenLastCalledWith({ verdict: 200 + RESIZE_STEP_PX });
    await user.keyboard("{ArrowLeft}");
    expect(onSizing).toHaveBeenLastCalledWith({ verdict: 200 - RESIZE_STEP_PX });
    await user.keyboard("{Enter}");
    expect(onSizing).toHaveBeenLastCalledWith({});
    rerender(
      <DataTable
        label="Clients"
        data={rows}
        columns={columns}
        getRowId={(c) => c.client_id}
        columnSizing={{ verdict: 10_000 }}
      />,
    );
    // Uncontrolled mode keeps working, and widths are clamped on the next step.
    expect(screen.getByRole("separator", { name: "Resize Verdict column" })).toBeInTheDocument();
  });

  it("gives the handle 24 px to grab, and keeps the last one inside the table", () => {
    renderWithClient(
      <DataTable
        label="Clients"
        data={rows}
        columns={columns}
        getRowId={(c) => c.client_id}
        resizable
      />,
    );
    const handles = screen.getAllByRole("separator");
    for (const handle of handles) expect(handle).toHaveClass("w-6");
    expect(handles[0]).toHaveClass("-right-3");
    expect(handles.at(-1)).toHaveClass("right-0");
  });

  it("keeps the handle inside where the columns after it are left out", () => {
    const some = [
      col.accessor("client_id", { header: "Client" }),
      col.accessor("verdict", { header: "Verdict" }),
      col.accessor("policy_version", { header: "Policy", meta: { notOnPhone: true } }),
    ];
    renderWithClient(
      <DataTable
        label="Clients"
        data={rows}
        columns={some}
        getRowId={(c) => c.client_id}
        resizable
      />,
    );
    const [client, verdict] = screen.getAllByRole("separator");
    expect(client).not.toHaveClass("max-sm:right-0");
    expect(verdict).toHaveClass("max-sm:right-0");
  });

  it("cuts a long name, and says it whole on hover", () => {
    const long = "W".repeat(120);
    const named = createColumnHelper<{ name: string }>();
    renderWithClient(
      <DataTable
        label="Runs"
        data={[{ name: long }]}
        columns={[named.accessor("name", { header: "Run", meta: { name: true } })]}
        getRowId={(r) => r.name}
      />,
    );
    const cell = screen.getByText(long);
    expect(cell).toHaveClass("truncate", "max-w-[32ch]");
    expect(cell).toHaveAttribute("title", long);
  });

  it("hides columns through columnVisibility", () => {
    renderWithClient(
      <DataTable
        label="Clients"
        data={rows}
        columns={columns}
        getRowId={(c) => c.client_id}
        columnVisibility={{ policy_version: false }}
      />,
    );
    expect(screen.queryByRole("columnheader", { name: /Policy/ })).toBeNull();
    expect(screen.getByRole("columnheader", { name: /Verdict/ })).toBeInTheDocument();
  });
});

function ViewHarness() {
  const view = useTableView("test", ["verdict", "q"]);
  return (
    <>
      <TableViewControls view={view} columns={columnChoices(columns)} />
      <DataTable
        label="Clients"
        data={rows}
        columns={columns}
        getRowId={(c) => c.client_id}
        density={view.density}
        columnVisibility={view.visibility}
      />
    </>
  );
}

function renderViews(url: string) {
  const router = createMemoryRouter([{ path: "/", element: <ViewHarness /> }], {
    initialEntries: [url],
  });
  renderWithClient(<RouterProvider router={router} />);
  return router;
}

describe("saved views, columns and density", () => {
  it("columnChoices leaves the first column out", () => {
    expect(columnChoices(columns)).toEqual([
      { id: "verdict", label: "Verdict" },
      { id: "policy_version", label: "Policy" },
    ]);
  });

  it("hides a column from the Columns menu and toggles density", async () => {
    const user = userEvent.setup();
    renderViews("/");
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Policy" }));
    expect(screen.queryByRole("columnheader", { name: /Policy/ })).toBeNull();
    const density = screen.getByRole("button", { name: "Compact rows" });
    await user.click(density);
    expect(density).toHaveAttribute("aria-pressed", "true");
    expect(dataRows()[0]).toHaveStyle({ height: "28px" });
  });

  it("saves the filters and columns under a name, applies and deletes the view", async () => {
    const user = userEvent.setup();
    const router = renderViews("/?verdict=QUARANTINE&q=client-0&exp=x");
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Verdict" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Views" }));
    await user.type(screen.getByLabelText("Save current view as"), "Quarantined");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(readViews("test")).toEqual([
      {
        name: "Quarantined",
        filters: { verdict: "QUARANTINE", q: "client-0" },
        hidden: ["verdict"],
        density: "comfortable",
        sizing: {},
      },
    ]);
    await user.keyboard("{Escape}");
    // Change the filters and columns, then apply the saved view.
    await act(() => router.navigate("/?exp=x&q=other"));
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Verdict" }));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("columnheader", { name: /Verdict/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Views" }));
    await user.click(screen.getByRole("button", { name: "Apply view Quarantined" }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("?exp=x&verdict=QUARANTINE&q=client-0");
    });
    expect(screen.queryByRole("columnheader", { name: /Verdict/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Delete view Quarantined" }));
    expect(readViews("test")).toEqual([]);
  });

  it("ignores corrupt stored views", () => {
    writeSetting("views.test", "{not json");
    expect(readViews("test")).toEqual([]);
    writeSetting("views.test", JSON.stringify([{ name: 3 }]));
    expect(readViews("test")).toEqual([]);
  });
});

describe("last viewed memory", () => {
  it("searchFor carries the run and adds back the page's client for the same run", () => {
    rememberView("/clients", `?exp=${EXP}&round=round-000&client=client-04&q=x`);
    expect(readLastViewed("/clients")?.toString()).toBe(
      `exp=${EXP}&round=round-000&client=client-04`,
    );
    expect(searchFor("/clients", `?exp=${EXP}&round=round-000`)).toBe(
      `?exp=${EXP}&round=round-000&client=client-04`,
    );
    // Another run: the client is not carried over.
    expect(searchFor("/clients", `?exp=other&round=round-000`)).toBe("?exp=other&round=round-000");
    // No current selection: the whole memory.
    expect(searchFor("/clients", "")).toBe(`?exp=${EXP}&round=round-000&client=client-04`);
    expect(searchFor("/spectral", "")).toBe("");
  });

  it("restoring never targets the URL that is already open", () => {
    rememberView("/studio", "?mode=quick");
    expect(restoreTarget("/studio", "?mode=quick")).toBeNull();
    expect(restoreTarget("/studio", "")).toBe("/studio?mode=quick");
  });

  it("a link's own tab and job win over the remembered ones", () => {
    rememberView("/studio", `?exp=${EXP}&round=round-000&mode=sessions&job=old`);
    expect(restoreTarget("/studio", "?mode=quick&job=new")).toBe(
      `/studio?exp=${EXP}&round=round-000&job=new&mode=quick`,
    );
  });

  it("a bare page URL returns to the page's last view", async () => {
    rememberView("/clients", `?exp=${EXP}&round=round-000&client=client-00`);
    const { router } = renderRoute("/clients");
    await waitFor(() => {
      expect(router.state.location.search).toBe(`?exp=${EXP}&round=round-000&client=client-00`);
    });
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("the side nav returns to the page's last client", async () => {
    const user = userEvent.setup();
    rememberView("/clients", `?exp=${EXP}&round=round-000&client=client-00`);
    const { router } = renderRoute("/settings" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    await user.click(
      within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", {
        name: "Clients",
      }),
    );
    await waitFor(() => {
      expect(router.state.location.search).toContain("client=client-00");
    });
  });
});

describe("breadcrumbs", () => {
  it("continue into the experiment, round and client", () => {
    const params = new URLSearchParams(`exp=${EXP}&round=round-000&client=client-00&q=x`);
    expect(scopeCrumbs(params, "round").map((c) => [c.label, c.search])).toEqual([
      [EXP, `?exp=${EXP}`],
      ["round-000", `?exp=${EXP}&round=round-000`],
      ["client-00", `?exp=${EXP}&round=round-000&client=client-00`],
    ]);
    expect(scopeCrumbs(params, "experiment").map((c) => c.label)).toEqual([EXP]);
    expect(scopeCrumbs(params, undefined)).toEqual([]);
  });

  it("the Clients page breadcrumb ends at the open client", async () => {
    renderRoute(`/clients${RUN}&client=client-00`);
    // The open drawer is modal, so the page behind it is aria-hidden: query hidden elements too.
    const crumbs = await screen.findByRole("navigation", { name: "Breadcrumb", hidden: true });
    expect(within(crumbs).getByRole("link", { name: "Clients", hidden: true })).toBeInTheDocument();
    expect(
      within(crumbs).getByRole("link", { name: "round-000", hidden: true }),
    ).toBeInTheDocument();
    expect(within(crumbs).getByText("client-00")).toHaveAttribute("aria-current", "page");
  });
});
