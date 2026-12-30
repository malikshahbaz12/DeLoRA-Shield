import { describe, expect, it } from "vitest";

import { shortTag } from "./scoring";

describe("the tag of a run in its own audit log", () => {
  const run = "e2_detection--backdoor-r0_4-a0_5-s0";

  it("leaves out the name of the run on screen, which its id already tells", () => {
    expect(shortTag("backdoor-r0.4-a0.5-s0|default", run)).toBe("default");
    expect(shortTag("backdoor-r0.4-a0.5-s0|v2@0.3.0", run)).toBe("v2@0.3.0");
  });

  it("keeps whatever names something else", () => {
    expect(shortTag("backdoor-r0.4-a0.5-s1|default", run)).toBe("backdoor-r0.4-a0.5-s1|default");
    expect(shortTag("default", run)).toBe("default");
    expect(shortTag("|default", "smoke_llama_tiny")).toBe("|default");
    expect(shortTag("backdoor-r0.4-a0.5-s0|default", null)).toBe("backdoor-r0.4-a0.5-s0|default");
    expect(shortTag(null, run)).toBe("—");
  });
});
