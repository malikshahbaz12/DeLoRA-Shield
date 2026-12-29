/**
 * Shown instead of the console while this server asks the user's role for a second factor and there
 * is none yet (DELORA_REQUIRE_SECOND_FACTOR, ADR-027). The API refuses everything else meanwhile.
 */
import { useState } from "react";

import { useLogout } from "../api/account";
import { usePageTitle } from "../app/usePageTitle";
import { SecondFactorDialog } from "../components/account/SecondFactorDialog";
import { Wordmark } from "../design/brand/Mark";
import { Button } from "../design/primitives/Button";

export default function SecondFactorPage() {
  usePageTitle("Second factor");
  const logout = useLogout();
  const [open, setOpen] = useState(false);
  return (
    <main className="m-auto w-full max-w-md p-8">
      <h1>
        <Wordmark size="lg" />
      </h1>
      <p className="mt-4 mb-5 text-base">
        Your role needs a second factor on this server. You need an authenticator app on your phone;
        any app that takes time based codes will do.
      </p>
      <div className="flex gap-2">
        <Button
          variant="primary"
          onClick={() => {
            setOpen(true);
          }}
        >
          Set up second factor
        </Button>
        <Button
          variant="secondary"
          disabled={logout.isPending}
          onClick={() => {
            logout.mutate();
          }}
        >
          Sign out
        </Button>
      </div>
      <SecondFactorDialog open={open} on={false} onOpenChange={setOpen} />
    </main>
  );
}
