import type { GraphMailClient } from "./graph-client";
import type { MailSettingsResolved } from "./mail-settings";

/**
 * ADR-0040, ADR-0041 — how a Graph client is made from a set of values. By
 * token, so the tests can put a fake Graph behind it; the application's own is
 * `new GraphMailClient(settings)`.
 */
export type GraphClientFactory = (settings: MailSettingsResolved) => GraphMailClient;
export const GRAPH_CLIENT_FACTORY = Symbol("ecapital.mail.graphClientFactory");
