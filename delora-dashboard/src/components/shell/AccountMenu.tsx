/**
 * The top bar's account control (I-33). Local mode: a "Local mode" badge (no sign-in; the API
 * listens on this machine only). Server mode: the signed-in user and role, with Change password
 * and Sign out.
 */
import { CircleUser, Laptop } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ROLE_LABEL, useChangePassword, useLogout, useMe } from "../../api/account";
import { Button } from "../../design/primitives/Button";
import { Dialog } from "../../design/primitives/Dialog";
import { Popover } from "../../design/primitives/Popover";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { LabeledInput } from "../account/LabeledInput";
import { SecondFactorDialog } from "../account/SecondFactorDialog";
import { barField } from "./barField";

export function AccountMenu() {
  const me = useMe();
  const logout = useLogout();
  const [open, setOpen] = useState(false);
  const [changing, setChanging] = useState(false);
  const [factor, setFactor] = useState(false);
  const data = me.data;
  if (data === undefined) return null;
  if (data.auth === "none") {
    return (
      <span
        className={barField}
        data-testid="local-mode"
        title="No sign-in: the console and the API run on this machine and listen on 127.0.0.1 only. Use DELORA_MODE=server to share it."
      >
        <Laptop aria-hidden className="size-4 text-ink-muted" />
        <span className="sr-only @min-[1320px]:not-sr-only">Local mode</span>
      </span>
    );
  }
  if (data.user === null) return null;
  const user = data.user;
  return (
    <>
      <Popover
        label="Account"
        align="end"
        open={open}
        onOpenChange={setOpen}
        trigger={
          <button type="button" className={cn(barField, "rounded-sm hover:bg-surface-sunken")}>
            <CircleUser aria-hidden className="size-4 text-ink-muted" />
            <span className="max-w-32 truncate max-sm:sr-only">{user.username}</span>
            <span className="sr-only text-ink-muted @min-[1320px]:not-sr-only">
              {ROLE_LABEL[user.role]}
            </span>
          </button>
        }
      >
        <div className="w-56 space-y-2 text-sm">
          <p>
            Signed in as <span className="font-medium">{user.username}</span> (
            {ROLE_LABEL[user.role]})
          </p>
          <Button
            variant="secondary"
            size="sm"
            className="w-full justify-center"
            onClick={() => {
              setOpen(false);
              setChanging(true);
            }}
          >
            Change password
          </Button>
          <Button
            variant="secondary"
            size="sm"
            className="w-full justify-center"
            onClick={() => {
              setOpen(false);
              setFactor(true);
            }}
          >
            {data.second_factor ? "Remove second factor" : "Set up second factor"}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            className="w-full justify-center"
            disabled={logout.isPending}
            onClick={() => {
              logout.mutate();
            }}
          >
            Sign out
          </Button>
        </div>
      </Popover>
      <ChangePasswordDialog
        open={changing}
        onOpenChange={setChanging}
        minLength={data.password_policy.min_length}
        breached={data.password_policy.breached_list_size}
      />
      <SecondFactorDialog open={factor} on={data.second_factor} onOpenChange={setFactor} />
    </>
  );
}

function ChangePasswordDialog({
  open,
  onOpenChange,
  minLength,
  breached,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  minLength: number;
  breached: number;
}) {
  const change = useChangePassword();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const mismatch = repeat !== "" && repeat !== next;
  const close = (o: boolean) => {
    if (!o) {
      setCurrent("");
      setNext("");
      setRepeat("");
      change.reset();
    }
    onOpenChange(o);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    change.mutate({ current_password: current, new_password: next });
  };
  return (
    <Dialog
      open={open}
      onOpenChange={close}
      title="Change password"
      description="Your other browsers are signed out; this one stays signed in."
    >
      {change.isSuccess ? (
        <div className="space-y-3 text-sm">
          <p role="status">Password changed.</p>
          <Button
            variant="primary"
            onClick={() => {
              close(false);
            }}
          >
            Close
          </Button>
        </div>
      ) : (
        <form className="space-y-3" onSubmit={submit} aria-label="Change password">
          <LabeledInput
            label="Current password"
            type="password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(e) => {
              setCurrent(e.target.value);
            }}
          />
          <LabeledInput
            label="New password"
            type="password"
            autoComplete="new-password"
            required
            minLength={minLength}
            hint={`At least ${formatCount(minLength)} characters, and not one of the ${formatCount(breached)} passwords known from data breaches. Any characters; a few unrelated words work well.`}
            value={next}
            onChange={(e) => {
              setNext(e.target.value);
            }}
          />
          <LabeledInput
            label="Repeat new password"
            type="password"
            autoComplete="new-password"
            required
            error={mismatch ? "The passwords differ." : undefined}
            value={repeat}
            onChange={(e) => {
              setRepeat(e.target.value);
            }}
          />
          {change.error !== null && (
            <p role="alert" className="text-sm text-block">
              {change.error.detail}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                close(false);
              }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={change.isPending || mismatch || next.length < minLength || current === ""}
            >
              Change password
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
