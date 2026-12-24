import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { changedPaths, policyParams } from "../components/policy/policyParams";
import { formatScore } from "../lib/format";
import { VERDICTS } from "../lib/verdicts";
import { body } from "../test/fixtures";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

type Detail = Schemas["PolicyDetail"];
const policy = (version: string) => body(`policy-${version}`) as Detail;
const catalogue = body("policies") as Schemas["PolicyList"];
const active = catalogue.items.find((p) => p.active)?.version ?? "";

const PAGE = "/policy" + RUN;
const open = (query = "") => renderRoute(PAGE + query);
const params = async () => within(await screen.findByRole("grid", { name: "Policy parameters" }));
const lines = async () =>
  (await params()).getAllByRole("row").filter((r) => r.hasAttribute("data-index"));
const line = async (path: string) => {
  const row = (await params()).getByText(path).closest("tr");
  if (row === null) throw new Error(`no line for ${path}`);
  return row;
};
const cellsOf = (row: HTMLElement) =>
  within(row)
    .getAllByRole("cell")
    .map((c) => c.textContent);
const rules = async () =>
  within(await screen.findByRole("list", { name: "Rules in order" })).getAllByRole("listitem");
const diffOf = (a: string, b: string) =>
  changedPaths(policyParams(policy(a)), policyParams(policy(b)));

describe("the parameters of two versions", () => {
  it("opens on what differs, and a switch shows the rest", async () => {
    const user = userEvent.setup();
    const { router } = open("&version=0.3.0&compare=0.2.0");
    const diff = diffOf("0.3.0", "0.2.0");
    await waitFor(async () => {
      expect(await lines()).toHaveLength(diff.size);
    });
    expect((await params()).queryByText("stage1.top_k")).toBeNull();
    const only = screen.getByRole("switch", { name: "Only differences" });
    expect(only).toBeChecked();

    await user.click(only);
    expect(await lines()).toHaveLength(policyParams(policy("0.3.0")).length);
    expect(router.state.location.search).toContain("all=1");
    await user.click(only);
    expect(await lines()).toHaveLength(diff.size);
    expect(router.state.location.search).not.toContain("all=");
  });

  it("names the files of both versions as the source", async () => {
    open("&version=0.3.0&compare=0.0.2");
    const both = `policies/${policy("0.3.0").file}, ${policy("0.0.2").file}`;
    expect(await screen.findByText(both)).toBeInTheDocument();
  });

  it("lists a value that only the other version has", async () => {
    open("&version=0.3.0&compare=0.5.0");
    const ring = (policy("0.5.0").content.attribution as Record<string, unknown>).ring_cos;
    await waitFor(async () => {
      expect(await lines()).toHaveLength(diffOf("0.3.0", "0.5.0").size);
    });
    expect(cellsOf(await line("attribution.ring_cos")).slice(1)).toEqual([
      "Not in 0.3.0",
      `${String(ring)} (differs)`,
    ]);
    expect(cellsOf(await line("attribution"))[2]).toMatch(/^\d+ values/);
  });

  it("says one parameter differs, not one parameters", async () => {
    const twin = { ...policy("0.2.0"), content: { ...policy("0.3.0").content, version: "0.2.0" } };
    const { http, HttpResponse } = await import("msw");
    server.use(http.get("*/api/v1/policies/0.2.0", () => HttpResponse.json(twin)));
    open("&version=0.3.0&compare=0.2.0");
    expect(
      await screen.findByText("1 parameter differs from 0.2.0; it is shown in bold."),
    ).toBeInTheDocument();
  });

  it("changes places when the version it is compared with is opened", async () => {
    const user = userEvent.setup();
    const { router } = open("&version=0.3.0&compare=0.2.0");
    await lines();
    const list = screen.getByRole("grid", { name: "Policy versions" });
    await user.click(within(list).getByText("0.2.0"));
    expect(await screen.findByText(/^Policy 0\.2\.0: the rules in the order/)).toBeInTheDocument();
    const query = new URLSearchParams(router.state.location.search);
    expect([query.get("version"), query.get("compare")]).toEqual(["0.2.0", "0.3.0"]);
  });
});

describe("what a value means in this policy", () => {
  it("marks the thresholds that the decision rule does not use", async () => {
    open("&version=0.3.0");
    expect(await line("stage1.tau_peer")).toHaveTextContent("not used");
    expect(await line("stage1.tau_projected_peer")).not.toHaveTextContent("not used");
  });

  it("marks them for each version of a comparison by its own rule", async () => {
    open("&version=0.3.0&compare=0.2.0&all=1");
    const [, own, other] = cellsOf(await line("stage1.tau_peer"));
    expect(own).toContain("not used");
    expect(other).not.toContain("not used");
  });

  it("names the model and the rank of the adapters it judges", async () => {
    open("&version=0.6.0");
    // the navigation has a page called Model as well
    const main = await screen.findByRole("main");
    const fact = (await within(main).findByText("Model")).closest("div");
    expect(fact).toHaveTextContent("tinyllama, LoRA rank 8");
  });
});

describe("the rules of two versions", () => {
  it("say what the other version has in place of a rule that differs", async () => {
    open("&version=0.3.0&compare=0.2.0");
    const peer = (policy("0.2.0").content.stage1 as Record<string, number>).tau_peer ?? 0;
    await waitFor(async () => {
      expect((await rules())[1]).toHaveTextContent(
        /In 0\.2\.0: Spectral ratio of the round above .* and spectral score above/,
      );
    });
    const [first, second, last] = await rules();
    expect(second).toHaveTextContent(`peer score above ${formatScore(peer)}`);
    expect(first).not.toHaveTextContent("In 0.2.0");
    expect(last).not.toHaveTextContent("In 0.2.0");
  });

  it("list a rule of the other version alone, without giving its verdict as one of this policy", async () => {
    open("&version=0.3.0&compare=0.5.0");
    await waitFor(async () => {
      expect(await rules()).toHaveLength(5);
    });
    const norm = (await rules())[2];
    expect(norm).toHaveTextContent(/Only in 0\.5\.0: Update size \(robust z\) above 2\.289/);
    if (norm === undefined) throw new Error("no third rule");
    expect(within(norm).queryByTitle(VERDICTS.QUARANTINE.help)).toBeNull();
  });

  it("say which of its rules the other version does not have", async () => {
    open("&version=0.5.0&compare=0.3.0");
    await waitFor(async () => {
      expect((await rules())[2]).toHaveTextContent("Not in 0.3.0");
    });
    expect((await rules())[1]).not.toHaveTextContent("0.3.0");
  });
});

describe("a policy that only measures", () => {
  it("says so, and gives no verdict for a rule that is never met", async () => {
    open("&version=0.6.0");
    expect(await screen.findByText(/This policy only measures/)).toBeInTheDocument();
    const never = (await rules()).filter((r) => r.textContent.includes("Never met"));
    expect(never).toHaveLength(3);
    for (const r of never) expect(r).not.toHaveTextContent("Quarantined");
    expect(cellsOf(await line("stage1.tau_projected_peer"))[1]).toBe("infinity");
    expect(screen.queryByText(/not fitted yet/)).toBeNull();
    const row = within(screen.getByRole("grid", { name: "Policy versions" }))
      .getByText("0.6.0")
      .closest("tr");
    expect(row).toHaveTextContent("measures only");
  });
});

describe("the policy of synthetic rounds", () => {
  it("opens from the header of such a round, and says what it decides", async () => {
    open("&version=0.0.2");
    expect(await screen.findByRole("heading", { name: "Policy 0.0.2" })).toBeInTheDocument();
    expect(await screen.findByText(/judges generated rounds only/)).toBeInTheDocument();
    const list = within(screen.getByRole("grid", { name: "Policy versions" }));
    const row = list.getByText("0.0.2").closest("tr");
    expect(row).toHaveTextContent("Synthetic");
    expect(row).not.toHaveTextContent("Inactive");
    expect(row).toHaveAttribute("aria-selected", "true");
    // it is not one of the files under policies/
    expect(screen.queryByText("policies/synthetic_policy.yaml")).toBeNull();
  });
});

describe("a version that is not there", () => {
  it("is said once, with the way to the active policy, and nothing is asked for", async () => {
    const asked: string[] = [];
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/policies/")) asked.push(request.url);
    });
    const user = userEvent.setup();
    open("&version=9.9.9");
    expect(await screen.findByText(/^Policy 9\.9\.9 is not in the catalogue/)).toBeInTheDocument();
    expect(screen.queryByRole("grid", { name: "Policy parameters" })).toBeNull();
    expect(asked).toEqual([]);
    await user.click(screen.getByRole("button", { name: `Open the active policy, ${active}` }));
    expect(
      await screen.findByText((text) => text.startsWith(`Policy ${active}: the rules`)),
    ).toBeInTheDocument();
  });

  it("is not compared with, and the page says why", async () => {
    open("&compare=9.9.9");
    expect(await screen.findByText(/9\.9\.9 is not in the catalogue/)).toBeInTheDocument();
    expect(await lines()).toHaveLength(policyParams(policy(active)).length);
  });
});
