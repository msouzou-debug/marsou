// S24m — ADR-0040

import { buildMailSettings, buildMailSettingsNotConfigured, buildMailTestResult } from "@/mocks/mail";
import type { PreviewEntry } from "@/preview/types";
import { MailAdmin } from "./MailAdmin";

const noop = () => undefined;

const entry: PreviewEntry = {
  id: "s24m-mail",
  title: "S24m E-mail (Microsoft 365)",
  states: {
    default: () => (
      <MailAdmin state="default" data={buildMailSettings()} testResult={buildMailTestResult()} onTest={noop} onRequeue={noop} />
    ),
    loading: () => <MailAdmin state="loading" onTest={noop} onRequeue={noop} />,
    empty: () => (
      <MailAdmin state="default" data={buildMailSettingsNotConfigured()} onTest={noop} onRequeue={noop} />
    ),
    error: () => (
      <MailAdmin
        state="default"
        data={buildMailSettings({
          sendEnabled: false,
          secretExpires: "2027-01-10",
          secretExpiresInDays: 13,
          secretExpiryWarning: true,
        })}
        testResult={buildMailTestResult({
          ok: false,
          status: 401,
          code: "TOKEN_invalid_client",
          message: "AADSTS7000215: Invalid client secret provided.",
        })}
        onTest={noop}
        onRequeue={noop}
      />
    ),
    offline: () => <MailAdmin state="offline" data={buildMailSettings()} onTest={noop} onRequeue={noop} />,
  },
  notes:
    "`empty` is the server before IT's values are placed: not configured, the queue holding, «Δοκιμή» disabled. " +
    "`error` shows the expiry warning, sending off, and a test Graph refused (redacted code and sentence). " +
    "The page is admin-only, so no-permission is the page's NoPermission, not this component's. " +
    "There is no field for the client secret anywhere in the data: only «Ορίστηκε / Δεν ορίστηκε».",
};

export default entry;
