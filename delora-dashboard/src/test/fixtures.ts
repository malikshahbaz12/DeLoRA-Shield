/**
 * Recorded real API responses (scripts/record-fixtures.ts). The only source of data in unit tests.
 */
export interface Fixture {
  name: string;
  request: {
    method: "GET" | "POST" | "PATCH" | "DELETE";
    path: string;
    query: Record<string, string>;
    body?: unknown;
  };
  status: number;
  headers: Record<string, string>;
  body: unknown;
}

const modules = import.meta.glob<Fixture>("./fixtures/*.json", { eager: true, import: "default" });

export const fixtures: Record<string, Fixture> = Object.fromEntries(
  Object.entries(modules)
    .filter(([file]) => !file.endsWith("/_meta.json"))
    .map(([, fixture]) => [fixture.name, fixture]),
);

/** A fixture by name; throws if it was not recorded, so a test cannot silently use nothing. */
export function fixture(name: string): Fixture {
  const found = fixtures[name];
  if (found === undefined)
    throw new Error(`fixture "${name}" not recorded (npm run record-fixtures)`);
  return found;
}

/** The recorded body; callers narrow it with the schema.d.ts type they expect. */
export function body(name: string): unknown {
  return fixture(name).body;
}
