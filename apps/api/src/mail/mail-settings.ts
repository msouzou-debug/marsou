/**
 * ADR-0040 — what the seven MSGRAPH_* lines of /etc/ecapital/api.env mean.
 * Since ADR-0041 they are the fallback: they count while nothing has been
 * saved on the e-mail page (mail-connection.ts).
 *
 * config.ts reads them as plain strings and never refuses a boot over them:
 * the server is meant to run, and to keep queueing e-mails, before IT has
 * made the app registration and before anybody has entered the secret. This
 * file is where «unset», «blank» and the template's CHANGE-ME all become
 * «not placed», and where a value that is present but unusable (a tenant ID
 * that is not a GUID) becomes an issue the settings page names, instead of a
 * request to Microsoft that fails in a way nobody reads.
 *
 * The secret leaves this file only inside `MailSettingsResolved`, which the
 * Graph client takes and nothing else does. `publicView` is what may be
 * shown, and it has no field the secret could ride in.
 */
import {
  MAIL_SECRET_WARNING_DAYS,
  type MailConnectionSource,
  type MailSettingsIssue,
  calendarDaysBetween,
  checkProxyUrl,
  isCalendarDate,
  isGuid,
  isMailAddress,
  nicosiaToday,
} from "@ecapital/shared";
import type { AppConfig } from "../config";

export interface MailSettingsResolved {
  /** Saved on the page, the server's env file, or neither. */
  source: MailConnectionSource;
  /** All four connection values placed and well-formed. */
  configured: boolean;
  tenantId: string | null;
  clientId: string | null;
  sender: string | null;
  /** The secret itself. Read by GraphMailClient only. */
  clientSecret: string | null;
  secretSet: boolean;
  /** One is stored and this server's key does not open it. */
  secretUnreadable: boolean;
  secretExpires: string | null;
  sendEnabled: boolean;
  proxyUrl: string | null;
  issues: MailSettingsIssue[];
  /** `mail_connection.connection_revision`: what a test proves. Null for the env file's values. */
  revision: number | null;
}

/** Unset, blank and CHANGE-ME are the same thing: not placed yet. */
export function placed(value: string | undefined): string | null {
  const trimmed = value?.trim();
  if (!trimmed || trimmed.toUpperCase() === "CHANGE-ME") return null;
  return trimmed;
}

function switchedOn(value: string | undefined): boolean {
  const v = value?.trim().toLowerCase();
  return v === "1" || v === "true";
}

type MailEnv = Pick<
  AppConfig,
  | "MSGRAPH_TENANT_ID"
  | "MSGRAPH_CLIENT_ID"
  | "MSGRAPH_CLIENT_SECRET"
  | "MSGRAPH_SENDER"
  | "MSGRAPH_SECRET_EXPIRES"
  | "MSGRAPH_SEND_ENABLED"
  | "MSGRAPH_PROXY_URL"
>;

export function resolveMailSettings(env: MailEnv): MailSettingsResolved {
  const issues: MailSettingsIssue[] = [];
  const tenantId = placed(env.MSGRAPH_TENANT_ID);
  const clientId = placed(env.MSGRAPH_CLIENT_ID);
  const sender = placed(env.MSGRAPH_SENDER);
  const clientSecret = placed(env.MSGRAPH_CLIENT_SECRET);

  if (tenantId && !isGuid(tenantId)) issues.push("tenantIdNotGuid");
  if (clientId && !isGuid(clientId)) issues.push("clientIdNotGuid");
  if (sender && !isMailAddress(sender)) issues.push("senderNotEmail");

  let secretExpires = placed(env.MSGRAPH_SECRET_EXPIRES);
  if (secretExpires && !isCalendarDate(secretExpires)) {
    issues.push("secretExpiresNotDate");
    secretExpires = null;
  }

  let proxyUrl = placed(env.MSGRAPH_PROXY_URL);
  if (proxyUrl) {
    try {
      const url = new URL(proxyUrl);
      if (url.protocol !== "http:" && url.protocol !== "https:") throw new Error("scheme");
    } catch {
      issues.push("proxyUrlNotValid");
      proxyUrl = null;
    }
  }

  const placedAny = Boolean(tenantId || clientId || sender || clientSecret);
  const connectionIssues = issues.filter((i) => i !== "secretExpiresNotDate");
  const configured = Boolean(tenantId && clientId && sender && clientSecret) && connectionIssues.length === 0;

  return {
    source: placedAny ? "server" : "none",
    configured,
    tenantId,
    clientId,
    sender,
    clientSecret,
    secretSet: clientSecret !== null,
    secretUnreadable: false,
    secretExpires,
    sendEnabled: switchedOn(env.MSGRAPH_SEND_ENABLED),
    proxyUrl,
    issues,
    revision: null,
  };
}

/**
 * The part of the settings the page may show. No secret, and no proxy address
 * with a user name or a password in it, which only the env file can hold.
 */
export function publicView(settings: MailSettingsResolved, now: Date = new Date()) {
  const days = settings.secretExpires ? calendarDaysBetween(nicosiaToday(now), settings.secretExpires) : null;
  return {
    source: settings.source,
    configured: settings.configured,
    tenantId: settings.tenantId,
    clientId: settings.clientId,
    sender: settings.sender,
    secretSet: settings.secretSet,
    secretUnreadable: settings.secretUnreadable,
    secretExpires: settings.secretExpires,
    secretExpiresInDays: days,
    secretExpiryWarning: days !== null && days <= MAIL_SECRET_WARNING_DAYS,
    sendEnabled: settings.sendEnabled,
    proxySet: settings.proxyUrl !== null,
    proxyUrl: settings.proxyUrl && "origin" in checkProxyUrl(settings.proxyUrl) ? settings.proxyUrl : null,
    issues: settings.issues,
  };
}
