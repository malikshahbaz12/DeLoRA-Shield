import { Link } from "react-router";

export default function NotFoundPage() {
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title">Page not found</h1>
      <p>No page exists at this address.</p>
      <p>
        <Link to="/">Back to Overview</Link>
      </p>
    </section>
  );
}
