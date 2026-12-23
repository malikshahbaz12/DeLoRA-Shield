/**
 * T2.6 (P-3): a page that is not there, not allowed or broken is still a page of the console: it
 * has the page header, says what to do, and leads back to the run that was on screen.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { TooltipProvider } from "../design/primitives/Tooltip";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute, testQueryClient } from "../test/render";
import { routeObjects } from "./router";
import { RUN } from "./router.test";

const crumbs = () => screen.getByRole("navigation", { name: "Breadcrumb" });
const back = () => screen.getByRole("link", { name: "Back to Overview" });

describe("an address without a page", () => {
  it("names the address and leads back to the run on screen", async () => {
    renderRoute("/no-such-page" + RUN);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Page not found" }),
    ).toBeInTheDocument();
    expect(crumbs()).toHaveTextContent("Page not found");
    expect(screen.getByRole("main")).toHaveTextContent("/no-such-page");
    expect(back()).toHaveAttribute("href", "/" + RUN);
  });

  it("sends an old bookmark of the sign-in page to the Overview", async () => {
    const { router } = renderRoute("/login" + RUN);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    expect(router.state.location.search).toBe(RUN);
  });
});

describe("a page the role may not open", () => {
  it("keeps the page's name, says which role is signed in, and leads back", async () => {
    server.use(fixtureHandler("auth-me-viewer"));
    renderRoute("/policy" + RUN);
    expect(await screen.findByRole("heading", { level: 1, name: "Policy" })).toBeInTheDocument();
    expect(crumbs()).toHaveTextContent("Policy");
    const main = screen.getByRole("main");
    expect(main).toHaveTextContent("not available to your role");
    expect(main).toHaveTextContent("Viewer");
    expect(back()).toHaveAttribute("href", "/" + RUN);
  });
});

describe("a page that fails", () => {
  /** The real route tree with one more page, which throws. */
  function renderBroken(error: Error) {
    const [root] = routeObjects;
    const like = root?.children?.find((r) => r.path === "/settings");
    if (root?.children === undefined || like?.errorElement === undefined)
      throw new Error("the route tree has changed");
    const broken: RouteObject = {
      path: "/broken",
      errorElement: like.errorElement,
      Component: () => {
        throw error;
      },
    };
    const tree = [{ ...root, children: [broken, ...root.children] }] as RouteObject[];
    const router = createMemoryRouter(tree, { initialEntries: ["/broken" + RUN] });
    render(
      <QueryClientProvider client={testQueryClient()}>
        <TooltipProvider>
          <RouterProvider router={router} />
        </TooltipProvider>
      </QueryClientProvider>,
    );
  }
  /** React and the browser both report the throw; here it is meant to happen. */
  const quiet = (e: ErrorEvent) => {
    e.preventDefault();
  };
  beforeEach(() => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    window.addEventListener("error", quiet);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    window.removeEventListener("error", quiet);
  });

  it("keeps the frame, says what happened and offers to reload or to go back", async () => {
    renderBroken(new Error("the chart has no data"));
    expect(
      await screen.findByRole("heading", { level: 1, name: "This page failed to load" }),
    ).toBeInTheDocument();
    expect(crumbs()).toHaveTextContent("This page failed to load");
    expect(within(screen.getByRole("alert")).getByText(/the chart has no data/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Reload the page" })).toBeInTheDocument();
    expect(back()).toHaveAttribute("href", "/" + RUN);
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
  });

  it("gives the request id of an API error, to quote in a report", async () => {
    renderBroken(
      new ApiError({
        status: 500,
        type: "about:blank",
        title: "Internal Server Error",
        detail: "The API returned an error.",
        requestId: "0a1b2c",
        instance: null,
      }),
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "Internal Server Error" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("0a1b2c");
  });
});
