import { QueryClient } from "@tanstack/react-query";

import "../api/register";

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Offline (status 0) and 4xx answers are not retried: the page shows them at once.
        retry: (count, error) => error.status >= 500 && count < 2,
        refetchOnWindowFocus: false,
      },
    },
  });
}
