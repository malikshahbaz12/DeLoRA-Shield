/** Asks before a scenario is deleted: what goes, what stays. The focus is on Cancel. */
import { useRef } from "react";

import type { ApiError, Schemas } from "../../api/client";
import { Button } from "../../design/primitives/Button";
import { Dialog } from "../../design/primitives/Dialog";
import { plural } from "../../lib/format";
import { ErrorState } from "../shared/ErrorState";

export function DeleteScenarioDialog({
  scenario,
  open,
  onOpenChange,
  pending,
  error,
  onDelete,
}: {
  scenario: Schemas["Scenario"];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  pending: boolean;
  error: ApiError | null;
  onDelete: () => void;
}) {
  const cancel = useRef<HTMLButtonElement>(null);
  const close = () => {
    onOpenChange(false);
  };
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Delete “${scenario.name}”?`}
      description="This cannot be undone."
      initialFocus={cancel}
      footer={
        <>
          <Button ref={cancel} onClick={close}>
            Cancel
          </Button>
          <Button variant="danger" loading={pending} onClick={onDelete}>
            Delete scenario
          </Button>
        </>
      }
    >
      <div className="space-y-2">
        <p>
          {scenario.n_nodes === 0
            ? "The scenario is deleted for everybody."
            : `The scenario and its ${plural(scenario.n_nodes, "node")} are deleted for everybody.`}
        </p>
        <p>Sessions and comparisons that ran from it stay: each has its own copy of the nodes.</p>
        {error !== null && <ErrorState error={error} />}
      </div>
    </Dialog>
  );
}
