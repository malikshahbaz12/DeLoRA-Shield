/**
 * SaveConflict: somebody changed the scenario between the reading and the saving of it, and the API
 * refused the save. It says what is different now and offers the two ways out; until one of them is
 * chosen, what was typed stays in the form.
 */
import { CircleAlert } from "lucide-react";

import type { Schemas } from "../../api/client";
import { Button } from "../../design/primitives/Button";
import { plural } from "../../lib/format";

type Settings = Pick<Schemas["Scenario"], "name" | "mode" | "rounds" | "seed">;

/** What is different now, in one sentence. */
export function whatChanged(read: Settings, now: Settings): string {
  const has = [
    ...(now.rounds !== read.rounds ? [plural(now.rounds, "round")] : []),
    ...(now.seed !== read.seed ? [`seed ${String(now.seed)}`] : []),
    ...(now.mode !== read.mode ? [`the ${now.mode} mode`] : []),
  ].join(", ");
  const name = now.name !== read.name ? `Its name is “${now.name}” now` : null;
  if (name === null) return has === "" ? "Its nodes were changed." : `It has ${has} now.`;
  return has === "" ? `${name}.` : `${name}, and it has ${has}.`;
}

export function SaveConflict({
  read,
  now,
  onLoad,
  onSave,
}: {
  read: Settings;
  now: Settings;
  onLoad: () => void;
  onSave: () => void;
}) {
  return (
    <div role="alert" className="mt-4 rounded-md border border-quarantine bg-quarantine-bg p-3">
      <p className="flex items-start gap-2 font-medium">
        <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-quarantine" />
        Somebody changed this scenario after you opened it
      </p>
      <p className="mt-1 text-sm break-words">
        {whatChanged(read, now)} Nothing of yours is saved yet.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" onClick={onLoad}>
          Load the newest
        </Button>
        <Button size="sm" onClick={onSave}>
          Save mine anyway
        </Button>
      </div>
    </div>
  );
}
