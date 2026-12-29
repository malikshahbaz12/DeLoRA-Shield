/**
 * I-30 Studio: form schemas built from capabilities (range rejection), the Studio page (scenarios,
 * presets, quick run, disabled), and the scenario builder (bulk add: n nodes in one ring, warnings).
 * Every response is a recorded fixture (scripts/record-fixtures.ts --studio).
 */
import { RUN } from "../test/run";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../api/client";
import {
  attackParams,
  bulkDefaults,
  bulkFormSchema,
  bulkToRequest,
  defaultParams,
  formToNode,
  nodeDefaults,
  nodeFormSchema,
  paramError,
  paramSpec,
  studioAttacks,
  type StudioOptions,
} from "../components/studio/studioForm";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const caps = body("capabilities") as Schemas["Capabilities"];
const presets = body("studio-presets") as Schemas["PresetList"];
const built = body("studio-scenario") as Schemas["Scenario"];
const warned = body("studio-scenario-warnings") as Schemas["Scenario"];
const opts: StudioOptions = { caps, mode: "synthetic", rounds: 5, takenIds: ["node-01"] };

describe("node form schema (built from GET /api/v1/capabilities)", () => {
  const schema = nodeFormSchema(opts);
  const honest = nodeDefaults(opts, "honest", "node-02");
  const bad = nodeDefaults(opts, "malicious", "node-03");
  const { sample_count: sc } = caps.studio.limits;

  it("accepts the defaults for both roles", () => {
    expect(schema.safeParse(honest).success).toBe(true);
    expect(schema.safeParse(bad).success).toBe(true);
  });

  it("rejects out-of-range values", () => {
    const reject = (v: object) => schema.safeParse({ ...honest, ...v }).success;
    expect(reject({ sample_count: sc.min - 1 })).toBe(false);
    expect(reject({ sample_count: sc.max + 1 })).toBe(false);
    expect(reject({ data_kind: "dirichlet", alpha: 0.3 })).toBe(false);
    expect(reject({ node_id: "bad id!" })).toBe(false);
    expect(reject({ node_id: "node-01" })).toBe(false); // in use
    expect(reject({ join_round: 2, leave_round: 2 })).toBe(false);
    const m = (v: object) => schema.safeParse({ ...bad, ...v }).success;
    expect(m({ start_round: opts.rounds })).toBe(false);
    expect(m({ attack: "label_flip" })).toBe(false); // not in the registry: not offered
    expect(m({ attack_params: { ...bad.attack_params, poison_fraction: 0 } })).toBe(false);
    expect(m({ attack_params: { ...bad.attack_params, poison_fraction: 1.5 } })).toBe(false);
  });

  it("the recorded 422 node is rejected by the form too", () => {
    const req = fixture("studio-node-invalid");
    expect(req.status).toBe(422);
    const sent = req.request.body as { profile: { sample_count: number } };
    expect(schema.safeParse({ ...honest, sample_count: sent.profile.sample_count }).success).toBe(
      false,
    );
  });

  it("identity rotation needs Stage 2", () => {
    const stage2 = caps.stages.find((s) => s.id === "stage2")?.available === true;
    expect(schema.safeParse({ ...bad, identity_rotation: true }).success).toBe(stage2);
  });

  it("offers only implemented registry attacks, with their parameter ranges", () => {
    expect(studioAttacks(caps).map((a) => a.id)).toEqual(
      caps.attacks.filter((a) => a.implemented).map((a) => a.id),
    );
    const backdoor = caps.attacks.find((a) => a.id === "backdoor");
    const pf = backdoor?.params.find((p) => p.name === "poison_fraction");
    expect(pf).toBeDefined();
    if (!pf) return;
    const spec = paramSpec(pf);
    expect(paramError(spec, 0)).not.toBeNull();
    expect(paramError(spec, 1)).toBeNull();
    expect(paramError(spec, 1.01)).not.toBeNull();
  });

  it("adaptive Sybil tactics: limits of a nullable parameter, blanks not sent", () => {
    const specs = attackParams(caps, "adaptive_sybil");
    const cos = specs.find((s) => s.name === "adaptive_target_cos");
    expect(cos).toMatchObject({ kind: "number", optional: true, min: 0, max: 1 });
    if (!cos) return;
    expect(paramError(cos, "")).toBeNull();
    expect(paramError(cos, 0)).not.toBeNull(); // exclusive minimum
    expect(paramError(cos, 0.2)).toBeNull();
    expect(paramError(cos, 1.5)).not.toBeNull();
    const defaults = { ...bad, attack: "adaptive_sybil", attack_params: defaultParams(specs) };
    expect(schema.safeParse(defaults).success).toBe(true);
    const sent = formToNode(opts, defaults).profile?.attack_params ?? {};
    expect(sent).toMatchObject({ adaptive_budget: 0, adaptive_norm_match: false });
    expect(sent).not.toHaveProperty("adaptive_target_cos");
  });

  it("keeps to the API's limits for rounds and attack parameters", () => {
    const most = caps.studio.limits.rounds;
    const says = (v: object) =>
      schema.safeParse({ ...honest, ...v }).error?.issues.map((i) => i.message) ?? [];
    expect(says({ join_round: most, leave_round: null })).toEqual([]);
    expect(says({ join_round: most + 1 })).toEqual([`At most ${String(most)}`]);
    expect(says({ leave_round: most + 1 })).toEqual([`At most ${String(most)}`]);
    const specs = attackParams(caps, "backdoor");
    const trigger = specs.find((s) => s.name === "trigger");
    const epochs = specs.find((s) => s.name === "local_epochs");
    if (!trigger || !epochs) throw new Error("the backdoor has a trigger and local epochs");
    expect(paramError(trigger, "c".repeat(64))).toBeNull();
    expect(paramError(trigger, "c".repeat(65))).toBe("At most 64 characters");
    expect(paramError(epochs, 20)).toBeNull();
    expect(paramError(epochs, 21)).toBe("At most 20");
  });

  it("an honest node carries no attack settings", () => {
    const node = formToNode(opts, honest);
    expect(node.profile?.attack).toBeNull();
    expect(node.profile?.ring_id).toBeNull();
    expect(node.profile?.start_round).toBe(0);
  });
});

describe("bulk forms", () => {
  it("the Sybil ring dialog's defaults are exactly the request the API accepted", () => {
    const ring = bulkToRequest(opts, "malicious", bulkDefaults(opts, "malicious", "ring-a"));
    expect(ring).toEqual(fixture("studio-bulk-ring").request.body);
  });

  it("caps the count at the nodes left in the scenario", () => {
    const s = bulkFormSchema(opts, "honest", caps.studio.limits.synthetic_nodes - 3);
    const v = bulkDefaults(opts, "honest");
    expect(s.safeParse({ ...v, count: 3 }).success).toBe(true);
    expect(s.safeParse({ ...v, count: 4 }).success).toBe(false);
    const ring = bulkFormSchema(opts, "malicious", 0);
    expect(ring.safeParse({ ...bulkDefaults(opts, "malicious"), count: 1 }).success).toBe(false);
  });
});

describe("Studio page", () => {
  it("lists scenarios and the presets gallery", async () => {
    renderRoute("/studio" + RUN);
    expect(await screen.findByRole("heading", { level: 1, name: "Studio" })).toBeInTheDocument();
    const grid = await screen.findByRole("grid", { name: "Scenarios" });
    const items = (body("studio-scenarios") as Schemas["ScenarioList"]).items;
    await waitFor(() => {
      expect(within(grid).getAllByRole("row").slice(1)).toHaveLength(items.length);
    });
    for (const p of presets.items) {
      const button = screen.getByRole("button", { name: `Use preset ${p.name}` });
      if (p.available) expect(button).toBeEnabled();
      else expect(button).toBeDisabled();
    }
  });

  it("explains how to enable the Studio when the API answers 403", async () => {
    server.use(fixtureHandler("studio-scenarios-disabled"));
    renderRoute("/studio" + RUN);
    expect(await screen.findByText("The Studio is disabled")).toBeInTheDocument();
    expect(screen.getByText("DELORA_LAB_ENABLED=1 make api")).toBeInTheDocument();
  });

  it("the Quick run tab is the Detection Lab form", async () => {
    renderRoute("/studio" + RUN + "&mode=quick");
    expect(await screen.findByRole("form", { name: "New lab run" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Quick run" })).toHaveAttribute("aria-selected", "true");
  });

  it("lists sessions on the Sessions tab", async () => {
    renderRoute("/studio" + RUN + "&mode=sessions");
    const grid = await screen.findByRole("grid", { name: "Studio sessions" });
    const items = (body("studio-sessions") as Schemas["SessionList"]).items;
    await waitFor(() => {
      expect(within(grid).getAllByRole("row").slice(1)).toHaveLength(items.length);
    });
  });
});

/** An API with `total` sessions, made of the recorded one; notes every limit it was asked for. */
function manySessions(total: number) {
  const one = (body("studio-sessions") as Schemas["SessionList"]).items[0];
  const state = { total, asked: new Set<string | null>() };
  server.use(
    http.get(`${apiBaseUrl()}/api/v1/studio/sessions`, ({ request }) => {
      const limit = new URL(request.url).searchParams.get("limit");
      state.asked.add(limit);
      const n = Math.min(state.total, limit === null ? Infinity : Number(limit));
      const items = Array.from({ length: n }, (_, i) => {
        const nth = String(state.total - i);
        return { ...one, id: `s${nth}`, name: `Session number ${nth}` };
      });
      return HttpResponse.json({ items, total: state.total });
    }),
  );
  return state;
}

describe("long lists", () => {
  const names = () =>
    within(screen.getByRole("grid", { name: "Studio sessions" }))
      .getAllByText(/^Session number/)
      .map((cell) => cell.textContent);

  it("shows the newest 50 and says how many there are, then 50 more", async () => {
    const user = userEvent.setup();
    const api = manySessions(120);
    const { router } = renderRoute("/studio" + RUN + "&mode=sessions");
    expect(await screen.findByText("The newest 50 of 120")).toBeInTheDocument();
    expect(names()).toHaveLength(50);
    await user.click(screen.getByRole("button", { name: "Show 50 more" }));
    expect(await screen.findByText("The newest 100 of 120")).toBeInTheDocument();
    expect(names()).toHaveLength(100);
    // the address keeps the length, so that Back from a session finds the row again
    expect(router.state.location.search).toContain("rows=100");
    await user.click(screen.getByRole("button", { name: "Show all 120" }));
    expect(await screen.findByText("All 120")).toBeInTheDocument();
    expect(names()).toHaveLength(120);
    // the buttons are gone: the reader's place in the page is not
    expect(screen.queryByRole("button", { name: /^Show (all|50)/ })).toBeNull();
    expect(screen.getByText("All 120")).toHaveFocus();
    expect(api.asked).toEqual(new Set(["50", "100", null]));
  });

  it("a session that starts in between is not shown twice", async () => {
    const user = userEvent.setup();
    const api = manySessions(120);
    renderRoute("/studio" + RUN + "&mode=sessions");
    await screen.findByText("The newest 50 of 120");
    api.total = 121;
    await user.click(screen.getByRole("button", { name: "Show 50 more" }));
    await screen.findByText("The newest 100 of 121");
    expect(new Set(names()).size).toBe(100);
    expect(names()[0]).toBe("Session number 121");
  });

  it("a short list has no such line", async () => {
    renderRoute("/studio" + RUN + "&mode=sessions");
    await screen.findByRole("grid", { name: "Studio sessions" });
    expect(screen.queryByText(/^The newest|^All /)).toBeNull();
  });

  it.each(["0", "7", "abc", "99999999", "-50", ""])("no list of length '%s'", async (rows) => {
    const api = manySessions(3000);
    renderRoute("/studio" + RUN + `&mode=sessions&rows=${rows}`);
    expect(await screen.findByText("The newest 50 of 3,000")).toBeInTheDocument();
    expect(api.asked).toEqual(new Set(["50"]));
  });

  it("another tab begins with its own newest", async () => {
    const user = userEvent.setup();
    manySessions(120);
    const { router } = renderRoute("/studio" + RUN + "&mode=sessions&rows=100");
    await screen.findByText("The newest 100 of 120");
    await user.click(screen.getByRole("tab", { name: "Comparisons" }));
    await screen.findByRole("grid", { name: "Comparisons" });
    expect(router.state.location.search).not.toContain("rows");
  });
});

describe("scenario builder", () => {
  it("bulk add creates n nodes, and a Sybil ring puts n nodes in one ring", async () => {
    const user = userEvent.setup();
    server.use(fixtureHandler("studio-scenario-empty"), fixtureHandler("studio-bulk-honest"));
    renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    await screen.findByText(/No nodes yet/);

    await user.click(screen.getByRole("button", { name: "Add honest nodes" }));
    const honestDialog = await screen.findByRole("dialog", { name: "Add honest nodes" });
    await user.click(within(honestDialog).getByRole("button", { name: "Add nodes" }));
    await waitFor(() => {
      expect(screen.getByTestId("n-nodes")).toHaveTextContent("12");
    });

    // The ring's answer is the recorded one (20 nodes: 12 honest, an 8-node ring).
    server.resetHandlers();
    await user.click(screen.getByRole("button", { name: "Add Sybil ring" }));
    const ringDialog = await screen.findByRole("dialog", { name: "Add Sybil ring" });
    await user.click(within(ringDialog).getByRole("button", { name: "Add ring" }));
    await waitFor(() => {
      expect(screen.getByTestId("n-nodes")).toHaveTextContent("20");
    });
    expect(screen.getByTestId("n-malicious")).toHaveTextContent("8");
    const ring = built.nodes.filter((n) => n.profile?.ring_id === "ring-a");
    expect(ring).toHaveLength(8);
    expect(built.rings).toEqual({ "ring-a": 8 });
    const grid = screen.getByRole("grid", { name: "Scenario nodes" });
    expect(within(grid).getAllByRole("row").slice(1)).toHaveLength(20);
  });

  it("rejects an out-of-range sample count in the Add node drawer", async () => {
    const user = userEvent.setup();
    renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    await screen.findByRole("grid", { name: "Scenario nodes" });
    // The scenario is full only at the limit; 20 nodes leave room.
    await user.click(screen.getByRole("button", { name: "Add node" }));
    const drawer = await screen.findByRole("dialog", { name: "Add node" });
    const samples = within(drawer).getByLabelText("Local samples");
    await user.clear(samples);
    await user.type(samples, "5");
    expect(
      await within(drawer).findByText(
        `At least ${String(caps.studio.limits.sample_count.min)} samples`,
      ),
    ).toBeInTheDocument();
    expect(within(drawer).getByRole("button", { name: "Add node" })).toBeDisabled();
  });

  it("does not take a name or a seed that the API refuses", async () => {
    const user = userEvent.setup();
    renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    const form = await screen.findByRole("form", { name: "Scenario settings" });
    const { name_chars, seed } = caps.studio.limits;
    expect(within(form).getByLabelText("Name")).toHaveAttribute("maxlength", String(name_chars));
    const field = within(form).getByLabelText("Seed");
    await user.clear(field);
    await user.type(field, String(seed.max + 1));
    expect(within(form).getByRole("alert")).toHaveTextContent(
      `A whole number, 0 to ${String(seed.max)}`,
    );
    await user.clear(field);
    await user.type(field, String(seed.max));
    expect(within(form).queryByRole("alert")).not.toBeInTheDocument();
  });

  describe("two people on one scenario", () => {
    const url = `${apiBaseUrl()}/api/v1/studio/scenarios/${built.id}`;
    const theirs = { ...built, name: "Theirs", rounds: 9, revision: "later" };
    /** The API: a save of an older revision is refused, as recorded; a colleague saved already. */
    const colleague = (now: Schemas["Scenario"] = theirs) => {
      const saved: Schemas["ScenarioPatch"][] = [];
      let kept = built;
      server.use(
        http.get(url, () => HttpResponse.json(kept)),
        http.patch(url, async ({ request }) => {
          const asked = (await request.json()) as Schemas["ScenarioPatch"];
          saved.push(asked);
          if (saved.length === 1) kept = now;
          if (asked.expected_revision !== kept.revision)
            return HttpResponse.json(body("studio-scenario-changed") as Record<string, string>, {
              status: 409,
            });
          kept = {
            ...kept,
            name: asked.name ?? kept.name,
            rounds: asked.rounds ?? kept.rounds,
            revision: "mine",
          };
          return HttpResponse.json(kept);
        }),
      );
      return saved;
    };
    const rename = async (to: string) => {
      const user = userEvent.setup();
      renderRoute(`/studio/scenarios/${built.id}${RUN}`);
      const form = within(await screen.findByRole("form", { name: "Scenario settings" }));
      await user.clear(form.getByLabelText("Name"));
      await user.type(form.getByLabelText("Name"), to);
      await user.click(form.getByRole("button", { name: "Save" }));
      const note = await screen.findByRole("alert");
      return { user, form, note };
    };

    it("says that a colleague saved in between, and loads what they saved", async () => {
      expect(fixture("studio-scenario-changed").status).toBe(409);
      const saved = colleague();
      const { user, form, note } = await rename("Mine");
      expect(saved[0]).toMatchObject({ name: "Mine", expected_revision: built.revision });
      expect(note).toHaveTextContent("Somebody changed this scenario after you opened it");
      expect(note).toHaveTextContent("Its name is “Theirs” now, and it has 9 rounds.");
      expect(form.getByLabelText("Name")).toHaveValue("Mine");
      await user.click(within(note).getByRole("button", { name: "Load the newest" }));
      expect(form.getByLabelText("Name")).toHaveValue("Theirs");
      expect(form.getByLabelText("Rounds")).toHaveValue(9);
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(saved).toHaveLength(1);
    });

    it("saves mine over it when I say so", async () => {
      const saved = colleague();
      const { user, form, note } = await rename("Mine");
      await user.click(within(note).getByRole("button", { name: "Save mine anyway" }));
      await waitFor(() => {
        expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      });
      expect(saved[1]).toMatchObject({ name: "Mine", expected_revision: "later" });
      expect(form.getByLabelText("Name")).toHaveValue("Mine");
      expect(form.getByRole("button", { name: "Save" })).toBeDisabled();
    });

    it("says that only the nodes were changed", async () => {
      colleague({ ...built, revision: "later" });
      const { note } = await rename("Mine");
      expect(note).toHaveTextContent("Its nodes were changed.");
    });
  });

  it("keeps what I typed when a node is added", async () => {
    const user = userEvent.setup();
    server.use(fixtureHandler("studio-scenario-empty"), fixtureHandler("studio-bulk-honest"));
    renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    const name = await screen.findByLabelText("Name");
    await user.clear(name);
    await user.type(name, "Half a name");
    await user.click(screen.getByRole("button", { name: "Add honest nodes" }));
    const dialog = await screen.findByRole("dialog", { name: "Add honest nodes" });
    await user.click(within(dialog).getByRole("button", { name: "Add nodes" }));
    await waitFor(() => {
      expect(screen.getByTestId("n-nodes")).toHaveTextContent("12");
    });
    expect(screen.getByLabelText("Name")).toHaveValue("Half a name");
  });

  it("asks before it deletes: what goes, what stays, and Cancel has the focus", async () => {
    const user = userEvent.setup();
    const asked: string[] = [];
    server.use(
      http.delete(`${apiBaseUrl()}/api/v1/studio/scenarios/:id`, ({ params }) => {
        asked.push(String(params.id));
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { router } = renderRoute(`/studio/scenarios/${built.id}${RUN}`);
    const open = await screen.findByRole("button", { name: "Delete" });
    await user.click(open);
    const dialog = await screen.findByRole("dialog", { name: `Delete “${built.name}”?` });
    expect(dialog).toHaveTextContent("The scenario and its 20 nodes are deleted for everybody.");
    expect(dialog).toHaveTextContent("Sessions and comparisons that ran from it stay");
    const cancel = within(dialog).getByRole("button", { name: "Cancel" });
    expect(cancel).toHaveFocus();
    await user.click(cancel);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(asked).toEqual([]);

    await user.click(open);
    await user.click(await screen.findByRole("button", { name: "Delete scenario" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/studio");
    });
    expect(asked).toEqual([built.id]);
  });

  it("shows the API's warnings (more than 60% malicious, a one-node ring)", async () => {
    renderRoute(`/studio/scenarios/${warned.id}${RUN}`);
    for (const w of warned.warnings) expect(await screen.findByText(w)).toBeInTheDocument();
  });
});
