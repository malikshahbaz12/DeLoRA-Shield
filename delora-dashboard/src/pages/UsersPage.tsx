/**
 * Users (I-33, Admin, server mode): every account with its role and status. An Admin creates
 * accounts, changes roles, disables accounts, resets passwords and lifts lockouts. A role,
 * password or status change signs that user out. The first Admin is created on the server with
 * `delora-admin create-user`.
 */
import { createColumnHelper } from "@tanstack/react-table";
import { CircleCheck, CircleSlash, Lock } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";

import {
  ROLE_LABEL,
  ROLE_ORDER,
  useCreateUser,
  useMe,
  usePatchUser,
  useUsers,
  type RoleName,
  type UserOut,
} from "../api/account";
import { LabeledInput } from "../components/account/LabeledInput";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { StatStrip, StatTile } from "../components/shared/StatTile";
import { PageHeader } from "../components/shell/PageHeader";
import { Button } from "../design/primitives/Button";
import { DataTable } from "../design/primitives/DataTable";
import { Dialog } from "../design/primitives/Dialog";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { TableSkeleton } from "../design/primitives/Skeleton";
import { cn } from "../lib/cn";
import { formatCount, formatTime } from "../lib/format";

export const USERS_API = "/api/v1/admin/users";

const ROLE_OPTIONS = ROLE_ORDER.map((r) => ({ value: r, label: ROLE_LABEL[r] }));

/** What a role may do; each one can do everything the role before it can. */
const ROLE_HELP: Record<RoleName, string> = {
  viewer: "Reads everything",
  analyst: "Adds exports and saved views",
  operator: "Adds quick runs and the Studio",
  admin: "Adds users, user activity and policies",
};

function Time({ iso }: { iso: string }) {
  const t = formatTime(iso);
  return <span title={t.utc}>{t.local}</span>;
}

function status(u: UserOut): string {
  if (u.disabled) return "Disabled";
  if (u.locked_until !== null) return `Locked until ${formatTime(u.locked_until).local}`;
  return "Active";
}

const col = createColumnHelper<UserOut>();
const userColumns = (own: string | undefined) => [
  col.accessor("username", {
    header: "User",
    meta: { mono: true },
    cell: (c) => (
      <>
        <span>{c.getValue()}</span>
        {c.row.original.id === own && <span className="ml-2 font-sans text-ink-muted">you</span>}
      </>
    ),
  }),
  col.accessor("role", { header: "Role", cell: (c) => ROLE_LABEL[c.getValue()] }),
  col.accessor(status, {
    id: "status",
    header: "Status",
    cell: (c) => {
      const u = c.row.original;
      const locked = !u.disabled && u.locked_until !== null;
      const Icon = u.disabled ? CircleSlash : locked ? Lock : CircleCheck;
      return (
        <span
          className={cn(
            "inline-flex items-center gap-1.5",
            u.disabled && "text-ink-muted",
            locked && "font-medium text-quarantine",
          )}
        >
          <Icon aria-hidden className={cn("size-4", !u.disabled && !locked && "text-allow")} />
          {c.getValue()}
        </span>
      );
    },
  }),
  col.accessor("last_login_utc", {
    header: "Last sign-in",
    cell: (c) => {
      const v = c.getValue();
      return v ? <Time iso={v} /> : <span className="text-ink-muted">Never</span>;
    },
  }),
  col.accessor("created_utc", {
    header: "Created",
    cell: (c) => {
      const v = c.getValue();
      return v ? <Time iso={v} /> : <span className="text-ink-muted">—</span>;
    },
  }),
];

export default function UsersPage() {
  const users = useUsers();
  const me = useMe();
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const policy = me.data?.password_policy;
  const minLength = policy?.min_length ?? 0;
  const current = users.data?.users.find((u) => u.id === selected) ?? null;
  const own = me.data?.user?.id ?? undefined;
  const columns = useMemo(() => userColumns(own), [own]);

  return (
    <>
      <PageHeader
        title="Users"
        description="Accounts and their roles. Changing a role, a password or the status signs that user out."
        actions={
          <Button
            variant="primary"
            onClick={() => {
              setCreating(true);
            }}
          >
            New user
          </Button>
        }
      />
      <StatStrip label="Roles">
        {ROLE_ORDER.map((r) => (
          <StatTile
            key={r}
            label={ROLE_LABEL[r]}
            value={formatCount(users.data?.users.filter((u) => u.role === r).length)}
            loading={users.isPending}
            source={{ endpoint: `GET ${USERS_API}` }}
            footnote={ROLE_HELP[r]}
          />
        ))}
      </StatStrip>
      <Panel
        title="Accounts"
        description="Select an account to change its role, password or status."
        bodyClassName="p-0"
      >
        <QueryState
          query={users}
          loadingView={
            <div className="p-4 pt-2">
              <TableSkeleton />
            </div>
          }
        >
          {(d) => (
            <>
              <DataTable
                label="Users"
                data={d.users}
                columns={columns}
                getRowId={(u) => u.id}
                selectedId={selected}
                onRowActivate={(u) => {
                  setSelected(u.id);
                }}
              />
              <SourceLine
                source={{ endpoint: `GET ${USERS_API}` }}
                className="border-t border-border px-4 py-3"
              />
            </>
          )}
        </QueryState>
      </Panel>
      {current !== null && (
        <EditUser
          key={current.id}
          user={current}
          self={current.id === own}
          minLength={minLength}
          onClose={() => {
            setSelected(null);
          }}
        />
      )}
      <CreateUser open={creating} onOpenChange={setCreating} minLength={minLength} />
    </>
  );
}

function passwordHint(minLength: number): string {
  return `At least ${formatCount(minLength)} characters and not a password known from data breaches; no other rules.`;
}

function CreateUser({
  open,
  onOpenChange,
  minLength,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  minLength: number;
}) {
  const create = useCreateUser();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<RoleName>("viewer");
  const close = (o: boolean) => {
    if (!o) {
      setUsername("");
      setPassword("");
      setRole("viewer");
      create.reset();
    }
    onOpenChange(o);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate(
      { username: username.trim(), password, role },
      {
        onSuccess: () => {
          close(false);
        },
      },
    );
  };
  return (
    <Dialog open={open} onOpenChange={close} title="New user">
      <form className="space-y-3" onSubmit={submit} aria-label="New user">
        <LabeledInput
          label="Username"
          autoComplete="off"
          required
          pattern="[A-Za-z0-9._@\-]+"
          maxLength={64}
          hint="Letters, digits and . _ @ -"
          value={username}
          onChange={(e) => {
            setUsername(e.target.value);
          }}
        />
        <LabeledInput
          label="Initial password"
          type="password"
          autoComplete="new-password"
          required
          minLength={minLength}
          hint={`${passwordHint(minLength)} Give it to the user; they can change it after signing in.`}
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
          }}
        />
        <Select
          label="Role"
          stacked
          showLabel
          value={role}
          onValueChange={(v) => {
            setRole(v as RoleName);
          }}
          options={ROLE_OPTIONS}
        />
        {create.error !== null && (
          <p role="alert" className="text-sm text-block">
            {create.error.detail}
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
            disabled={create.isPending || username.trim() === "" || password.length < minLength}
          >
            Create user
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function EditUser({
  user,
  self,
  minLength,
  onClose,
}: {
  user: UserOut;
  self: boolean;
  minLength: number;
  onClose: () => void;
}) {
  const patch = usePatchUser();
  const [role, setRole] = useState<RoleName>(user.role);
  const [password, setPassword] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const run = (body: Parameters<typeof patch.mutate>[0], message: string) => {
    setDone(null);
    patch.mutate(body, {
      onSuccess: () => {
        setDone(message);
        setPassword("");
      },
    });
  };
  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) onClose();
      }}
      title={`User ${user.username}`}
      description={`${ROLE_LABEL[user.role]}, ${status(user).replace(/^./, (c) => c.toLowerCase())}`}
    >
      <div className="space-y-4 text-sm">
        <div className="flex items-end gap-2">
          <Select
            label="Role"
            stacked
            showLabel
            className="flex-1"
            value={role}
            onValueChange={(v) => {
              setRole(v as RoleName);
            }}
            options={ROLE_OPTIONS}
          />
          <Button
            variant="secondary"
            disabled={patch.isPending || role === user.role}
            onClick={() => {
              run({ id: user.id, role }, `Role changed to ${ROLE_LABEL[role]}.`);
            }}
          >
            Change role
          </Button>
        </div>
        <form
          className="flex items-end gap-2"
          aria-label="Reset password"
          onSubmit={(e) => {
            e.preventDefault();
            run({ id: user.id, password }, "Password reset; the user was signed out.");
          }}
        >
          <div className="flex-1">
            <LabeledInput
              label="New password"
              type="password"
              autoComplete="new-password"
              minLength={minLength}
              hint={passwordHint(minLength)}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
              }}
            />
          </div>
          <Button
            type="submit"
            variant="secondary"
            disabled={patch.isPending || password.length < minLength}
          >
            Reset password
          </Button>
        </form>
        <div className="flex flex-wrap gap-2">
          {user.locked_until !== null && (
            <Button
              variant="secondary"
              disabled={patch.isPending}
              onClick={() => {
                run({ id: user.id, unlock: true }, "Lockout lifted.");
              }}
            >
              Lift lockout
            </Button>
          )}
          {user.second_factor && (
            <Button
              variant="secondary"
              disabled={patch.isPending}
              onClick={() => {
                run(
                  { id: user.id, reset_second_factor: true },
                  "Second factor removed; the user was signed out.",
                );
              }}
            >
              Remove second factor
            </Button>
          )}
          <Button
            variant={user.disabled ? "secondary" : "danger"}
            disabled={patch.isPending || (self && !user.disabled)}
            title={self ? "You cannot disable your own account" : undefined}
            onClick={() => {
              run(
                { id: user.id, disabled: !user.disabled },
                user.disabled ? "Account enabled." : "Account disabled; the user was signed out.",
              );
            }}
          >
            {user.disabled ? "Enable account" : "Disable account"}
          </Button>
        </div>
        {done !== null && <p role="status">{done}</p>}
        {patch.error !== null && (
          <p role="alert" className="text-block">
            {patch.error.detail}
          </p>
        )}
      </div>
    </Dialog>
  );
}
