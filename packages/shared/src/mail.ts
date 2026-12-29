import { z } from "zod";
import { isCalendarDate, nicosiaDateOf } from "./calendar-date";

// ADR-0040, ADR-0041 — the Microsoft Graph e-mail connection and the outbox it
// drains.
//
// What the settings page («E-mail (Microsoft 365)») reads and writes. The
// client secret travels one way, in `MailConnectionWrite`, from the form to
// the API. No answer has a field for it: the page learns whether one is set,
// when it was set and when it expires.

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
  /** Not sent and not refused: waiting for the sender (or for the switch). */
  pending: z.number().int().nonnegative(),
  /** Of `pending`, how many have waited more than MAIL_MAX_AGE_DAYS and will be skipped, not sent. */
  pendingStale: z.number().int().nonnegative(),
  sent: z.number().int().nonnegative(),
  failed: z.number().int().nonnegative(),
  /** Never sent: waited more than MAIL_MAX_AGE_DAYS. */
  skipped: z.number().int().nonnegative(),
});
export type MailOutboxCounts = z.infer<typeof MailOutboxCounts>;

/**
 * Where the values in force come from (ADR-0041). `database`: saved on the
 * page. `server`: the MSGRAPH_* lines of api.env, which count only while
 * nothing has been saved. `none`: neither.
 */
export const MailConnectionSource = z.enum(["database", "server", "none"]);
export type MailConnectionSource = z.infer<typeof MailConnectionSource>;

/** Why the queue cannot be switched on. */
export const MailSendBlock = z.enum(["notStored", "notConfigured", "notTested"]);
export type MailSendBlock = z.infer<typeof MailSendBlock>;

/** The last «Δοκιμή» of the saved connection. */
export const MailLastTest = z.object({
  at: z.string(),
  ok: z.boolean(),
  code: z.string().nullable(),
});
export type MailLastTest = z.infer<typeof MailLastTest>;

// GET /admin/mail, and what every write on the page answers with
export const MailSettings = z.object({
  source: MailConnectionSource,
  /** All four values placed and usable: the test e-mail can be sent. */
  configured: z.boolean(),
  tenantId: z.string().nullable(),
  clientId: z.string().nullable(),
  sender: z.string().nullable(),
  /** Whether a client secret is held. Never the value. */
  secretSet: z.boolean(),
  /** One is stored and this server cannot decrypt it: SESSION_SECRET has changed. It has to be entered again. */
  secretUnreadable: z.boolean(),
  /** When the stored secret was entered. Null for one from the server file. */
  secretUpdatedAt: z.string().nullable(),
  /** YYYY-MM-DD, when it is known. */
  secretExpires: z.string().nullable(),
  /** Days from today (Nicosia) to the expiry; negative once it has passed. */
  secretExpiresInDays: z.number().int().nullable(),
  /** True within 30 days of the expiry, and after it. */
  secretExpiryWarning: z.boolean(),
  /** False when the server has no SESSION_SECRET to encrypt with: nothing can be saved. */
  canStoreSecret: z.boolean(),
  /** With it off the queue is held, whatever else is set. */
  sendEnabled: z.boolean(),
  /** Null when the switch may be turned on. */
  sendBlockedBy: MailSendBlock.nullable(),
  /** Whether a proxy is set. */
  proxySet: z.boolean(),
  /** Its address, unless it came from the server file with a password in it. */
  proxyUrl: z.string().nullable(),
  issues: z.array(MailSettingsIssue),
  lastTest: MailLastTest.nullable(),
  /** A test has succeeded since tenant, application, sender, secret or proxy last changed. */
  testedSinceChange: z.boolean(),
  updatedAt: z.string().nullable(),
  updatedBy: z.string().nullable(),
  /** RULE (ADR-0041): the queue is the administrator's. Null for IT: not sent, rather than hidden. */
  counts: MailOutboxCounts.nullable(),
  failures: z.array(MailOutboxFailure).nullable(),
});
export type MailSettings = z.infer<typeof MailSettings>;

/** What can be wrong with a value on the form. Text under `mailConnection` in the API's i18n and `screens.s24m.fieldErrors` in the web's. */
export const MailConnectionIssue = z.enum([
  "tenantIdRequired",
  "tenantIdNotGuid",
  "clientIdRequired",
  "clientIdNotGuid",
  "senderRequired",
  "senderNotEmail",
  "secretRequired",
  "secretLooksLikeId",
  "secretNotValid",
  "secretExpiresNotDate",
  "secretExpiresNotFuture",
  "proxyUrlNotValid",
  "proxyUrlHasCredentials",
]);
export type MailConnectionIssue = z.infer<typeof MailConnectionIssue>;

export type MailConnectionField = "tenantId" | "clientId" | "sender" | "clientSecret" | "secretExpires" | "proxyUrl";

/** The field each issue is about, so a refusal from the API lands beside its own input. */
export const MAIL_ISSUE_FIELD: Record<MailConnectionIssue, MailConnectionField> = {
  tenantIdRequired: "tenantId",
  tenantIdNotGuid: "tenantId",
  clientIdRequired: "clientId",
  clientIdNotGuid: "clientId",
  senderRequired: "sender",
  senderNotEmail: "sender",
  secretRequired: "clientSecret",
  secretLooksLikeId: "clientSecret",
  secretNotValid: "clientSecret",
  secretExpiresNotDate: "secretExpires",
  secretExpiresNotFuture: "secretExpires",
  proxyUrlNotValid: "proxyUrl",
  proxyUrlHasCredentials: "proxyUrl",
};

const GUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function isGuid(value: string): boolean {
  return GUID.test(value);
}

export function isMailAddress(value: string): boolean {
  return value.length <= 254 && EMAIL.test(value);
}

/** An http or https address and nothing after the port, or what is wrong with it. */
export function checkProxyUrl(value: string): { origin: string } | { issue: MailConnectionIssue } {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return { issue: "proxyUrlNotValid" };
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return { issue: "proxyUrlNotValid" };
  // RULE (ADR-0041): the address is shown on the page and kept in the audit
  // trail, so a user name or a password has no place in it.
  if (url.username || url.password) return { issue: "proxyUrlHasCredentials" };
  if (url.pathname !== "/" || url.search || url.hash || !url.hostname) return { issue: "proxyUrlNotValid" };
  return { origin: url.origin };
}

const guidField = (required: MailConnectionIssue, notGuid: MailConnectionIssue) =>
  z
    .string({ error: required })
    .trim()
    .superRefine((value, ctx) => {
      if (!value) ctx.addIssue({ code: "custom", message: required });
      else if (!isGuid(value)) ctx.addIssue({ code: "custom", message: notGuid });
    })
    .transform((value) => value.toLowerCase());

const optionalText = (issue: MailConnectionIssue) =>
  z
    .string({ error: issue })
    .trim()
    .nullish()
    .transform((value) => value || null);

/**
 * PUT /admin/mail/connection — the form, checked by the same rules in the
 * browser and in the API. Each message is a `MailConnectionIssue`, so neither
 * end ever quotes a value back.
 *
 * `clientSecret` empty or null keeps the one that is held.
 */
export const MailConnectionWrite = z.object({
  tenantId: guidField("tenantIdRequired", "tenantIdNotGuid"),
  clientId: guidField("clientIdRequired", "clientIdNotGuid"),
  sender: z
    .string({ error: "senderRequired" })
    .trim()
    .superRefine((value, ctx) => {
      if (!value) ctx.addIssue({ code: "custom", message: "senderRequired" });
      else if (!isMailAddress(value)) ctx.addIssue({ code: "custom", message: "senderNotEmail" });
    }),
  clientSecret: optionalText("secretNotValid").superRefine((value, ctx) => {
    if (value === null) return;
    // RULE (ADR-0041): Entra ID lists a Secret ID, a GUID, beside the secret's
    // Value, and the ID is what gets pasted. No Value has that shape.
    if (isGuid(value)) ctx.addIssue({ code: "custom", message: "secretLooksLikeId" });
    else if (/\s/.test(value) || value.length > 500) ctx.addIssue({ code: "custom", message: "secretNotValid" });
  }),
  secretExpires: optionalText("secretExpiresNotDate").superRefine((value, ctx) => {
    if (value === null) return;
    if (!isCalendarDate(value)) ctx.addIssue({ code: "custom", message: "secretExpiresNotDate" });
    else if (value <= nicosiaDateOf()) ctx.addIssue({ code: "custom", message: "secretExpiresNotFuture" });
  }),
  proxyUrl: optionalText("proxyUrlNotValid").transform((value, ctx) => {
    if (value === null) return null;
    const checked = checkProxyUrl(value);
    if ("origin" in checked) return checked.origin;
    ctx.addIssue({ code: "custom", message: checked.issue });
    return z.NEVER;
  }),
});
export type MailConnectionWrite = z.infer<typeof MailConnectionWrite>;

// PUT /admin/mail/sending
export const MailSendingWrite = z.object({ enabled: z.boolean() });
export type MailSendingWrite = z.infer<typeof MailSendingWrite>;

// POST /admin/mail/test
export const MailTestResult = z.object({
  ok: z.boolean(),
  /** The caller's own address, the only place a test goes. */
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

/** What a failed test most likely means, for the sentence beside the raw code. */
export const MailTestHint = z.enum([
  "wrongSecret",
  "expiredSecret",
  "wrongTenant",
  "unknownApp",
  "accessDenied",
  "mailboxNotFound",
  "network",
]);
export type MailTestHint = z.infer<typeof MailTestHint>;

/**
 * Microsoft's own number (AADSTS…, at the start of the message) decides when
 * it is there; the OAuth error or Graph's code when it is not, which is all
 * the page has for a test made before it was opened.
 */
export function mailTestHint(code: string | null, message: string | null = null): MailTestHint | null {
  const number = /AADSTS(\d+)/.exec(message ?? "")?.[1];
  switch (number) {
    case "7000215":
      return "wrongSecret";
    case "7000222":
      return "expiredSecret";
    case "90002":
    case "900023":
      return "wrongTenant";
    case "700016":
      return "unknownApp";
  }
  switch (code) {
    case "TOKEN_invalid_client":
      return "wrongSecret";
    case "TOKEN_invalid_request":
    case "TOKEN_invalid_tenant":
      return "wrongTenant";
    case "TOKEN_unauthorized_client":
      return "unknownApp";
    case "ErrorAccessDenied":
    case "Authorization_RequestDenied":
      return "accessDenied";
    case "ErrorInvalidUser":
    case "ResourceNotFound":
    case "Request_ResourceNotFound":
    case "MailboxNotEnabledForRESTAPI":
    case "ErrorNonExistentMailbox":
      return "mailboxNotFound";
    case "NETWORK":
    case "TIMEOUT":
    case "TOKEN_NETWORK":
    case "TOKEN_TIMEOUT":
      return "network";
    default:
      return null;
  }
}
