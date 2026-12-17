/**
 * Sign-in (I-33, server mode). Shown instead of the console while nobody is signed in, and again
 * when the session ends (sign-out, 12 h idle, or a change to the account). The answer of a failed
 * attempt is the API's: wrong credentials, a lockout after repeated failures, or the rate limit.
 */
import { ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useLogin } from "../api/account";
import { LabeledInput } from "../components/account/LabeledInput";
import { Button } from "../design/primitives/Button";

export default function LoginPage({ expired = false }: { expired?: boolean }) {
  const login = useLogin();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate({ username: username.trim(), password });
  };

  const error = login.error;
  const message =
    error === null
      ? undefined
      : error.status === 401
        ? "Wrong username or password."
        : error.offline
          ? error.detail
          : `${error.title}: ${error.detail}`;

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
      <main className="w-full max-w-sm rounded-md border border-border bg-surface p-6">
        <div className="mb-4 flex items-center gap-2">
          <ShieldCheck aria-hidden className="size-5 text-accent" />
          <h1 className="text-lg font-semibold text-ink">DeLoRA-Shield</h1>
        </div>
        <p className="mb-4 text-sm text-ink-muted">
          {expired
            ? "Your session ended. Sign in again to continue."
            : "Sign in to the operations console."}
        </p>
        <form className="space-y-3" onSubmit={submit} aria-label="Sign in">
          <LabeledInput
            label="Username"
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(e) => {
              setUsername(e.target.value);
            }}
          />
          <LabeledInput
            label="Password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
            }}
          />
          {message !== undefined && (
            <p role="alert" className="text-sm text-block">
              {message}
            </p>
          )}
          <Button
            type="submit"
            variant="primary"
            className="w-full justify-center"
            disabled={login.isPending || username.trim() === "" || password === ""}
          >
            {login.isPending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
        <p className="mt-4 text-xs text-ink-muted">
          No account? An Admin creates one (Users page, or delora-admin create-user).
        </p>
      </main>
    </div>
  );
}
