import { type IncomingMessage, type Server, type ServerResponse, createServer } from "node:http";
import { type AddressInfo, connect } from "node:net";

/**
 * A fake Microsoft identity platform and Microsoft Graph, in-process, on a
 * free loopback port (ADR-0040). It answers the two requests eCapital makes
 * the way Microsoft documents them:
 *
 *   POST /{tenant}/oauth2/v2.0/token   form-encoded client credentials →
 *     { token_type, expires_in, access_token }, or 401
 *     { error: "invalid_client", error_description: "AADSTS7000215: …" }
 *   POST /v1.0/users/{sender}/sendMail  JSON → 202, no body, or
 *     { error: { code, message } }
 *
 * What it answers is chosen by the recipient address, so one queue can hold
 * every case at once: `reject` → 400 ErrorInvalidRecipients, `throttle` →
 * 429 with Retry-After, `flaky` → 503, `slow` → no answer for a while,
 * `echo` → a 400 whose message repeats the Authorization header (to prove
 * the client redacts what Graph sends back). Anything else is accepted.
 *
 * The values below are test values. They are not, and do not look like,
 * anything Entra ID issues.
 */
export const FAKE_TENANT = "00000000-0000-4000-8000-000000000001";
export const FAKE_CLIENT_ID = "00000000-0000-4000-8000-000000000002";
export const FAKE_SECRET = "fake-graph-secret-for-tests-only-0123";
export const FAKE_SENDER = "ecapital-noreply@ecapital.test";

export interface SentMail {
  sender: string;
  authorization: string;
  body: {
    message: {
      subject: string;
      body: { contentType: string; content: string };
      toRecipients: { emailAddress: { address: string; name?: string } }[];
    };
    saveToSentItems: boolean;
  };
}

export interface FakeGraph {
  url: string;
  sent: SentMail[];
  tokenRequests: { tenant: string; form: URLSearchParams }[];
  /** Tokens the fake will refuse with 401 from now on. */
  revoke(): void;
  /** Seconds the next tokens live. */
  tokenLifetime: number;
  retryAfter: string;
  slowMs: number;
  close(): Promise<void>;
}

function readBody(req: IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

function json(res: ServerResponse, status: number, body: unknown, headers: Record<string, string> = {}): void {
  res.writeHead(status, { "content-type": "application/json", ...headers });
  res.end(JSON.stringify(body));
}

export async function startFakeGraph(): Promise<FakeGraph> {
  let issued = 0;
  const valid = new Set<string>();
  const state = {
    sent: [] as SentMail[],
    tokenRequests: [] as { tenant: string; form: URLSearchParams }[],
    tokenLifetime: 3599,
    retryAfter: "120",
    slowMs: 2_000,
  };

  const server: Server = createServer((req, res) => {
    void (async () => {
      const url = new URL(req.url ?? "/", "http://fake");
      const raw = await readBody(req);

      const token = /^\/([^/]+)\/oauth2\/v2\.0\/token$/.exec(url.pathname);
      if (req.method === "POST" && token) {
        const form = new URLSearchParams(raw);
        state.tokenRequests.push({ tenant: decodeURIComponent(token[1]), form });
        if (form.get("grant_type") !== "client_credentials" || form.get("scope") !== "https://graph.microsoft.com/.default") {
          return json(res, 400, { error: "invalid_request", error_description: "AADSTS900144: bad request" });
        }
        if (form.get("client_id") !== FAKE_CLIENT_ID || form.get("client_secret") !== FAKE_SECRET) {
          // Repeats what it was sent, as a careless server might: the client
          // must not pass it on.
          return json(res, 401, {
            error: "invalid_client",
            error_description: `AADSTS7000215: Invalid client secret provided (${form.get("client_secret")}).\r\nTrace ID: 1\r\nCorrelation ID: 2`,
            error_codes: [7000215],
            trace_id: "1",
            correlation_id: "2",
          });
        }
        issued += 1;
        const value = `fake-access-token-${issued}-${Date.now()}`;
        valid.add(value);
        return json(res, 200, { token_type: "Bearer", expires_in: state.tokenLifetime, access_token: value });
      }

      const send = /^\/v1\.0\/users\/([^/]+)\/sendMail$/.exec(url.pathname);
      if (req.method === "POST" && send) {
        const authorization = req.headers.authorization ?? "";
        const bearerToken = authorization.replace(/^Bearer /, "");
        if (!valid.has(bearerToken)) {
          return json(res, 401, { error: { code: "InvalidAuthenticationToken", message: "Access token has expired or is not yet valid." } });
        }
        const body = JSON.parse(raw) as SentMail["body"];
        const to = body.message.toRecipients[0]?.emailAddress.address ?? "";
        if (to.includes("slow")) {
          await new Promise((r) => setTimeout(r, state.slowMs));
        }
        if (to.includes("reject")) {
          return json(res, 400, { error: { code: "ErrorInvalidRecipients", message: "At least one recipient is not valid." } });
        }
        if (to.includes("throttle")) {
          return json(res, 429, { error: { code: "ApplicationThrottled", message: "Too many requests." } }, { "retry-after": state.retryAfter });
        }
        if (to.includes("flaky")) {
          return json(res, 503, { error: { code: "ServiceUnavailable", message: "Try again later." } });
        }
        if (to.includes("echo")) {
          return json(res, 400, { error: { code: "ErrorEcho", message: `You sent: ${authorization}` } });
        }
        state.sent.push({ sender: decodeURIComponent(send[1]), authorization, body });
        res.writeHead(202);
        return res.end();
      }

      json(res, 404, { error: { code: "NotFound", message: "no route" } });
    })().catch(() => {
      if (!res.headersSent) res.writeHead(500);
      res.end();
    });
  });

  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;

  return Object.assign(state, {
    url: `http://127.0.0.1:${port}`,
    revoke: () => valid.clear(),
    close: () =>
      new Promise<void>((resolve) => {
        server.closeAllConnections();
        server.close(() => resolve());
      }),
  });
}

/** A forward proxy that only tunnels (CONNECT), and says where it was asked to go. */
export async function startFakeProxy(): Promise<{ url: string; connects: string[]; close(): Promise<void> }> {
  const connects: string[] = [];
  const sockets = new Set<{ destroy(): void }>();
  const server = createServer((_req, res) => {
    res.writeHead(405);
    res.end();
  });
  server.on("connect", (req: IncomingMessage, client, head: Buffer) => {
    connects.push(req.url ?? "");
    sockets.add(client);
    const [host, port] = (req.url ?? "").split(":");
    const upstream = connect(Number(port), host, () => {
      client.write("HTTP/1.1 200 Connection Established\r\n\r\n");
      if (head.length) upstream.write(head);
      upstream.pipe(client);
      client.pipe(upstream);
    });
    sockets.add(upstream);
    upstream.on("error", () => client.destroy());
    client.on("error", () => upstream.destroy());
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;
  return {
    url: `http://127.0.0.1:${port}`,
    connects,
    close: () =>
      new Promise<void>((resolve) => {
        for (const socket of sockets) socket.destroy();
        server.closeAllConnections();
        server.close(() => resolve());
      }),
  };
}
