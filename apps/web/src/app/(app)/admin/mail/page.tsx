// S24m «E-mail (Microsoft 365)» — ADR-0040, ADR-0041

import { getTranslations } from "next-intl/server";
import { getSession } from "@/auth/session";
import { canEditMailConnection, canViewMailConnection, isAdmin, isItSupportOnly } from "@/auth/roles";
import { AdminTabs, NoPermission } from "@/components/app-shell";
import { HelpSection } from "@/help/HelpSection";
import { MailAdminScreen } from "@/screens/s24m-mail/MailAdminScreen";

// Server Component. RULE (ADR-0041): the page asks the matrix's
// `mailConnection` row, as the API's routes do: the administrator and IT, and
// nobody else is shown a page that could only ever come back 403. The tabs of
// «Διαχείριση» are left out for an account that is IT alone, because this is
// the only one of them it may open.
export default async function AdminMailPage() {
  const session = await getSession();
  const roles = session?.me.roles ?? [];
  const tabs = isItSupportOnly(roles) ? null : <AdminTabs />;

  if (!canViewMailConnection(roles)) {
    const t = await getTranslations("screens.s24m");
    return (
      <>
        {tabs}
        <NoPermission askRole={t("noPermissionAskRole")} />
      </>
    );
  }

  return (
    <>
      {tabs}
      <MailAdminScreen canEdit={canEditMailConnection(roles)} isAdmin={isAdmin(roles)} />
      <HelpSection route="/admin/mail" />
    </>
  );
}
