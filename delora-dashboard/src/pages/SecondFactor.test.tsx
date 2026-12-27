/** ADR-027 in the console: the code at sign-in, setting it up, and the server that asks for it. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";

import { apiBaseUrl } from "../api/client";
import { body } from "../test/fixtures";
import { fixtureHandler } from "../test/msw/handlers";
import { server } from "../test/msw/server";
import { renderRoute } from "../test/render";
import { RUN } from "../test/run";

const problem = (status: number, slug: string, detail: string) =>
  HttpResponse.json(
    {
      type: `urn:delora-shield:problem:${slug}`,
      title: "Unauthorized",
      status,
      detail,
      instance: "",
      request_id: "r",
    },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
const admin = body("auth-me-admin") as Record<string, unknown>;
const CODES = ["aaaa-bbbb-cccc", "dddd-eeee-ffff"];

describe("second factor", () => {
  it("asks for the code after the password and sends both", async () => {
    const sent: unknown[] = [];
    server.use(
      fixtureHandler("auth-me-signed-out"),
      http.post(apiBaseUrl() + "/api/v1/auth/login", async ({ request }) => {
        const got = (await request.json()) as { code?: string };
        sent.push(got);
        return got.code === undefined
          ? problem(401, "second-factor-needed", "enter the code")
          : problem(401, "wrong-code", "wrong");
      }),
    );
    const user = userEvent.setup();
    renderRoute("/" + RUN);
    const form = await screen.findByRole("form", { name: "Sign in" });
    await user.type(within(form).getByLabelText("Username"), "ada");
    await user.type(within(form).getByLabelText("Password"), "tall-river");
    expect(within(form).queryByLabelText("Code")).not.toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Sign in" }));
    const code = await within(form).findByLabelText("Code");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.type(code, "123456");
    await user.click(within(form).getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/wrong or was used already/);
    expect(sent.at(-1)).toEqual({ username: "ada", password: "tall-river", code: "123456" });
  });

  it("a server that needs it shows nothing else, and the recovery codes stay until read", async () => {
    let on = false;
    server.use(
      http.get(apiBaseUrl() + "/api/v1/auth/me", () =>
        HttpResponse.json({ ...admin, second_factor: on, second_factor_required: !on }),
      ),
      http.post(apiBaseUrl() + "/api/v1/auth/second-factor/start", () =>
        HttpResponse.json({ secret: "ABCDEFGH", uri: "otpauth://totp/x" }),
      ),
      http.post(apiBaseUrl() + "/api/v1/auth/second-factor/confirm", () => {
        on = true;
        return HttpResponse.json({ recovery_codes: CODES });
      }),
    );
    const user = userEvent.setup();
    renderRoute("/" + RUN);
    await user.click(await screen.findByRole("button", { name: "Set up second factor" }));
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    await user.type(await screen.findByLabelText("Current password"), "tall-river");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText("ABCD EFGH")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Code"), "123456");
    await user.click(screen.getByRole("button", { name: "Turn on" }));
    const list = await screen.findByRole("list", { name: "Recovery codes" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(CODES);
    await user.click(screen.getByRole("button", { name: "I have kept them" }));
    await waitFor(() => {
      expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    });
  });
});
