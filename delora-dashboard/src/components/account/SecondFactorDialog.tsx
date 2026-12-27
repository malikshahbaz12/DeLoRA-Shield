/**
 * The second factor of one's own account (ADR-027): get a secret, type it into an authenticator
 * app, enter the first code, and keep the recovery codes, which are shown this once. With one set
 * up the same dialog removes it.
 */
import { useState, type FormEvent } from "react";

import {
  useAccountChanged,
  useConfirmSecondFactor,
  useRemoveSecondFactor,
  useStartSecondFactor,
} from "../../api/account";
import { Button } from "../../design/primitives/Button";
import { Dialog } from "../../design/primitives/Dialog";
import { downloadText } from "../../lib/csv";
import { CopyCommand } from "../shared/CopyCommand";
import { LabeledInput } from "./LabeledInput";

const inFours = (secret: string) => secret.match(/.{1,4}/g)?.join(" ") ?? secret;

function Problem({ text }: { text: string | undefined }) {
  if (text === undefined) return null;
  return (
    <p role="alert" className="text-sm text-block">
      {text}
    </p>
  );
}

function CodeInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <LabeledInput
      label="Code"
      autoComplete="one-time-code"
      required
      maxLength={32}
      value={value}
      onChange={(e) => {
        onChange(e.target.value);
      }}
    />
  );
}

function PasswordInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <LabeledInput
      label="Current password"
      type="password"
      autoComplete="current-password"
      required
      value={value}
      onChange={(e) => {
        onChange(e.target.value);
      }}
    />
  );
}

export function SecondFactorDialog({
  open,
  on,
  onOpenChange,
}: {
  open: boolean;
  /** One is set up already. */
  on: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const start = useStartSecondFactor();
  const confirm = useConfirmSecondFactor();
  const remove = useRemoveSecondFactor();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const codes = confirm.data?.recovery_codes;
  const accountChanged = useAccountChanged();

  const change = (o: boolean) => {
    if (!o) {
      if (codes !== undefined) accountChanged();
      setPassword("");
      setCode("");
      start.reset();
      confirm.reset();
      remove.reset();
    }
    onOpenChange(o);
  };
  const submit = (act: () => void) => (e: FormEvent) => {
    e.preventDefault();
    act();
  };

  let content;
  if (codes !== undefined) {
    content = (
      <div className="space-y-3 text-sm">
        <p role="status">The second factor is on. Your other browsers were signed out.</p>
        <p>
          Keep these recovery codes away from your phone. Each lets you sign in once without the
          app. They are not shown again.
        </p>
        <ul className="grid grid-cols-2 gap-x-6 gap-y-1 font-mono" aria-label="Recovery codes">
          {codes.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            onClick={() => {
              downloadText("delora-recovery-codes.txt", codes.join("\n") + "\n", "text/plain");
            }}
          >
            Download
          </Button>
          <Button
            variant="primary"
            onClick={() => {
              change(false);
            }}
          >
            I have kept them
          </Button>
        </div>
      </div>
    );
  } else if (remove.isSuccess) {
    content = <p role="status">The second factor is off. The password alone signs you in.</p>;
  } else if (on) {
    content = (
      <form
        className="space-y-3"
        aria-label="Remove second factor"
        onSubmit={submit(() => {
          remove.mutate({ current_password: password, code });
        })}
      >
        <PasswordInput value={password} onChange={setPassword} />
        <CodeInput value={code} onChange={setCode} />
        <Problem text={remove.error?.detail} />
        <div className="flex justify-end">
          <Button
            type="submit"
            variant="danger"
            disabled={remove.isPending || password === "" || code === ""}
          >
            Remove second factor
          </Button>
        </div>
      </form>
    );
  } else if (start.data === undefined) {
    content = (
      <form
        className="space-y-3"
        aria-label="Set up second factor"
        onSubmit={submit(() => {
          start.mutate({ current_password: password });
        })}
      >
        <PasswordInput value={password} onChange={setPassword} />
        <Problem text={start.error?.detail} />
        <div className="flex justify-end">
          <Button type="submit" variant="primary" disabled={start.isPending || password === ""}>
            Continue
          </Button>
        </div>
      </form>
    );
  } else {
    content = (
      <form
        className="space-y-3 text-sm"
        aria-label="Confirm second factor"
        onSubmit={submit(() => {
          confirm.mutate({ code });
        })}
      >
        <p>
          In your authenticator app, add an account by hand with this key (time based). On the phone
          itself you can{" "}
          <a className="underline" href={start.data.uri}>
            open the app
          </a>
          .
        </p>
        <CopyCommand command={inFours(start.data.secret)} />
        <CodeInput value={code} onChange={setCode} />
        <Problem text={confirm.error?.detail} />
        <div className="flex justify-end">
          <Button type="submit" variant="primary" disabled={confirm.isPending || code === ""}>
            Turn on
          </Button>
        </div>
      </form>
    );
  }
  return (
    <Dialog
      open={open}
      onOpenChange={change}
      title="Second factor"
      description="At sign-in the console also asks for a code from an app on your phone."
    >
      {content}
    </Dialog>
  );
}
