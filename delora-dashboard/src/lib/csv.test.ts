import { afterEach, describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import { keyScore } from "../components/audit/scoring";
import { body, fixture } from "../test/fixtures";
import { downloadText, toCsv } from "./csv";
import { lineNumber } from "./format";

describe("toCsv", () => {
  it("quotes commas, quotes and line breaks, and keeps every other character", () => {
    expect(
      toCsv(
        ["Client", "Reason, first"],
        [
          ["client-00", 'said "no"'],
          ["α=0.5", "two\nlines"],
          ["", null],
        ],
      ),
    ).toBe('Client,"Reason, first"\nclient-00,"said ""no"""\nα=0.5,"two\nlines"\n,\n');
  });

  it("keeps the full precision of a number", () => {
    expect(toCsv(["v"], [[0.07794263750800522], [-1], [undefined]])).toBe(
      "v\n0.07794263750800522\n-1\n\n",
    );
  });

  it("never writes text that a spreadsheet would run as a formula", () => {
    for (const start of ["=", "+", "-", "@", "\t"])
      expect(toCsv(["Client"], [[`${start}cmd()`]])).toBe(`Client\n'${start}cmd()\n`);
  });

  it("writes the same file as the API does from the same records", () => {
    const page = body("audit-current") as Schemas["AuditPage"];
    const header = [
      "Line",
      "Time",
      "Round",
      "Client",
      "Verdict",
      "Reason",
      "Key score",
      "Policy",
      "Scoring",
      "Evidence",
      "Run",
    ];
    const rows = page.items.map((r) => [
      lineNumber(r.line),
      r.timestamp,
      r.round_id,
      r.client_id,
      r.verdict,
      r.reasons.join("; "),
      keyScore(r)?.value,
      r.policy_version,
      r.current === true ? "current" : "earlier",
      r.evidence_hash,
      r.run_tag,
    ]);
    expect(toCsv(header, rows)).toBe(fixture("audit-export-csv").body);
  });
});

describe("downloadText", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("hands the text to the browser as a file and lets go of it", async () => {
    const files: Blob[] = [];
    const revoke = vi.fn();
    vi.stubGlobal(
      "URL",
      Object.assign(URL, {
        createObjectURL: (b: Blob) => {
          files.push(b);
          return "blob:one";
        },
        revokeObjectURL: revoke,
      }),
    );
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      expect(this.download).toBe("clients.csv");
      expect(this.href).toBe("blob:one");
    });
    downloadText("clients.csv", "a,b\n", "text/csv");
    expect(click).toHaveBeenCalledOnce();
    expect(await files[0]?.text()).toBe("a,b\n");
    expect(files[0]?.type).toBe("text/csv;charset=utf-8");
    await vi.waitFor(() => {
      expect(revoke).toHaveBeenCalledWith("blob:one");
    });
  });
});
