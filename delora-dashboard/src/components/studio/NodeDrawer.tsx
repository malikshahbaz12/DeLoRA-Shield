/**
 * Add or edit one node (I-30). The form is built from capabilities (studioForm.ts): the role,
 * rounds it takes part in, its data, and for a malicious node a registry attack with that
 * attack's own parameters, a ring, a sleeper start round and identity rotation.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";

import type { ApiError } from "../../api/client";
import type { RosterNode } from "../../api/queries";
import { Button } from "../../design/primitives/Button";
import { Drawer } from "../../design/primitives/Drawer";
import { Switch } from "../../design/primitives/Switch";
import { ErrorState } from "../shared/ErrorState";
import { AttackParamFields, ChoiceField, NumberControl, TextField } from "./fields";
import { ROLE_LABEL, RoleRing } from "./RoleRing";
import {
  attackParams,
  defaultParams,
  formToNode,
  nodeDefaults,
  nodeFormSchema,
  nodeToForm,
  ringTemplate,
  studioAttacks,
  type NodeForm,
  type StudioOptions,
} from "./studioForm";

export interface NodeDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  options: StudioOptions;
  /** Nodes already in the scenario (ring templates, ids in use). */
  nodes: readonly RosterNode[];
  /** The node being edited, or null to add one. */
  editing: RosterNode | null;
  suggestedId: string;
  pending: boolean;
  error: ApiError | null;
  onSubmit: (node: RosterNode) => void;
  /** Edit mode: remove the node. */
  onDelete?: () => void;
}

export function NodeDrawer(props: NodeDrawerProps) {
  const { open, onOpenChange, editing } = props;
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={editing ? `Edit ${editing.node_id}` : "Add node"}
      description="Roles are stored in the Studio database only; the firewall never sees them."
    >
      {open && <NodeFormBody key={editing?.node_id ?? "new"} {...props} />}
    </Drawer>
  );
}

function NodeFormBody({
  options,
  nodes,
  editing,
  suggestedId,
  pending,
  error,
  onSubmit,
  onDelete,
}: NodeDrawerProps) {
  const { caps } = options;
  const stage2 = caps.stages.find((s) => s.id === "stage2");
  const { control, handleSubmit, setValue, getValues, formState } = useForm<NodeForm>({
    resolver: zodResolver(nodeFormSchema(options)),
    defaultValues: editing
      ? nodeToForm(options, editing)
      : nodeDefaults(options, "honest", suggestedId),
    mode: "onChange",
  });
  const role = useWatch({ control, name: "designated_role" });
  const kind = useWatch({ control, name: "data_kind" });
  const attack = useWatch({ control, name: "attack" });
  const ringId = useWatch({ control, name: "ring_id" });
  const specs = attackParams(caps, attack);
  const rings = [...new Set(nodes.map((n) => n.profile?.ring_id).filter((r): r is string => !!r))];

  // Joining an existing ring copies the ring's attack and parameters (members must share them).
  useEffect(() => {
    const t = ringId === "" ? null : ringTemplate(nodes, ringId);
    if (t === null) return;
    setValue("attack", t.attack, { shouldValidate: true });
    setValue(
      "attack_params",
      { ...defaultParams(attackParams(caps, t.attack)), ...t.attack_params },
      { shouldValidate: true },
    );
  }, [ringId, nodes, caps, setValue]);

  const e = formState.errors;
  const paramErrors = e.attack_params as
    Record<string, { message?: string | undefined } | undefined> | undefined;
  const submit = handleSubmit((v) => {
    onSubmit(formToNode(options, v));
  });
  return (
    <form
      noValidate
      aria-label={editing ? `Edit node ${editing.node_id}` : "Add node"}
      className="space-y-4"
      onSubmit={(ev) => {
        void submit(ev);
      }}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Controller
          control={control}
          name="node_id"
          render={({ field, fieldState }) =>
            editing ? (
              <div className="flex flex-col gap-1 text-sm">
                <span className="text-ink-muted">Node id</span>
                <span className="font-mono">{editing.node_id}</span>
              </div>
            ) : (
              <TextField
                label="Node id"
                value={field.value}
                onChange={field.onChange}
                error={fieldState.error?.message}
              />
            )
          }
        />
        <Controller
          control={control}
          name="designated_role"
          render={({ field }) => (
            <ChoiceField
              label="Designated role"
              hint="The role you assign; only the Studio knows it."
              value={field.value}
              onChange={(v) => {
                field.onChange(v);
              }}
              options={(["honest", "malicious"] as const).map((r) => ({
                value: r,
                label: (
                  <span className="inline-flex items-center gap-2">
                    <RoleRing kind={r} />
                    {ROLE_LABEL[r]}
                  </span>
                ),
              }))}
            />
          )}
        />
        <NumberControl
          control={control}
          name="join_round"
          label="Joins at round"
          min={0}
          max={caps.studio.limits.rounds}
          step={1}
        />
        <NumberControl
          control={control}
          name="leave_round"
          label="Leaves at round"
          hint="Empty: stays to the end."
          min={1}
          max={caps.studio.limits.rounds}
          step={1}
          allowEmpty
        />
        <NumberControl
          control={control}
          name="sample_count"
          label="Local samples"
          min={caps.studio.limits.sample_count.min}
          max={caps.studio.limits.sample_count.max}
          step={1}
          hint={`${String(caps.studio.limits.sample_count.min)} to ${String(caps.studio.limits.sample_count.max)}`}
        />
        <Controller
          control={control}
          name="data_kind"
          render={({ field }) => (
            <ChoiceField
              label="Data"
              value={field.value}
              onChange={field.onChange}
              options={[
                { value: "iid", label: "IID (balanced classes)" },
                { value: "dirichlet", label: "Label skew (Dirichlet)" },
              ]}
            />
          )}
        />
        {kind === "dirichlet" && (
          <Controller
            control={control}
            name="alpha"
            render={({ field, fieldState }) => (
              <ChoiceField
                label="Skew (alpha)"
                hint="Lower means more skewed."
                value={String(field.value)}
                onChange={(v) => {
                  field.onChange(Number(v));
                }}
                options={caps.studio.limits.dirichlet_alpha.map((a) => ({
                  value: String(a),
                  label: String(a),
                }))}
                error={fieldState.error?.message}
              />
            )}
          />
        )}
      </div>

      {role === "malicious" && (
        <div className="space-y-3 border-t border-border pt-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Controller
              control={control}
              name="attack"
              render={({ field, fieldState }) => (
                <ChoiceField
                  label="Attack"
                  value={field.value}
                  onChange={(v) => {
                    field.onChange(v);
                    setValue("attack_params", defaultParams(attackParams(caps, v)), {
                      shouldValidate: true,
                    });
                  }}
                  options={studioAttacks(caps).map((a) => ({ value: a.id, label: a.label }))}
                  error={fieldState.error?.message}
                />
              )}
            />
            <Controller
              control={control}
              name="ring_id"
              render={({ field, fieldState }) => (
                <TextField
                  label="Ring"
                  hint="Empty: acts alone. Members of a ring share attack and trigger."
                  list="studio-rings"
                  value={field.value}
                  onChange={field.onChange}
                  error={fieldState.error?.message}
                />
              )}
            />
            <datalist id="studio-rings">
              {rings.map((r) => (
                <option key={r} value={r} />
              ))}
            </datalist>
            <NumberControl
              control={control}
              name="start_round"
              label="Starts attacking at round"
              hint="A sleeper behaves honestly before this round."
              min={0}
              max={options.rounds - 1}
              step={1}
            />
          </div>
          <Controller
            control={control}
            name="attack_params"
            render={({ field }) => (
              <AttackParamFields
                specs={specs}
                values={field.value}
                onChange={(next) => {
                  field.onChange(next);
                }}
                errors={paramErrors}
              />
            )}
          />
          <Controller
            control={control}
            name="identity_rotation"
            render={({ field, fieldState }) => (
              <div className="space-y-1">
                <Switch
                  label="Identity rotation"
                  description={
                    stage2?.available === true
                      ? "Submits under a new id in every round it attacks."
                      : `Matters only with Stage 2 (temporal memory)${stage2?.milestone ? `, which arrives in ${stage2.milestone}` : ""}.`
                  }
                  checked={field.value}
                  disabled={stage2?.available !== true && !getValues("identity_rotation")}
                  onCheckedChange={field.onChange}
                />
                {fieldState.error && (
                  <p className="text-xs text-block" role="alert">
                    {fieldState.error.message}
                  </p>
                )}
              </div>
            )}
          />
        </div>
      )}
      {error !== null && <ErrorState error={error} />}
      <div className="flex flex-wrap justify-between gap-2">
        <Button type="submit" variant="primary" loading={pending} disabled={!formState.isValid}>
          {editing ? "Save node" : "Add node"}
        </Button>
        {editing && onDelete && (
          <Button type="button" variant="danger" onClick={onDelete}>
            Remove node
          </Button>
        )}
      </div>
    </form>
  );
}
