/**
 * /lab (I-21) is the Studio's Quick run tab since I-30: redirect there, keeping the query
 * (experiment, round, job), so old links and bookmarks still open the same run.
 */
import { Navigate, useLocation } from "react-router";

export default function LabRedirect() {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  params.set("mode", "quick");
  return <Navigate replace to={{ pathname: "/studio", search: `?${params.toString()}` }} />;
}
