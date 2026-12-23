/**
 * T2.5: every page begins the same way. The breadcrumb says where it is, one line what it answers,
 * and a page about a run names the facts of what is on screen, taken from the API's lists.
 */
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { RUN } from "../../app/router.test";
import { ROUTES } from "../../app/routes";
import { formatTime } from "../../lib/format";
import { body } from "../../test/fixtures";
import { renderRoute } from "../../test/render";

const [round] = (body("rounds") as Schemas["RoundList"]).items;
if (round === undefined) throw new Error("no recorded round");

async function header(url: string, title: string) {
  renderRoute(url);
  const h1 = await screen.findByRole("heading", { level: 1, name: title });
  const el = h1.closest("header");
  if (el === null) throw new Error("the title is not in a page header");
  return el;
}
const facts = (el: HTMLElement) => within(el).findByRole("list", { name: "Facts" });

describe("the page header", () => {
  it.each(ROUTES.filter((r) => r.serverOnly !== true).map((r) => [r.path, r.title] as const))(
    "%s says in one line what the page answers",
    async (path, title) => {
      const el = await header(path + RUN, title);
      expect(within(el).getByTestId("page-answers").textContent).toMatch(/^[A-Z].{20,}\.$/);
    },
  );

  it.each([
    ["/", "Overview"],
    ["/spectral", "Spectral"],
    ["/clients", "Clients"],
    ["/attacks", "Attack monitor"],
    ["/model", "Model"],
  ])("%s names the facts of the round on screen", async (path, title) => {
    const el = await header(path + RUN, title);
    const list = await facts(el);
    expect(within(list).getByText("20 clients")).toBeInTheDocument();
    const policy = within(list).getByRole("link", { name: `Policy ${round.policy_version ?? ""}` });
    expect(policy).toHaveAttribute("href", `/policy${RUN}&version=${round.policy_version ?? ""}`);
    expect(list).toHaveTextContent(`Rule ${round.decision_rule ?? ""}`);
    // The reader's own time; the exact one in UTC stands behind it.
    expect(within(list).getByTitle(formatTime(round.created_utc).utc)).toBeInTheDocument();
  });

  it("the audit log names the facts of the run", async () => {
    const el = await header("/audit" + RUN, "Audit log");
    expect(within(await facts(el)).getByText("1 round")).toBeInTheDocument();
  });

  it("claims nothing about a round that the API does not list", async () => {
    const el = await header(
      "/clients?exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-999",
      "Clients",
    );
    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "Experiment" })).toHaveTextContent("Backdoor");
    });
    expect(within(el).queryByRole("list", { name: "Facts" })).not.toBeInTheDocument();
  });
});
