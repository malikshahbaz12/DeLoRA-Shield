/**
 * Import a scenario file (I-32). The file is sent as a dry run first, so the dialog shows what
 * it holds (a new scenario) or exactly what would change (re-import onto an open scenario):
 * settings before and after, nodes added, removed and changed field by field. Nothing changes
 * until "Apply". The API validates the file like every other edit; its errors are shown as is.
 */
import { FileUp } from "lucide-react";
import { useId, useState } from "react";

import type { Schemas } from "../../api/client";
import { useCapabilities, useImportScenario, useReimportScenario } from "../../api/queries";
import { Button, buttonClass } from "../../design/primitives/Button";
import { Dialog } from "../../design/primitives/Dialog";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { ErrorState } from "../shared/ErrorState";

type Diff = Schemas["ScenarioDiff"];
type Scenario = Schemas["Scenario"];

export function DiffView({ diff, fresh }: { diff: Diff; fresh: boolean }) {
  const none =
    diff.settings.length + diff.added.length + diff.removed.length + diff.changed.length === 0;
  if (none) {
    return (
      <p className="text-sm" data-testid="diff-none">
        The file matches this scenario: nothing would change.
      </p>
    );
  }
  return (
    <div className="space-y-3 text-sm" data-testid="diff">
      {diff.settings.length > 0 && (
        <section>
          <h3 className="font-medium">Settings</h3>
          <ul className="mt-1 space-y-0.5">
            {diff.settings.map((c) => (
              <li key={c.field}>
                <span className="text-ink-muted">{c.field}:</span>{" "}
                <span className="font-mono line-through decoration-ink-muted">
                  {String(c.before ?? "none")}
                </span>{" "}
                to <span className="font-mono">{String(c.after ?? "none")}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {diff.added.length > 0 && (
        <section>
          <h3 className="font-medium">
            {fresh ? "Nodes" : "Added"} ({formatCount(diff.added.length)})
          </h3>
          <p className="mt-1 font-mono text-xs break-words">{diff.added.join(", ")}</p>
        </section>
      )}
      {diff.removed.length > 0 && (
        <section>
          <h3 className="font-medium">Removed ({formatCount(diff.removed.length)})</h3>
          <p className="mt-1 font-mono text-xs break-words">{diff.removed.join(", ")}</p>
        </section>
      )}
      {diff.changed.length > 0 && (
        <section>
          <h3 className="font-medium">Changed ({formatCount(diff.changed.length)})</h3>
          <ul className="mt-1 space-y-0.5">
            {diff.changed.map((c) => (
              <li key={c.node_id}>
                <span className="font-mono">{c.node_id}</span>:{" "}
                <span className="font-mono text-xs text-ink-muted">{c.fields.join(", ")}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!fresh && (
        <p className="text-xs text-ink-muted">
          {formatCount(diff.unchanged)} other nodes are unchanged.
        </p>
      )}
    </div>
  );
}

export function ImportDialog({
  open,
  onOpenChange,
  scenarioId,
  onDone,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Re-import onto this scenario; omitted: create a new scenario. */
  scenarioId?: string;
  onDone: (scenario: Scenario) => void;
}) {
  const fresh = scenarioId === undefined;
  const create = useImportScenario();
  const reimport = useReimportScenario(scenarioId ?? "");
  const m = fresh ? create : reimport;
  const most = useCapabilities().data?.studio.limits.file_chars;
  const [text, setText] = useState<string | null>(null);
  /** The characters of a file that is too long to be sent. */
  const [tooLong, setTooLong] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [diff, setDiff] = useState<Diff | null>(null);
  const inputId = useId();
  const reset = () => {
    setText(null);
    setTooLong(null);
    setDiff(null);
    setName("");
    m.reset();
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) reset();
        onOpenChange(o);
      }}
      title={fresh ? "Import a scenario" : "Re-import this scenario"}
      description={
        fresh
          ? "A scenario file (.yaml) exported from the Studio. You see what it holds before anything is created."
          : "Replace this scenario's settings and nodes with a file's. You see every change before it is applied."
      }
      footer={
        <>
          <Button
            size="sm"
            onClick={() => {
              onOpenChange(false);
              reset();
            }}
          >
            Cancel
          </Button>
          <Button
            size="sm"
            variant="primary"
            disabled={text === null || diff === null}
            loading={m.isPending && diff !== null}
            onClick={() => {
              if (text === null) return;
              m.mutate(
                { yaml: text, dry_run: false },
                {
                  onSuccess: (res) => {
                    if (res.scenario) onDone(res.scenario);
                    onOpenChange(false);
                    reset();
                  },
                },
              );
            }}
          >
            {fresh ? "Create scenario" : "Apply changes"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <label
            htmlFor={inputId}
            className={cn(
              buttonClass("secondary", "sm"),
              "cursor-pointer focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent",
            )}
          >
            <FileUp aria-hidden className="size-4" />
            Choose file
            <input
              id={inputId}
              type="file"
              accept=".yaml,.yml,application/yaml,text/yaml"
              aria-label="Scenario file"
              className="sr-only"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                setName(file.name);
                setText(null);
                setTooLong(null);
                setDiff(null);
                m.reset();
                void file.text().then((t) => {
                  if (most !== undefined && t.length > most) {
                    setTooLong(t.length);
                    return;
                  }
                  setText(t);
                  m.mutate(
                    { yaml: t, dry_run: true },
                    {
                      onSuccess: (res) => {
                        setDiff(res.diff);
                      },
                    },
                  );
                });
              }}
            />
          </label>
          <span className="font-mono text-xs text-ink-muted">{name || "No file chosen"}</span>
        </div>
        {tooLong !== null && most !== undefined && (
          <p role="alert" className="text-sm text-block">
            This file has {formatCount(tooLong)} characters. A scenario file has at most{" "}
            {formatCount(most)}.
          </p>
        )}
        {m.error !== null && <ErrorState error={m.error} />}
        {diff !== null && <DiffView diff={diff} fresh={fresh} />}
      </div>
    </Dialog>
  );
}
