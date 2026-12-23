import { useLocation } from "react-router";

import { ShellNotice } from "../components/shell/ShellNotice";

export default function NotFoundPage() {
  const { pathname } = useLocation();
  return (
    <ShellNotice
      title="Page not found"
      description={
        <>
          The console has no page at <span className="font-mono break-all">{pathname}</span>.
        </>
      }
    >
      <p>Check the address, choose a page in the navigation, or start again from the Overview.</p>
    </ShellNotice>
  );
}
