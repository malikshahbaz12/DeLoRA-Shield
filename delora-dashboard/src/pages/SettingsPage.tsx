/**
 * Settings: API connection status, keyboard shortcuts (I-26: single-key shortcuts can be turned
 * off, WCAG 2.1.4) and the design reference (I-17, single theme since I-25).
 */
import { useState } from "react";

import { apiBaseUrl } from "../api/client";
import { useLiveEvents } from "../app/EventsProvider";
import { useChainStatus, useSystem } from "../api/queries";
import { PageHeader } from "../components/shell/PageHeader";
import { QueryState } from "../components/shared/QueryState";
import { DesignReference } from "../components/settings/DesignReference";
import { setSingleKeyShortcuts, singleKeyShortcutsEnabled } from "../app/shortcuts";
import { Panel } from "../design/primitives/Panel";
import { Switch } from "../design/primitives/Switch";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-border py-2 last:border-0">
      <dt className="text-ink-muted">{label}</dt>
      <dd className="text-right font-mono text-sm break-all">{children}</dd>
    </div>
  );
}

export default function SettingsPage() {
  const system = useSystem();
  const chain = useChainStatus();
  const { status } = useLiveEvents();
  const [singleKey, setSingleKey] = useState(singleKeyShortcutsEnabled);
  return (
    <>
      <PageHeader
        title="Settings"
        description="API connection, keyboard shortcuts and the design reference."
      />
      <Panel title="API connection">
        <QueryState query={system}>
          {(s) => (
            <dl className="text-base">
              <Field label="Base URL">{apiBaseUrl()}</Field>
              <Field label="API version">
                <span data-testid="api-version">{s.api_version}</span>
              </Field>
              <Field label="round_result schema">{s.round_result_schema}</Field>
              <Field label="Run mode">{s.run_mode}</Field>
              <Field label="Active policy">
                {s.active_policy
                  ? `${s.active_policy.file} ${s.active_policy.version} (${s.active_policy.decision_rule})`
                  : "none"}
              </Field>
              <Field label="Detection Lab">
                {s.lab_enabled ? "enabled" : "disabled (DELORA_LAB_ENABLED=1)"}
              </Field>
              <Field label="Chain">{chain.data?.mode ?? s.chain.status}</Field>
              <Field label="Live events">{status}</Field>
            </dl>
          )}
        </QueryState>
      </Panel>
      <Panel title="Keyboard" description="Press ? anywhere for the list of shortcuts.">
        <Switch
          label="Single-key shortcuts"
          description="g then a letter to change page, [ and ] for rounds, / for search, ? for help. Ctrl+K (⌘K) always opens the command palette."
          checked={singleKey}
          onCheckedChange={(on) => {
            setSingleKeyShortcuts(on);
            setSingleKey(on);
          }}
        />
      </Panel>
      <Panel
        title="Design reference"
        description="Every component in every state, with the selected round's data."
      >
        <DesignReference />
      </Panel>
    </>
  );
}
