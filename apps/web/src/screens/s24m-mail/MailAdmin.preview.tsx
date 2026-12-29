// S24m — ADR-0040, ADR-0041

import {
  buildMailSettings,
  buildMailSettingsForIt,
  buildMailSettingsNotConfigured,
  buildMailTestResult,
} from "@/mocks/mail";
import type { PreviewEntry } from "@/preview/types";
import { MailAdmin } from "./MailAdmin";

const noop = () => undefined;
const actions = {
  canEdit: true,
  isAdmin: true,
  onSave: async () => ({ ok: true }) as const,
  onClear: noop,
  onSwitch: noop,
  onTest: noop,
  onRequeue: noop,
};

const entry: PreviewEntry = {
  id: "s24m-mail",
  title: "S24m E-mail (Microsoft 365)",
  states: {
    default: () => <MailAdmin state="default" data={buildMailSettings()} testResult={buildMailTestResult()} {...actions} />,
    loading: () => <MailAdmin state="loading" {...actions} />,
    empty: () => (
      <MailAdmin
        state="default"
        data={buildMailSettingsForIt({ ...buildMailSettingsNotConfigured(), counts: null, failures: null })}
        {...actions}
        isAdmin={false}
      />
    ),
    error: () => (
      <MailAdmin
        state="default"
        data={buildMailSettings({
          sendEnabled: false,
          sendBlockedBy: "notTested",
          testedSinceChange: false,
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
        {...actions}
      />
    ),
    offline: () => <MailAdmin state="offline" data={buildMailSettings()} {...actions} />,
  },
  notes:
    "`empty` is what IT opens on the first day: nothing entered, the checklist open, no queue at all because the API " +
    "sends IT none. `error` is the administrator's page with the expiry warning, the switch blocked with its reason " +
    "under it, and a test Microsoft refused (a sentence, then the redacted code). No-permission is the page's " +
    "NoPermission, not this component's. There is no field for the client secret anywhere in the data.",
};

export default entry;
