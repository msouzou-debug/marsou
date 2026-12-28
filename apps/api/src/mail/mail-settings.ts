/**
 * ADR-0040 — what the seven MSGRAPH_* lines of /etc/ecapital/api.env mean.
 *
 * config.ts reads them as plain strings and never refuses a boot over them:
 * the server is meant to run, and to keep queueing e-mails, before IT has
 * made the app registration and before Marios has typed the secret in. This
 * file is where «unset», «blank» and the template's CHANGE-ME all become
 * «not placed», and where a value that is present but unusable (a tenant ID
 * that is not a GUID) becomes an issue the settings page names, instead of a
 * request to Microsoft that fails in a way nobody reads.
 *
 * The secret leaves this file only inside `MailSettingsResolved`, which the
 * Graph client takes and nothing else does. `publicView` is what may be
 * shown, and it has no field the secret could ride in.
 */
import { MAIL_SECRET_WARNING_DAYS, type MailSettingsIssue, nicosiaToday } from "@ecapital/shared";
import type { AppConfig } from "../config";

const GUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export interface MailSettingsResolved {
  /** All four connection values placed and well-formed. */
  configured: boolean;
  tenantId: string | null;
  clientId: string | null;
  sender: string | null;
  /** The secret itself. Read by GraphMailClient only. */
  clientSecret: string | null;
  secretExpires: string | null;
  sendEnabled: boolean;
  proxyUrl: string | null;
  issues: MailSettingsIssue[];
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

function validDate(value: string): boolean {
  if (!DATE.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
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

  if (tenantId && !GUID.test(tenantId)) issues.push("tenantIdNotGuid");
  if (clientId && !GUID.test(clientId)) issues.push("clientIdNotGuid");
  if (sender && !EMAIL.test(sender)) issues.push("senderNotEmail");

  let secretExpires = placed(env.MSGRAPH_SECRET_EXPIRES);
  if (secretExpires && !validDate(secretExpires)) {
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

  const connectionIssues = issues.filter((i) => i !== "secretExpiresNotDate");
  const configured = Boolean(tenantId && clientId && sender && clientSecret) && connectionIssues.length === 0;

  return {
    configured,
    tenantId,
    clientId,
    sender,
    clientSecret,
    secretExpires,
    sendEnabled: switchedOn(env.MSGRAPH_SEND_ENABLED),
    proxyUrl,
    issues,
  };
}

/** Whole days from `today` to `date`, both YYYY-MM-DD. */
export function daysBetween(today: string, date: string): number {
  const a = Date.parse(`${today}T00:00:00Z`);
  const b = Date.parse(`${date}T00:00:00Z`);
  return Math.round((b - a) / 86_400_000);
}

/** The part of the settings the page may show. No secret, no proxy address. */
export function publicView(settings: MailSettingsResolved, now: Date = new Date()) {
  const days = settings.secretExpires ? daysBetween(nicosiaToday(now), settings.secretExpires) : null;
  return {
    configured: settings.configured,
    tenantId: settings.tenantId,
    clientId: settings.clientId,
    sender: settings.sender,
    secretSet: settings.clientSecret !== null,
    secretExpires: settings.secretExpires,
    secretExpiresInDays: days,
    secretExpiryWarning: days !== null && days <= MAIL_SECRET_WARNING_DAYS,
    sendEnabled: settings.sendEnabled,
    proxySet: settings.proxyUrl !== null,
    issues: settings.issues,
  };
}
