import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { apiAddress } from "../api/client";
import { renderRoute } from "../test/render";

/** The documents of the project, by their path from its folder. */
const DOCS = Object.keys(import.meta.glob("../../../docs/**/*.md")).map((p) =>
  p.replace("../../../", ""),
);

describe("Settings", () => {
  it("says what the console is connected to in words, and names the address", async () => {
    renderRoute("/settings");
    const panel = within(await screen.findByRole("region", { name: "API connection" }));
    const fact = async (name: string) => (await panel.findByText(name)).parentElement;
    expect(await fact("Address")).toHaveTextContent(apiAddress());
    expect(await fact("Studio and quick runs")).toHaveTextContent(/On$/);
    await waitFor(async () => {
      expect(await fact("Chain")).toHaveTextContent("Not deployed");
    });
    expect((await fact("Live updates"))?.textContent).toMatch(/^Live updates[A-Z]/);
    // The environment keeps its exact label: it stands in every report under this name.
    expect(await fact("Run mode")).toHaveTextContent(/SINGLE_HOST_SEQUENTIAL_SIMULATION|MIXED/);
  });

  it("names the guides, and each of them is in the project", async () => {
    renderRoute("/settings");
    const guides = within(await screen.findByRole("region", { name: "Guides" }));
    const files = guides.getAllByText(/\.md$/).map((e) => e.textContent);
    expect(files).toEqual(["docs/ops/USER_GUIDE.md", "docs/ui/UI_GUIDE.md", "docs/LIMITATIONS.md"]);
    expect(DOCS).toEqual(expect.arrayContaining(files));
  });
});
