/**
 * The user activity log in words. The log keeps a code and a few details for each action
 * (delora_api/auth/audit.py and auth/service.py); a code nobody wrote words for is shown as it is.
 */
import type { Schemas } from "../api/client";
import { ROLE_LABEL, type RoleName } from "../api/account";

export type UserAction = Schemas["UserAction"];

/** The kinds the page counts and filters by: the first part of a code. */
export const ACTION_KINDS = [
  { prefix: "auth.", label: "Sign-ins" },
  { prefix: "user.", label: "Accounts" },
  { prefix: "studio.", label: "Studio" },
  { prefix: "lab.", label: "Quick runs" },
  { prefix: "live.", label: "Live nodes" },
  { prefix: "export.", label: "Exports" },
] as const;

/** Somebody was kept out: the lines an Admin looks for first. */
export const REFUSED = ["auth.login_failed", "auth.login_refused", "auth.locked"];

const WORDS: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.logout": "Signed out",
  "auth.login_failed": "Sign-in failed",
  "auth.login_refused": "Sign-in refused",
  "auth.locked": "Account locked",
  "user.created": "Account created",
  "user.changed": "Account changed",
  "user.password_changed": "Changed the own password",
  "user.password_change_failed": "Own password not changed: the current one was wrong",
  "user.second_factor_on": "Second factor set up",
  "user.second_factor_off": "Second factor removed",
  "user.second_factor_failed": "Second factor not changed: the password or code was wrong",
  "lab.job_created": "Quick run started",
  "lab.job_cancelled": "Quick run cancelled",
  "lab.job_retried": "Quick run started again",
  "probe.created": "Model probe started",
  "studio.scenario_created": "Scenario created",
  "studio.scenario_imported": "Scenario imported from a file",
  "studio.scenario_reimported": "Scenario replaced by a file",
  "studio.scenario_changed": "Scenario changed",
  "studio.scenario_deleted": "Scenario deleted",
  "studio.node_added": "Node added",
  "studio.node_changed": "Node changed",
  "studio.node_removed": "Node removed",
  "studio.session_started": "Session started",
  "studio.session_run": "Session: rounds queued",
  "studio.session_paused": "Session paused",
  "studio.session_stopped": "Session stopped",
  "studio.comparison_started": "Comparison started",
  "studio.comparison_stopped": "Comparison stopped",
  "live.run_created": "Live run created",
  "live.node_added": "Live node added",
  "live.node_removed": "Key of a live node withdrawn",
  "live.round_closed": "Live round closed for judging",
  "live.run_stopped": "Live run stopped",
  "export.audit_log": "Audit log exported",
  "export.scenario": "Scenario exported",
  "export.session": "Session exported",
  "export.report": "Session report opened",
  "export.user_actions": "User activity exported",
};

const REASONS: Record<string, string> = {
  credentials: "wrong name or password",
  disabled: "the account is disabled",
  locked: "the account is locked",
};

const role = (name: unknown) =>
  typeof name === "string" && name in ROLE_LABEL ? ROLE_LABEL[name as RoleName] : String(name);

/** What the details say, in the order a reader asks for them. */
function details({ action, target, detail }: Pick<UserAction, "action" | "target" | "detail">) {
  const out: string[] = [];
  if (typeof detail.reason === "string") out.push(REASONS[detail.reason] ?? detail.reason);
  if (typeof detail.minutes === "number") out.push(`for ${String(detail.minutes)} minutes`);
  if (Array.isArray(detail.role)) {
    out.push(`role ${role(detail.role[0])} to ${role(detail.role[1])}`);
  } else if (detail.role !== undefined) {
    out.push(`role ${role(detail.role)}`);
  }
  if (detail.by === "delora-admin") out.push("on the server");
  if (Array.isArray(detail.disabled))
    out.push(detail.disabled[1] === true ? "disabled" : "enabled");
  if (detail.password === "reset") out.push("password reset");
  if (detail.unlocked === true) out.push("lockout lifted");
  const preset = /^preset_id=(.+)$/.exec(target ?? "")?.[1];
  if (preset !== undefined) out.push(`from preset ${preset}`);
  const copied = (target ?? "").startsWith("scenario_id=") && typeof detail.created === "string";
  if (action === "studio.scenario_created" && copied) out.push("as a copy");
  const node = /node_id=([^,]+)/.exec(target ?? "")?.[1];
  if (node !== undefined) out.push(node);
  if (typeof detail.table === "string") out.push(detail.table);
  if (typeof detail.format === "string") out.push(detail.format.toUpperCase());
  if (typeof detail.filters === "object" && detail.filters !== null) {
    out.push(...Object.entries(detail.filters).map(([k, v]) => `${k} ${String(v)}`));
  }
  return out;
}

/** "Account changed: role Viewer to Analyst". */
export function actionSentence(a: Pick<UserAction, "action" | "target" | "detail">): string {
  const more = details(a);
  return `${WORDS[a.action] ?? a.action}${more.length > 0 ? `: ${more.join(", ")}` : ""}`;
}

/** The target without the name of its key: "session_id=8c40…" is the session 8c40…. */
export function actionTarget(target: string | null): string {
  return (target ?? "").replace(/^[a-z]+_id=/, "").replace(/, node_id=.*$/, "");
}
