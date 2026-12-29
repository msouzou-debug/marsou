import { type INestApplication, Logger } from "@nestjs/common";
import { MailSettings } from "@ecapital/shared";
import { Test } from "@nestjs/testing";
import { Client } from "pg";
import request from "supertest";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { AppModule } from "../src/app.module";
import { CONFIG, loadConfig } from "../src/config";
import { GraphMailClient } from "../src/mail/graph-client";
import { MailService } from "../src/mail/mail.service";
import type { MailSettingsResolved } from "../src/mail/mail-settings";
import { GRAPH_CLIENT_FACTORY } from "../src/mail/mail-tokens";
import { SecretBox } from "../src/mail/secret-box";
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
 * ADR-0041 — the connection entered on the page: who may, what is stored,
 * what is shown, what is audited, and that it takes effect without a restart.
 * Against a fake Microsoft on the loopback; no value is a real one.
 */
const KEY = "test-session-secret-for-0039-0123456789";
const OTHER_KEY = "test-session-secret-changed-0123456789";
const WRONG_SECRET = "wrong-secret-for-the-fake-0000";

const NO_ENV = {
  MSGRAPH_TENANT_ID: "",
  MSGRAPH_CLIENT_ID: "",
  MSGRAPH_CLIENT_SECRET: "",
  MSGRAPH_SENDER: "",
  MSGRAPH_SECRET_EXPIRES: "",
  MSGRAPH_SEND_ENABLED: "",
  MSGRAPH_PROXY_URL: "",
};

const FORM = {
  tenantId: FAKE_TENANT,
  clientId: FAKE_CLIENT_ID,
  sender: FAKE_SENDER,
  clientSecret: FAKE_SECRET,
  secretExpires: "2099-01-01",
  proxyUrl: "",
};

interface Built {
  app: INestApplication;
  mail: MailService;
  /** Every client made, oldest first, and which of them were closed. */
  clients: GraphMailClient[];
  closed: GraphMailClient[];
}

describe("the e-mail connection on the page (ADR-0041)", () => {
  let graph: FakeGraph;
  let owner: Client;
  let main: Built;
  const apps: INestApplication[] = [];
  const logged: string[] = [];
  const responses: string[] = [];

  async function build(env: Record<string, string>): Promise<Built> {
    const clients: GraphMailClient[] = [];
    const closed: GraphMailClient[] = [];
    const moduleRef = await Test.createTestingModule({ imports: [AppModule] })
      .overrideProvider(CONFIG)
      .useValue(loadConfig({ ...process.env, ...NO_ENV, ...env }))
      .overrideProvider(GRAPH_CLIENT_FACTORY)
      .useValue((settings: MailSettingsResolved) => {
        const client = new GraphMailClient(settings, { loginBaseUrl: graph.url, graphBaseUrl: graph.url });
        const close = client.close.bind(client);
        client.close = async () => {
          closed.push(client);
          await close();
        };
        clients.push(client);
        return client;
      })
      .compile();
    const app = moduleRef.createNestApplication({ logger: false });
    await app.init();
    withoutTimers(app);
    apps.push(app);
    return { app, mail: app.get(MailService), clients, closed };
  }

  async function call(built: Built, email: string, method: "get" | "post" | "put" | "delete", path: string, body?: unknown) {
    // Each app signs with its own SESSION_SECRET, so the token is its own.
    const req = request(built.app.getHttpServer())[method](path).set(bearer(await tokenFor(built.app, email)));
    const res = await (body === undefined ? req : req.send(body as object));
    responses.push(res.text);
    return res;
  }
  const page = async (built: Built, email: string) =>
    MailSettings.parse((await call(built, email, "get", "/admin/mail")).body);
  const save = (built: Built, email: string, changes: Record<string, unknown> = {}) =>
    call(built, email, "put", "/admin/mail/connection", { ...FORM, ...changes });

  async function queue(to: string, age = "0 days"): Promise<string> {
    const { rows } = await owner.query<{ id: string }>(
      `select ecapital.queue_email(null, $1, 'Δοκιμή', 'Θέμα', 'Subject', 'Κείμενο.', 'Text.', 'mail_test', null) as id`,
      [to],
    );
    await owner.query("update ecapital.email_outbox set created_at = now() - $2::interval where id = $1", [rows[0].id, age]);
    return rows[0].id;
  }
  const outboxRow = async (id: string) =>
    (await owner.query("select sent_at, failed_at, attempts from ecapital.email_outbox where id = $1", [id])).rows[0];
  const stored = async () => (await owner.query("select * from ecapital.mail_connection")).rows[0];

  beforeAll(async () => {
    graph = await startFakeGraph();
    owner = new Client({ connectionString: process.env.MIGRATION_DATABASE_URL });
    await owner.connect();
    for (const level of ["log", "warn", "error", "debug", "verbose"] as const) {
      vi.spyOn(Logger.prototype, level).mockImplementation(function (...args: unknown[]) {
        logged.push(args.map(String).join(" "));
      });
    }
    main = await build({ SESSION_SECRET: KEY });
  });
  beforeEach(async () => {
    await owner.query("delete from ecapital.mail_connection");
  });
  afterAll(async () => {
    vi.restoreAllMocks();
    await owner.query("delete from ecapital.mail_connection");
    await owner.query("delete from ecapital.email_outbox where entity_type = 'mail_test'");
    for (const app of apps) await app.close();
    await owner.end();
    await graph.close();
  });

  // ------------------------------------------------------- the happy path --

  it("IT saves and tests; the administrator switches the queue on; it is sent, with no restart", async () => {
    expect(await page(main, USERS.it)).toMatchObject({ source: "none", configured: false, canStoreSecret: true });

    const saved = await save(main, USERS.it);
    expect(saved.status).toBe(200);
    expect(MailSettings.parse(saved.body)).toMatchObject({
      source: "database",
      configured: true,
      tenantId: FAKE_TENANT,
      sender: FAKE_SENDER,
      secretSet: true,
      secretUnreadable: false,
      secretExpires: "2099-01-01",
      sendEnabled: false,
      sendBlockedBy: "notTested",
      testedSinceChange: false,
      updatedBy: "Σωτήρης Ιακώβου",
    });
    expect(saved.body.secretUpdatedAt).not.toBeNull();

    // Not before a test has succeeded.
    const early = await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true });
    expect(early.status).toBe(409);
    expect(early.body.key).toBe("errors.mailSendingNotTested");

    const tested = await call(main, USERS.it, "post", "/admin/mail/test");
    expect(tested.body).toMatchObject({ ok: true, to: USERS.it });
    expect(graph.sent.at(-1)?.body.message.toRecipients[0].emailAddress.address).toBe(USERS.it);
    expect(await page(main, USERS.it)).toMatchObject({
      sendBlockedBy: null,
      testedSinceChange: true,
      lastTest: { ok: true, code: null },
    });

    const id = await queue("waiting.0039@ecapital.test");
    expect((await main.mail.drain({ ids: [id] })).claimed).toBe(0);
    const on = await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true });
    expect(on.status).toBe(200);
    expect(on.body.sendEnabled).toBe(true);
    expect((await main.mail.drain({ ids: [id] })).sent).toBe(1);

    const off = await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: false });
    expect(off.body.sendEnabled).toBe(false);
    expect((await main.mail.drain({ ids: [await queue("held.0039@ecapital.test")] })).claimed).toBe(0);
  });

  // --------------------------------------------------------- who may what --

  it("gives IT no queue, no switch and no retry; every other role nothing", async () => {
    await save(main, USERS.admin);
    const id = await queue("secret.recipient@ecapital.test");
    const it_ = await call(main, USERS.it, "get", "/admin/mail");
    expect(it_.body.counts).toBeNull();
    expect(it_.body.failures).toBeNull();
    expect(it_.text).not.toContain("secret.recipient");
    expect((await call(main, USERS.it, "put", "/admin/mail/sending", { enabled: true })).status).toBe(403);
    expect((await call(main, USERS.it, "post", `/admin/mail/outbox/${id}/retry`)).status).toBe(403);

    for (const user of [USERS.estatesNicosia, USERS.engineerLarnaca, USERS.finance, USERS.auditor, USERS.executive]) {
      expect((await call(main, user, "get", "/admin/mail")).status, user).toBe(403);
      expect((await save(main, user)).status, user).toBe(403);
      expect((await call(main, user, "delete", "/admin/mail/connection/secret")).status, user).toBe(403);
      expect((await call(main, user, "post", "/admin/mail/test")).status, user).toBe(403);
      expect((await call(main, user, "put", "/admin/mail/sending", { enabled: true })).status, user).toBe(403);
    }
  });

  it("the database refuses the same on its own, and hands the ciphertext to no signed-in session", async () => {
    await save(main, USERS.admin);
    const app = new Client({ connectionString: process.env.DATABASE_URL });
    await app.connect();
    const as = async <T extends object>(actor: string, roles: string, query: string): Promise<T[]> => {
      await app.query("begin");
      try {
        await app.query("select set_config('app.user_id', $1, true), set_config('app.roles', $2, true)", [actor, roles]);
        return (await app.query<T & Record<string, unknown>>(query)).rows;
      } finally {
        await app.query("rollback");
      }
    };
    try {
      // No grant on the table at all, whoever asks.
      for (const roles of ["admin", "it_support", ""]) {
        await expect(as("dev-admin", roles, "select * from ecapital.mail_connection")).rejects.toThrow(/permission denied/);
        await expect(as("dev-admin", roles, "update ecapital.mail_connection set send_enabled = true")).rejects.toThrow(/permission denied/);
      }
      // The ciphertext: not to an administrator, not to IT, only to nobody.
      for (const roles of ["admin", "it_support", "estates_head"]) {
        expect(await as("dev-admin", roles, "select * from ecapital.mail_connection_runtime()")).toEqual([]);
      }
      expect(await as("", "", "select * from ecapital.mail_connection_runtime()")).toHaveLength(1);
      // The view has no column for it.
      const [view] = await as<Record<string, unknown>>("dev-admin", "admin", "select * from ecapital.mail_connection_view()");
      expect(Object.keys(view)).not.toContain("secret_encrypted");
      expect(JSON.stringify(view)).not.toContain((await stored()).secret_encrypted);
      expect(await as("dev-finance", "finance", "select * from ecapital.mail_connection_view()")).toEqual([]);

      const write = `select ecapital.mail_connection_save('${FAKE_TENANT}', '${FAKE_CLIENT_ID}', 'other@ecapital.test', null, null, null) as ok`;
      for (const [actor, roles] of [
        ["dev-estates-nicosia", "estates_head"],
        ["dev-auditor", "auditor_readonly"],
        // A read-only role beside the IT role writes nothing (ADR-0010).
        ["dev-it", "it_support,auditor_readonly"],
        ["", "it_support"],
      ]) {
        expect(await as(actor, roles, write), roles).toEqual([{ ok: false }]);
        expect(await as(actor, roles, "select ecapital.mail_connection_clear_secret() as ok"), roles).toEqual([{ ok: false }]);
      }
      expect(await as("dev-it", "it_support", write)).toEqual([{ ok: true }]);
      expect(await as("dev-it", "it_support", "select ecapital.mail_connection_set_sending(true) as r")).toEqual([{ r: "denied" }]);
      // A secret written in the clear is refused by the table itself.
      await expect(
        as("dev-it", "it_support", `select ecapital.mail_connection_save('${FAKE_TENANT}', '${FAKE_CLIENT_ID}', 'a@b.test', null, null, 'dummy-in-the-clear')`),
      ).rejects.toThrow(/mail_connection_secret_sealed/);
    } finally {
      await app.end();
    }
  });

  // ------------------------------------------------------- the validation --

  it("refuses a bad field with its own sentence, in both languages, and never quotes it", async () => {
    for (const [changes, key] of [
      [{ tenantId: "contoso" }, "tenantIdNotGuid"],
      [{ clientId: "" }, "clientIdRequired"],
      [{ sender: "nobody" }, "senderNotEmail"],
      [{ clientSecret: "" }, "secretRequired"],
      [{ clientSecret: FAKE_TENANT }, "secretLooksLikeId"],
      [{ secretExpires: "2020-01-01" }, "secretExpiresNotFuture"],
      [{ proxyUrl: "http://user:dummy-pw@proxy.test:3128" }, "proxyUrlHasCredentials"],
    ] as const) {
      const res = await save(main, USERS.it, changes);
      expect(res.status, key).toBe(400);
      expect(res.body.key).toBe(`mailConnection.${key}`);
      expect(res.body.message).not.toBe(res.body.key);
      expect(res.text).not.toContain("dummy-pw");
    }
    const id = await request(main.app.getHttpServer())
      .put("/admin/mail/connection")
      .set(bearer(await tokenFor(main.app, USERS.it)))
      .set("Accept-Language", "en")
      .send({ ...FORM, clientSecret: FAKE_TENANT });
    expect(id.body.message).toContain("Secret ID");
    expect(id.body.message).toContain("Value");
    expect(await stored()).toBeUndefined();
  });

  it("does not save without a SESSION_SECRET, and says so", async () => {
    const keyless = await build({ SESSION_SECRET: undefined as unknown as string });
    expect((await page(keyless, USERS.admin)).canStoreSecret).toBe(false);
    const res = await save(keyless, USERS.admin);
    expect(res.status).toBe(409);
    expect(res.body.key).toBe("errors.mailNoSessionSecret");
    expect(await stored()).toBeUndefined();
  });

  // -------------------------------------------------- at rest and in audit --

  it("stores an envelope only this server opens, and audits the change without it", async () => {
    const { rows: [{ last }] } = await owner.query<{ last: string }>("select coalesce(max(id), 0) as last from ecapital.audit_log");
    await save(main, USERS.it);
    const first = await stored();
    expect(first.secret_encrypted).toMatch(/^v1\./);
    expect(new SecretBox(KEY).open(first.secret_encrypted)).toBe(FAKE_SECRET);
    await save(main, USERS.admin, { clientSecret: ` ${WRONG_SECRET} ` });
    const second = await stored();
    expect(new SecretBox(KEY).open(second.secret_encrypted)).toBe(WRONG_SECRET);
    await save(main, USERS.admin, { clientSecret: "", secretExpires: "2098-01-01" });
    expect((await stored()).secret_encrypted).toBe(second.secret_encrypted);
    expect((await call(main, USERS.it, "delete", "/admin/mail/connection/secret")).status).toBe(200);

    const { rows: trail } = await owner.query(
      "select actor_id, action, before, after from ecapital.audit_log where entity_type = 'mail_connection' and id > $1 order by id",
      [last],
    );
    expect(trail.map((r) => [r.actor_id, r.action])).toEqual([
      ["dev-it", "INSERT"],
      ["dev-admin", "UPDATE"],
      ["dev-admin", "UPDATE"],
      ["dev-it", "UPDATE"],
    ]);
    expect(trail[0].after).toMatchObject({ secret_set: true, sender: FAKE_SENDER });
    expect(trail[1].after.secret_changed).toBe(true);
    expect(trail[1].after.secret_updated_at).not.toBe(trail[1].before.secret_updated_at);
    expect(trail[2].after).toMatchObject({ secret_changed: false, secret_expires: "2098-01-01" });
    expect(trail[3].after).toMatchObject({ secret_changed: true, secret_set: false });
    // Anywhere in the whole log, not only in these rows.
    for (const value of [FAKE_SECRET, WRONG_SECRET, first.secret_encrypted, second.secret_encrypted, "secret_encrypted"]) {
      const { rows: [{ n }] } = await owner.query<{ n: number }>(
        "select count(*)::int as n from ecapital.audit_log where position($1 in coalesce(before::text, '') || coalesce(after::text, '')) > 0",
        [value],
      );
      expect(n).toBe(0);
    }
  });

  // ------------------------------------------------------- taking effect --

  it("a new secret is used at once, the old token is dropped, and the queue stays on", async () => {
    await save(main, USERS.it);
    await call(main, USERS.it, "post", "/admin/mail/test");
    await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true });
    const before = main.clients.length;
    const closedBefore = main.closed.length;

    const changed = await save(main, USERS.it, { clientSecret: WRONG_SECRET });
    // RULE: renewing the secret does not stop the mail; it does ask for a new test.
    expect(changed.body).toMatchObject({ sendEnabled: true, testedSinceChange: false, sendBlockedBy: "notTested" });
    const failed = await call(main, USERS.it, "post", "/admin/mail/test");
    expect(failed.body).toMatchObject({ ok: false, code: "TOKEN_invalid_client" });
    expect(main.clients.length).toBe(before + 1);
    expect(main.closed.length).toBe(closedBefore + 1);
    expect((await page(main, USERS.it)).lastTest).toMatchObject({ ok: false, code: "TOKEN_invalid_client" });
    // A token failure is not the message's fault: it waits.
    const id = await queue("patient.0039@ecapital.test");
    expect((await main.mail.drain({ ids: [id] })).retrying).toBe(1);

    await save(main, USERS.it, { clientSecret: FAKE_SECRET });
    await owner.query("update ecapital.email_outbox set next_attempt_at = now() where id = $1", [id]);
    expect((await main.mail.drain({ ids: [id] })).sent).toBe(1);
    // Nothing changed since: the same client, so the token is still cached.
    const kept = main.clients.length;
    await call(main, USERS.it, "post", "/admin/mail/test");
    expect(main.clients.length).toBe(kept);
    expect(main.clients.at(-1)?.tokenRequests).toBe(1);
  });

  it("a new tenant, application, sender or proxy switches the queue off; a new expiry does not", async () => {
    const other = "00000000-0000-4000-8000-0000000000ff";
    for (const changes of [{ tenantId: other }, { clientId: other }, { sender: "other@ecapital.test" }, { proxyUrl: "http://127.0.0.1:9" }]) {
      await save(main, USERS.it);
      await call(main, USERS.it, "post", "/admin/mail/test");
      expect((await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true })).body.sendEnabled).toBe(true);
      const expiry = await save(main, USERS.it, { clientSecret: "", secretExpires: "2097-01-01" });
      expect(expiry.body).toMatchObject({ sendEnabled: true, testedSinceChange: true, secretExpires: "2097-01-01" });
      const moved = await save(main, USERS.it, { clientSecret: "", ...changes });
      expect(moved.body, JSON.stringify(changes)).toMatchObject({ sendEnabled: false, testedSinceChange: false, secretSet: true });
    }
  });

  it("a save during a pass stops it at the next message, and the rest waits untried", async () => {
    await save(main, USERS.it);
    await call(main, USERS.it, "post", "/admin/mail/test");
    await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true });
    graph.slowMs = 700;
    const closedBefore = main.closed.length;
    const slow = await queue("slow.0039@ecapital.test");
    const behind = await queue("behind.0039@ecapital.test");
    await owner.query("update ecapital.email_outbox set created_at = now() - interval '1 hour' where id = $1", [slow]);
    const pass = main.mail.drain({ ids: [slow, behind] });
    await new Promise((r) => setTimeout(r, 300));
    await save(main, USERS.it, { clientSecret: "", sender: "moved@ecapital.test" });
    // Somebody else asks for a client while the old one is still in use.
    await call(main, USERS.it, "post", "/admin/mail/test");
    expect(main.closed.length).toBe(closedBefore);
    expect(await pass).toMatchObject({ claimed: 2, sent: 1, retrying: 0, failed: 0 });
    // Closed once the last request on it was over, not under it.
    expect(main.closed.length).toBe(closedBefore + 1);
    expect((await outboxRow(slow)).sent_at).not.toBeNull();
    expect(await outboxRow(behind)).toMatchObject({ sent_at: null, failed_at: null, attempts: 0 });
    graph.slowMs = 2_000;
  });

  it("goes through the proxy that was saved, and shows its address", async () => {
    const proxy = await startFakeProxy();
    try {
      const saved = await save(main, USERS.it, { proxyUrl: `${proxy.url}/` });
      expect(saved.body).toMatchObject({ proxySet: true, proxyUrl: proxy.url });
      expect((await call(main, USERS.it, "post", "/admin/mail/test")).body.ok).toBe(true);
      expect(proxy.connects).toContain(new URL(graph.url).host);
      const direct = await save(main, USERS.it, { clientSecret: "" });
      expect(direct.body).toMatchObject({ proxySet: false, proxyUrl: null });
    } finally {
      await proxy.close();
    }
  });

  it("deleting the secret switches the queue off, and there is nothing left to test with", async () => {
    await save(main, USERS.it);
    await call(main, USERS.it, "post", "/admin/mail/test");
    await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true });
    const cleared = await call(main, USERS.it, "delete", "/admin/mail/connection/secret");
    expect(cleared.body).toMatchObject({
      configured: false,
      secretSet: false,
      secretUpdatedAt: null,
      secretExpires: null,
      sendEnabled: false,
      sendBlockedBy: "notConfigured",
      sender: FAKE_SENDER,
    });
    expect((await stored()).secret_encrypted).toBeNull();
    expect((await call(main, USERS.it, "post", "/admin/mail/test")).body.key).toBe("errors.mailNotConfigured");
    expect((await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true })).body.key).toBe("errors.mailSendingNotConfigured");
    // The next secret does not start the queue on its own.
    expect((await save(main, USERS.it)).body.sendEnabled).toBe(false);
  });

  // ------------------------------------------- a changed SESSION_SECRET --

  it("a secret this server cannot open is asked for again; nothing crashes and the queue waits", async () => {
    await save(main, USERS.it);
    await call(main, USERS.it, "post", "/admin/mail/test");
    await call(main, USERS.admin, "put", "/admin/mail/sending", { enabled: true });

    const moved = await build({ SESSION_SECRET: OTHER_KEY });
    expect(await page(moved, USERS.it)).toMatchObject({
      source: "database",
      configured: false,
      secretSet: true,
      secretUnreadable: true,
      sendBlockedBy: "notConfigured",
    });
    const id = await queue("unreadable.0039@ecapital.test");
    expect((await moved.mail.drain({ ids: [id] })).claimed).toBe(0);
    expect(await outboxRow(id)).toMatchObject({ sent_at: null, failed_at: null, attempts: 0 });
    expect((await call(moved, USERS.it, "post", "/admin/mail/test")).status).toBe(409);
    expect((await save(moved, USERS.it, { clientSecret: "" })).body.key).toBe("mailConnection.secretRequired");

    const again = await save(moved, USERS.it);
    expect(again.body).toMatchObject({ configured: true, secretUnreadable: false });
    expect((await moved.mail.drain({ ids: [id] })).sent).toBe(1);
  });

  // ------------------------------------------------- the env file beneath --

  it("the server file counts while nothing is saved, and stops counting once something is", async () => {
    const fallback = await build({
      SESSION_SECRET: KEY,
      MSGRAPH_TENANT_ID: FAKE_TENANT,
      MSGRAPH_CLIENT_ID: FAKE_CLIENT_ID,
      MSGRAPH_CLIENT_SECRET: FAKE_SECRET,
      MSGRAPH_SENDER: FAKE_SENDER,
      MSGRAPH_SEND_ENABLED: "1",
    });
    expect(await page(fallback, USERS.it)).toMatchObject({
      source: "server",
      configured: true,
      sendEnabled: true,
      sendBlockedBy: "notStored",
      secretUpdatedAt: null,
    });
    expect((await call(fallback, USERS.it, "delete", "/admin/mail/connection/secret")).body.key).toBe("errors.mailSecretNotStored");
    expect((await call(fallback, USERS.admin, "put", "/admin/mail/sending", { enabled: false })).body.key).toBe("errors.mailSendingNotStored");

    // An empty secret keeps the one in force, sealed into the row; sending
    // waits for the administrator, whatever the file says.
    const saved = await save(fallback, USERS.it, { clientSecret: "" });
    expect(saved.body).toMatchObject({ source: "database", configured: true, sendEnabled: false });
    expect(new SecretBox(KEY).open((await stored()).secret_encrypted)).toBe(FAKE_SECRET);
    expect((await call(fallback, USERS.it, "post", "/admin/mail/test")).body.ok).toBe(true);
    // Deleted means deleted: the file's secret does not come back.
    const cleared = await call(fallback, USERS.it, "delete", "/admin/mail/connection/secret");
    expect(cleared.body).toMatchObject({ source: "database", configured: false, secretSet: false });
  });

  // -------------------------------------------------- the switch's figures --

  it("tells the administrator how many would go and how many are too old", async () => {
    const before = (await page(main, USERS.admin)).counts;
    await queue("fresh.0039@ecapital.test", "6 days");
    await queue("stale.0039@ecapital.test", "8 days");
    const requeued = await queue("requeued.0039@ecapital.test", "20 days");
    await owner.query("update ecapital.email_outbox set requeued_at = now() where id = $1", [requeued]);
    const after = (await page(main, USERS.admin)).counts;
    expect((after?.pending ?? 0) - (before?.pending ?? 0)).toBe(3);
    expect((after?.pendingStale ?? 0) - (before?.pendingStale ?? 0)).toBe(1);
  });

  // --------------------------------------------------------- never leaked --

  it("never put the secret or its envelope in any answer or log line above", async () => {
    await save(main, USERS.it);
    const { secret_encrypted: envelope } = await stored();
    await page(main, USERS.admin);
    expect(responses.length).toBeGreaterThan(50);
    for (const text of [...responses, ...logged]) {
      for (const value of [FAKE_SECRET, WRONG_SECRET, envelope, "secret_encrypted", "v1."]) expect(text).not.toContain(value);
    }
  });
});
