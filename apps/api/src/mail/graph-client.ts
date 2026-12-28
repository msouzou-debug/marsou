/**
 * ADR-0040 — the Microsoft Graph mail client: one token request, one send.
 *
 *   token  POST {login}/{tenant}/oauth2/v2.0/token, form-encoded,
 *          grant_type=client_credentials, scope https://graph.microsoft.com/.default.
 *          Answers { token_type, expires_in, access_token }, or
 *          { error, error_description, error_codes, trace_id, … }.
 *   send   POST {graph}/v1.0/users/{sender}/sendMail, JSON,
 *          { message: { subject, body: { contentType: "Text", content },
 *          toRecipients: [{ emailAddress: { address, name } }] },
 *          saveToSentItems: true }. Answers 202 with no body, or
 *          { error: { code, message } }.
 *
 * The rules it keeps:
 *
 *  - The access token is cached until five minutes before it expires, and a
 *    401 from sendMail throws the cached one away and asks once more. A
 *    second 401 is an answer, not a reason to loop.
 *  - What each answer costs the outbox row is decided here, once:
 *      2xx                        sent
 *      429                        try again after Retry-After
 *      401, 408, 5xx, no answer   try again on the backoff
 *      any other 4xx              refused for good (permanent)
 *    A token that cannot be had (a wrong or expired secret) is never the
 *    message's fault, so it is never permanent for the message.
 *  - **The secret and the access token never leave this class.** Every
 *    message that does leave — to the outbox row, to the settings page, to
 *    the log — has gone through `redact`, which removes both values and
 *    anything shaped like a bearer token or a form-encoded secret.
 *  - MSGRAPH_PROXY_URL, when set, carries these two hosts' requests and no
 *    others: the dispatcher is this client's own, not a global one, so the
 *    loopback calls to eFinance and eArchive never meet it.
 */
import { type Dispatcher, ProxyAgent, fetch as undiciFetch } from "undici";
import type { MailSettingsResolved } from "./mail-settings";

export const LOGIN_BASE_URL = "https://login.microsoftonline.com";
export const GRAPH_BASE_URL = "https://graph.microsoft.com";
export const GRAPH_SCOPE = "https://graph.microsoft.com/.default";
export const TOKEN_TIMEOUT_MS = 10_000;
export const SEND_TIMEOUT_MS = 15_000;
/** A cached token is renewed this long before Microsoft says it expires. */
export const TOKEN_REFRESH_MARGIN_MS = 5 * 60_000;
/** When a 429 carries no Retry-After. */
export const DEFAULT_RETRY_AFTER_MS = 60_000;
const MAX_MESSAGE = 500;

export interface MailMessage {
  to: string;
  toName?: string | null;
  subject: string;
  body: string;
}

export type GraphSendResult =
  | { outcome: "sent"; status: number }
  | {
      outcome: "failed";
      /** True: sending the same message again will not change the answer. */
      permanent: boolean;
      status: number | null;
      code: string;
      message: string;
      /** From a 429's Retry-After, in milliseconds. */
      retryAfterMs: number | null;
    };

export interface GraphMailClientOptions {
  loginBaseUrl?: string;
  graphBaseUrl?: string;
  tokenTimeoutMs?: number;
  sendTimeoutMs?: number;
  now?: () => number;
}

interface CachedToken {
  value: string;
  expiresAt: number;
}

interface Answer {
  status: number;
  headers: Headers;
  json: unknown;
  text: string;
}

class NoAnswer extends Error {
  constructor(readonly code: "TIMEOUT" | "NETWORK", message: string) {
    super(message);
  }
}

export class GraphMailClient {
  readonly configured: boolean;
  private readonly loginBaseUrl: string;
  private readonly graphBaseUrl: string;
  private readonly tokenTimeoutMs: number;
  private readonly sendTimeoutMs: number;
  private readonly now: () => number;
  private readonly dispatcher: Dispatcher | undefined;
  private cached: CachedToken | null = null;
  private inflight: Promise<CachedToken> | null = null;
  /** How many times a token was asked for. The tests read it; nothing else does. */
  tokenRequests = 0;

  constructor(
    private readonly settings: MailSettingsResolved,
    options: GraphMailClientOptions = {},
  ) {
    this.configured = settings.configured;
    this.loginBaseUrl = (options.loginBaseUrl ?? LOGIN_BASE_URL).replace(/\/+$/, "");
    this.graphBaseUrl = (options.graphBaseUrl ?? GRAPH_BASE_URL).replace(/\/+$/, "");
    this.tokenTimeoutMs = options.tokenTimeoutMs ?? TOKEN_TIMEOUT_MS;
    this.sendTimeoutMs = options.sendTimeoutMs ?? SEND_TIMEOUT_MS;
    this.now = options.now ?? Date.now;
    this.dispatcher = settings.proxyUrl ? new ProxyAgent(settings.proxyUrl) : undefined;
  }

  get sender(): string | null {
    return this.settings.sender;
  }

  get sendEnabled(): boolean {
    return this.settings.sendEnabled;
  }

  /** Send one message. Never throws: every outcome is a result. */
  async send(message: MailMessage): Promise<GraphSendResult> {
    if (!this.configured) {
      return failed(false, null, "NOT_CONFIGURED", "Microsoft Graph is not configured on this server");
    }
    try {
      let token = await this.token();
      let answer = await this.postMail(token, message);
      if (answer.status === 401) {
        // The token Microsoft gave us is not good any more (revoked, or the
        // clock is out). Throw it away and ask once more; a second 401 is an
        // answer.
        this.cached = null;
        token = await this.token();
        answer = await this.postMail(token, message);
      }
      return this.classify(answer);
    } catch (error) {
      if (error instanceof TokenFailure) return failed(false, error.status, error.code, this.redact(error.message));
      if (error instanceof NoAnswer) return failed(false, null, error.code, this.redact(error.message));
      return failed(false, null, "NETWORK", this.redact(messageOf(error)));
    }
  }

  /** Remove the secret, the access token and anything shaped like either. */
  redact(text: string): string {
    let out = text;
    for (const secret of [this.settings.clientSecret, this.cached?.value]) {
      if (secret && secret.length >= 4) out = out.split(secret).join("[redacted]");
    }
    out = out
      .replace(/eyJ[\w-]+\.[\w-]+\.[\w-]*/g, "[redacted]")
      .replace(/(bearer\s+)[^\s"',;]+/gi, "$1[redacted]")
      .replace(/(client_secret=)[^&\s"']+/gi, "$1[redacted]")
      .replace(/("?(?:access_token|client_secret)"?\s*[:=]\s*"?)[^"\s,}]+/gi, "$1[redacted]");
    return out.length > MAX_MESSAGE ? `${out.slice(0, MAX_MESSAGE)}…` : out;
  }

  // ------------------------------------------------------------- token --

  private async token(): Promise<string> {
    const cached = this.cached;
    if (cached && this.now() < cached.expiresAt - TOKEN_REFRESH_MARGIN_MS) return cached.value;
    if (!this.inflight) {
      this.inflight = this.fetchToken().finally(() => {
        this.inflight = null;
      });
    }
    const fresh = await this.inflight;
    return fresh.value;
  }

  private async fetchToken(): Promise<CachedToken> {
    this.tokenRequests += 1;
    const { tenantId, clientId, clientSecret } = this.settings;
    const body = new URLSearchParams({
      client_id: clientId ?? "",
      scope: GRAPH_SCOPE,
      client_secret: clientSecret ?? "",
      grant_type: "client_credentials",
    });
    let answer: Answer;
    try {
      answer = await this.call(
        `${this.loginBaseUrl}/${encodeURIComponent(tenantId ?? "")}/oauth2/v2.0/token`,
        { "Content-Type": "application/x-www-form-urlencoded", Accept: "application/json" },
        body.toString(),
        this.tokenTimeoutMs,
      );
    } catch (error) {
      if (error instanceof NoAnswer) throw new TokenFailure(`TOKEN_${error.code}`, error.message, null);
      throw error;
    }

    const json = answer.json as Record<string, unknown> | undefined;
    if (answer.status >= 200 && answer.status < 300 && json && typeof json.access_token === "string") {
      const seconds = Number(json.expires_in);
      const lifetime = Number.isFinite(seconds) && seconds > 0 ? seconds * 1000 : 3_600_000;
      const token = { value: json.access_token, expiresAt: this.now() + lifetime };
      this.cached = token;
      return token;
    }
    // AADSTS sentences run to several lines (trace id, correlation id,
    // timestamp); the first one says what is wrong.
    const code = typeof json?.error === "string" ? json.error : `HTTP_${answer.status}`;
    const description =
      typeof json?.error_description === "string" ? json.error_description.split(/\r?\n/)[0] : answer.text.slice(0, 200);
    throw new TokenFailure(`TOKEN_${code}`, description, answer.status);
  }

  // -------------------------------------------------------------- send --

  private postMail(token: string, message: MailMessage): Promise<Answer> {
    const recipient: { address: string; name?: string } = { address: message.to };
    if (message.toName) recipient.name = message.toName;
    const body = {
      message: {
        subject: message.subject,
        body: { contentType: "Text", content: message.body },
        toRecipients: [{ emailAddress: recipient }],
      },
      saveToSentItems: true,
    };
    return this.call(
      `${this.graphBaseUrl}/v1.0/users/${encodeURIComponent(this.settings.sender ?? "")}/sendMail`,
      { Authorization: `Bearer ${token}`, "Content-Type": "application/json", Accept: "application/json" },
      JSON.stringify(body),
      this.sendTimeoutMs,
    );
  }

  private classify(answer: Answer): GraphSendResult {
    if (answer.status >= 200 && answer.status < 300) return { outcome: "sent", status: answer.status };

    const envelope = (answer.json as { error?: { code?: unknown; message?: unknown } } | undefined)?.error;
    const code = typeof envelope?.code === "string" && envelope.code ? envelope.code : `HTTP_${answer.status}`;
    const message = this.redact(
      typeof envelope?.message === "string" ? envelope.message : answer.text.slice(0, 200) || `HTTP ${answer.status}`,
    );

    if (answer.status === 429) {
      return {
        outcome: "failed",
        permanent: false,
        status: 429,
        code,
        message,
        retryAfterMs: retryAfterMs(answer.headers.get("retry-after"), this.now()),
      };
    }
    const transient = answer.status === 401 || answer.status === 408 || answer.status >= 500 || answer.status < 400;
    return failed(!transient, answer.status, code, message);
  }

  // --------------------------------------------------------- transport --

  private async call(url: string, headers: Record<string, string>, body: string, timeoutMs: number): Promise<Answer> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await undiciFetch(url, {
        method: "POST",
        headers,
        body,
        signal: controller.signal,
        dispatcher: this.dispatcher,
      });
      const text = await response.text();
      return { status: response.status, headers: response.headers as unknown as Headers, json: readJson(text), text };
    } catch (error) {
      const aborted = controller.signal.aborted || (error instanceof Error && error.name === "AbortError");
      throw new NoAnswer(aborted ? "TIMEOUT" : "NETWORK", aborted ? `no answer within ${timeoutMs} ms` : messageOf(error));
    } finally {
      clearTimeout(timer);
    }
  }

  async close(): Promise<void> {
    await this.dispatcher?.close();
  }
}

class TokenFailure extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number | null,
  ) {
    super(message);
  }
}

function failed(permanent: boolean, status: number | null, code: string, message: string): GraphSendResult {
  return { outcome: "failed", permanent, status, code, message, retryAfterMs: null };
}

/** Retry-After is seconds, or an HTTP date. Missing or unreadable: a minute. */
export function retryAfterMs(header: string | null, now: number = Date.now()): number {
  if (!header) return DEFAULT_RETRY_AFTER_MS;
  const seconds = Number(header.trim());
  if (Number.isFinite(seconds) && seconds >= 0) return Math.round(seconds * 1000);
  const at = Date.parse(header);
  if (!Number.isNaN(at)) return Math.max(0, at - now);
  return DEFAULT_RETRY_AFTER_MS;
}

function readJson(text: string): unknown {
  if (!text) return undefined;
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

function messageOf(error: unknown): string {
  if (error instanceof Error) {
    const cause = (error as Error & { cause?: unknown }).cause;
    if (cause instanceof Error && cause.message) return cause.message;
    return error.message;
  }
  return String(error);
}
