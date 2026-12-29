// S24m, ADR-0040, ADR-0041 — fixtures shared by the unit tests and the /preview gallery,
// one builder per response shape of the mail routes. Obviously fake
// identifiers and addresses; never a real tenant, application or secret
// (there is no field for a secret in these shapes at all).
import type { MailOutboxFailure, MailSettings, MailTestResult } from "@ecapital/shared";

export function buildMailFailure(overrides: Partial<MailOutboxFailure> = {}): MailOutboxFailure {
  return {
    id: "00000000-0000-4000-8000-0000000000f1",
    state: "failed",
    toEmail: "estates.nicosia@ecapital.test",
    subject: "eCapital — υπέρβαση διάρκειας άδειας διακοπής",
    entityType: "shutdown_permit",
    attempts: 1,
    lastErrorCode: "ErrorInvalidRecipients",
    lastError: "At least one recipient is not valid.",
    createdAt: "2026-12-27T08:00:00.000Z",
    failedAt: "2026-12-27T08:01:00.000Z",
    skippedAt: null,
    nextAttemptAt: null,
    ...overrides,
  };
}

/** GET /admin/mail for the administrator: saved on the page, tested, sending on. */
export function buildMailSettings(overrides: Partial<MailSettings> = {}): MailSettings {
  return {
    source: "database",
    configured: true,
    tenantId: "00000000-0000-4000-8000-000000000001",
    clientId: "00000000-0000-4000-8000-000000000002",
    sender: "ecapital-noreply@ecapital.test",
    secretSet: true,
    secretUnreadable: false,
    secretUpdatedAt: "2026-12-29T09:00:00.000Z",
    secretExpires: "2027-12-01",
    secretExpiresInDays: 338,
    secretExpiryWarning: false,
    canStoreSecret: true,
    sendEnabled: true,
    sendBlockedBy: null,
    proxySet: false,
    proxyUrl: null,
    issues: [],
    lastTest: { at: "2026-12-29T09:05:00.000Z", ok: true, code: null },
    testedSinceChange: true,
    updatedAt: "2026-12-29T09:00:00.000Z",
    updatedBy: "Σωτήρης Ιακώβου",
    counts: { pending: 3, pendingStale: 0, sent: 128, failed: 1, skipped: 1 },
    failures: [
      buildMailFailure(),
      buildMailFailure({
        id: "00000000-0000-4000-8000-0000000000f2",
        state: "retrying",
        toEmail: "finance@ecapital.test",
        subject: "eCapital — προειδοποίηση κόστους",
        entityType: "cost_warning",
        attempts: 2,
        lastErrorCode: "ServiceUnavailable",
        lastError: "Try again later.",
        failedAt: null,
        nextAttemptAt: "2026-12-28T09:15:00.000Z",
      }),
      buildMailFailure({
        id: "00000000-0000-4000-8000-0000000000f3",
        state: "skipped",
        attempts: 0,
        lastErrorCode: null,
        lastError: null,
        createdAt: "2026-11-20T08:00:00.000Z",
        failedAt: null,
        skippedAt: "2026-12-28T07:00:00.000Z",
      }),
    ],
    ...overrides,
  };
}

/** GET /admin/mail before anybody has entered anything. */
export function buildMailSettingsNotConfigured(overrides: Partial<MailSettings> = {}): MailSettings {
  return buildMailSettings({
    source: "none",
    configured: false,
    tenantId: null,
    clientId: null,
    sender: null,
    secretSet: false,
    secretUpdatedAt: null,
    secretExpires: null,
    secretExpiresInDays: null,
    sendEnabled: false,
    sendBlockedBy: "notStored",
    lastTest: null,
    testedSinceChange: false,
    updatedAt: null,
    updatedBy: null,
    counts: { pending: 42, pendingStale: 30, sent: 0, failed: 0, skipped: 0 },
    failures: [],
    ...overrides,
  });
}

/** The same answer as IT gets it: no queue at all. */
export function buildMailSettingsForIt(overrides: Partial<MailSettings> = {}): MailSettings {
  return buildMailSettings({ counts: null, failures: null, ...overrides });
}

/** POST /admin/mail/test. */
export function buildMailTestResult(overrides: Partial<MailTestResult> = {}): MailTestResult {
  return {
    ok: true,
    to: "admin@ecapital.test",
    status: 202,
    code: null,
    message: null,
    ranAt: "2026-12-28T07:30:00.000Z",
    ...overrides,
  };
}
