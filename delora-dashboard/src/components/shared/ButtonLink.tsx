/** The way on from an empty state when it is another page: a link that looks like the main button. */
import { Link, type To } from "react-router";

import { buttonClass } from "../../design/primitives/Button";

export function ButtonLink({ to, children }: { to: To; children: string }) {
  return (
    <Link to={to} className={`${buttonClass("primary")} hover:text-surface`}>
      {children}
    </Link>
  );
}
