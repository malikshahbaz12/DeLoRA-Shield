import { isRouteErrorResponse, useRouteError } from "react-router";

import { ApiError } from "../api/client";
import { PageNotice } from "../components/shared/PageNotice";
import { ShellNotice } from "../components/shell/ShellNotice";
import { Button } from "../design/primitives/Button";

/** What a thrown value says about itself. */
function describeError(error: unknown): {
  title: string;
  detail: string;
  requestId: string | null;
} {
  if (isRouteErrorResponse(error)) {
    return error.status === 404
      ? { title: "Page not found", detail: "No page exists at this address.", requestId: null }
      : { title: error.statusText, detail: String(error.data), requestId: null };
  }
  if (error instanceof ApiError)
    return { title: error.title, detail: error.detail, requestId: error.requestId };
  return {
    title: "This page failed to load",
    detail:
      error instanceof Error
        ? error.message
        : "An unexpected error occurred while rendering this page.",
    requestId: null,
  };
}

/**
 * Error boundary used by every route: one failing page never takes down the others. A page's error
 * is shown in the frame of the console; `bare` is for an error of the frame itself, and uses
 * nothing of it.
 */
export function RouteError({ bare = false }: { bare?: boolean }) {
  const { title, detail, requestId } = describeError(useRouteError());
  const what = (
    <>
      <p>{detail}</p>
      {requestId !== null && (
        <p className="text-sm">
          Request id <code>{requestId}</code>
        </p>
      )}
    </>
  );
  if (bare)
    return (
      <PageNotice title={title} alert>
        {what}
      </PageNotice>
    );
  return (
    <ShellNotice
      title={title}
      description="The other pages of the console still work."
      alert
      actions={
        <Button
          onClick={() => {
            window.location.reload();
          }}
        >
          Reload the page
        </Button>
      }
    >
      {what}
    </ShellNotice>
  );
}
