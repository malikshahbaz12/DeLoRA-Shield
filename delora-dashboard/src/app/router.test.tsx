import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { body } from "../test/fixtures";
import { renderRoute } from "../test/render";
import { ROUTES } from "./routes";

/** The recorded run (scripts/record-fixtures.ts); every page is opened on it. */
export const RUN = "?exp=e2_detection--backdoor-r0_4-a0_5-s0&round=round-000";
const apiVersion = (body("system") as { api_version: string }).api_version;

describe("routes", () => {
  it("lists the nine pages in navigation order", () => {
    expect(ROUTES.map((r) => r.path)).toEqual([
      "/",
      "/spectral",
      "/clients",
      "/lab",
      "/benchmarks",
      "/audit",
      "/policy",
      "/chain",
      "/settings",
    ]);
  });

  it.each(ROUTES.map((r) => [r.path, r.title] as const))(
    "%s renders its page heading inside the shell",
    async (path, title) => {
      renderRoute(path + RUN);
      expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
      expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute(
        "href",
        "#main",
      );
    },
  );

  it("settings shows the API version from /system", async () => {
    renderRoute("/settings" + RUN);
    expect(await screen.findByTestId("api-version")).toHaveTextContent(apiVersion);
  });

  it("shows a not-found page inside the layout for unknown paths", async () => {
    renderRoute("/no-such-page" + RUN);
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
  });

  it("nav links keep the selected run", async () => {
    renderRoute("/" + RUN);
    const link = await screen.findByRole("link", { name: "Clients" });
    expect(link.getAttribute("href")).toContain("exp=e2_detection--backdoor-r0_4-a0_5-s0");
    expect(link.getAttribute("href")).toContain("round=round-000");
  });
});
