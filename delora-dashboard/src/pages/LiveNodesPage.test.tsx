/**
 * The page Live nodes (ADR-023). Recorded from an API with two live runs: one whose round is open
 * (two updates in, one node connected, two never seen, one key withdrawn) and one that is over
 * (four updates merged, a broken file rejected). The updates in it were random numbers; the routes,
 * the checks of the files and the firewall were the real ones.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { LiveNode, LiveRunDetail } from "../api/live";
import { apiBaseUrl } from "../api/client";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const open = body("live-run-open") as LiveRunDetail;
const over = body("live-run-finished") as LiveRunDetail;
const API = `${apiBaseUrl()}/api/v1/live/runs`;

/** Radix measures a switch that stands in a form; jsdom has nothing to measure with. */
class NoObserver {
  observe = () => undefined;
  unobserve = () => undefined;
  disconnect = () => undefined;
}

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", NoObserver);
  vi.useFakeTimers({ toFake: ["Date"], now: Date.parse(open.updated_utc) + 60_000 });
  server.use(fixtureHandler("live-runs-two"));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const show = (run?: LiveRunDetail) =>
  renderRoute(run === undefined ? "/live" : `/live?live=${run.id}`);
/** The page on the open run as it would be with these changes. */
const showWith = (change: Partial<LiveRunDetail>) => {
  server.use(http.get(`${API}/${open.id}`, () => HttpResponse.json({ ...open, ...change })));
  return show(open);
};
const nodes = (run: LiveRunDetail) => screen.findByRole("grid", { name: `Nodes of ${run.name}` });
const cells = async (run: LiveRunDetail, id: string) => {
  const row = within(await nodes(run))
    .getByText(id)
    .closest("tr");
  return [...(row?.querySelectorAll("td") ?? [])].map((c) => c.textContent);
};
const names = (region: HTMLElement) =>
  within(region)
    .getAllByRole("listitem")
    .map((li) => li.querySelector(".font-mono")?.textContent);

describe("a server without live nodes", () => {
  it("says how to switch them on, and offers nothing that would fail", async () => {
    server.use(fixtureHandler("live-runs"));
    show();
    expect(
      await screen.findByRole("heading", { name: "Live nodes are off on this server" }),
    ).toBeInTheDocument();
    expect(screen.getByText("DELORA_LIVE_ENABLED=1 make dev")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New live run" })).not.toBeInTheDocument();
  });
});

describe("a run whose round is open", () => {
  it("comes first, and shows who has sent and who is missing", async () => {
    show();
    expect(
      await screen.findByRole("heading", { name: "2 of 5 nodes have sent their update" }),
    ).toBeInTheDocument();
    expect(names(screen.getByRole("region", { name: "Still to send: 3" }))).toEqual([
      "bilal",
      "chen",
      "farah",
    ]);
    expect(names(screen.getByRole("region", { name: "Arrived: 2" }))).toEqual(["anna", "dua"]);
  });

  it("says of every node what it did", async () => {
    show();
    expect(await cells(open, "anna")).toEqual(
      expect.arrayContaining(["Update arrived", "120", "12.50 s"]),
    );
    expect(await cells(open, "bilal")).toContain("Connected, no update yet");
    expect(await cells(open, "chen")).toContain("Not connected yet");
    expect(await cells(open, "emil")).toContain("Key withdrawn");
  });

  it("notices when a node has gone silent", async () => {
    vi.setSystemTime(Date.parse(open.updated_utc) + 16 * 60_000);
    show();
    expect(await cells(open, "bilal")).toContain("Not heard from for over 15 minutes");
  });

  it("can be judged only with as many updates as the firewall needs", async () => {
    show();
    const judge = await screen.findByRole("button", { name: "Judge now" });
    expect(judge).toBeDisabled();
    expect(judge).toHaveAttribute("title", "Possible from 4 updates on, while a round is open");
  });

  it("is judged on request once there are enough", async () => {
    const asked = vi.fn();
    server.use(
      http.post(`${API}/${open.id}/close`, () => {
        asked();
        return HttpResponse.json({ ...open, status: "judging", sent: 4 });
      }),
    );
    showWith({ sent: 4, close_when_all_sent: false });
    await userEvent.click(await screen.findByRole("button", { name: "Judge now" }));
    await waitFor(() => {
      expect(asked).toHaveBeenCalledOnce();
    });
  });

  it("says what went wrong, and lets the step start again", async () => {
    const asked = vi.fn();
    server.use(
      http.post(`${API}/${open.id}/close`, () => {
        asked();
        return HttpResponse.json(open);
      }),
    );
    showWith({ status: "judging", sent: 5, error: "the disk is full" });
    expect(await screen.findByText("the disk is full")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Start this step again" }));
    await waitFor(() => {
      expect(asked).toHaveBeenCalledOnce();
    });
  });

  it("warns of a policy that stops nobody", async () => {
    showWith({ detects: false, policy_version: "0.6.0" });
    expect(await screen.findByText("Policy 0.6.0 only measures.")).toBeInTheDocument();
  });
});

describe("a run that is over", () => {
  it("shows what the firewall decided, and leads to each node's scores", async () => {
    show(over);
    expect(
      await screen.findByRole("heading", { name: "4 of 5 updates were merged in the last round" }),
    ).toBeInTheDocument();
    expect(names(screen.getByRole("region", { name: "Allowed (merged): 4" }))).toEqual([
      "anna",
      "bilal",
      "chen",
      "dua",
    ]);
    expect(names(screen.getByRole("region", { name: "Rejected: 1" }))).toEqual(["emil"]);
    const link = within(await nodes(over)).getByTitle("emil in round-000");
    expect(link).toHaveAttribute(
      "href",
      `/clients?exp=${over.experiment_id}&round=round-000&client=emil`,
    );
  });

  it("cannot be changed any more", async () => {
    show(over);
    await nodes(over);
    for (const name of ["Stop run", "Judge now", "Add node"])
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Withdraw key/ })).not.toBeInTheDocument();
  });

  it("is opened from the list", async () => {
    const { router } = show();
    const list = await screen.findByRole("grid", { name: "Live runs" });
    await userEvent.click(within(list).getByText(over.name));
    expect(await nodes(over)).toBeInTheDocument();
    expect(new URLSearchParams(router.state.location.search).get("live")).toBe(over.id);
  });
});

describe("what an Operator does", () => {
  it("creates a run with what stands in the form", async () => {
    const sent = vi.fn();
    server.use(
      http.post(API, async ({ request }) => {
        sent(await request.json());
        return HttpResponse.json(over, { status: 201 });
      }),
    );
    const { router } = show();
    await userEvent.click(await screen.findByRole("button", { name: "New live run" }));
    const form = within(await screen.findByRole("form", { name: "New live run" }));
    expect(form.getByRole("button", { name: "Create run" })).toBeDisabled();
    await userEvent.type(form.getByLabelText(/^Name/), " Evening round ");
    await userEvent.click(form.getByRole("button", { name: "Create run" }));
    await waitFor(() => {
      expect(new URLSearchParams(router.state.location.search).get("live")).toBe(over.id);
    });
    expect(sent).toHaveBeenCalledWith({
      name: "Evening round",
      model: "distilbert",
      rounds: 5,
      min_nodes: null,
      close_when_all_sent: true,
      own_wallets: false,
      commit_minutes: 60,
      reveal_minutes: 15,
    });
    expect(screen.queryByRole("form", { name: "New live run" })).not.toBeInTheDocument();
  });

  it("reads why the server refused, and keeps what was typed", async () => {
    const detail = "own wallets need a bridge that is running";
    server.use(
      http.post(API, () =>
        HttpResponse.json({ type: "about:blank", title: "Conflict", detail }, { status: 409 }),
      ),
    );
    show();
    await userEvent.click(await screen.findByRole("button", { name: "New live run" }));
    const form = within(await screen.findByRole("form", { name: "New live run" }));
    await userEvent.type(form.getByLabelText(/^Name/), "Evening round");
    await userEvent.click(
      form.getByRole("switch", { name: "Every node holds its own wallet and stake" }),
    );
    expect(form.getByLabelText(/^Minutes to train and commit/)).toHaveValue(60);
    await userEvent.click(form.getByRole("button", { name: "Create run" }));
    expect(await form.findByRole("alert")).toHaveTextContent(detail);
    expect(form.getByLabelText(/^Name/)).toHaveValue("Evening round");
  });

  it("gets a node's key once, with the commands for its computer", async () => {
    const sent = vi.fn();
    server.use(
      http.post(`${API}/${open.id}/nodes`, async ({ request }) => {
        sent(await request.json());
        return HttpResponse.json({ id: "gul", key: "EXAMPLE", run_id: open.id }, { status: 201 });
      }),
    );
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Add node" }));
    const form = within(await screen.findByRole("form", { name: "Add a node" }));
    await userEvent.type(form.getByLabelText(/^Name/), "gul");
    await userEvent.click(form.getByRole("button", { name: "Add node" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Node gul was added" }));
    expect(sent).toHaveBeenCalledWith({ node_id: "gul" });
    expect(dialog.getByText("export DELORA_NODE_KEY=EXAMPLE")).toBeInTheDocument();
    expect(dialog.getByText(/^\.venv\/bin\/python -m delora_client\.node/)).toBeInTheDocument();
    await userEvent.click(dialog.getByRole("button", { name: "Windows" }));
    expect(dialog.getByText('$env:DELORA_NODE_KEY="EXAMPLE"')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole("button", { name: "I have copied the key" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    // not even when the dialog is opened again
    await userEvent.click(screen.getByRole("button", { name: "Add node" }));
    expect(await screen.findByRole("form", { name: "Add a node" })).toBeInTheDocument();
    expect(screen.queryByText(/EXAMPLE/)).not.toBeInTheDocument();
  });

  it("withdraws a key", async () => {
    const gone = vi.fn();
    server.use(
      http.delete(`${API}/${open.id}/nodes/:node`, ({ params }) => {
        gone(params.node);
        return HttpResponse.json(open);
      }),
    );
    show();
    await nodes(open);
    expect(screen.queryByRole("button", { name: "Withdraw key of emil" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Withdraw key of chen" }));
    await waitFor(() => {
      expect(gone).toHaveBeenCalledWith("chen");
    });
  });

  it("stops a run only after a second question", async () => {
    const stopped = vi.fn();
    server.use(
      http.post(`${API}/${open.id}/stop`, () => {
        stopped();
        return HttpResponse.json({ ...open, status: "stopped" });
      }),
    );
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Stop run" }));
    const ask = () => screen.findByRole("dialog", { name: `Stop ${open.name}?` });
    await userEvent.click(within(await ask()).getByRole("button", { name: "Keep it running" }));
    expect(stopped).not.toHaveBeenCalled();
    await userEvent.click(await screen.findByRole("button", { name: "Stop run" }));
    await userEvent.click(within(await ask()).getByRole("button", { name: "Stop run" }));
    await waitFor(() => {
      expect(stopped).toHaveBeenCalledOnce();
    });
  });
});

it("a Viewer sees the run, and nothing to press", async () => {
  server.use(fixtureHandler("auth-me-viewer"));
  show();
  await nodes(open);
  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "New live run" })).not.toBeInTheDocument();
  });
  for (const name of ["Stop run", "Judge now", "Add node", "Withdraw key of chen"])
    expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
});

describe("nodes with their own wallets (ADR-025)", () => {
  const wallet = (state: NonNullable<LiveNode["wallet"]>["state"], stake: string | null) => ({
    address: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
    state,
    stake,
  });
  const chain = {
    chain_id: 31337,
    coordinator: "0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0",
    minimum_stake: "100",
    number: 1,
    ready: 4,
    committed: 3,
    revealed: 2,
    commit_deadline_utc: null,
    reveal_deadline_utc: null,
  } as NonNullable<LiveRunDetail["chain"]>;

  it("shows each owner's stake, and leaves the closing of a round to the chain", async () => {
    showWith({
      own_wallets: true,
      chain,
      sent: 5,
      items: open.items.map((n) => ({
        ...n,
        wallet: n.node_id === "dua" ? wallet("slashed", "0") : wallet("committed", "100"),
      })),
    });
    expect((await cells(open, "dua")).join()).toContain("Slashed, 0 DLORA");
    expect((await cells(open, "anna")).join()).toContain("Committed, 100 DLORA");
    const judge = screen.getByRole("button", { name: "Judge now" });
    expect(judge).toBeDisabled();
    expect(judge).toHaveAttribute("title", "The windows on the chain close this round");
  });
});
