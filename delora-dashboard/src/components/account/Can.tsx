/**
 * Renders its children only when the signed-in user may call `op` (an OpenAPI operation id,
 * I-33). The API refuses the call anyway; this keeps controls a role cannot use out of sight.
 */
import type { ReactNode } from "react";

import { useCan } from "../../api/account";

export function Can({
  op,
  children,
  fallback = null,
}: {
  op: string;
  children: ReactNode;
  fallback?: ReactNode;
}) {
  const can = useCan();
  return <>{can(op) ? children : fallback}</>;
}
