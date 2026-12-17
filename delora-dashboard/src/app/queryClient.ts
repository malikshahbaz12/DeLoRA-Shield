import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { accountKeys } from "../api/account";
import type { ApiError } from "../api/client";
import "../api/register";

/**
 * Caches that react to a 401: the session ended (sign-out elsewhere, idle timeout, a change to
 * the account), so /auth/me is asked again and the sign-in page appears (I-33).
 */
export function sessionCaches(client: () => QueryClient) {
  const onError = (error: ApiError) => {
    if (error.status === 401) void client().invalidateQueries({ queryKey: accountKeys.me() });
  };
  return { queryCache: new QueryCache({ onError }), mutationCache: new MutationCache({ onError }) };
}

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    ...sessionCaches(() => client),
    defaultOptions: {
      queries: {
        // Offline (status 0) and 4xx answers are not retried: the page shows them at once.
        retry: (count, error) => error.status >= 500 && count < 2,
        refetchOnWindowFocus: false,
      },
    },
  });
  return client;
}
