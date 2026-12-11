import { createColumnHelper } from "@tanstack/react-table";
import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../../api/client";
import { DataTable } from "../../design/primitives/DataTable";
import { IconButton } from "../../design/primitives/IconButton";
import { Panel } from "../../design/primitives/Panel";
import { body } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { Banner } from "./Banner";
import { CopyableHash } from "./CopyableHash";
import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { StageFlag } from "./StageFlag";
import { StatTile } from "./StatTile";
import { VerdictBadge } from "./VerdictBadge";
import { ChevronRight } from "lucide-react";

interface Client {
  client_id: string;
  verdict: string;
  evidence_hash: string;
  scores: Record<string, number>;
}
const clients = (body("clients") as { items: Client[] }).items;

describe("VerdictBadge", () => {
  it("shows icon and word, never colour alone", () => {
    renderWithClient(<VerdictBadge verdict="QUARANTINE" />);
    const badge = screen.getByText("Quarantined");
    expect(badge.querySelector("svg")).not.toBeNull();
  });
});

describe("StageFlag", () => {
  it("names the milestone when the stage is not available", () => {
    renderWithClient(<StageFlag label="Temporal" state="not-available" milestone="M4" />);
    expect(screen.getByTitle("Temporal: Arrives in M4")).toBeInTheDocument();
  });
});

describe("CopyableHash", () => {
  it("truncates, copies the full value and confirms for 1.5 s", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const hash = clients[0]?.evidence_hash ?? "";
    renderWithClient(<CopyableHash value={hash} label="evidence hash" />);
    expect(screen.getByTitle(hash)).toHaveTextContent(`${hash.slice(0, 8)}…${hash.slice(-6)}`);
    fireEvent.click(screen.getByRole("button", { name: "Copy evidence hash" }));
    expect(await screen.findByText("Copied")).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith(hash);
    act(() => {
      vi.advanceTimersByTime(1600);
    });
    expect(screen.queryByText("Copied")).toBeNull();
    vi.useRealTimers();
  });
});

describe("StatTile", () => {
  it("shows the milestone instead of a value when not available", () => {
    renderWithClient(<StatTile label="Blocked" value="—" notAvailable="M4" />);
    expect(screen.getByText("M4")).toBeInTheDocument();
  });

  it("is a button when clickable", async () => {
    const onClick = vi.fn();
    renderWithClient(<StatTile label="Quarantined" value="7" onClick={onClick} />);
    await userEvent.click(screen.getByRole("button", { name: /Quarantined/ }));
    expect(onClick).toHaveBeenCalled();
  });
});

describe("states", () => {
  it("ErrorState shows the request id and retries", async () => {
    const onRetry = vi.fn();
    const error = new ApiError({
      status: 404,
      type: "urn:delora-shield:problem:unknown-round",
      title: "Not Found",
      detail: "no round",
      requestId: "abc123",
      instance: null,
    });
    renderWithClient(<ErrorState error={error} onRetry={onRetry} />);
    expect(screen.getByText("abc123")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalled();
  });

  it("ErrorState tells the user how to start an unreachable API", () => {
    const error = new ApiError({
      status: 0,
      type: "urn:delora-shield:problem:offline",
      title: "API unreachable",
      detail: "No response",
      requestId: null,
      instance: null,
    });
    renderWithClient(<ErrorState error={error} />);
    expect(screen.getByText("make api")).toBeInTheDocument();
  });

  it("EmptyState shows a copyable command", () => {
    renderWithClient(<EmptyState title="No runs" command="make e2" />);
    expect(screen.getByRole("button", { name: "Copy command make e2" })).toBeInTheDocument();
  });

  it("Banner simulated tone is announced as status", () => {
    renderWithClient(<Banner tone="simulated" title="Simulated run" />);
    expect(screen.getByRole("status")).toHaveTextContent("Simulated run");
  });
});

describe("primitives", () => {
  it("IconButton is named by its required label", () => {
    renderWithClient(<IconButton label="Next round" icon={ChevronRight} />);
    expect(screen.getByRole("button", { name: "Next round" })).toBeInTheDocument();
  });

  it("Panel warns when nested", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    renderWithClient(
      <Panel title="Outer">
        <Panel title="Inner">x</Panel>
      </Panel>,
    );
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("nested"));
  });
});

describe("DataTable", () => {
  const col = createColumnHelper<Client>();
  const columns = [
    col.accessor("client_id", { header: "Client", meta: { mono: true } }),
    col.accessor("verdict", { header: "Verdict" }),
    col.accessor((c) => c.scores.combined ?? 0, {
      id: "combined",
      header: "Combined",
      meta: { numeric: true },
    }),
  ];

  it("renders every recorded client, sorts, and right-aligns numeric columns", async () => {
    renderWithClient(
      <DataTable label="Clients" data={clients} columns={columns} getRowId={(c) => c.client_id} />,
    );
    const grid = screen.getByRole("grid", { name: "Clients" });
    expect(within(grid).getAllByRole("row")).toHaveLength(clients.length + 1);
    const header = screen.getByRole("columnheader", { name: /Combined/ });
    expect(header).toHaveAttribute("aria-sort", "none");
    expect(header).toHaveClass("text-right");
    await userEvent.click(within(header).getByRole("button"));
    expect(header).not.toHaveAttribute("aria-sort", "none");
  });

  it("moves with arrow keys, activates with Enter and escapes with Esc", async () => {
    const onRowActivate = vi.fn();
    const onEscape = vi.fn();
    renderWithClient(
      <DataTable
        label="Clients"
        data={clients}
        columns={columns}
        getRowId={(c) => c.client_id}
        onRowActivate={onRowActivate}
        onEscape={onEscape}
      />,
    );
    const rows = screen.getAllByRole("row").slice(1);
    rows[0]?.focus();
    await userEvent.keyboard("{ArrowDown}{ArrowDown}{Enter}");
    expect(onRowActivate).toHaveBeenCalledWith(clients[2]);
    await userEvent.keyboard("{Escape}");
    expect(onEscape).toHaveBeenCalled();
  });
});
