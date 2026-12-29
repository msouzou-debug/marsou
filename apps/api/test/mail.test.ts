import { Logger, type INestApplication } from "@nestjs/common";
import { Test } from "@nestjs/testing";
import { Client } from "pg";
import request from "supertest";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppModule } from "../src/app.module";
import { CONFIG, loadConfig } from "../src/config";
import { GraphMailClient } from "../src/mail/graph-client";
import { MailService } from "../src/mail/mail.service";
import { type MailSettingsResolved, resolveMailSettings } from "../src/mail/mail-settings";
import { GRAPH_CLIENT_FACTORY } from "../src/mail/mail-tokens";
import { USERS, bearer, tokenFor, withoutTimers } from "./app";
import {
  FAKE_CLIENT_ID,
  FAKE_SECRET,
  FAKE_SENDER,
  FAKE_TENANT,
  type FakeGraph,
  startFakeGraph,
  startFakeProxy,
} from "./graph-fake";

/**
 * ADR-0040 — the Microsoft Graph connection, the outbox sender and the
 * settings page's read, test and retry, against a fake Microsoft on the
 * loopback. The connection here comes from the MSGRAPH_* variables, which is
 * ADR-0041's fallback; mail-connection.test.ts has the one saved on the page.
 * Nothing here is a real tenant, application or secret.
 */

const CONFIGURED = {
  MSGRAPH_TENANT_ID: FAKE_TENANT,
  MSGRAPH_CLIENT_ID: FAKE_CLIENT_ID,
  MSGRAPH_CLIENT_SECRET: FAKE_SECRET,
  MSGRAPH_SENDER: FAKE_SENDER,
  MSGRAPH_SECRET_EXPIRES: "2099-01-01",
};

const NOT_CONFIGURED = {
  MSGRAPH_TENANT_ID: "",
  MSGRAPH_CLIENT_ID: "CHANGE-ME",
  MSGRAPH_CLIENT_SECRET: "CHANGE-ME",
  MSGRAPH_SENDER: "",
  MSGRAPH_SEND_ENABLED: "0",
};

interface Built {
  app: INestApplication;
  mail: MailService;
  tokenRequests(): number;
}

async function build(env: Record<string, string>, graph: FakeGraph): Promise<Built> {
  const config = loadConfig({ ...process.env, ...env });
  let client: GraphMailClient | undefined;
  const moduleRef = await Test.createTestingModule({ imports: [AppModule] })
    .overrideProvider(CONFIG)
    .useValue(config)
    .overrideProvider(GRAPH_CLIENT_FACTORY)
    .useValue((settings: MailSettingsResolved) => {
      client = new GraphMailClient(settings, { loginBaseUrl: graph.url, graphBaseUrl: graph.url, sendTimeoutMs: 500 });
      return client;
    })
    .compile();
  const app = moduleRef.createNestApplication({ logger: false });
  await app.init();
  withoutTimers(app);
  return {
    app,
    mail: app.get(MailService),
    /** Token requests of the client in use; none before anything has been sent. */
    tokenRequests: () => client?.tokenRequests ?? 0,
  };
}

describe("e-mail through Microsoft Graph (ADR-0040)", () => {
  let graph: FakeGraph;
  let owner: Client;
  const apps: INestApplication[] = [];
  const logged: string[] = [];

  beforeAll(async () => {
    graph = await startFakeGraph();
    owner = new Client({ connectionString: process.env.MIGRATION_DATABASE_URL });
    await owner.connect();
    // Nothing saved on the page: the variables count (ADR-0041).
    await owner.query("delete from ecapital.mail_connection");
    // Every line any logger writes, for the «never in the logs» test.
    for (const level of ["log", "warn", "error", "debug", "verbose"] as const) {
      vi.spyOn(Logger.prototype, level).mockImplementation(function (...args: unknown[]) {
        logged.push(args.map(String).join(" "));
      });
    }
  });
  afterAll(async () => {
    vi.restoreAllMocks();
    for (const app of apps) await app.close();
    await owner.end();
    await graph.close();
  });

  async function queue(to: string, tag: string): Promise<string> {
    const { rows } = await owner.query<{ id: string }>(
      `select ecapital.queue_email(null, $1, 'Δοκιμή', $2, $3, 'Κείμενο στα ελληνικά.', 'Text in English.', 'mail_test', null) as id`,
      [to, `Θέμα ${tag}`, `Subject ${tag}`],
    );
    return rows[0].id;
  }

  async function row(id: string) {
    const { rows } = await owner.query(
      `select sent_at, failed_at, attempts, last_error_code, error, next_attempt_at
         from ecapital.email_outbox where id = $1`,
      [id],
    );
    return rows[0] as {
      sent_at: Date | null;
      failed_at: Date | null;
      attempts: number;
      last_error_code: string | null;
      error: string | null;
      next_attempt_at: Date;
    };
  }

  // ------------------------------------------------------ not configured --

  describe("not configured", () => {
    let built: Built;
    beforeAll(async () => {
      built = await build(NOT_CONFIGURED, graph);
      apps.push(built.app);
    });

    it("says so on the settings page, and shows no secret", async () => {
      const token = await tokenFor(built.app, USERS.admin);
      const res = await request(built.app.getHttpServer()).get("/admin/mail").set(bearer(token));
      expect(res.status).toBe(200);
      expect(res.body).toMatchObject({
        configured: false,
        tenantId: null,
        clientId: null,
        sender: null,
        source: "none",
        secretSet: false,
        sendEnabled: false,
        sendBlockedBy: "notStored",
      });
      expect(res.body.counts.pending).toBeGreaterThanOrEqual(0);
    });

    it("refuses the test e-mail with a sentence, and sends nothing", async () => {
      const token = await tokenFor(built.app, USERS.admin);
      const before = graph.sent.length;
      const res = await request(built.app.getHttpServer()).post("/admin/mail/test").set(bearer(token));
      expect(res.status).toBe(409);
      expect(res.body.key).toBe("errors.mailNotConfigured");
      expect(graph.sent.length).toBe(before);
    });

    it("claims nothing: a queued e-mail stays exactly as it was", async () => {
      const id = await queue("held@ecapital.test", "held");
      const before = await row(id);
      const pass = await built.mail.drain({ ids: [id] });
      expect(pass.claimed).toBe(0);
      const after = await row(id);
      expect(after).toEqual(before);
      expect(after.attempts).toBe(0);
    });
  });

  // ------------------------------------- configured, sending switched off --

  describe("configured, MSGRAPH_SEND_ENABLED off", () => {
    let built: Built;
    beforeAll(async () => {
      built = await build({ ...CONFIGURED, MSGRAPH_SEND_ENABLED: "0" }, graph);
      apps.push(built.app);
    });

    it("shows the non-secret values as they are, and only whether the secret is set", async () => {
      const token = await tokenFor(built.app, USERS.admin);
      const res = await request(built.app.getHttpServer()).get("/admin/mail").set(bearer(token));
      expect(res.status).toBe(200);
      expect(res.body).toMatchObject({
        source: "server",
        configured: true,
        tenantId: FAKE_TENANT,
        clientId: FAKE_CLIENT_ID,
        sender: FAKE_SENDER,
        secretSet: true,
        secretExpires: "2099-01-01",
        secretExpiryWarning: false,
        sendEnabled: false,
        proxySet: false,
        issues: [],
      });
      expect(res.text).not.toContain(FAKE_SECRET);
    });

    it("sends the test e-mail to the administrator's own address", async () => {
      const token = await tokenFor(built.app, USERS.admin);
      const before = graph.sent.length;
      const res = await request(built.app.getHttpServer()).post("/admin/mail/test").set(bearer(token));
      expect(res.status).toBe(200);
      expect(res.body).toMatchObject({ ok: true, to: USERS.admin, status: 202, code: null });
      expect(graph.sent.length).toBe(before + 1);
      const mail = graph.sent[graph.sent.length - 1];
      expect(mail.sender).toBe(FAKE_SENDER);
      expect(mail.body.saveToSentItems).toBe(true);
      expect(mail.body.message.body.contentType).toBe("Text");
      expect(mail.body.message.toRecipients).toEqual([{ emailAddress: { address: USERS.admin, name: expect.any(String) } }]);
      expect(mail.body.message.subject).toBe("eCapital — δοκιμαστικό μήνυμα");
      expect(res.text).not.toMatch(/fake-access-token/);
    });

    it("leaves the queue untouched", async () => {
      const id = await queue("waiting@ecapital.test", "waiting");
      const before = await row(id);
      const pass = await built.mail.drain({ ids: [id] });
      expect(pass).toEqual({ claimed: 0, sent: 0, failed: 0, skipped: 0, retrying: 0 });
      expect(await row(id)).toEqual(before);
    });

    it("is closed to every role but the administrator and IT", async () => {
      const server = built.app.getHttpServer();
      for (const user of [USERS.estatesNicosia, USERS.auditor, USERS.engineerLarnaca, USERS.finance]) {
        const token = await tokenFor(built.app, user);
        expect((await request(server).get("/admin/mail").set(bearer(token))).status).toBe(403);
        expect((await request(server).post("/admin/mail/test").set(bearer(token))).status).toBe(403);
      }
      expect((await request(server).get("/admin/mail")).status).toBe(401);
    });
  });

  // ---------------------------------------------- configured and sending --

  describe("configured and sending", () => {
    let built: Built;
    beforeAll(async () => {
      built = await build({ ...CONFIGURED, MSGRAPH_SEND_ENABLED: "1" }, graph);
      apps.push(built.app);
    });
    afterEach(() => {
      graph.retryAfter = "120";
    });

    it("sends in Greek, marks it sent, and asks for one token for several e-mails", async () => {
      const a = await queue("one@ecapital.test", "a");
      const b = await queue("two@ecapital.test", "b");
      const tokensBefore = built.tokenRequests();
      const pass = await built.mail.drain({ ids: [a, b] });
      expect(pass).toEqual({ claimed: 2, sent: 2, failed: 0, skipped: 0, retrying: 0 });
      expect(built.tokenRequests() - tokensBefore).toBeLessThanOrEqual(1);
      const mail = graph.sent.find((m) => m.body.message.toRecipients[0].emailAddress.address === "one@ecapital.test");
      expect(mail?.body.message.subject).toBe("Θέμα a");
      expect(mail?.body.message.body.content).toBe("Κείμενο στα ελληνικά.");
      const stored = await row(a);
      expect(stored.sent_at).not.toBeNull();
      expect(stored.attempts).toBe(1);
      // Sent once: a second pass does not send it again.
      expect((await built.mail.drain({ ids: [a] })).claimed).toBe(0);
    });

    it("on a 401 throws the token away, asks for a new one once, and sends", async () => {
      const id = await queue("after-revoke@ecapital.test", "revoke");
      await built.mail.drain({ ids: [await queue("warm@ecapital.test", "warm")] });
      graph.revoke();
      const tokensBefore = built.tokenRequests();
      const pass = await built.mail.drain({ ids: [id] });
      expect(pass.sent).toBe(1);
      expect(built.tokenRequests() - tokensBefore).toBe(1);
      expect((await row(id)).sent_at).not.toBeNull();
    });

    it("a permanent 4xx is failed with Graph's code and not tried again", async () => {
      const id = await queue("reject@ecapital.test", "reject");
      const pass = await built.mail.drain({ ids: [id] });
      expect(pass.failed).toBe(1);
      const stored = await row(id);
      expect(stored.failed_at).not.toBeNull();
      expect(stored.sent_at).toBeNull();
      expect(stored.last_error_code).toBe("ErrorInvalidRecipients");
      expect(stored.attempts).toBe(1);
      expect((await built.mail.drain({ ids: [id] })).claimed).toBe(0);
    });

    it("a 5xx or a timeout goes back on the backoff, never dropped", async () => {
      const flaky = await queue("flaky@ecapital.test", "flaky");
      const slow = await queue("slow@ecapital.test", "slow");
      const started = Date.now();
      const pass = await built.mail.drain({ ids: [flaky, slow] });
      expect(pass.retrying).toBe(2);
      for (const [id, code] of [
        [flaky, "ServiceUnavailable"],
        [slow, "TIMEOUT"],
      ] as const) {
        const stored = await row(id);
        expect(stored.failed_at).toBeNull();
        expect(stored.sent_at).toBeNull();
        expect(stored.attempts).toBe(1);
        expect(stored.last_error_code).toBe(code);
        // First retry: one minute out.
        const wait = stored.next_attempt_at.getTime() - started;
        expect(wait).toBeGreaterThan(50_000);
        expect(wait).toBeLessThan(75_000);
      }
    });

    it("a 429 waits as long as Retry-After says, and releases the rest of the batch untried", async () => {
      graph.retryAfter = "300";
      const throttled = await queue("throttle@ecapital.test", "throttle");
      const behind = await queue("behind@ecapital.test", "behind");
      const started = Date.now();
      const pass = await built.mail.drain({ ids: [throttled, behind] });
      expect(pass).toMatchObject({ claimed: 2, sent: 0, retrying: 1 });

      const first = await row(throttled);
      expect(first.last_error_code).toBe("ApplicationThrottled");
      expect(first.attempts).toBe(1);
      const wait = first.next_attempt_at.getTime() - started;
      expect(wait).toBeGreaterThan(290_000);
      expect(wait).toBeLessThan(320_000);

      const second = await row(behind);
      expect(second.attempts).toBe(0);
      expect(second.last_error_code).toBeNull();
      expect(second.next_attempt_at.getTime()).toBe(first.next_attempt_at.getTime());
    });

    it("lists failures on the settings page, and «Επανάληψη» puts one back", async () => {
      const id = await queue("reject-then-retry@ecapital.test", "requeue");
      await built.mail.drain({ ids: [id] });
      const token = await tokenFor(built.app, USERS.admin);
      const server = built.app.getHttpServer();

      const page = await request(server).get("/admin/mail").set(bearer(token));
      expect(page.status).toBe(200);
      expect(page.body.counts.failed).toBeGreaterThanOrEqual(1);
      const listed = page.body.failures.find((f: { id: string }) => f.id === id);
      expect(listed).toMatchObject({ state: "failed", lastErrorCode: "ErrorInvalidRecipients", attempts: 1 });

      const retried = await request(server).post(`/admin/mail/outbox/${id}/retry`).set(bearer(token));
      expect(retried.status).toBe(200);
      expect(retried.body).toMatchObject({ id, state: "retrying", attempts: 1, failedAt: null });
      const stored = await row(id);
      expect(stored.failed_at).toBeNull();
      expect(stored.next_attempt_at.getTime()).toBeLessThanOrEqual(Date.now());

      // Somebody else may not; a sent e-mail is not sent twice; nonsense is 404.
      const estates = await tokenFor(built.app, USERS.estatesNicosia);
      expect((await request(server).post(`/admin/mail/outbox/${id}/retry`).set(bearer(estates))).status).toBe(403);
      const sentId = await queue("fine@ecapital.test", "fine");
      await built.mail.drain({ ids: [sentId] });
      const again = await request(server).post(`/admin/mail/outbox/${sentId}/retry`).set(bearer(token));
      expect(again.status).toBe(422);
      expect(again.body.key).toBe("errors.mailAlreadySent");
      expect((await request(server).post("/admin/mail/outbox/not-a-uuid/retry").set(bearer(token))).status).toBe(404);
    });

    it("skips a message older than seven days, shows it, and «Επανάληψη» sends it after all", async () => {
      const old = await queue("old@ecapital.test", "old");
      const recent = await queue("recent@ecapital.test", "recent");
      const leased = await queue("leased@ecapital.test", "leased");
      await owner.query("update ecapital.email_outbox set created_at = now() - interval '7 days 1 hour' where id = $1", [old]);
      await owner.query("update ecapital.email_outbox set created_at = now() - interval '6 days 23 hours' where id = $1", [recent]);
      // Old, but not due: a retry's wait or another pass's lease is left alone.
      await owner.query(
        "update ecapital.email_outbox set created_at = now() - interval '30 days', next_attempt_at = now() + interval '10 minutes' where id = $1",
        [leased],
      );
      const pass = await built.mail.drain({ ids: [old, recent, leased] });
      expect(pass).toEqual({ claimed: 1, sent: 1, failed: 0, skipped: 1, retrying: 0 });
      const addressed = (to: string) =>
        graph.sent.filter((m) => m.body.message.toRecipients[0].emailAddress.address === to).length;
      expect(addressed("old@ecapital.test")).toBe(0);
      expect(addressed("recent@ecapital.test")).toBe(1);
      expect(await row(old)).toMatchObject({ sent_at: null, failed_at: null, attempts: 0 });
      const { rows: untouched } = await owner.query("select skipped_at from ecapital.email_outbox where id = $1", [leased]);
      expect(untouched[0].skipped_at).toBeNull();

      const token = await tokenFor(built.app, USERS.admin);
      const server = built.app.getHttpServer();
      const page = await request(server).get("/admin/mail").set(bearer(token));
      expect(page.body.counts.skipped).toBeGreaterThanOrEqual(1);
      const listed = page.body.failures.find((f: { id: string }) => f.id === old);
      expect(listed).toMatchObject({ state: "skipped", failedAt: null, nextAttemptAt: null });
      expect(listed.skippedAt).not.toBeNull();

      // Skipped once: a second pass leaves it.
      expect((await built.mail.drain({ ids: [old] })).skipped).toBe(0);
      expect((await request(server).post(`/admin/mail/outbox/${old}/retry`).set(bearer(token))).status).toBe(200);
      expect(await built.mail.drain({ ids: [old] })).toMatchObject({ sent: 1, skipped: 0 });
      expect(addressed("old@ecapital.test")).toBe(1);
    });

    it("the requeue function refuses anybody but the administrator, in the database too", async () => {
      const id = await queue("reject-db@ecapital.test", "db");
      await built.mail.drain({ ids: [id] });
      const app = new Client({ connectionString: process.env.DATABASE_URL });
      await app.connect();
      try {
        await app.query("begin");
        await app.query("select set_config('app.roles', 'estates_head', true)");
        const { rows } = await app.query("select ecapital.email_outbox_requeue($1) as ok", [id]);
        expect(rows[0].ok).toBe(false);
        // And the application role writes no outbox row directly.
        await expect(app.query("update ecapital.email_outbox set failed_at = null where id = $1", [id])).resolves.toMatchObject({
          rowCount: 0,
        });
        await app.query("rollback");
      } finally {
        await app.end();
      }
      expect((await row(id)).failed_at).not.toBeNull();
    });

    it("never lets the secret or an access token into a response, a row or a log line", async () => {
      // Graph repeats the Authorization header back in its error message.
      const echo = await queue("echo@ecapital.test", "echo");
      await built.mail.drain({ ids: [echo] });
      const stored = await row(echo);
      expect(stored.last_error_code).toBe("ErrorEcho");
      expect(stored.error).toContain("[redacted]");
      expect(stored.error).not.toMatch(/fake-access-token/);

      const token = await tokenFor(built.app, USERS.admin);
      const page = await request(built.app.getHttpServer()).get("/admin/mail").set(bearer(token));
      expect(page.text).not.toContain(FAKE_SECRET);
      expect(page.text).not.toMatch(/fake-access-token/);

      const everything = logged.join("\n");
      expect(everything).not.toContain(FAKE_SECRET);
      expect(everything).not.toMatch(/fake-access-token/);
    });
  });

  // -------------------------------------------------------- wrong secret --

  describe("a wrong secret", () => {
    let built: Built;
    beforeAll(async () => {
      built = await build({ ...CONFIGURED, MSGRAPH_CLIENT_SECRET: "wrong-secret-for-the-fake-0000", MSGRAPH_SEND_ENABLED: "1" }, graph);
      apps.push(built.app);
    });

    it("the test answers with the token error, redacted, and the queue waits instead of failing", async () => {
      const token = await tokenFor(built.app, USERS.admin);
      const res = await request(built.app.getHttpServer()).post("/admin/mail/test").set(bearer(token));
      expect(res.status).toBe(200);
      expect(res.body).toMatchObject({ ok: false, status: 401, code: "TOKEN_invalid_client" });
      expect(res.body.message).toMatch(/^AADSTS7000215/);
      expect(res.text).not.toContain("wrong-secret-for-the-fake-0000");

      const id = await queue("waits@ecapital.test", "token");
      await built.mail.drain({ ids: [id] });
      const stored = await row(id);
      expect(stored.failed_at).toBeNull();
      expect(stored.last_error_code).toBe("TOKEN_invalid_client");
      expect(stored.error).not.toContain("wrong-secret-for-the-fake-0000");
      expect(logged.join("\n")).not.toContain("wrong-secret-for-the-fake-0000");
    });
  });
});

// ------------------------------------------------------------ the client --

describe("GraphMailClient", () => {
  let graph: FakeGraph;
  beforeAll(async () => {
    graph = await startFakeGraph();
  });
  afterAll(async () => {
    await graph.close();
  });

  const settings = () =>
    resolveMailSettings({
      MSGRAPH_TENANT_ID: FAKE_TENANT,
      MSGRAPH_CLIENT_ID: FAKE_CLIENT_ID,
      MSGRAPH_CLIENT_SECRET: FAKE_SECRET,
      MSGRAPH_SENDER: FAKE_SENDER,
      MSGRAPH_SECRET_EXPIRES: undefined,
      MSGRAPH_SEND_ENABLED: undefined,
      MSGRAPH_PROXY_URL: undefined,
    });

  it("caches the token until five minutes before it expires", async () => {
    let clock = 1_000_000;
    graph.tokenLifetime = 3600;
    const client = new GraphMailClient(settings(), { loginBaseUrl: graph.url, graphBaseUrl: graph.url, now: () => clock });
    const mail = { to: "cache@ecapital.test", subject: "s", body: "b" };
    expect((await client.send(mail)).outcome).toBe("sent");
    clock += 54 * 60_000;
    expect((await client.send(mail)).outcome).toBe("sent");
    expect(client.tokenRequests).toBe(1);
    clock += 2 * 60_000; // 56 minutes in: inside the five-minute margin.
    expect((await client.send(mail)).outcome).toBe("sent");
    expect(client.tokenRequests).toBe(2);
    expect(graph.tokenRequests.at(-1)?.tenant).toBe(FAKE_TENANT);
    expect(graph.tokenRequests.at(-1)?.form.get("scope")).toBe("https://graph.microsoft.com/.default");
  });

  it("goes through MSGRAPH_PROXY_URL when it is set", async () => {
    const proxy = await startFakeProxy();
    try {
      const client = new GraphMailClient(
        { ...settings(), proxyUrl: proxy.url },
        { loginBaseUrl: graph.url, graphBaseUrl: graph.url },
      );
      const result = await client.send({ to: "proxied@ecapital.test", subject: "s", body: "b" });
      expect(result.outcome).toBe("sent");
      const host = new URL(graph.url).host;
      expect(proxy.connects).toContain(host);
      await client.close();
    } finally {
      await proxy.close();
    }
  });

  it("says NOT_CONFIGURED without asking anybody when the values are not placed", async () => {
    const client = new GraphMailClient(
      resolveMailSettings({
        MSGRAPH_TENANT_ID: "CHANGE-ME",
        MSGRAPH_CLIENT_ID: undefined,
        MSGRAPH_CLIENT_SECRET: "",
        MSGRAPH_SENDER: undefined,
        MSGRAPH_SECRET_EXPIRES: undefined,
        MSGRAPH_SEND_ENABLED: "1",
        MSGRAPH_PROXY_URL: undefined,
      }),
      { loginBaseUrl: graph.url, graphBaseUrl: graph.url },
    );
    const before = graph.tokenRequests.length;
    expect(await client.send({ to: "x@ecapital.test", subject: "s", body: "b" })).toMatchObject({
      outcome: "failed",
      permanent: false,
      code: "NOT_CONFIGURED",
    });
    expect(graph.tokenRequests.length).toBe(before);
  });

  it("an unreachable Microsoft is NETWORK and transient", async () => {
    const client = new GraphMailClient(settings(), { loginBaseUrl: "http://127.0.0.1:1", graphBaseUrl: "http://127.0.0.1:1" });
    expect(await client.send({ to: "x@ecapital.test", subject: "s", body: "b" })).toMatchObject({
      outcome: "failed",
      permanent: false,
      code: "TOKEN_NETWORK",
    });
  });
});
