import { z } from "zod";

// ADR-0040 — the Microsoft Graph e-mail connection and the outbox it drains.
//
// What the settings page («Ρυθμίσεις › E-mail (Microsoft 365)») reads and
// what its two buttons answer with. The client secret is never in any of
// these shapes: the page learns only whether one is set and when it expires.

/** Something in /etc/ecapital/api.env that is present but cannot be used as it is. */
export const MailSettingsIssue = z.enum([
  "tenantIdNotGuid",
  "clientIdNotGuid",
  "senderNotEmail",
  "secretExpiresNotDate",
  "proxyUrlNotValid",
]);
export type MailSettingsIssue = z.infer<typeof MailSettingsIssue>;

/** A queued e-mail older than this is skipped, not sent (owner decision 29/12/2026). */
export const MAIL_MAX_AGE_DAYS = 7;

/** One queued e-mail that has not gone: refused for good, waiting to be tried again, or skipped for its age. */
export const MailOutboxFailure = z.object({
  id: z.string().uuid(),
  /** failed: Microsoft refused it and it will not be tried again on its own. retrying: it will. skipped: it waited more than MAIL_MAX_AGE_DAYS. */
  state: z.enum(["failed", "retrying", "skipped"]),
  toEmail: z.string(),
  subject: z.string(),
  entityType: z.string(),
  attempts: z.number().int().nonnegative(),
  /** Graph's own code (ErrorInvalidRecipients, …) or one of ours (TIMEOUT, NETWORK, TOKEN_…). */
  lastErrorCode: z.string().nullable(),
  /** Redacted: no secret and no access token ever reaches this field. */
  lastError: z.string().nullable(),
  createdAt: z.string(),
  failedAt: z.string().nullable(),
  skippedAt: z.string().nullable(),
  nextAttemptAt: z.string().nullable(),
});
export type MailOutboxFailure = z.infer<typeof MailOutboxFailure>;

export const MailOutboxCounts = z.object({
  /** Not sent and not refused: waiting for the sender (or for MSGRAPH_SEND_ENABLED). */
  pending: z.number().int().nonnegative(),
  sent: z.number().int().nonnegative(),
  failed: z.number().int().nonnegative(),
  /** Never sent: waited more than MAIL_MAX_AGE_DAYS. */
  skipped: z.number().int().nonnegative(),
});
export type MailOutboxCounts = z.infer<typeof MailOutboxCounts>;

// GET /admin/mail
export const MailSettings = z.object({
  /** All four values placed and usable: the test e-mail can be sent. */
  configured: z.boolean(),
  tenantId: z.string().nullable(),
  clientId: z.string().nullable(),
  sender: z.string().nullable(),
  /** Whether MSGRAPH_CLIENT_SECRET holds a value. Never the value. */
  secretSet: z.boolean(),
  /** MSGRAPH_SECRET_EXPIRES, YYYY-MM-DD, when it is set and is a date. */
  secretExpires: z.string().nullable(),
  /** Days from today (Nicosia) to the expiry; negative once it has passed. */
  secretExpiresInDays: z.number().int().nullable(),
  /** True within 30 days of the expiry, and after it. */
  secretExpiryWarning: z.boolean(),
  /** MSGRAPH_SEND_ENABLED. With it off the queue is held, whatever else is set. */
  sendEnabled: z.boolean(),
  /** Whether MSGRAPH_PROXY_URL is set. The address itself is not shown: it can carry a password. */
  proxySet: z.boolean(),
  issues: z.array(MailSettingsIssue),
  counts: MailOutboxCounts,
  failures: z.array(MailOutboxFailure),
});
export type MailSettings = z.infer<typeof MailSettings>;

// POST /admin/mail/test
export const MailTestResult = z.object({
  ok: z.boolean(),
  /** The signed-in administrator's own address, the only place a test goes. */
  to: z.string(),
  /** Graph's HTTP status, or null when no answer came. */
  status: z.number().int().nullable(),
  code: z.string().nullable(),
  /** Graph's message, redacted. */
  message: z.string().nullable(),
  ranAt: z.string(),
});
export type MailTestResult = z.infer<typeof MailTestResult>;

/** The settings page warns this many days before the client secret expires. */
export const MAIL_SECRET_WARNING_DAYS = 30;
