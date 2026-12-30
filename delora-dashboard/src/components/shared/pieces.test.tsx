import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { nextStep } from "./ErrorState";
import { Fact, Facts } from "./Facts";
import { PageNotice } from "./PageNotice";
import { provenanceRows } from "./ProvenanceTooltip";
import { SourceLine } from "./SourceLine";
import { StatStrip, StatTile } from "./StatTile";
import { VerdictBar, verdictParts } from "./VerdictBar";
import { formatHash } from "../../lib/format";
import { renderWithClient } from "../../test/render";

describe("VerdictBar", () => {
  it("keeps the verdicts in their fixed order and leaves out the ones that did not occur", () => {
    expect(verdictParts({ REJECT: 1, ALLOW: 13, QUARANTINE: 7, BLOCK: 0 })).toEqual([
      { verdict: "ALLOW", n: 13 },
      { verdict: "QUARANTINE", n: 7 },
      { verdict: "REJECT", n: 1 },
    ]);
  });

  it("says its numbers in words, and gives each verdict its share of the width", () => {
    renderWithClient(<VerdictBar counts={{ ALLOW: 13, QUARANTINE: 7 }} />);
    const bar = screen.getByRole("img", { name: "13 allowed, 7 quarantined" });
    expect([...bar.children].map((c) => (c as HTMLElement).style.flexGrow)).toEqual(["13", "7"]);
  });

  it("says so when there is no verdict yet", () => {
    renderWithClient(<VerdictBar counts={{}} />);
    expect(screen.getByRole("img", { name: "No verdicts" })).toBeInTheDocument();
  });
});

describe("StatStrip", () => {
  it("is one named group whose tiles are read as label, value, note", () => {
    renderWithClient(
      <StatStrip label="Round readout" footer={<VerdictBar counts={{ ALLOW: 2 }} />}>
        <StatTile label="Clients" value="20" footnote="sent an update" />
        <StatTile label="Blocked" value="0" footnote="Stage 2 did not run" />
      </StatStrip>,
    );
    const strip = screen.getByRole("group", { name: "Round readout" });
    expect(strip).toHaveTextContent(/^Clients20sent an updateBlocked0Stage 2 did not run$/);
    expect(within(strip).getByRole("img", { name: "2 allowed" })).toBeInTheDocument();
  });

  it("keeps the tile's height while it loads and says that it loads", () => {
    renderWithClient(<StatTile label="Clients" value="—" loading />);
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
    expect(screen.queryByText("—")).not.toBeInTheDocument();
  });
});

describe("where a value comes from", () => {
  const source = {
    endpoint: "GET /api/v1/x",
    artifact: "runs/a/round_result.json",
    policy: "0.3.0",
    manifest: "ab".repeat(32),
  };

  it("names the file first, then the policy, the manifest's hash and the API call", () => {
    expect(provenanceRows(source)).toEqual([
      ["File", source.artifact],
      ["Policy", "0.3.0"],
      ["Manifest", formatHash(source.manifest)],
      ["API call", source.endpoint],
    ]);
  });

  it("leaves out what is not known instead of an empty line", () => {
    expect(provenanceRows({ endpoint: "GET /x", artifact: "" })).toEqual([["API call", "GET /x"]]);
  });

  it("stands under a panel as the file, or the API call when there is no file", async () => {
    const user = userEvent.setup();
    const { unmount } = renderWithClient(<SourceLine source={source} />);
    expect(screen.getByText(source.artifact)).toBeInTheDocument();
    await user.tab(); // the full source opens from the keyboard too
    expect(await screen.findByRole("tooltip")).toHaveTextContent(source.endpoint);
    unmount();
    renderWithClient(<SourceLine source={{ endpoint: "GET /api/v1/x" }} />);
    expect(screen.getByText("GET /api/v1/x")).toBeInTheDocument();
  });
});

describe("Facts", () => {
  it("pairs each name with its value for screen readers", () => {
    renderWithClient(
      <Facts>
        <Fact name="API" mono data-testid="api-version">
          0.5.0
        </Fact>
      </Facts>,
    );
    expect(screen.getByRole("term")).toHaveTextContent("API");
    expect(screen.getByRole("definition")).toHaveTextContent("0.5.0");
    expect(screen.getByTestId("api-version")).toBeInTheDocument();
  });
});

describe("PageNotice", () => {
  const draw = (alert: boolean) =>
    renderWithClient(
      <MemoryRouter>
        <PageNotice title="Page not found" alert={alert}>
          Nothing is at this address.
        </PageNotice>
      </MemoryRouter>,
    );

  it("has the page's heading and a way back", () => {
    draw(false);
    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Overview" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("is announced at once when the page failed", () => {
    draw(true);
    expect(screen.getByRole("alert")).toHaveTextContent("Page not found");
  });
});

describe("nextStep", () => {
  it.each([
    [0, true, /Start the API/],
    [401, false, /Sign in/],
    [403, false, /Admin/],
    [404, false, /round in the top bar/],
    [429, false, /Wait/],
    [500, false, /request id/],
    [503, false, /request id/],
  ])("tells the reader what to do about %d (offline: %s)", (status, offline, text) => {
    expect(nextStep(status, offline)).toMatch(text);
  });

  it("does not send the reader to the top bar for what does not stand there", () => {
    for (const slug of ["scenario-not-found", "session-not-found", "user-not-found", "unknown-job"])
      expect(nextStep(404, false, slug)).toBe(
        "It may have been deleted, or the link is incomplete.",
      );
    expect(nextStep(404, false, "unknown-round")).toMatch(/top bar/);
  });

  it("adds nothing where the API's own text already says it", () => {
    expect(nextStep(422, false)).toBeNull();
    expect(nextStep(409, false)).toBeNull();
  });
});
