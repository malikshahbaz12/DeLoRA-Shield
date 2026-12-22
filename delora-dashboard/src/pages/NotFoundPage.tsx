import { PageNotice } from "../components/shared/PageNotice";

export default function NotFoundPage() {
  return (
    <PageNotice title="Page not found">
      <p>No page exists at this address. Check the address, or start again from the Overview.</p>
    </PageNotice>
  );
}
