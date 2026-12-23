import { describe, expect, it, vi } from "vitest";

import { forgetRecent, MAX_RECENT, readRecent, remember, type Recent } from "./recent";

const run = (exp: string): Recent => ({ kind: "run", exp });
const client: Recent = { kind: "client", exp: "a--b", round: "round-000", client: "client-04" };

describe("what was open last", () => {
  it("is kept newest first, each thing once, and not without end", () => {
    remember(run("one"));
    remember(client);
    remember(run("two"));
    remember(run("one"));
    expect(readRecent()).toEqual([run("one"), run("two"), client]);
    for (let i = 0; i < 20; i += 1) remember(run(`run-${String(i)}`));
    expect(readRecent()).toHaveLength(MAX_RECENT);
    expect(readRecent()[0]).toEqual(run("run-19"));
  });

  it("takes a session's new name", () => {
    remember({ kind: "session", session: "s1", name: "Untitled scenario" });
    remember({ kind: "session", session: "s1", name: "Late ring" });
    expect(readRecent()).toEqual([{ kind: "session", session: "s1", name: "Late ring" }]);
  });

  it("stays in this tab, and is forgotten when asked", () => {
    remember(run("one"));
    expect(window.localStorage).toHaveLength(0);
    forgetRecent();
    expect(readRecent()).toEqual([]);
    expect(window.sessionStorage).toHaveLength(0);
  });

  it("is empty when the storage holds something else, or is not there", () => {
    remember(run("one"));
    const key = window.sessionStorage.key(0) ?? "";
    for (const wrong of ["{", "3", '[{"kind":"run"}]', '[{"kind":"other","exp":"a"}]']) {
      window.sessionStorage.setItem(key, wrong);
      expect(readRecent()).toEqual([]);
    }
    const refuse = () => {
      throw new Error("storage is disabled");
    };
    const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(refuse);
    const get = vi.spyOn(Storage.prototype, "getItem").mockImplementation(refuse);
    remember(run("two"));
    expect(readRecent()).toEqual([]);
    set.mockRestore();
    get.mockRestore();
  });
});
