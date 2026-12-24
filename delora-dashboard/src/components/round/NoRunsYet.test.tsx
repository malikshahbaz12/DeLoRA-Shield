import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl, type Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { server } from "../../test/msw/server";
import { renderRoute } from "../../test/render";

const system = body("system") as Schemas["SystemInfo"];
const answer = (path: string, json: object) =>
  http.get(`${apiBaseUrl()}/api/v1${path}`, () => HttpResponse.json(json));
const none = answer("/experiments", { ...(body("experiments") as object), items: [], total: 0 });

describe("an installation without runs", () => {
  it.each(["/", "/spectral", "/clients", "/model", "/attacks", "/audit"])(
    "sends the reader of %s to the Studio",
    async (path) => {
      server.use(none, answer("/system", { ...system, lab_enabled: true }));
      renderRoute(path);
      expect(await screen.findByRole("link", { name: "Open the Studio" })).toHaveAttribute(
        "href",
        "/studio",
      );
      expect(screen.queryByText("make demo")).not.toBeInTheDocument();
    },
  );

  it("names the command where the Studio is off", async () => {
    server.use(none, answer("/system", { ...system, lab_enabled: false }));
    renderRoute("/");
    expect(await screen.findByText("make demo")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open the Studio" })).not.toBeInTheDocument();
  });

  it("does not send a viewer to something they may not start", async () => {
    server.use(
      none,
      answer("/system", { ...system, lab_enabled: true }),
      answer("/auth/me", body("auth-me-viewer") as object),
    );
    renderRoute("/");
    expect(await screen.findByText(/^No runs yet; run the demo/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open the Studio" })).not.toBeInTheDocument();
  });
});
