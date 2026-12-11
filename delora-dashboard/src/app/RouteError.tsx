import { isRouteErrorResponse, Link, useRouteError } from "react-router";

import { ApiError } from "../api/client";

/** Error boundary used by every route: one failing page never takes down the others. */
export function RouteError() {
  const error = useRouteError();
  let title = "This page failed to load";
  let detail = "An unexpected error occurred while rendering this page.";
  let requestId: string | null = null;
  if (isRouteErrorResponse(error)) {
    title = error.status === 404 ? "Page not found" : error.statusText;
    detail = error.status === 404 ? "No page exists at this address." : String(error.data);
  } else if (error instanceof ApiError) {
    title = error.title;
    detail = error.detail;
    requestId = error.requestId;
  } else if (error instanceof Error) {
    detail = error.message;
  }
  return (
    <section role="alert" aria-labelledby="route-error-title">
      <h1 id="route-error-title">{title}</h1>
      <p>{detail}</p>
      {requestId !== null && (
        <p>
          Request id <code>{requestId}</code>
        </p>
      )}
      <p>
        <Link to="/">Back to Overview</Link>
      </p>
    </section>
  );
}
