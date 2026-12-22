/**
 * Settings: API connection status, keyboard shortcuts (I-26: single-key shortcuts can be turned
 * off, WCAG 2.1.4) and the design reference (I-17, single theme since I-25).
 */
import { useState } from "react";

import { apiBaseUrl } from "../api/client";
import { useLiveEvents } from "../app/EventsProvider";
import { prov } from "../app/provenance";
import { useChainStatus, useSystem } from "../api/queries";
import { PageHeader } from "../components/shell/PageHeader";
import { Fact, Facts } from "../components/shared/Facts";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { DesignReference } from "../components/settings/DesignReference";
import { setSingleKeyShortcuts, singleKeyShortcutsEnabled } from "../app/shortcuts";
import { Panel } from "../design/primitives/Panel";
import { Switch } from "../design/primitives/Switch";

export default function SettingsPage() {
  const system = useSystem();
  const chain = useChainStatus();
  const { status, paused } = useLiveEvents();
  const [singleKey, setSingleKey] = useState(singleKeyShortcutsEnabled);
  return (
    <>
      <PageHeader
        title="Settings"
        description="API connection, keyboard shortcuts and the design reference."
      />
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-2">
        <Panel title="API connection" description="What this console is connected to right now.">
          <QueryState query={system}>
            {(s) => (
              <>
                <Facts>
                  <Fact name="Base URL" mono>
                    {apiBaseUrl()}
                  </Fact>
                  <Fact name="API version" mono>
                    <span data-testid="api-version">{s.api_version}</span>
                  </Fact>
                  <Fact name="round_result schema" mono>
                    {s.round_result_schema}
                  </Fact>
                  <Fact name="Run mode" mono>
                    {s.run_mode}
                  </Fact>
                  <Fact name="Active policy" mono>
                    {s.active_policy
                      ? `${s.active_policy.file} ${s.active_policy.version} (${s.active_policy.decision_rule})`
                      : "none"}
                  </Fact>
                  <Fact name="Detection Lab" mono>
                    {s.lab_enabled ? "enabled" : "disabled (DELORA_LAB_ENABLED=1)"}
                  </Fact>
                  <Fact name="Chain" mono>
                    {chain.data?.mode ?? s.chain.status}
                  </Fact>
                  <Fact name="Live events" mono>
                    {paused ? "paused" : status}
                  </Fact>
                </Facts>
                <SourceLine source={{ endpoint: prov.system().endpoint }} className="mt-3" />
              </>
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
      </div>
      <DesignReference />
    </>
  );
}
