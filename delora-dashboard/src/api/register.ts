import type { ApiError } from "./client";

// Every query and mutation error is an ApiError (see unwrap in client.ts).
declare module "@tanstack/react-query" {
  interface Register {
    defaultError: ApiError;
  }
}
