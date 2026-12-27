import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderRoute } from "../test/render";

/** The documents of the project, by their path from its folder. */
const DOCS = Object.keys(import.meta.glob("../../../docs/**/*.md")).map((p) =>
  p.replace("../../../", ""),
);

describe("Settings", () => {
  it("names the guides, and each of them is in the project", async () => {
    renderRoute("/settings");
    const guides = within(await screen.findByRole("region", { name: "Guides" }));
    const files = guides.getAllByText(/\.md$/).map((e) => e.textContent);
    expect(files).toEqual(["docs/ops/USER_GUIDE.md", "docs/ui/UI_GUIDE.md", "docs/LIMITATIONS.md"]);
    expect(DOCS).toEqual(expect.arrayContaining(files));
  });
});
