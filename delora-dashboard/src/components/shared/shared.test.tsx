import { createColumnHelper } from "@tanstack/react-table";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiBaseUrl, type Schemas } from "../../api/client";
import { DataTable } from "../../design/primitives/DataTable";
import { IconButton } from "../../design/primitives/IconButton";
import { Panel } from "../../design/primitives/Panel";
import { body } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { Banner } from "./Banner";
import { CopyableHash } from "./CopyableHash";
import { CopyCommand } from "./CopyCommand";
import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { JsonBlock } from "./JsonBlock";
import { StageCapabilityFlag, StageFlag } from "./StageFlag";
import { StatTile } from "./StatTile";
import { VerdictBadge } from "./VerdictBadge";
import { ChevronRight } from "lucide-react";
import { clearToasts, toastsSnapshot } from "../../lib/toast";
import { http, HttpResponse } from "msw/http";
import { server } from "../../test/msw/server";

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
    renderWithClient(<StageFlag label="Bridge" state="not-available" milestone="M6" />);
    expect(screen.getByTitle("Bridge: Arrives in M6")).toBeInTheDocument();
  });
});

describe("StageCapabilityFlag (I-27: availability from GET /api/v1/capabilities)", () => {
  const caps = body("capabilities") as Schemas["Capabilities"];
  const stage2 = caps.stages.find((st) => st.id === "stage2");

  it("claims nothing while capabilities load, then says the record's policy did not run it", async () => {
    renderWithClient(<StageCapabilityFlag stage="stage2" label="Temporal" flagged={null} />);
    expect(screen.getByText("Temporal")).not.toHaveAttribute("title");
    expect(stage2?.available).toBe(true);
    expect(
      await screen.findByTitle("Temporal: not run by this record's policy"),
    ).toBeInTheDocument();
  });

  it("shows the engine's milestone while the engine reports the stage not built", async () => {
    const older = {
      ...caps,
      stages: caps.stages.map((st) =>
        st.id === "stage2" ? { ...st, available: false, milestone: "M4" } : st,
      ),
    };
    server.use(http.get(`${apiBaseUrl()}/api/v1/capabilities`, () => HttpResponse.json(older)));
    renderWithClient(<StageCapabilityFlag stage="stage2" label="Temporal" flagged={null} />);
    expect(await screen.findByTitle("Temporal: Arrives in M4")).toBeInTheDocument();
  });

  it("shows the flag once the engine reports the stage built", async () => {
    renderWithClient(
      <>
        <StageCapabilityFlag stage="stage2" label="Temporal" flagged={true} />
        <StageCapabilityFlag stage="stage2" label="Memory" flagged={false} />
      </>,
    );
    expect(await screen.findByTitle("Temporal: flagged")).toBeInTheDocument();
    expect(screen.getByTitle("Memory: clear")).toBeInTheDocument();
  });

  it("Spectral (stage1) is reported available", async () => {
    expect(caps.stages.find((st) => st.id === "stage1")?.available).toBe(true);
    renderWithClient(<StageCapabilityFlag stage="stage1" label="Spectral" flagged={true} />);
    expect(await screen.findByTitle("Spectral: flagged")).toBeInTheDocument();
  });
});

describe("CopyableHash", () => {
  it("truncates, copies the full value and confirms with a toast and a 1.5 s check", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const hash = clients[0]?.evidence_hash ?? "";
    renderWithClient(<CopyableHash value={hash} label="evidence hash" />);
    expect(screen.getByTitle(hash)).toHaveTextContent(`${hash.slice(0, 8)}…${hash.slice(-6)}`);
    fireEvent.click(screen.getByRole("button", { name: "Copy evidence hash" }));
    expect(await screen.findByRole("button", { name: "evidence hash copied" })).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith(hash);
    expect(toastsSnapshot().map((t) => t.message)).toContain("Copied evidence hash.");
    act(() => {
      vi.advanceTimersByTime(1600);
    });
    expect(screen.getByRole("button", { name: "Copy evidence hash" })).toBeInTheDocument();
    vi.useRealTimers();
  });
});

describe("copying where the browser refuses it", () => {
  const selected = () => window.getSelection()?.toString();
  beforeEach(() => {
    clearToasts();
    Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
    Object.defineProperty(document, "execCommand", { value: () => false, configurable: true });
  });

  it("says so and selects the command", async () => {
    renderWithClient(<CopyCommand command="export DELORA_NODE_KEY=dsn_1" />);
    fireEvent.click(screen.getByRole("button", { name: /^Copy command/ }));
    await waitFor(() => {
      expect(toastsSnapshot().map((t) => t.message)).toEqual([
        "Not copied. The text is selected: copy it with the keyboard.",
      ]);
    });
    expect(selected()).toBe("export DELORA_NODE_KEY=dsn_1");
    expect(screen.getByRole("button", { name: /^Copy command/ })).toBeInTheDocument();
  });

  it("shows a hash in full, since a shortened one cannot be copied by hand", async () => {
    const hash = clients[0]?.evidence_hash ?? "";
    renderWithClient(<CopyableHash value={hash} label="evidence hash" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy evidence hash" }));
    expect(await screen.findByText(hash)).toBeInTheDocument();
    await waitFor(() => {
      expect(selected()).toBe(hash);
    });
  });

  it("selects a record", async () => {
    renderWithClient(<JsonBlock title="Record" value={{ a: 1 }} copyLabel="Copy record" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy record" }));
    await waitFor(() => {
      expect(JSON.parse(selected() ?? "")).toEqual({ a: 1 });
    });
  });
});

describe("StatTile", () => {
  it("shows the milestone instead of a value when not available", () => {
    renderWithClient(<StatTile label="Settled" value="—" notAvailable="M5" />);
    expect(screen.getByText("M5")).toBeInTheDocument();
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
    renderWithClient(<EmptyState message="No runs yet." command="make e2" />);
    expect(screen.getByRole("button", { name: "Copy command make e2" })).toBeInTheDocument();
  });

  it("Banner simulated tone is announced as status", () => {
    renderWithClient(<Banner tone="simulated" title="Simulator run" />);
    expect(screen.getByRole("status")).toHaveTextContent("SimulatedSimulator run");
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
