/**
 * I-33 in the console: local mode badge, the sign-in page, pages and controls hidden by role,
 * the Users and User activity pages, the CSRF header, and saved views from the user's profile.
 * Every answer is a recorded fixture (scripts/record-fixtures.ts --api-server).
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl } from "../api/client";
import { RUN } from "../app/router.test";
import { readRecent } from "../lib/recent";
import { body, fixture } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";

const as = (role: "admin" | "analyst" | "operator" | "viewer") => {
  server.use(fixtureHandler(`auth-me-${role}`));
};
const nav = () => screen.getByRole("navigation", { name: "Main" });
const csrfOf = (name: string) => (body(name) as { csrf_token: string }).csrf_token;

describe("local mode", () => {
  it("shows the Local mode badge, no sign-in and no Users page", async () => {
    renderRoute("/" + RUN);
    expect(await screen.findByTestId("local-mode")).toHaveTextContent("Local mode");
    expect(within(nav()).queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
    expect(within(nav()).getByRole("link", { name: "Policy" })).toBeInTheDocument();
  });

  it("refuses the Users page with a notice", async () => {
    renderRoute("/admin/users");
    expect(await screen.findByText(/not available to your role/)).toBeInTheDocument();
  });
});

describe("signing in (server mode)", () => {
  it("shows the sign-in page instead of the console, and the API's refusal", async () => {
    server.use(fixtureHandler("auth-me-signed-out"));
    const user = userEvent.setup();
    renderRoute("/" + RUN);
    const form = await screen.findByRole("form", { name: "Sign in" });
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    const login = fixture("auth-login-failed").request.body as { username: string };
    await user.type(within(form).getByLabelText("Username"), login.username);
    await user.type(within(form).getByLabelText("Password"), "not-the-password");
    await user.click(within(form).getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");
  });

  it("a name that no account can have is a wrong name, not a technical error", async () => {
    server.use(
      fixtureHandler("auth-me-signed-out"),
      http.post(`${apiBaseUrl()}/api/v1/auth/login`, () =>
        HttpResponse.json(
          {
            type: "urn:delora-shield:problem:validation",
            title: "Unprocessable Entity",
            status: 422,
            detail: "username: String should have at most 64 characters",
          },
          { status: 422 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderRoute("/" + RUN);
    const form = await screen.findByRole("form", { name: "Sign in" });
    await user.type(within(form).getByLabelText("Username"), "a".repeat(65));
    await user.type(within(form).getByLabelText("Password"), "not-the-password");
    await user.click(within(form).getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/^Wrong username or password\.$/);
  });

  it("a 401 from any request brings the sign-in page back", async () => {
    as("viewer");
    const { client } = renderRoute("/" + RUN);
    expect(await screen.findByRole("button", { name: /viewer-1/ })).toBeInTheDocument();
    server.use(fixtureHandler("auth-me-signed-out"), fixtureHandler("experiments-unauthenticated"));
    await client.invalidateQueries({ queryKey: ["experiments"] });
    expect(await screen.findByRole("form", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByText(/Your session ended/)).toBeInTheDocument();
  });
});

describe("roles", () => {
  it("a Viewer sees no Policy, Users or activity pages and no Studio controls", async () => {
    as("viewer");
    renderRoute("/studio" + RUN);
    expect(await screen.findByRole("heading", { level: 1, name: "Studio" })).toBeInTheDocument();
    await screen.findByRole("button", { name: /viewer-1/ });
    for (const page of ["Policy", "Users", "User activity"]) {
      expect(within(nav()).queryByRole("link", { name: page })).not.toBeInTheDocument();
    }
    await screen.findByRole("grid", { name: "Scenarios" });
    expect(screen.queryByRole("button", { name: /New scenario/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Import scenario/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Use preset/ })).not.toBeInTheDocument();
  });

  it("a Viewer opening the Policy page directly gets the notice", async () => {
    as("viewer");
    renderRoute("/policy" + RUN);
    expect(await screen.findByText(/not available to your role/)).toBeInTheDocument();
  });

  it("an Operator sees the Studio controls and sends the CSRF token", async () => {
    as("operator");
    let sent: string | null = null;
    const created = fixture("studio-scenario-create");
    server.use(
      http.post(`${apiBaseUrl()}/api/v1/studio/scenarios`, ({ request }) => {
        sent = request.headers.get("x-csrf-token");
        return HttpResponse.json(created.body as Record<string, unknown>, {
          status: created.status,
        });
      }),
    );
    const user = userEvent.setup();
    renderRoute("/studio" + RUN);
    await screen.findByRole("button", { name: /operator-1/ });
    await user.click(await screen.findByRole("button", { name: /New scenario/ }));
    await waitFor(() => {
      expect(sent).toBe(csrfOf("auth-me-operator"));
    });
  });

  it("shows the user and role, with sign-out, in the top bar", async () => {
    as("analyst");
    const user = userEvent.setup();
    renderRoute("/" + RUN);
    await user.click(await screen.findByRole("button", { name: /analyst-1/ }));
    const menu = await screen.findByRole("dialog", { name: "Account" });
    expect(menu).toHaveTextContent("Analyst");
    expect(within(menu).getByRole("button", { name: "Sign out" })).toBeInTheDocument();
    expect(screen.queryByTestId("local-mode")).not.toBeInTheDocument();
  });

  it("signing out forgets what was open, for the next person at this computer", async () => {
    as("analyst");
    server.use(
      http.post(
        `${apiBaseUrl()}/api/v1/auth/logout`,
        () => new HttpResponse(null, { status: 204 }),
      ),
    );
    const user = userEvent.setup();
    renderRoute("/" + RUN);
    await waitFor(() => {
      expect(readRecent()).toHaveLength(1);
    });
    await user.click(await screen.findByRole("button", { name: /analyst-1/ }));
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => {
      expect(readRecent()).toEqual([]);
    });
  });
});

describe("saved views (server mode)", () => {
  it("come from the user's profile", async () => {
    as("analyst");
    const user = userEvent.setup();
    renderRoute("/clients" + RUN);
    await screen.findByRole("button", { name: /analyst-1/ });
    await user.click(await screen.findByRole("button", { name: "Views" }));
    const saved = body("preferences") as { views: { clients: { name: string }[] } };
    const name = saved.views.clients[0]?.name ?? "";
    expect(await screen.findByRole("button", { name: `Apply view ${name}` })).toBeInTheDocument();
    expect(screen.getByText("Save current view as")).toBeInTheDocument();
  });

  it("a Viewer can apply views but not save them", async () => {
    as("viewer");
    const user = userEvent.setup();
    renderRoute("/clients" + RUN);
    await screen.findByRole("button", { name: /viewer-1/ });
    await user.click(await screen.findByRole("button", { name: "Views" }));
    await screen.findByRole("dialog", { name: "Saved views" });
    expect(screen.queryByText("Save current view as")).not.toBeInTheDocument();
  });
});

describe("administration", () => {
  it("lists users with their roles", async () => {
    as("admin");
    renderRoute("/admin/users");
    const grid = await screen.findByRole("grid", { name: "Users" });
    const users = (body("admin-users") as { users: { username: string }[] }).users;
    for (const u of users) expect(within(grid).getByText(u.username)).toBeInTheDocument();
    expect(within(nav()).getByRole("link", { name: "Users" })).toBeInTheDocument();
  });

  it("shows the API's refusal of a weak password", async () => {
    as("admin");
    const user = userEvent.setup();
    renderRoute("/admin/users");
    await user.click(await screen.findByRole("button", { name: "New user" }));
    const form = await screen.findByRole("form", { name: "New user" });
    const sent = fixture("admin-user-weak-password").request.body as {
      username: string;
      password: string;
    };
    await user.type(within(form).getByLabelText("Username"), sent.username);
    await user.type(within(form).getByLabelText("Initial password"), sent.password);
    await user.click(within(form).getByRole("button", { name: "Create user" }));
    const detail = (body("admin-user-weak-password") as { detail: string }).detail;
    expect(await within(form).findByRole("alert")).toHaveTextContent(detail);
  });

  it("shows user activity with exports", async () => {
    as("admin");
    renderRoute("/admin/activity");
    const grid = await screen.findByRole("grid", { name: "User actions" });
    const page = body("admin-user-actions") as { total: number; actions: { action: string }[] };
    expect(within(grid).getAllByRole("row")).toHaveLength(page.actions.length + 1);
    expect(screen.getByTestId("actions-range")).toHaveTextContent(String(page.total));
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
      "href",
      `${apiBaseUrl()}/api/v1/admin/user-actions/export?format=csv`,
    );
  });

  /** The recorded day of work; every query the page sends is kept. */
  const day = () => {
    const asked: URLSearchParams[] = [];
    as("admin");
    server.use(
      http.get(`${apiBaseUrl()}/api/v1/admin/user-actions`, ({ request }) => {
        asked.push(new URL(request.url).searchParams);
        return HttpResponse.json(body("admin-user-actions-day") as object);
      }),
    );
    return asked;
  };

  it("says in words what was done, with the code beside it", async () => {
    day();
    renderRoute("/admin/activity");
    const grid = await screen.findByRole("grid", { name: "User actions" });
    expect(
      within(grid).getByText("Audit log exported: CSV, verdict QUARANTINE"),
    ).toBeInTheDocument();
    expect(within(grid).getByText("user.created", { selector: "tr:last-child *" })).toBeVisible();
  });

  it("counts every kind and shows one kind at a click", async () => {
    const asked = day();
    const user = userEvent.setup();
    renderRoute("/admin/activity");
    await screen.findByRole("grid", { name: "User actions" });
    const counts = (body("admin-user-actions-day") as { counts: Record<string, number> }).counts;
    const accounts = Object.entries(counts)
      .filter(([code]) => code.startsWith("user."))
      .reduce((n, [, k]) => n + k, 0);
    const kind = screen.getByRole("button", { name: new RegExp(`^Accounts\\s*${accounts}`) });
    expect(kind).toHaveAttribute("aria-pressed", "false");
    await user.click(kind);
    await waitFor(() => {
      expect(asked.at(-1)?.get("action")).toBe("user.");
    });
    expect(screen.getByRole("button", { name: /^Accounts/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(screen.getByRole("button", { name: /^Accounts/ }));
    await waitFor(() => {
      expect(screen.getByLabelText("Action starts with")).toHaveValue("");
    });
  });

  it("downloads what the filters show", async () => {
    day();
    renderRoute("/admin/activity?user=viewer-1&action=auth.");
    await screen.findByRole("grid", { name: "User actions" });
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
      "href",
      `${apiBaseUrl()}/api/v1/admin/user-actions/export?format=csv&user=viewer-1&action=auth.`,
    );
  });

  it("asks for a user only when the whole name is there", async () => {
    const asked = day();
    const user = userEvent.setup();
    renderRoute("/admin/activity");
    await screen.findByRole("grid", { name: "User actions" });
    await user.type(screen.getByLabelText("User"), "viewer-1{Enter}");
    await waitFor(() => {
      expect(asked.at(-1)?.get("user")).toBe("viewer-1");
    });
    expect(asked.flatMap((q) => q.get("user") ?? [])).toEqual(["viewer-1"]);
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(screen.getByLabelText("User")).toHaveValue("");
  });
});
