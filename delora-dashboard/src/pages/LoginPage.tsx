/**
 * Sign-in (I-33, server mode). Shown instead of the console while nobody is signed in, and again
 * when the session ends (sign-out, 12 h idle, or a change to the account). The answer of a failed
 * attempt is the API's: wrong credentials, a lockout after repeated failures, or the rate limit.
 */
import { useState, type FormEvent } from "react";

import { useLogin } from "../api/account";
import { usePageTitle } from "../app/usePageTitle";
import { LabeledInput } from "../components/account/LabeledInput";
import { MARK_CUT, MARK_REST, Wordmark } from "../design/brand/Mark";
import { Button } from "../design/primitives/Button";

export default function LoginPage({ expired = false }: { expired?: boolean }) {
  usePageTitle("Sign in");
  const login = useLogin();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const [code, setCode] = useState("");
  const [asksCode, setAsksCode] = useState(false);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate(
      { username: username.trim(), password, ...(asksCode ? { code } : {}) },
      {
        onError: (err) => {
          setCode("");
          if (err.type.endsWith(":second-factor-needed")) setAsksCode(true);
        },
      },
    );
  };

  const error = login.error;
  const message =
    error === null || error.type.endsWith(":second-factor-needed")
      ? undefined
      : error.type.endsWith(":wrong-code")
        ? "This code is wrong or was used already. Wait for the next one."
        : error.status === 401 || error.status === 422 // 422: no account can have such a name
          ? "Wrong username or password."
          : error.offline
            ? error.detail
            : `${error.title}: ${error.detail}`;

  return (
    <div className="grid min-h-screen bg-canvas lg:grid-cols-2">
      {/* The mark, large: the line takes one bar out. */}
      <div aria-hidden className="frame relative overflow-hidden max-lg:hidden">
        <svg
          viewBox="0 0 19 20"
          className="absolute top-1/2 left-1/2 h-1/2 -translate-1/2 overflow-visible"
        >
          <path d={MARK_REST} className="fill-ink" />
          <path d={MARK_CUT} className="fill-quarantine" />
          <line
            x1={-100}
            x2={100}
            y1={6}
            y2={6}
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
            className="stroke-ink"
          />
        </svg>
      </div>
      <main className="m-auto w-full max-w-sm p-8">
        <h1>
          <Wordmark size="lg" />
        </h1>
        <p className="mt-4 mb-5 text-base text-ink-muted">
          {expired
            ? "Your session ended. Sign in again to continue."
            : "Sign in to the operations console."}
        </p>
        <form className="space-y-4" onSubmit={submit} aria-label="Sign in">
          <LabeledInput
            label="Username"
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(e) => {
              setUsername(e.target.value);
              setAsksCode(false);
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
          {asksCode && (
            <LabeledInput
              label="Code"
              name="code"
              autoComplete="one-time-code"
              required
              maxLength={32}
              hint="From your authenticator app, or one of your recovery codes."
              value={code}
              onChange={(e) => {
                setCode(e.target.value);
              }}
            />
          )}
          {message !== undefined && (
            <p role="alert" className="text-sm text-block">
              {message}
            </p>
          )}
          <Button
            type="submit"
            variant="primary"
            className="w-full justify-center"
            disabled={
              login.isPending ||
              username.trim() === "" ||
              password === "" ||
              (asksCode && code === "")
            }
          >
            {login.isPending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
        <p className="mt-6 border-t border-border pt-4 text-xs text-ink-muted">
          No account? An Admin creates one (Users page, or delora-admin create-user).
        </p>
      </main>
    </div>
  );
}
