/**
 * Signing in has no address of its own: in server mode it takes the place of whatever page was
 * asked for (Layout.tsx). An old bookmark of /login opens the Overview, keeping its query.
 */
import { Navigate, useLocation } from "react-router";

export default function LoginRedirect() {
  const { search } = useLocation();
  return <Navigate replace to={{ pathname: "/", search }} />;
}
