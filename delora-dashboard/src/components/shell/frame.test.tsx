/**
 * T2.1 and T2.4: the frame around every page. What fits into the bar at which width is checked in
 * a browser (e2e/frame.spec.ts); here: what the frame says, and what it opens.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay } from "msw";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../../api/client";
import { RUN } from "../../app/router.test";
import { readSetting } from "../../lib/storage";
import { body } from "../../test/fixtures";
import { fixtureHandler } from "../../test/msw/handlers";
import { server } from "../../test/msw/server";
import { renderRoute } from "../../test/render";

const V1 = `${apiBaseUrl()}/api/v1`;
const system = body("system") as Schemas["SystemInfo"];

async function openStatus(url = "/" + RUN) {
  const user = userEvent.setup();
  renderRoute(url);
  await user.click(await screen.findByRole("button", { name: "Status and environment" }));
  const panel = await screen.findByRole("dialog", { name: "Status and environment" });
  await within(panel).findByText("Database");
  const fact = (name: string) => {
    const value = within(panel).getByText(name, { selector: "dt" }).nextElementSibling;
    if (!(value instanceof HTMLElement)) throw new Error(`${name} has no value`);
    return value;
  };
  return { user, panel, fact };
}

describe("the status panel", () => {
  it("lists everything that the bar may have no room for", async () => {
    const { panel, fact } = await openStatus();
    expect(fact("Updates")).toHaveTextContent("Trained");
    expect(fact("Environment")).toHaveTextContent("Single-host simulation");
    expect(panel).toHaveTextContent("SINGLE_HOST_SEQUENTIAL_SIMULATION");
    expect(within(fact("Active policy")).getByRole("link", { name: "0.3.0" })).toHaveAttribute(
      "href",
      "/policy" + RUN,
    );
    expect(within(fact("Chain")).getByRole("link", { name: "Not deployed" })).toHaveAttribute(
      "href",
      "/chain" + RUN,
    );
    expect(fact("Database")).toHaveTextContent("Ready, schema 0003");
    expect(fact("Runs folder")).toHaveTextContent("Ready");
    expect(fact("Worker")).toHaveTextContent("Ready, 1 worker online");
    expect(fact("Live updates")).toHaveTextContent(/^(Live|Connecting|Reconnecting|Offline)/);
    expect(fact("Access")).toHaveTextContent("Local mode");
  });

  it("gives the reason when a part is not ready", async () => {
    server.use(fixtureHandler("readyz-no-worker"));
    const { fact } = await openStatus();
    expect(fact("Worker")).toHaveTextContent("Not ready, no worker heartbeat in the last 30 s");
  });

  it("names the policy that scored the round on screen, not only the active one", async () => {
    server.use(
      http.get(`${V1}/system`, () =>
        HttpResponse.json({
          ...system,
          active_policy: { ...system.active_policy, version: "0.4.0" },
        }),
      ),
    );
    const { fact } = await openStatus();
    await waitFor(() => {
      expect(fact("Scored with")).toHaveTextContent("Policy 0.3.0");
    });
    expect(fact("Active policy")).toHaveTextContent("0.4.0");
  });

  it("does not call runs of several machines a single-host simulation", async () => {
    server.use(
      http.get(`${V1}/system`, () =>
        HttpResponse.json({
          ...system,
          run_mode: "MIXED",
          run_mode_evidence: { rounds_scanned: 30, simulated_rounds: 20, distinct_hosts: 2 },
        }),
      ),
    );
    const { fact } = await openStatus();
    expect(fact("Environment")).toHaveTextContent("Mixed environments");
    expect(fact("Environment")).toHaveTextContent("30 rounds, 20 simulated, 2 hosts");
  });
});

describe("the policy in the bar", () => {
  async function bar() {
    renderRoute("/" + RUN);
    await screen.findByRole("heading", { level: 1, name: "Overview" });
    return within(screen.getAllByRole("banner")[0] ?? document.body);
  }
  const active = (version: string) =>
    http.get(`${V1}/system`, () =>
      HttpResponse.json({ ...system, active_policy: { ...system.active_policy, version } }),
    );

  it("is only named where it is the policy of the round on screen", async () => {
    expect(await (await bar()).findByRole("link", { name: "Policy 0.3.0" })).toBeInTheDocument();
  });

  it("is called the active one where another policy judged the round", async () => {
    server.use(active("0.4.0"));
    expect(await (await bar()).findByRole("link", { name: "Active policy 0.4.0" })).toHaveAttribute(
      "href",
      "/policy" + RUN,
    );
  });
});

describe("the navigation", () => {
  const paths = (list: HTMLElement) =>
    within(list)
      .getAllByRole("link")
      .map((a) => a.getAttribute("href")?.split("?")[0]);

  it("groups the pages by the job they serve", async () => {
    renderRoute("/" + RUN);
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const group = (name: string) => paths(within(nav).getByRole("list", { name }));
    expect(group("This round")).toEqual(["/", "/spectral", "/clients", "/model"]);
    expect(group("This run")).toEqual(["/attacks", "/audit"]);
    expect(group("Experiments")).toEqual(["/studio", "/live", "/benchmarks"]);
    expect(group("Firewall")).toEqual(["/policy", "/chain"]);
    expect(group("Console")).toEqual(["/settings", "/admin/activity", "/admin/system"]);
  });

  it("remembers that it was collapsed, and keeps every name", async () => {
    const user = userEvent.setup();
    const first = renderRoute("/" + RUN);
    await user.click(await screen.findByRole("button", { name: "Collapse navigation" }));
    expect(readSetting("nav.collapsed")).toBe("1");
    first.unmount();
    renderRoute("/" + RUN);
    expect(await screen.findByRole("button", { name: "Expand navigation" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    // Regression: under the tooltip every icon had lost its style, the page on screen its mark.
    const here = within(nav).getByRole("link", { name: "Overview" });
    const other = within(nav).getByRole("link", { name: "Attack monitor" });
    expect(here).toHaveClass("nav-here", "justify-center");
    expect(other).toHaveClass("text-ink-muted", "justify-center");
    expect(other).not.toHaveClass("nav-here");
    expect(screen.getByRole("link", { name: "DeLoRA-Shield, Overview" })).toBeInTheDocument();
  });

  it("opens as a drawer on a narrow window, and closes when a page is chosen", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/settings" + RUN);
    await user.click(await screen.findByRole("button", { name: "Open navigation" }));
    const drawer = await screen.findByRole("dialog", { name: "Navigation" });
    await user.click(within(drawer).getByRole("link", { name: "Clients" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/clients");
    });
    expect(screen.queryByRole("dialog", { name: "Navigation" })).not.toBeInTheDocument();
  });
});

describe("the loading line", () => {
  it("is about the run on screen, not about a run that the picker previews", async () => {
    const user = userEvent.setup();
    const asked: string[] = [];
    renderRoute("/settings" + RUN);
    const control = await screen.findByRole("combobox", { name: "Experiment" });
    await waitFor(() => {
      expect(control).toHaveTextContent("Backdoor 40%");
    });
    server.use(
      http.get(`${V1}/experiments/:exp/rounds`, ({ params }) =>
        HttpResponse.json({ ...(body("rounds") as object), experiment_id: String(params.exp) }),
      ),
      http.get(`${V1}/experiments/:exp/rounds/:round`, async ({ params }) => {
        asked.push(String(params.exp));
        await delay("infinite");
        return HttpResponse.json({});
      }),
      http.get(`${V1}/experiments/:exp/rounds/:round/clients`, async () => {
        await delay("infinite");
        return HttpResponse.json({});
      }),
    );
    await user.click(control);
    await user.keyboard("{ArrowDown}");
    await waitFor(() => {
      // the picker opens on the run on screen; the key moves it to the next one
      expect(asked.at(-1)).toBe("e2_detection--backdoor-r0_4-a0_5-s1");
    });
    expect(screen.getByRole("main")).toHaveAttribute("aria-busy", "false");
  });
});
