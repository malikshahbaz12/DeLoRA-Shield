import pipelineSource from "../../../delora-engine/src/delora_engine/firewall/pipeline.py?raw";
import stage1Source from "../../../delora-engine/src/delora_engine/firewall/stage1_spectral.py?raw";
import stage2Source from "../../../delora-engine/src/delora_engine/firewall/stage2_temporal.py?raw";
import { describe, expect, it } from "vitest";

import { body } from "../test/fixtures";
import {
  formatClock,
  formatCount,
  formatCountdown,
  formatDate,
  formatDurationMs,
  formatDurationS,
  formatHash,
  formatOf,
  formatRate,
  formatScore,
  formatTime,
  formatToken,
  isoFromSeconds,
  plural,
  tokenUnits,
} from "./format";
import { matchRanges } from "./fuzzy";
import { arrivesIn } from "./milestones";
import {
  isDiagnostic,
  KNOWN_REASON_CODES,
  reasonCode,
  reasonDetail,
  reasonLabel,
  reasonSentence,
} from "./reasons";
import { orderedScoreKeys, scoreField } from "./scoreFields";
import { VERDICT_ORDER, VERDICTS, verdictInfo } from "./verdicts";

interface Client {
  verdict: string;
  reasons: string[];
  scores: Record<string, number>;
}
const clients = (body("clients") as { items: Client[] }).items;

describe("counts in words", () => {
  it("puts a count beside its rate, with the thing that was counted", () => {
    expect(formatOf({ k: 7, n: 8 })).toBe("7 of 8");
    expect(formatOf({ k: 7, n: 8 }, "attacker")).toBe("7 of 8 attackers");
    expect(formatOf({ k: 0, n: 1 }, "attacker")).toBe("0 of 1 attacker");
    expect(formatOf({ k: 1016, n: 7600 })).toBe("1,016 of 7,600");
    expect(formatOf(null, "attacker")).toBe("—");
  });

  it("uses the plural for every number but one", () => {
    expect([0, 1, 2, 1200].map((n) => plural(n, "client"))).toEqual([
      "0 clients",
      "1 client",
      "2 clients",
      "1,200 clients",
    ]);
  });
});

describe("format", () => {
  it("formats scores with 3 decimals and rates as % with 1 decimal", () => {
    expect(formatScore(0.28491)).toBe("0.285");
    expect(formatRate(0.875)).toBe("87.5%");
    expect(formatRate(0)).toBe("0.0%");
  });

  it("formats durations as ms under 1 s, else s with 2 decimals", () => {
    expect(formatDurationMs(206.7)).toBe("207 ms");
    expect(formatDurationMs(999.4)).toBe("999 ms");
    expect(formatDurationMs(1310)).toBe("1.31 s");
    expect(formatDurationS(0.8006)).toBe("801 ms");
    expect(formatDurationS(2.5)).toBe("2.50 s");
  });

  it("truncates hashes to first 8 … last 6", () => {
    const h = "fda67628900dbe1ee817b414025b99f7706d83ea436d7de716f1806066a5800d";
    expect(formatHash(h)).toBe("fda67628…a5800d");
    expect(formatHash("short")).toBe("short");
  });

  it("gives a dash for missing or non-finite values", () => {
    for (const v of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(formatScore(v)).toBe("—");
      expect(formatRate(v)).toBe("—");
      expect(formatDurationMs(v)).toBe("—");
      expect(formatCount(v)).toBe("—");
    }
    expect(formatHash("")).toBe("—");
  });

  it("shows local time and keeps UTC for the hover title", () => {
    const t = formatTime("2026-12-10T18:57:47Z");
    expect(t.utc).toBe("2026-12-10T18:57:47Z");
    expect(t.local).not.toBe("—");
    expect(formatTime(null).local).toBe("—");
  });
});

describe("clock and date", () => {
  it("shows the local time to the second, on a 24-hour clock", () => {
    expect(formatClock(new Date(2026, 11, 22, 21, 5, 9).getTime())).toBe("21:05:09");
  });

  it("shows a date without a time, and a dash when there is none", () => {
    expect(formatDate("2026-12-10T12:00:00Z")).toMatch(/2026/);
    expect(formatDate("2026-12-10T12:00:00Z")).not.toMatch(/:/);
    expect(formatDate(null)).toBe("—");
    expect(formatDate("soon")).toBe("—");
  });
});

describe("registries", () => {
  it("has a label, icon, colour and distinct 3D shape for every verdict", () => {
    const shapes = new Set(VERDICT_ORDER.map((v) => VERDICTS[v].shape));
    expect(shapes.size).toBe(VERDICT_ORDER.length);
    expect(VERDICTS.ALLOW.label).toBe("Allowed");
    expect(VERDICTS.QUARANTINE.label).toBe("Quarantined");
    expect(VERDICTS.BLOCK.label).toBe("Blocked");
    expect(VERDICTS.REJECT.label).toBe("Rejected");
    expect(verdictInfo("NOPE")).toBeUndefined();
  });

  it("knows every verdict, reason code and score key in a recorded real round", () => {
    for (const c of clients) {
      expect(verdictInfo(c.verdict)).toBeDefined();
      for (const r of c.reasons) expect(KNOWN_REASON_CODES).toContain(reasonCode(r));
      for (const k of Object.keys(c.scores)) expect(scoreField(k).label).not.toBe(k);
    }
  });

  it("splits a reason into code, detail and a plain sentence", () => {
    const r = "S1:SKEW_PROJECTED_PEER peer=0.3628>0.2849";
    expect(reasonCode(r)).toBe("S1:SKEW_PROJECTED_PEER");
    expect(reasonDetail(r)).toBe("peer=0.3628>0.2849");
    expect(reasonSentence(r)).toMatch(/coordinated ring/);
    expect(reasonSentence("X:UNKNOWN 1")).toBe("X:UNKNOWN 1");
  });

  it("has a sentence for every reason and a label for every score the engine writes", () => {
    const codes = [
      ...(stage1Source + stage2Source).matchAll(/"(S[12]:[A-Z_]+)|f"(S[12]:[A-Z_]+)/g),
    ].map((m) => m[1] ?? m[2] ?? "");
    expect(new Set(codes).size).toBeGreaterThanOrEqual(10);
    for (const code of codes) expect(KNOWN_REASON_CODES).toContain(code);
    for (const k of ["norm_z", "align_reference", "align_cohort"]) {
      expect(pipelineSource).toContain(`"${k}"`);
      expect(scoreField(k).label).not.toBe(k);
    }
  });

  it("has a few words for every reason code, for tables", () => {
    for (const code of KNOWN_REASON_CODES) {
      const label = reasonLabel(`${code} x=1`);
      expect(label, code).not.toBe(code);
      expect(label.length, code).toBeLessThanOrEqual(28);
      expect(label, code).toMatch(/^[A-Z]/);
    }
    expect(reasonLabel("X:UNKNOWN 1")).toBe("X:UNKNOWN");
  });

  it("knows which reason only informs and never decides", () => {
    expect(KNOWN_REASON_CODES.filter(isDiagnostic)).toEqual(["S1:CLASS_ENERGY"]);
    expect(reasonSentence("S1:CLASS_ENERGY")).toMatch(/^Diagnostic/);
  });

  it("renders unknown score keys by their raw name", () => {
    expect(scoreField("brand_new_score").label).toBe("brand_new_score");
    expect(orderedScoreKeys({ zeta: 1, combined: 2, projected_peer: 3 })).toEqual([
      "projected_peer",
      "combined",
      "zeta",
    ]);
  });

  it("names the milestone of unbuilt features", () => {
    expect(arrivesIn("settle")).toBe("Arrives in M5");
  });
});

describe("formatBytes and formatSpanS (I-34)", () => {
  it("formats sizes in powers of 1024", async () => {
    const { formatBytes } = await import("./format");
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1000)).toBe("1000 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(5 * 1024 ** 3)).toBe("5.0 GB");
    expect(formatBytes(null)).toBe("—");
    expect(formatBytes(-1)).toBe("—");
  });
  it("formats long spans", async () => {
    const { formatSpanS } = await import("./format");
    expect(formatSpanS(42.9)).toBe("42 s");
    expect(formatSpanS(7 * 60 + 5)).toBe("7 min");
    expect(formatSpanS(5 * 3600 + 12 * 60)).toBe("5 h 12 min");
    expect(formatSpanS(3 * 86400 + 4 * 3600 + 59)).toBe("3 d 4 h");
    expect(formatSpanS(undefined)).toBe("—");
  });
});

describe("what a contract stores", () => {
  const DLORA = 10n ** 18n;
  it("gives an amount in the token with at most 3 decimals, and the exact one", () => {
    expect(formatToken(100n * DLORA)).toEqual({ text: "100 DLORA", exact: "100 DLORA" });
    expect(formatToken(12_500n * DLORA + DLORA / 4n)).toEqual({
      text: "12,500.25 DLORA",
      exact: "12500.25 DLORA",
    });
    // the wei that a division leaves over is in the exact value only
    expect(formatToken(50n * DLORA + 2n)).toEqual({
      text: "50 DLORA",
      exact: "50.000000000000000002 DLORA",
    });
    expect(formatToken(50n * DLORA - 2n)).toEqual({
      text: "50 DLORA",
      exact: "49.999999999999999998 DLORA",
    });
    expect(formatToken(0n).text).toBe("0 DLORA");
    // something is not nothing
    expect(formatToken(3n).text).toBe("under 0.001 DLORA");
  });

  it("leaves the unit out where a heading names it", () => {
    expect(formatToken(50n * DLORA + 2n, "")).toEqual({
      text: "50",
      exact: "50.000000000000000002",
    });
    expect(formatToken(3n, "").text).toBe("under 0.001");
  });

  it("reads an amount as the API writes it, to the last digit", () => {
    expect(tokenUnits("100")).toBe(100n * DLORA);
    expect(tokenUnits("0")).toBe(0n);
    expect(tokenUnits("0.5")).toBe(DLORA / 2n);
    expect(tokenUnits("133.333333333333333333")).toBe(133_333_333_333_333_333_333n);
    expect(formatToken(tokenUnits("200.000000000000000002")).exact).toBe(
      "200.000000000000000002 DLORA",
    );
  });

  it("counts down to a deadline and stops at zero", () => {
    expect(formatCountdown(42_000)).toBe("0:42");
    // a second that has begun is still there
    expect(formatCountdown(41_001)).toBe("0:42");
    expect(formatCountdown(59 * 60_000 + 5_000)).toBe("59:05");
    expect(formatCountdown(3_600_000)).toBe("1:00:00");
    expect(formatCountdown(3_723_000)).toBe("1:02:03");
    expect(formatCountdown(0)).toBe("0:00");
    expect(formatCountdown(-5_000)).toBe("0:00");
  });

  it("gives a time in seconds as ISO, and nothing for a number that is no date", () => {
    expect(isoFromSeconds(1_798_172_573n)).toBe("2026-12-25T04:22:53.000Z");
    expect(isoFromSeconds(2n ** 255n)).toBe("");
    expect(formatTime(isoFromSeconds(2n ** 255n)).local).toBe("—");
  });
});

describe("matchRanges", () => {
  const marked = (query: string, text: string) =>
    matchRanges(query, text).map(([from, to]) => text.slice(from, to));

  it("marks whole words where the query has them", () => {
    expect(marked("client-0", "Open client client-04")).toEqual(["client-0"]);
    expect(marked("go audit", "Go to Audit log")).toEqual(["Go", "Audit"]);
  });

  it("marks the letters of a shortened query", () => {
    expect(marked("gtbnch", "Go to Benchmarks")).toEqual(["G", "t", "B", "nch"]);
  });

  it("marks the letters that stand closest together", () => {
    expect(marked("client-0", "Open client client-10")).toEqual(["client-", "0"]);
  });

  it("marks nothing when nothing is asked or the text does not match", () => {
    expect(marked("  ", "Go to Overview")).toEqual([]);
    expect(marked("zzz", "Go to Overview")).toEqual([]);
  });
});
