/** Where the console's code takes its libraries from. */
import { describe, expect, it } from "vitest";

import pkg from "../../package.json";
import { z } from "../lib/zod";

const SOURCES = import.meta.glob<string>(["../**/*.{ts,tsx}", "!../api/schema.d.ts"], {
  query: "?raw",
  import: "default",
  eager: true,
});

const named = new Set([...Object.keys(pkg.dependencies), ...Object.keys(pkg.devDependencies)]);

/** "@scope/name/part" and "name/part" belong to the package "@scope/name" and "name". */
const packageOf = (from: string) =>
  from
    .split("/")
    .slice(0, from.startsWith("@") ? 2 : 1)
    .join("/");

describe("imports", () => {
  it("come from the console itself or from a library in package.json", () => {
    const strange = Object.entries(SOURCES).flatMap(([file, text]) =>
      [...text.matchAll(/^(?:import|export)[^"';]*?from "([^".][^"]*)"/gm)]
        .map((m) => packageOf(m[1] ?? ""))
        .filter((name) => !named.has(name))
        .map((name) => `${file}: ${name}`),
    );
    expect(Object.keys(SOURCES).length).toBeGreaterThan(200);
    expect(strange).toEqual([]);
  });

  it("take the checks of the forms from lib/zod, which keeps to the security rule", () => {
    const direct = Object.keys(SOURCES).filter((f) => (SOURCES[f] ?? "").includes('from "zod"'));
    expect(direct).toEqual(["../lib/zod.ts"]);
    expect(z.config().jitless).toBe(true);
  });
});
