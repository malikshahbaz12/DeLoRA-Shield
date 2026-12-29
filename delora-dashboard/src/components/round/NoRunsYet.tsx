/**
 * What a new installation shows where a round would be (I-25). Who may start a session is sent to the
 * Studio, which works in every set-up; `make demo` writes to the project's own runs folder, which an
 * installation in containers does not read.
 */
import { useCan } from "../../api/account";
import { useSystem } from "../../api/queries";
import { ButtonLink } from "../shared/ButtonLink";
import { EmptyState } from "../shared/EmptyState";

export function NoRunsYet() {
  const studioOn = useSystem().data?.lab_enabled === true;
  const can = useCan();
  if (studioOn && can("startStudioSession"))
    return (
      <EmptyState
        message="No runs yet; start a scenario in the Studio and its rounds appear here."
        action={<ButtonLink to="/studio">Open the Studio</ButtonLink>}
      />
    );
  return (
    <EmptyState
      message="No runs yet; run the demo and its rounds appear here."
      command="make demo"
    />
  );
}
