/**
 * I-26: every keyboard shortcut and every command-palette command has a test here, plus the
 * palette's combobox semantics and the shortcuts help.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it, vi } from "vitest";

import { apiBaseUrl, type Schemas } from "../../api/client";
import type { DeloraEvent } from "../../api/events";
import { RUN } from "../../app/router.test";
import {
  createShortcutMatcher,
  isTypingTarget,
  SEQUENCE_MS,
  shortcutTable,
  setSingleKeyShortcuts,
  singleKeyShortcutsEnabled,
  type KeyLike,
} from "../../app/shortcuts";
import { toastsSnapshot } from "../../lib/toast";
import { body, fixture } from "../../test/fixtures";
import { server } from "../../test/msw/server";
import { renderRoute } from "../../test/render";
import { labFinishedToast, studioFinishedToast } from "./CommandLayer";

const EXP = "e2_detection--backdoor-r0_4-a0_5-s0";
const experiments = (body("experiments") as Schemas["ExperimentList"]).items;
const rounds = body("rounds") as Schemas["RoundList"];
const clients = (body("clients") as { items: { client_id: string }[] }).items;
const created = body("lab-create") as { id: string };

/** The recorded round list plus a copy of its round as "round-001", to have a next round. */
function twoRounds() {
  const second = { ...rounds.items[0], round_id: "round-001" };
  const missing = fixture("round-missing");
  return [
    http.get(`${apiBaseUrl()}/api/v1/experiments/${EXP}/rounds`, () =>
      HttpResponse.json({ ...rounds, items: [...rounds.items, second] }),
    ),
    // round-001 has no recorded data: its detail requests answer like a missing round.
    http.get(`${apiBaseUrl()}/api/v1/experiments/${EXP}/rounds/round-001*`, () =>
      HttpResponse.json(missing.body as never, { status: missing.status }),
    ),
  ];
}

const key = (k: string, extra: Partial<KeyLike> = {}): KeyLike => ({
  key: k,
  ctrlKey: false,
  metaKey: false,
  altKey: false,
  target: document.body,
  timeStamp: 1000,
  ...extra,
});

describe("shortcut matcher", () => {
  const goTargets: [string, string][] = [
    ["o", "/"],
    ["s", "/spectral"],
    ["c", "/clients"],
    ["t", "/lab"],
    ["b", "/benchmarks"],
    ["a", "/audit"],
    ["m", "/attacks"],
  ];
  it.each(goTargets)("g %s goes to %s", (second, path) => {
    const match = createShortcutMatcher(() => false);
    expect(match(key("g"))).toBeNull();
    expect(match(key(second, { timeStamp: 1200 }))).toEqual({ type: "go", path });
  });

  it("g t goes to the Studio once the Studio route exists", () => {
    const match = createShortcutMatcher(() => true);
    match(key("g"));
    expect(match(key("t", { timeStamp: 1100 }))).toEqual({ type: "go", path: "/studio" });
  });

  it("a g sequence expires", () => {
    const match = createShortcutMatcher(() => false);
    match(key("g"));
    expect(match(key("o", { timeStamp: 1000 + SEQUENCE_MS + 1 }))).toBeNull();
  });

  it.each([
    ["[", { type: "round", step: -1 }],
    ["]", { type: "round", step: 1 }],
    ["/", { type: "search" }],
    ["?", { type: "help" }],
    ["Escape", { type: "escape" }],
  ])("%s maps to its action", (k, action) => {
    expect(createShortcutMatcher(() => false)(key(k))).toEqual(action);
  });

  it("Ctrl+K and Cmd+K open the palette", () => {
    const match = createShortcutMatcher(() => false);
    expect(match(key("k", { ctrlKey: true }))).toEqual({ type: "palette" });
    expect(match(key("K", { metaKey: true }))).toEqual({ type: "palette" });
  });

  it("other modifier chords are ignored", () => {
    const match = createShortcutMatcher(() => false);
    expect(match(key("[", { ctrlKey: true }))).toBeNull();
    expect(match(key("g", { altKey: true }))).toBeNull();
  });

  it("never fires inside text inputs", () => {
    const match = createShortcutMatcher(() => false);
    const input = document.createElement("input");
    const textarea = document.createElement("textarea");
    const editable = document.createElement("div");
    editable.contentEditable = "true";
    Object.defineProperty(editable, "isContentEditable", { value: true });
    for (const target of [input, textarea, editable]) {
      for (const k of ["g", "[", "]", "/", "?", "Escape"]) {
        expect(match(key(k, { target }))).toBeNull();
      }
      expect(match(key("k", { target, ctrlKey: true }))).toBeNull();
    }
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    expect(isTypingTarget(checkbox)).toBe(false);
  });

  it("leaves the letters typed in an open list to the list, which finds an option by them", () => {
    const match = createShortcutMatcher(() => true);
    for (const role of ["listbox", "menu"]) {
      const list = document.createElement("div");
      list.setAttribute("role", role);
      const option = document.createElement("div");
      list.append(option);
      for (const target of [list, option]) {
        for (const k of ["g", "o", "r", "[", "]", "/", "?"])
          expect(match(key(k, { target }))).toBeNull();
        expect(match(key("k", { target, ctrlKey: true }))).toEqual({ type: "palette" });
      }
    }
  });

  it("r on a closed select is the select's own; on the run control it opens the runs", () => {
    const match = createShortcutMatcher(() => true);
    const select = document.createElement("button");
    select.setAttribute("role", "combobox");
    expect(match(key("r", { target: select }))).toBeNull();
    // The keys that no select uses keep working there, as after choosing a round.
    expect(match(key("]", { target: select }))).toEqual({ type: "round", step: 1 });
    match(key("g", { target: select }));
    expect(match(key("c", { target: select, timeStamp: 1100 }))).toEqual({
      type: "go",
      path: "/clients",
    });
    select.setAttribute("data-run-control", "");
    expect(match(key("r", { target: select }))).toEqual({ type: "run" });
  });

  it("single-key shortcuts can be turned off; Ctrl+K stays on (WCAG 2.1.4)", () => {
    setSingleKeyShortcuts(false);
    const match = createShortcutMatcher(() => false);
    for (const k of ["g", "[", "]", "/", "?", "Escape"]) expect(match(key(k))).toBeNull();
    expect(match(key("k", { ctrlKey: true }))).toEqual({ type: "palette" });
    setSingleKeyShortcuts(true);
    expect(match(key("?"))).toEqual({ type: "help" });
  });

  it("the Settings switch turns single-key shortcuts off", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/settings" + RUN);
    const toggle = await screen.findByRole("switch", { name: "Single-key shortcuts" });
    expect(toggle).toBeChecked();
    await user.click(toggle);
    expect(singleKeyShortcutsEnabled()).toBe(false);
    await user.keyboard("gc");
    expect(router.state.location.pathname).toBe("/settings");
    await user.keyboard("{Control>}k{/Control}");
    expect(await screen.findByRole("combobox", { name: "Search commands" })).toBeInTheDocument();
  });

  it("the help table lists every shortcut", () => {
    const labels = shortcutTable(false).map((s) => s.keys.join(" "));
    expect(labels).toEqual([
      "Ctrl K",
      "?",
      "g o",
      "g s",
      "g c",
      "g t",
      "g b",
      "g a",
      "g m",
      "r", // Phase 2: choose a run
      "[",
      "]",
      "/",
      "Esc",
    ]);
  });
});

describe("global shortcuts in the console", () => {
  const goCases: [string, string, string][] = [
    ["g o", "/", "Overview"],
    ["g s", "/spectral", "Spectral"],
    ["g c", "/clients", "Clients"],
    ["g t", "/studio", "Studio"],
    ["g b", "/benchmarks", "Benchmarks"],
    ["g a", "/audit", "Audit log"],
  ];
  it.each(goCases)("%s opens %s and keeps the run", async (keys, path, title) => {
    const user = userEvent.setup();
    const { router } = renderRoute("/settings" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    await user.keyboard(keys.replace(" ", ""));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(path);
    });
    expect(router.state.location.search).toContain(`exp=${EXP}`);
    expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
  });

  it("[ and ] step through the rounds", async () => {
    server.use(...twoRounds());
    const user = userEvent.setup();
    const { router } = renderRoute("/settings" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    // "]" does nothing until the round list has loaded; at the last round it does nothing again.
    await waitFor(async () => {
      await user.keyboard("]");
      expect(router.state.location.search).toContain("round=round-001");
    });
    await user.keyboard("[[");
    await waitFor(() => {
      expect(router.state.location.search).toContain("round=round-000");
    });
  });

  it("/ focuses the table search and typing there fires no shortcut", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/clients" + RUN);
    await screen.findByRole("grid", { name: "Clients" });
    await user.keyboard("/");
    const search = screen.getByPlaceholderText("client-07");
    expect(search).toHaveFocus();
    await user.keyboard("go");
    expect(router.state.location.pathname).toBe("/clients");
    expect(search).toHaveValue("go");
  });

  it("Esc closes the client drawer", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute(`/clients${RUN}&client=client-00`);
    const drawer = await screen.findByRole("dialog");
    await waitFor(() => {
      expect(within(drawer).getAllByText("client-00").length).toBeGreaterThan(0);
    });
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(router.state.location.search).not.toContain("client=");
  });

  it("? opens the shortcuts help", async () => {
    const user = userEvent.setup();
    renderRoute("/settings" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    await user.keyboard("?");
    const dialog = await screen.findByRole("dialog", { name: "Keyboard shortcuts" });
    for (const s of shortcutTable(true)) {
      expect(within(dialog).getByText(s.label)).toBeInTheDocument();
    }
  });
});

async function openPalette() {
  const user = userEvent.setup();
  const rendered = renderRoute("/settings" + RUN);
  await screen.findByRole("heading", { level: 1, name: "Settings" });
  await user.keyboard("{Control>}k{/Control}");
  const input = await screen.findByRole("combobox", { name: "Search commands" });
  /** Type a whole query at once (per-key typing re-filters ~100 commands per key in jsdom). */
  const search = (text: string) => {
    fireEvent.change(input, { target: { value: text } });
  };
  return { user, input, search, ...rendered };
}

describe("command palette", () => {
  it("is an ARIA combobox driving a listbox, and Esc closes it", async () => {
    const { user, input } = await openPalette();
    expect(input).toHaveFocus();
    expect(input).toHaveAttribute("aria-expanded", "true");
    const list = screen.getByRole("listbox", { name: "Commands" });
    expect(input).toHaveAttribute("aria-controls", list.id);
    const options = within(list).getAllByRole("option");
    expect(options[0]).toHaveAttribute("aria-selected", "true");
    expect(input).toHaveAttribute("aria-activedescendant", options[0]?.id);
    await user.keyboard("{ArrowDown}");
    expect(input).toHaveAttribute("aria-activedescendant", options[1]?.id);
    await user.keyboard("{ArrowUp}{ArrowUp}");
    expect(input.getAttribute("aria-activedescendant")).toBe(options.at(-1)?.id);
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("combobox", { name: "Search commands" })).toBeNull();
    });
  });

  it("filters with fuzzy search", async () => {
    const { search } = await openPalette();
    search("gtbnch");
    const options = screen.getAllByRole("option");
    expect(options[0]).toHaveTextContent("Go to Benchmarks");
    search("gtbnchzzzz");
    expect(screen.queryAllByRole("option")).toHaveLength(0);
    expect(screen.getByText(/No commands match/)).toBeInTheDocument();
  });

  it("goes to any page", async () => {
    const { user, router, search } = await openPalette();
    search("go to audit");
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/audit");
    });
    expect(router.state.location.search).toContain(`exp=${EXP}`);
  });

  it("switches experiment", async () => {
    const target = experiments.find((e) => e.id !== EXP && e.id.startsWith("e3_noniid"));
    if (!target) throw new Error("fixture has no e3_noniid run");
    const { user, router, search } = await openPalette();
    search(`experiment ${target.id}`);
    await screen.findByText(`Switch to experiment ${target.id}`);
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toContain(`exp=${target.id}`);
    });
  });

  it("switches round", async () => {
    server.use(...twoRounds());
    const { user, router, search } = await openPalette();
    await screen.findByText("Switch to round round-001");
    search("switch round round-001");
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toContain("round=round-001");
    });
    expect(screen.queryByRole("combobox", { name: "Search commands" })).toBeNull();
  });

  it("opens a client by id", async () => {
    const id = clients[0]?.client_id ?? "client-00";
    const { user, router, search } = await openPalette();
    await screen.findByText(`Open client ${id}`);
    search(`open client ${id}`);
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/clients");
    });
    expect(router.state.location.search).toContain(`client=${id}`);
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("starts a quick run with the lab defaults and opens the job", async () => {
    const { user, router, search } = await openPalette();
    await screen.findByText("Start a quick run");
    search("quick run");
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/studio");
    });
    expect(router.state.location.search).toContain(`job=${created.id}`);
    expect(router.state.location.search).toContain("mode=quick");
    expect(toastsSnapshot().map((t) => t.message)).toContain(`Quick run ${created.id} started.`);
  });

  it("offers no quick run when the lab is disabled", async () => {
    const system = body("system") as Schemas["SystemInfo"];
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/system`, () =>
        HttpResponse.json({ ...system, lab_enabled: false }),
      ),
    );
    await openPalette();
    await screen.findByText("Go to Overview");
    expect(screen.queryByText("Start a quick run")).toBeNull();
  });

  it("opens the latest Studio session", async () => {
    const latest = (body("studio-sessions") as Schemas["SessionList"]).items[0];
    expect(latest).toBeDefined();
    const { user, router, search } = await openPalette();
    await screen.findByText("Open the latest Studio session");
    search("latest studio session");
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/studio/sessions/${latest?.id ?? ""}`);
    });
  });

  it("shows the keyboard shortcuts", async () => {
    const { user, search } = await openPalette();
    search("keyboard shortcuts");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("dialog", { name: "Keyboard shortcuts" })).toBeInTheDocument();
  });
});

describe("what the palette says about its commands", () => {
  const OTHER = "e2_detection--backdoor-r0_6-a0_5-s2";
  const option = (name: string | RegExp) => screen.findByRole("option", { name });
  const group = (name: string) => screen.queryByRole("group", { name });
  /** Every run answers with the recorded round. */
  const anyRun = () => {
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/experiments/:exp/rounds`, ({ params }) =>
        HttpResponse.json({ ...rounds, experiment_id: String(params.exp) }),
      ),
    );
  };

  it("says the verdict of a client in words, with its mark", async () => {
    await openPalette();
    const held = await option(/^Open client client-04/);
    expect(held).toHaveTextContent("Quarantined");
    expect(held.querySelector("svg")).not.toBeNull();
    expect(await option(/^Open client client-00/)).toHaveTextContent("Allowed");
    expect(screen.queryByText("QUARANTINE")).toBeNull(); // the engine's code stays in the evidence
  });

  it("shows how the clients of a round were judged", async () => {
    await openPalette();
    const round = await option(/^Switch to round round-000/);
    const bar = within(round).getByRole("img");
    expect(bar).toHaveAccessibleName("13 allowed, 7 quarantined");
    expect(round).toHaveTextContent("20 clients");
  });

  it("finds a run by what it is, and says it beside the id", async () => {
    const { user, router, search } = await openPalette();
    await screen.findByRole("group", { name: "Experiments" });
    search("backdoor 60 seed 2");
    const [first] = screen.getAllByRole("option");
    expect(first).toHaveTextContent(`Switch to experiment ${OTHER}`);
    expect(first).toHaveTextContent("Backdoor 60%, α 0.5, seed 2");
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toContain(`exp=${OTHER}`);
    });
  });

  it("keeps the choice when a new run arrives above it", async () => {
    const { user, input, client, router } = await openPalette();
    await screen.findByRole("group", { name: "Experiments" });
    fireEvent.change(input, { target: { value: "switch to experiment e2_detection" } });
    await user.keyboard("{ArrowDown}{ArrowDown}");
    const chosen = screen.getByRole("option", { selected: true }).dataset.command ?? "";
    expect(chosen).toMatch(/^exp:/);
    // A live run is listed first, as the newest.
    act(() => {
      client.setQueryData<Schemas["ExperimentList"]>(["experiments"], (old) => {
        const [first] = old?.items ?? [];
        if (old === undefined || first === undefined) return old;
        return { ...old, items: [{ ...first, id: "e2_detection--live-s9" }, ...old.items] };
      });
    });
    await option(/e2_detection--live-s9/);
    expect(screen.getByRole("option", { selected: true }).dataset.command).toBe(chosen);
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toContain(`exp=${chosen.replace("exp:", "")}`);
    });
  });

  it("opens the runs", async () => {
    const { user, search } = await openPalette();
    search("choose a run");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("dialog", { name: "Choose a run" })).toBeInTheDocument();
  });

  it("offers the runs that were open before, once and first", async () => {
    anyRun();
    const { user, router } = await openPalette();
    expect(group("Recent")).toBeNull(); // the run on screen is not somewhere to go back to
    await user.keyboard("{Escape}");
    await act(async () => {
      await router.navigate(`/settings?exp=${OTHER}&round=round-000`);
    });
    await user.keyboard("{Control>}k{/Control}");
    const [first] = await screen.findAllByRole("option");
    expect(first).toHaveTextContent(`Switch to experiment ${EXP}`);
    expect(within(screen.getByRole("group", { name: "Recent" })).getAllByRole("option")).toEqual([
      first,
    ]);
    expect(screen.getAllByText(`Switch to experiment ${EXP}`)).toHaveLength(1);
    // A search looks through everything, and finds each command once.
    const box = screen.getByRole("combobox", { name: "Search commands" });
    fireEvent.change(box, { target: { value: "experiment" } });
    expect(group("Recent")).toBeNull();
    fireEvent.change(box, { target: { value: "" } });
    await user.keyboard("{Enter}"); // two keys back to the run from before
    await waitFor(() => {
      expect(router.state.location.search).toContain(`exp=${EXP}`);
    });
  });

  it("brings back a client of another run, with that run and round", async () => {
    anyRun();
    const user = userEvent.setup();
    const { router } = renderRoute(`/clients${RUN}&client=client-04`);
    await screen.findByRole("dialog");
    await act(async () => {
      await router.navigate(`/settings?exp=${OTHER}&round=round-000`);
    });
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    await user.keyboard("{Control>}k{/Control}");
    await waitFor(() => {
      expect(group("Recent")).not.toBeNull();
    });
    const [client] = within(screen.getByRole("group", { name: "Recent" })).getAllByRole("option");
    expect(client).toHaveTextContent("Open client client-04");
    expect(client).toHaveTextContent("Backdoor 40%, α 0.5, seed 0, round-000");
    await user.keyboard("{Enter}"); // the last thing left is the first one offered
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/clients");
    });
    const at = new URLSearchParams(router.state.location.search);
    expect([at.get("exp"), at.get("round"), at.get("client")]).toEqual([
      EXP,
      "round-000",
      "client-04",
    ]);
  });

  it("brings back a Studio session by its name", async () => {
    const session = body("studio-session") as Schemas["Session"];
    const user = userEvent.setup();
    const { router } = renderRoute(`/studio/sessions/${session.id}`);
    await screen.findByRole("heading", { level: 1, name: session.name });
    await act(async () => {
      await router.navigate("/settings" + RUN);
    });
    await user.keyboard("{Control>}k{/Control}");
    const back = await option(new RegExp(`^Open Studio session ${session.name}`));
    await user.click(back);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/studio/sessions/${session.id}`);
    });
  });
});

describe("studio session toasts", () => {
  const recorded = (fixture("events-studio").body as DeloraEvent[]).find(
    (e) => e.type === "studio.session.finished",
  );

  it("a finished session (recorded event) raises a toast that opens it", () => {
    expect(recorded).toBeDefined();
    if (!recorded) return;
    const open = vi.fn();
    act(() => {
      studioFinishedToast(recorded, open);
    });
    const t = toastsSnapshot().at(-1);
    const id = String(recorded.payload.session_id);
    expect(t?.message).toBe(`Studio session ${id} finished.`);
    expect(t?.tone).toBe("success");
    t?.action?.onClick();
    expect(open).toHaveBeenCalledWith(`/studio/sessions/${id}`);
    expect(studioFinishedToast({ ...recorded, type: "round.started" }, vi.fn())).toBeNull();
  });
});

describe("lab job toasts", () => {
  const finished = (status: string): DeloraEvent => ({
    schema_version: "1.0",
    type: "lab.job.finished",
    seq: 1,
    ts: "2026-12-11T09:26:20Z",
    experiment: null,
    round: null,
    payload: { job_id: created.id, status },
  });

  it("a finished job raises a toast that opens it", () => {
    const open = vi.fn();
    act(() => {
      labFinishedToast(finished("succeeded"), open);
    });
    const t = toastsSnapshot().at(-1);
    expect(t?.message).toBe(`Lab job ${created.id} succeeded.`);
    expect(t?.tone).toBe("success");
    t?.action?.onClick();
    expect(open).toHaveBeenCalledWith(`/studio?mode=quick&job=${created.id}`);
  });

  it("a failed job is an error toast, a cancelled one news; other events raise none", () => {
    labFinishedToast(finished("failed"), vi.fn());
    expect(toastsSnapshot().at(-1)?.tone).toBe("error");
    labFinishedToast(finished("cancelled"), vi.fn());
    expect(toastsSnapshot().at(-1)?.tone).toBe("info");
    // I-27: a job whose worker stopped needs a retry, so it is raised like a failure.
    labFinishedToast(finished("interrupted"), vi.fn());
    expect(toastsSnapshot().at(-1)?.tone).toBe("error");
    expect(labFinishedToast({ ...finished("x"), type: "round.started" }, vi.fn())).toBeNull();
  });
});
