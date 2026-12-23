/** The dialogs of the Live nodes page: a new run, a new node with its key, and stopping a run. */
import { useState, type FormEvent } from "react";

import { apiBaseUrl, type ApiError } from "../../api/client";
import {
  useAddLiveNode,
  useCreateLiveRun,
  useStopLiveRun,
  type LiveNodeKey,
  type LiveRun,
} from "../../api/live";
import { Button } from "../../design/primitives/Button";
import { Dialog } from "../../design/primitives/Dialog";
import { SegmentedControl } from "../../design/primitives/SegmentedControl";
import { Select } from "../../design/primitives/Select";
import { Switch } from "../../design/primitives/Switch";
import { LabeledInput } from "../account/LabeledInput";
import { CopyCommand } from "../shared/CopyCommand";
import { commands, MODEL_NAME } from "./liveText";

const MODELS = (["distilbert", "tinyllama"] as const).map((m) => ({
  value: m,
  label: MODEL_NAME[m],
}));
const NODE_NAME = "[A-Za-z0-9][A-Za-z0-9_\\-]*";
const MAX_ROUNDS = 100;
const MAX_NODES = 200;
const DEFAULT_ROUNDS = 5;

function Problem({ error }: { error: ApiError | null }) {
  if (error === null) return null;
  return (
    <p role="alert" className="text-sm text-block">
      {error.detail}
    </p>
  );
}

export function NewLiveRun({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (id: string) => void;
}) {
  const create = useCreateLiveRun();
  const [name, setName] = useState("");
  const [model, setModel] = useState<LiveRun["model"]>("distilbert");
  const [rounds, setRounds] = useState(String(DEFAULT_ROUNDS));
  const [minNodes, setMinNodes] = useState("");
  const [auto, setAuto] = useState(true);
  const close = (o: boolean) => {
    if (!o) create.reset();
    onOpenChange(o);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate(
      {
        name: name.trim(),
        model,
        rounds: Number(rounds),
        min_nodes: minNodes === "" ? null : Number(minNodes),
        close_when_all_sent: auto,
      },
      {
        onSuccess: (run) => {
          setName("");
          close(false);
          onCreated(run.id);
        },
      },
    );
  };
  return (
    <Dialog open={open} onOpenChange={close} title="New live run">
      <form className="space-y-4" onSubmit={submit} aria-label="New live run">
        <LabeledInput
          label="Name"
          required
          maxLength={120}
          autoComplete="off"
          value={name}
          onChange={(e) => {
            setName(e.target.value);
          }}
        />
        <Select
          label="Model"
          stacked
          showLabel
          value={model}
          onValueChange={(v) => {
            setModel(v as LiveRun["model"]);
          }}
          options={MODELS}
        />
        {model === "tinyllama" && (
          <p className="text-sm text-ink-muted">
            TinyLlama needs an NVIDIA graphics card in this server and in every node.
          </p>
        )}
        <div className="grid grid-cols-2 gap-4">
          <LabeledInput
            label="Rounds"
            type="number"
            required
            min={1}
            max={MAX_ROUNDS}
            value={rounds}
            onChange={(e) => {
              setRounds(e.target.value);
            }}
          />
          <LabeledInput
            label="Updates needed to judge"
            type="number"
            min={1}
            max={MAX_NODES}
            hint="Empty: as many as the policy needs to compare the nodes."
            value={minNodes}
            onChange={(e) => {
              setMinNodes(e.target.value);
            }}
          />
        </div>
        <Switch
          label="Judge a round as soon as every node has sent its update"
          checked={auto}
          onCheckedChange={setAuto}
        />
        <Problem error={create.error} />
        <div className="flex justify-end gap-2">
          <Button
            type="button"
            onClick={() => {
              close(false);
            }}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={create.isPending || name.trim() === "" || rounds === ""}
          >
            Create run
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Adds nodes one after the other; each one's key is on screen until the next one or until closed. */
export function AddLiveNode({
  runId,
  open,
  onOpenChange,
}: {
  runId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const add = useAddLiveNode(runId);
  const [name, setName] = useState("");
  const [added, setAdded] = useState<LiveNodeKey | null>(null);
  const close = (o: boolean) => {
    if (!o) {
      setAdded(null);
      setName("");
      add.reset();
    }
    onOpenChange(o);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate(name.trim(), {
      onSuccess: (key) => {
        setAdded(key);
        setName("");
      },
    });
  };
  return (
    <Dialog
      open={open}
      onOpenChange={close}
      title={added === null ? "Add a node" : `Node ${added.id} was added`}
    >
      {added === null ? (
        <form className="space-y-4" onSubmit={submit} aria-label="Add a node">
          <LabeledInput
            label="Name"
            required
            autoComplete="off"
            pattern={NODE_NAME}
            maxLength={48}
            hint="Letters, digits, _ and -. Every page shows the node under this name."
            value={name}
            onChange={(e) => {
              setName(e.target.value);
            }}
          />
          <Problem error={add.error} />
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              onClick={() => {
                close(false);
              }}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={add.isPending || name.trim() === ""}>
              Add node
            </Button>
          </div>
        </form>
      ) : (
        <NodeStart
          added={added}
          onNext={() => {
            setAdded(null);
          }}
          onDone={() => {
            close(false);
          }}
        />
      )}
    </Dialog>
  );
}

function NodeStart({
  added,
  onNext,
  onDone,
}: {
  added: LiveNodeKey;
  onNext: () => void;
  onDone: () => void;
}) {
  const [os, setOs] = useState<"unix" | "windows">("unix");
  const server = apiBaseUrl() === "" ? window.location.origin : apiBaseUrl();
  const [setKey, start] = commands(os, server, added.key);
  return (
    <div className="space-y-4 text-sm">
      <p>
        This key is shown once. Whoever has it can send updates as {added.id}, so give it only to
        the person who runs that computer.
      </p>
      <SegmentedControl
        label="Computer"
        value={os}
        onChange={setOs}
        segments={[
          { value: "unix", label: "Linux or macOS" },
          { value: "windows", label: "Windows" },
        ]}
      />
      <ol className="list-decimal space-y-3 pl-5">
        <li>
          <span className="mb-1 block">Set the key in a terminal on the node's computer.</span>
          <CopyCommand command={setKey} />
        </li>
        <li>
          <span className="mb-1 block">
            Start the node in the project folder, with its own file. The file needs the columns text
            and label.
          </span>
          <CopyCommand command={start} />
        </li>
      </ol>
      <div className="flex justify-end gap-2">
        <Button type="button" onClick={onNext}>
          Add another node
        </Button>
        <Button type="button" variant="primary" onClick={onDone}>
          I have copied the key
        </Button>
      </div>
    </div>
  );
}

export function StopLiveRun({
  run,
  open,
  onOpenChange,
}: {
  run: LiveRun;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const stop = useStopLiveRun(run.id);
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) stop.reset();
        onOpenChange(o);
      }}
      title={`Stop ${run.name}?`}
    >
      <div className="space-y-4 text-sm">
        <p>
          The nodes are told that the run has ended.{" "}
          {run.status === "open" &&
            "The open round is dropped with the updates that have arrived. "}
          Judged rounds stay. A stopped run cannot be started again.
        </p>
        <Problem error={stop.error} />
        <div className="flex justify-end gap-2">
          <Button
            type="button"
            onClick={() => {
              onOpenChange(false);
            }}
          >
            Keep it running
          </Button>
          <Button
            type="button"
            variant="danger"
            disabled={stop.isPending}
            onClick={() => {
              stop.mutate(undefined, {
                onSuccess: () => {
                  onOpenChange(false);
                },
              });
            }}
          >
            Stop run
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
