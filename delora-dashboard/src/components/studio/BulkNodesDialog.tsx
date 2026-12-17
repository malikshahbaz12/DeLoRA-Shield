/**
 * Add many nodes in one request (POST .../nodes/bulk): "Add honest nodes", or "Add Sybil ring":
 * `count` malicious nodes with one ring id, so they share the attack, trigger and target.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm, useWatch, type Resolver } from "react-hook-form";

import type { ApiError } from "../../api/client";
import type { NodeBulk } from "../../api/queries";
import { Button } from "../../design/primitives/Button";
import { Dialog } from "../../design/primitives/Dialog";
import { ErrorState } from "../shared/ErrorState";
import { AttackParamFields, ChoiceField, NumberControl, TextField } from "./fields";
import {
  attackParams,
  bulkDefaults,
  bulkFormSchema,
  bulkToRequest,
  defaultParams,
  maxNodes,
  studioAttacks,
  type BulkForm,
  type Role,
  type StudioOptions,
} from "./studioForm";

export interface BulkNodesDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  kind: Role;
  options: StudioOptions;
  existing: number;
  ringId: string;
  pending: boolean;
  error: ApiError | null;
  onSubmit: (body: NodeBulk) => void;
}

export function BulkNodesDialog(props: BulkNodesDialogProps) {
  const { open, onOpenChange, kind: role, options, existing } = props;
  const room = maxNodes(options.caps, options.mode) - existing;
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={role === "malicious" ? "Add Sybil ring" : "Add honest nodes"}
      description={
        role === "malicious"
          ? "Malicious nodes in one ring: they share the attack, trigger and target."
          : `Room for ${String(room)} more nodes in this ${options.mode} scenario.`
      }
    >
      {open && <BulkBody key={role} {...props} />}
    </Dialog>
  );
}

function BulkBody({
  kind: role,
  options,
  existing,
  ringId,
  pending,
  error,
  onSubmit,
}: BulkNodesDialogProps) {
  const { caps } = options;
  const schema = bulkFormSchema(options, role, existing);
  const { control, handleSubmit, setValue, formState } = useForm<BulkForm>({
    resolver: zodResolver(schema) as unknown as Resolver<BulkForm>,
    defaultValues: bulkDefaults(options, role, ringId),
    mode: "onChange",
  });
  const kind = useWatch({ control, name: "data_kind" });
  const attack = useWatch({ control, name: "attack" });
  const e = formState.errors;
  const paramErrors = e.attack_params as
    Record<string, { message?: string | undefined } | undefined> | undefined;
  const submit = handleSubmit((v) => {
    onSubmit(bulkToRequest(options, role, v));
  });
  return (
    <form
      noValidate
      aria-label={role === "malicious" ? "Add Sybil ring" : "Add honest nodes"}
      className="space-y-4"
      onSubmit={(ev) => {
        void submit(ev);
      }}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <NumberControl
          control={control}
          name="count"
          label={role === "malicious" ? "Ring members" : "Nodes"}
          min={role === "malicious" ? 2 : 1}
          step={1}
        />
        <Controller
          control={control}
          name="id_prefix"
          render={({ field, fieldState }) => (
            <TextField
              label="Id prefix"
              hint={`Named ${field.value || "prefix"}-01, ${field.value || "prefix"}-02, …`}
              value={field.value}
              onChange={field.onChange}
              error={fieldState.error?.message}
            />
          )}
        />
        {role === "malicious" && (
          <>
            <Controller
              control={control}
              name="ring_id"
              render={({ field, fieldState }) => (
                <TextField
                  label="Ring id"
                  value={field.value}
                  onChange={field.onChange}
                  error={fieldState.error?.message}
                />
              )}
            />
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
            <NumberControl
              control={control}
              name="start_round"
              label="Starts attacking at round"
              hint="0: from the first round it is in. Later: a sleeper ring."
              min={0}
              step={1}
            />
          </>
        )}
        <NumberControl
          control={control}
          name="join_round"
          label="Joins at round"
          hint="0: from the start. Later: a late-joining group."
          min={0}
          step={1}
        />
        <NumberControl
          control={control}
          name="sample_count"
          label="Local samples (each)"
          min={caps.studio.limits.sample_count.min}
          max={caps.studio.limits.sample_count.max}
          step={1}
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
            render={({ field }) => (
              <ChoiceField
                label="Skew (alpha)"
                value={String(field.value)}
                onChange={(v) => {
                  field.onChange(Number(v));
                }}
                options={caps.studio.limits.dirichlet_alpha.map((a) => ({
                  value: String(a),
                  label: String(a),
                }))}
              />
            )}
          />
        )}
      </div>
      {role === "malicious" && (
        <Controller
          control={control}
          name="attack_params"
          render={({ field }) => (
            <AttackParamFields
              specs={attackParams(caps, attack)}
              values={field.value}
              onChange={field.onChange}
              errors={paramErrors}
            />
          )}
        />
      )}
      {error !== null && <ErrorState error={error} />}
      <div className="flex justify-end">
        <Button type="submit" variant="primary" loading={pending} disabled={!formState.isValid}>
          {role === "malicious" ? "Add ring" : "Add nodes"}
        </Button>
      </div>
    </form>
  );
}
