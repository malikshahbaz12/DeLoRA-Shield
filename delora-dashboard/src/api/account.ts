/**
 * Accounts (I-33): who is signed in, sign-in and sign-out, the user's preferences (saved views),
 * and the Admin's users and user activity. Same conventions as queries.ts.
 *
 * | hook            | stale time | why                                                    |
 * |-----------------|-----------:|--------------------------------------------------------|
 * | useMe           |      1 min | the role changes only by an Admin (who signs you out)  |
 * | usePreferences  |      5 min | changed only from this console                         |
 * | useUsers        |       10 s | read again every 10 s: sign-ins and lockouts           |
 * | useUserActions  |       10 s | read again every 10 s: the log grows as people work    |
 */
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, offlineError, setCsrfToken, toApiError, unwrap } from "./client";
import type { Schemas } from "./client";
import { pollEvery } from "./pause";
import type { operations } from "./schema";
import { forgetRecent } from "../lib/recent";

const SECOND = 1_000;
const MINUTE = 60 * SECOND;

export type Me = Schemas["Me"];
export type UserOut = Schemas["UserOut"];
export type RoleName = UserOut["role"];
export type Preferences = Schemas["Preferences"];
export type UserActionQuery = NonNullable<operations["listUserActions"]["parameters"]["query"]>;

export const ROLE_LABEL: Record<RoleName, string> = {
  viewer: "Viewer",
  analyst: "Analyst",
  operator: "Operator",
  admin: "Admin",
};
export const ROLE_ORDER: readonly RoleName[] = ["viewer", "analyst", "operator", "admin"];

export const accountKeys = {
  me: () => ["me"] as const,
  preferences: () => ["me", "preferences"] as const,
  users: () => ["admin", "users"] as const,
  actions: (q: UserActionQuery) => ["admin", "actions", q] as const,
};

/** Who the console talks as; also keeps the CSRF token for later requests. */
export function useMe() {
  return useQuery({
    queryKey: accountKeys.me(),
    queryFn: async ({ signal }) => {
      const me = await unwrap(api.GET("/api/v1/auth/me", { signal }));
      setCsrfToken(me.csrf_token);
      return me;
    },
    staleTime: MINUTE,
  });
}

/**
 * May the current user call `operation` (an OpenAPI operation id)? While /auth/me is loading or
 * unreachable the answer is true: the console then behaves as before accounts, and the API stays
 * the authority (it answers 401/403).
 */
export function useCan(): (operation: string) => boolean {
  const { data } = useMe();
  return (operation: string) => {
    if (data === undefined) return true;
    if (data.auth === "none") return true;
    return data.permissions.includes(operation);
  };
}

/**
 * Forget every cached answer except /auth/me. The shell observes the me query; removing it too
 * (QueryClient.clear) would leave that observer on a dropped query that never updates.
 */
function dropAllButMe(client: QueryClient): void {
  forgetRecent();
  client.cancelQueries({ predicate: (q) => q.queryKey[0] !== "me" }).catch(() => undefined);
  client.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; password: string; code?: string }) =>
      unwrap(api.POST("/api/v1/auth/login", { body })),
    onSuccess: (me) => {
      setCsrfToken(me.csrf_token);
      dropAllButMe(client); // nothing read as another user (or signed out) survives
      client.setQueryData(accountKeys.me(), me);
    },
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => noContent(api.POST("/api/v1/auth/logout", {})),
    onSettled: () => {
      setCsrfToken(null);
      dropAllButMe(client);
      void client.invalidateQueries({ queryKey: accountKeys.me() });
    },
  });
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      noContent(api.POST("/api/v1/auth/password", { body })),
  });
}

/** The second factor of one's own account (ADR-027). */
export function useStartSecondFactor() {
  return useMutation({
    mutationFn: (body: Schemas["SecondFactorStartIn"]) =>
      unwrap(api.POST("/api/v1/auth/second-factor/start", { body })),
  });
}

/** Read `me` again only when the recovery codes were seen (`useAccountChanged`): the page that asks
 *  for a second factor would close at once and take them with it. */
export function useConfirmSecondFactor() {
  return useMutation({
    mutationFn: (body: Schemas["SecondFactorConfirmIn"]) =>
      unwrap(api.POST("/api/v1/auth/second-factor/confirm", { body })),
  });
}

export function useAccountChanged() {
  const client = useQueryClient();
  return () => {
    void client.invalidateQueries();
  };
}

export function useRemoveSecondFactor() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["SecondFactorRemoveIn"]) =>
      noContent(api.POST("/api/v1/auth/second-factor/remove", { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: accountKeys.me() }),
  });
}

/** Saved views and preferences of a signed-in user (server mode only). */
export function usePreferences(enabled: boolean) {
  return useQuery({
    queryKey: accountKeys.preferences(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/me/preferences", { signal })),
    staleTime: 5 * MINUTE,
    enabled,
  });
}

export function useSavePreferences() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Preferences) => unwrap(api.PUT("/api/v1/me/preferences", { body })),
    onMutate: (body) => {
      client.setQueryData(accountKeys.preferences(), body);
    },
    onSuccess: (prefs) => {
      client.setQueryData(accountKeys.preferences(), prefs);
    },
  });
}

export function useUsers(enabled = true) {
  return useQuery({
    queryKey: accountKeys.users(),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/admin/users", { signal })),
    staleTime: 10 * SECOND,
    refetchInterval: pollEvery(10 * SECOND),
    enabled,
  });
}

export function useCreateUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; password: string; role: RoleName }) =>
      unwrap(api.POST("/api/v1/admin/users", { body })),
    onSettled: () => client.invalidateQueries({ queryKey: ["admin"] }),
  });
}

export function usePatchUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Partial<Schemas["UserPatch"]>) =>
      unwrap(
        api.PATCH("/api/v1/admin/users/{user_id}", {
          params: { path: { user_id: id } },
          body: { unlock: false, reset_second_factor: false, ...body },
        }),
      ),
    onSettled: () => client.invalidateQueries({ queryKey: ["admin"] }),
  });
}

export function useUserActions(query: UserActionQuery, enabled = true) {
  return useQuery({
    queryKey: accountKeys.actions(query),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/admin/user-actions", { params: { query }, signal })),
    staleTime: 10 * SECOND,
    refetchInterval: pollEvery(10 * SECOND),
    // The lines on screen stay while a filter or another page loads.
    placeholderData: (previous) => previous,
    enabled,
  });
}

/** A 204 answer has no body: resolve on success, throw the usual ApiError otherwise. */
async function noContent(request: Promise<{ error?: unknown; response: Response }>): Promise<void> {
  let result: { error?: unknown; response: Response };
  try {
    result = await request;
  } catch (cause) {
    throw offlineError(cause);
  }
  if (!result.response.ok) throw toApiError(result.error, result.response);
}
