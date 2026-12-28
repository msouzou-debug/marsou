// S24m «E-mail (Microsoft 365)» — ADR-0040

import { getTranslations } from "next-intl/server";
import { getSession } from "@/auth/session";
import { isAdmin } from "@/auth/roles";
import { AdminTabs, NoPermission } from "@/components/app-shell";
import { HelpSection } from "@/help/HelpSection";
import { MailAdminScreen } from "@/screens/s24m-mail/MailAdminScreen";

// Server Component. RULE (ADR-0040): the three mail routes are the
// administrator's on the API (`efinance` row at MANAGE, the outbox's own read
// policy underneath), so the page is gated the same way as «eFinance» —
// nobody else is shown a page that could only ever come back 403.
export default async function AdminMailPage() {
  const session = await getSession();
  const roles = session?.me.roles ?? [];

  if (!isAdmin(roles)) {
    const t = await getTranslations("screens.s24users");
    return (
      <>
        <AdminTabs />
        <NoPermission askRole={t("noPermissionAskRole")} />
      </>
    );
  }

  return (
    <>
      <AdminTabs />
      <MailAdminScreen />
      <HelpSection route="/admin/mail" />
    </>
  );
}
