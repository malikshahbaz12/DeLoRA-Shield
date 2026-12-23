import { describe, expect, it } from "vitest";

import { body } from "../test/fixtures";
import { actionSentence, actionTarget, type UserAction } from "./userActions";

const day = (body("admin-user-actions-day") as { actions: UserAction[] }).actions;
const sentence = (id: number) => {
  const found = day.find((a) => a.id === id);
  if (found === undefined) throw new Error(`no line ${String(id)}`);
  return actionSentence(found);
};

describe("the activity log in words (a recorded day)", () => {
  it("has words for every action that day", () => {
    for (const a of day) expect(actionSentence(a)).not.toContain(a.action);
  });

  it("says what exactly was done", () => {
    expect(sentence(1)).toBe("Account created: role Admin, on the server");
    expect(sentence(7)).toBe("Sign-in failed: wrong name or password");
    expect(sentence(10)).toBe("Audit log exported: CSV, verdict QUARANTINE");
    expect(sentence(13)).toBe("Scenario created: from preset sybil-40");
    expect(sentence(17)).toBe("Node removed: guest-1");
    expect(sentence(18)).toBe("Scenario created: as a copy");
    expect(sentence(25)).toBe("Session exported: scoreboard, CSV");
    expect(sentence(43)).toBe("Account locked: for 15 minutes");
    expect(sentence(45)).toBe("Sign-in refused: the account is locked");
    expect(sentence(46)).toBe("Account changed: lockout lifted");
    expect(sentence(58)).toBe("Account changed: role Viewer to Analyst");
    expect(sentence(59)).toBe("Account changed: disabled");
    expect(sentence(60)).toBe("Account changed: password reset");
  });

  it("shows a code it does not know as it is", () => {
    expect(actionSentence({ action: "new.thing", target: null, detail: {} })).toBe("new.thing");
  });

  it("names the target without its key", () => {
    expect(actionTarget("session_id=8c40303a054d4c1e")).toBe("8c40303a054d4c1e");
    expect(actionTarget("scenario_id=4e6d915d41084e3f, node_id=guest-1")).toBe("4e6d915d41084e3f");
    expect(actionTarget("viewer-1")).toBe("viewer-1");
    expect(actionTarget(null)).toBe("");
  });
});
