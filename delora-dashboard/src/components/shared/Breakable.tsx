/**
 * Breakable: a path or a name in capitals that may go on in a new line after a "/" or a "_",
 * where the words end, and not in the middle of one.
 *
 *   <Breakable>docs/ops/USER_GUIDE.md</Breakable>
 */
import { Fragment } from "react";

export function Breakable({ children }: { children: string }) {
  return children.split(/(?<=[_/])/).map((part, i) => (
    <Fragment key={i}>
      {i > 0 && <wbr />}
      {part}
    </Fragment>
  ));
}
