/**
 * Typed HTTP client for delora-api (I-16).
 *
 * Types come only from the generated src/api/schema.d.ts (`make api-types`). Components never call
 * this module directly: they read data through the hooks in src/api/queries.ts.
 */
import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type Problem = Schemas["Problem"];

const DEFAULT_API_URL = "http://127.0.0.1:8000";

/**
 * Base URL of the API: VITE_API_URL, else the local default. Trailing slashes are removed, so
 * VITE_API_URL=/ gives "" and the console calls its own origin (behind a reverse proxy, which
 * server mode needs: the session cookie is SameSite=Lax, I-33).
 */
export function apiBaseUrl(): string {
  const configured: unknown = import.meta.env.VITE_API_URL;
  const raw =
    typeof configured === "string" && configured.trim() !== "" ? configured : DEFAULT_API_URL;
  return raw.trim().replace(/\/+$/, "");
}

/** The address that the browser really asks: the console's own where the API is behind it. */
export const apiAddress = (): string => apiBaseUrl() || window.location.origin;

/** What a refusal means to a reader. The API writes the standard's names, such as "Unprocessable Entity". */
const MEANS: Readonly<Record<number, string>> = {
  400: "Not accepted",
  401: "Not signed in",
  403: "Not allowed",
  404: "Not found",
  409: "Not possible",
  413: "Too large",
  422: "Not accepted",
  429: "Too many requests",
  500: "The API failed",
  502: "The API is not reachable",
  503: "Not available right now",
  504: "The API did not answer in time",
};

/**
 * A failed request, parsed from RFC 9457 problem+json when the API sent one.
 *
 * `status` is 0 when the request never reached the API (offline, CORS, DNS); `requestId` is the
 * API's request id (body `request_id`, else the X-Request-ID header) so a user can quote it.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly type: string;
  readonly title: string;
  readonly detail: string;
  readonly requestId: string | null;
  readonly instance: string | null;

  constructor(init: {
    status: number;
    type: string;
    title: string;
    detail: string;
    requestId: string | null;
    instance: string | null;
  }) {
    super(`${init.title}: ${init.detail}`);
    this.name = "ApiError";
    this.status = init.status;
    this.type = init.type;
    this.title = init.title;
    this.detail = init.detail;
    this.requestId = init.requestId;
    this.instance = init.instance;
  }

  /** True when the API could not be reached at all. */
  get offline(): boolean {
    return this.status === 0;
  }

  /** The problem slug, e.g. "round-result-missing" from urn:delora-shield:problem:round-result-missing. */
  get slug(): string {
    const prefix = "urn:delora-shield:problem:";
    return this.type.startsWith(prefix) ? this.type.slice(prefix.length) : this.type;
  }
}

function str(value: unknown): string | null {
  return typeof value === "string" && value !== "" ? value : null;
}

/** Build an ApiError from whatever body and response a failed request produced. */
export function toApiError(body: unknown, response: Response | undefined): ApiError {
  const record: Record<string, unknown> =
    typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
  const status = response?.status ?? 0;
  const statusText = response?.statusText ?? "";
  return new ApiError({
    status,
    type: str(record.type) ?? "about:blank",
    title:
      MEANS[status] ?? str(record.title) ?? (statusText !== "" ? statusText : "Request failed"),
    detail: str(record.detail) ?? (typeof body === "string" ? body : "The API returned an error."),
    requestId: str(record.request_id) ?? response?.headers.get("x-request-id") ?? null,
    instance: str(record.instance),
  });
}

/** The error used when fetch itself throws (API not running, network down, CORS refused). */
export function offlineError(cause: unknown): ApiError {
  const error = new ApiError({
    status: 0,
    type: "urn:delora-shield:problem:offline",
    title: "API unreachable",
    detail: `No response from ${apiAddress()}. Start it with make api.`,
    requestId: null,
    instance: null,
  });
  error.cause = cause;
  return error;
}

/**
 * `fetch` is looked up on every call rather than captured once, so test interceptors (MSW) and
 * browser extensions that patch fetch after this module loads are honoured.
 */
export const api = createClient<paths>({
  baseUrl: apiBaseUrl(),
  fetch: (request) => globalThis.fetch(request),
  // Server mode signs in with an httpOnly session cookie (I-33); local mode sends none.
  credentials: "include",
});

/**
 * The session's CSRF token (server mode, I-33). Set from GET /auth/me and the sign-in answer;
 * sent as X-CSRF-Token on every request that changes something. Null in local mode.
 */
let csrfToken: string | null = null;
export const CSRF_HEADER = "X-CSRF-Token";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export function setCsrfToken(token: string | null | undefined): void {
  csrfToken = token ?? null;
}

/** Headers for a request made without `api` (e.g. a raw fetch): the CSRF token when set. */
export function csrfHeaders(): Record<string, string> {
  return csrfToken === null ? {} : { [CSRF_HEADER]: csrfToken };
}

api.use({
  onRequest({ request }) {
    if (csrfToken !== null && !SAFE_METHODS.has(request.method)) {
      request.headers.set(CSRF_HEADER, csrfToken);
    }
    return request;
  },
});

/**
 * Turn an openapi-fetch result into data or a thrown ApiError. Network failures become an
 * offline ApiError, so every query error the UI sees has the same shape.
 */
export async function unwrap<T>(
  request: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result: { data?: T; error?: unknown; response: Response };
  try {
    result = await request;
  } catch (cause) {
    throw offlineError(cause);
  }
  if (result.error !== undefined || result.data === undefined) {
    throw toApiError(result.error, result.response);
  }
  return result.data;
}

/** A client row. `temporal_flag` is null when the record's policy had no Stage 2 (ADR-019). */
export type ClientRow = Schemas["ClientRow"];
