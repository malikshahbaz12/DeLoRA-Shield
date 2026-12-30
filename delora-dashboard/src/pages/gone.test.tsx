/** A link to something that somebody deleted since: what is missing, and the way to what there is. */
import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { expect, it } from "vitest";

import { apiBaseUrl } from "../api/client";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const missing = (path: string, slug: string, detail: string) =>
  http.get(`${apiBaseUrl()}/api/v1${path}`, () =>
    HttpResponse.json(
      { type: `urn:delora-shield:problem:${slug}`, title: "Not found", status: 404, detail },
      { status: 404, headers: { "content-type": "application/problem+json" } },
    ),
  );

it.each([
  ["scenarios", "scenario", "/studio?mode=scenarios"],
  ["sessions", "session", "/studio?mode=sessions"],
  ["comparisons", "comparison", "/studio?mode=comparisons"],
])("a missing one of the %s leads to the list", async (list, one, to) => {
  server.use(missing(`/studio/${list}/gone`, `${one}-not-found`, `no ${one} 'gone'`));
  renderRoute(`/studio/${list}/gone`);
  expect(await screen.findByText(`no ${one} 'gone'`)).toBeInTheDocument();
  expect(
    screen.getByText("It may have been deleted, or the link is incomplete."),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: `Show all ${list}` })).toHaveAttribute("href", to);
  // It would only ask for the same thing again.
  expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
});

it.each([
  ["that was removed", 404, "unknown-live-run"],
  // The API does not look for what cannot be an id, such as a link that was cut off.
  ["whose link is cut off", 422, "validation"],
])("a live run %s is not replaced by another one without a word", async (_, status, slug) => {
  server.use(
    fixtureHandler("live-runs-two"),
    http.get(`${apiBaseUrl()}/api/v1/live/runs/gone`, () =>
      HttpResponse.json(
        { type: `urn:delora-shield:problem:${slug}`, title: "No", status, detail: "a pattern" },
        { status, headers: { "content-type": "application/problem+json" } },
      ),
    ),
  );
  renderRoute("/live?live=gone");
  expect(
    await screen.findByText(
      "No live run is named “gone”. It may have been removed, or the link is incomplete.",
    ),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Show the newest live run" })).toHaveAttribute(
    "href",
    "/live",
  );
  expect(screen.queryByText("a pattern")).not.toBeInTheDocument();
  expect(screen.queryByRole("grid", { name: /^Nodes of/ })).not.toBeInTheDocument();
  expect(screen.getByRole("grid", { name: "Live runs" })).toBeInTheDocument();
});
