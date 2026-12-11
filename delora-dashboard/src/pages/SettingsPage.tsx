/** Settings: theme, API connection status, and the design reference (I-17). */
import { apiBaseUrl } from "../api/client";
import { useLiveEvents } from "../app/EventsProvider";
import { useChainStatus, useSystem } from "../api/queries";
import { PageHeader } from "../components/shell/PageHeader";
import { QueryState } from "../components/shared/QueryState";
import { DesignReference } from "../components/settings/DesignReference";
import { Panel } from "../design/primitives/Panel";
import { Switch } from "../design/primitives/Switch";
import { useTheme } from "../design/theme";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-border py-2 last:border-0">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right font-mono text-sm break-all">{children}</dd>
    </div>
  );
}

export default function SettingsPage() {
  const [theme, toggle] = useTheme();
  const system = useSystem();
  const chain = useChainStatus();
  const { status } = useLiveEvents();
  return (
    <>
      <PageHeader title="Settings" description="Theme, API connection and the design reference." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Appearance">
          <Switch
            label="Dark theme"
            description="Saved in this browser."
            checked={theme === "dark"}
            onCheckedChange={toggle}
          />
        </Panel>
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
      </div>
      <Panel
        title="Design reference"
        description="Every component in every state, light and dark, with the selected round's data."
      >
        <DesignReference />
      </Panel>
    </>
  );
}
