/**
 * P1-09 (ADR-018): an imported run is marked as a replay. The experiment summary is a response
 * the real API returned for a run added with `delora-admin import-run` (fixture
 * experiments-imported, recorded from a llama-tiny CPU smoke run).
 */
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../../api/client";
import { body } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { RunBanners } from "../round/RunBanners";
import { ReplayTag } from "./ReplayTag";

const imported = (body("experiments-imported") as Schemas["ExperimentList"]).items[0];
const local = (body("experiments") as Schemas["ExperimentList"]).items[0];

describe("Replay (imported runs)", () => {
  it("the recorded summary says the run was imported", () => {
    expect(imported?.source).toBe("imported");
    expect(local?.source ?? "local").toBe("local");
  });

  it("ReplayTag uses the neutral simulated treatment and says it is not live", () => {
    renderWithClient(<ReplayTag />);
    const tag = screen.getByText("Replay");
    expect(tag.className).toContain("border-dashed");
    expect(tag.getAttribute("title")).toMatch(/nothing here is live/);
  });

  it("an imported run gets the replay banner, not the simulator banner", () => {
    renderWithClient(<RunBanners experiment={imported} />);
    expect(screen.getByText("Replay of an imported run")).toBeInTheDocument();
    expect(screen.queryByText("Simulator run")).toBeNull();
  });

  it("a local run keeps its banner", () => {
    renderWithClient(<RunBanners experiment={local} />);
    expect(screen.queryByText("Replay of an imported run")).toBeNull();
  });
});
