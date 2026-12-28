/** ADR-0040 — the two things the mail module provides, by token, so the tests can put a fake Graph behind them. */
export const GRAPH_MAIL_CLIENT = Symbol("ecapital.mail.graphClient");
export const MAIL_SETTINGS = Symbol("ecapital.mail.settings");
