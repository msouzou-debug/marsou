/**
 * ADR-0040 — the outbox sender, and ADR-0041 — what the settings page reads
 * and writes.
 *
 * The sender, once a minute: only when the connection is configured AND the
 * queue is switched on, take a small batch of due rows off
 * `email_outbox`, send each through Graph, and write down what happened.
 * Like the eArchive sender (ADR-0023) it runs with no caller and no row
 * policy, so every write to the queue goes through migration 0037's (and 0038's)
 * SECURITY DEFINER functions over the unscoped pool.
 *
 *   sent            sent_at.
 *   refused (4xx)   failed_at, Graph's code and sentence. Not tried again
 *                   until an administrator presses «Επανάληψη».
 *   throttled (429) back to waiting until Retry-After, and the pass stops:
 *                   the mailbox is being throttled, not the one message, so
 *                   the rest of the batch is released untouched.
 *   anything else   back to waiting at 1, 5, 15, 60 minutes, then hourly.
 *   too old         skipped_at: a message that has waited more than
 *                   MAIL_MAX_AGE_DAYS is passed over, not delivered late
 *                   (owner decision 29/12/2026, 0038). The row stays, and
 *                   «Επανάληψη» sends it after all.
 *
 * Language: the outbox holds every message in Greek and in English. eCapital
 * keeps no language preference per person, so the Greek is sent — the
 * language the screens open in (ADR-0002). When a preference exists, this
 * is the one place that reads it.
 *
 * With the connection not configured, or the switch off, nothing is claimed
 * at all: the rows stay exactly as they were, which is the difference
 * between «held» and «tried and waiting» on the settings page.
 *
 * The connection is asked for on every pass and before every message
 * (mail-connection.ts), so a save, or the switch going off, stops a pass that
 * is under way at the next message; what it had claimed goes back untried.
 */
import { Inject, Injectable, Logger, type OnModuleInit } from "@nestjs/common";
import { Interval } from "@nestjs/schedule";
import {
  MAIL_MAX_AGE_DAYS,
  MailConnectionIssue,
  MailConnectionWrite,
  type MailOutboxFailure,
  type MailSendBlock,
  type MailSettings,
  type MailTestResult,
} from "@ecapital/shared";
import { eq, sql } from "drizzle-orm";
import { UUID } from "../common/actor";
import { AppError } from "../common/errors";
import { sqlState } from "../common/sql-error";
import { CONFIG, type AppConfig } from "../config";
import { DatabaseService, currentTx, type Db } from "../db/client";
import * as schema from "../db/schema";
import { backoffMinutes } from "../documents/earchive-contract";
import { MailConnection, type MailLease } from "./mail-connection";
import { type MailSettingsResolved, publicView } from "./mail-settings";

/** Small: each row is one request to Graph, and Exchange throttles per mailbox. */
export const MAIL_BATCH = 10;
export const MAIL_DRAIN_INTERVAL_MS = 60_000;
/** How many failures the settings page lists. */
const FAILURES_SHOWN = 20;

interface OutboxRow {
  id: string;
  to_email: string;
  to_name: string | null;
  subject_el: string;
  body_el: string;
  attempts: number;
}

/** `ecapital.mail_connection_view()`: the stored row without its ciphertext. */
interface ViewRow {
  tenant_id: string;
  client_id: string;
  sender: string;
  proxy_url: string | null;
  secret_set: boolean;
  secret_updated_at: Date | string | null;
  secret_expires: string | null;
  send_enabled: boolean;
  connection_revision: number;
  tested_since_change: boolean;
  last_test_at: Date | string | null;
  last_test_ok: boolean | null;
  last_test_code: string | null;
  updated_at: Date | string;
  updated_by_name: string | null;
}

export interface DrainResult {
  claimed: number;
  sent: number;
  failed: number;
  skipped: number;
  retrying: number;
}

@Injectable()
export class MailService implements OnModuleInit {
  private readonly logger = new Logger(MailService.name);
  private draining = false;

  constructor(
    private readonly database: DatabaseService,
    private readonly connection: MailConnection,
    @Inject(CONFIG) private readonly config: AppConfig,
  ) {}

  async onModuleInit(): Promise<void> {
    // Which state the server is in, never the values that put it there. A
    // database that does not answer yet is no reason not to start.
    let settings: MailSettingsResolved;
    try {
      settings = await this.connection.current();
    } catch {
      this.logger.warn("the Microsoft Graph mail connection could not be read at start-up; the next pass reads it again.");
      return;
    }
    if (!settings.configured) {
      this.logger.warn("Microsoft Graph mail is not configured. E-mails are queued and nothing is sent.");
    } else if (!settings.sendEnabled) {
      this.logger.warn("Microsoft Graph mail is configured; sending is switched off, so the queue is held.");
    }
    if (settings.issues.length) {
      this.logger.warn(`Microsoft Graph mail settings to check (MSGRAPH_*): ${settings.issues.join(", ")}`);
    }
  }

  @Interval("ecapital.mail.drain", MAIL_DRAIN_INTERVAL_MS)
  async drainTick(): Promise<void> {
    if (this.config.NODE_ENV === "test") return;
    try {
      await this.drain();
    } catch (error) {
      // The database's code and nothing else: a query's text can quote its values.
      this.logger.error(`mail outbox pass did not complete: ${sqlState(error) ?? (error instanceof Error ? error.name : "unknown error")}`);
    }
  }

  /** One pass. `ids` narrows it to those rows (tests, a repair). */
  async drain(options: { limit?: number; ids?: string[] } = {}): Promise<DrainResult> {
    const result: DrainResult = { claimed: 0, sent: 0, failed: 0, skipped: 0, retrying: 0 };
    if (this.draining) return result;
    this.draining = true;
    let lease: MailLease | undefined;
    try {
      lease = await this.connection.acquire();
      if (!lease.settings.configured || !lease.settings.sendEnabled) return result;

      // A Postgres array literal, built here: drizzle would spread a JS array
      // into a list of parameters. Only uuids get in.
      const ids = options.ids?.length ? `{${options.ids.filter((id) => UUID.test(id)).join(",")}}` : null;
      const stale = await this.database.unscoped.execute(
        sql`select ecapital.email_skip_stale(${MAIL_MAX_AGE_DAYS}::int, ${ids}::uuid[]) as n`,
      );
      result.skipped = Number((stale.rows[0] as { n?: number } | undefined)?.n ?? 0);
      if (result.skipped > 0) {
        this.logger.log(`mail outbox: skipped ${result.skipped} e-mail(s) older than ${MAIL_MAX_AGE_DAYS} days`);
      }

      const claimed = await this.database.unscoped.execute(
        sql`select id, to_email, to_name, subject_el, body_el, attempts
              from ecapital.email_claim_due(${options.limit ?? MAIL_BATCH}::int, ${ids}::uuid[])`,
      );
      const rows = (claimed.rows as unknown as OutboxRow[]) ?? [];
      result.claimed = rows.length;

      for (let index = 0; index < rows.length; index += 1) {
        const row = rows[index];
        // RULE (ADR-0041): a save or the switch going off is obeyed before the
        // next message. What this pass had claimed waits for the next one,
        // with no attempt counted.
        if (!(await lease.stillSending())) {
          await this.release(rows.slice(index), new Date());
          this.logger.log("mail outbox: the connection changed during the pass; the rest of the batch waits");
          break;
        }
        const answer = await lease.client.send({
          to: row.to_email,
          toName: row.to_name,
          subject: row.subject_el,
          body: row.body_el,
        });

        if (answer.outcome === "sent") {
          await this.database.unscoped.execute(sql`select ecapital.email_mark_sent(${row.id}::uuid)`);
          result.sent += 1;
          continue;
        }
        if (answer.permanent) {
          await this.database.unscoped.execute(
            sql`select ecapital.email_mark_failed(${row.id}::uuid, ${answer.code}::text, ${answer.message}::text)`,
          );
          this.logger.error(`mail outbox ${row.id}: refused by Graph (${answer.code})`);
          result.failed += 1;
          continue;
        }

        if (answer.retryAfterMs !== null) {
          // 429: the mailbox is throttled. This row waits as long as Graph
          // asked, and so does the rest of the batch, with no attempt counted
          // for rows that were never tried.
          const next = new Date(Date.now() + answer.retryAfterMs);
          await this.markRetry(row.id, answer.code, answer.message, next);
          await this.release(rows.slice(index + 1), next);
          this.logger.warn(`mail outbox: Graph is throttling (429), waiting ${Math.ceil(answer.retryAfterMs / 1000)} s`);
          result.retrying += 1;
          break;
        }

        const minutes = backoffMinutes(row.attempts + 1);
        await this.markRetry(row.id, answer.code, answer.message, new Date(Date.now() + minutes * 60_000));
        this.logger.warn(`mail outbox ${row.id}: ${answer.code}, trying again in ${minutes} minute(s)`);
        result.retrying += 1;
      }
      if (result.sent > 0) this.logger.log(`mail outbox: sent ${result.sent} e-mail(s)`);
      return result;
    } finally {
      lease?.release();
      this.draining = false;
    }
  }

  private async release(rows: OutboxRow[], next: Date): Promise<void> {
    for (const row of rows) {
      await this.database.unscoped.execute(
        sql`select ecapital.email_release(${row.id}::uuid, ${next.toISOString()}::timestamptz)`,
      );
    }
  }

  private async markRetry(id: string, code: string, message: string, next: Date): Promise<void> {
    await this.database.unscoped.execute(
      sql`select ecapital.email_mark_retry(${id}::uuid, ${code}::text, ${message}::text, ${next.toISOString()}::timestamptz)`,
    );
  }

  // ------------------------------------------------------ the settings --

  /** GET /admin/mail, inside the caller's transaction. */
  async overview(now: Date = new Date()): Promise<MailSettings> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    return this.describe(tx.db, tx.context.roles, await this.connection.current(), now);
  }

  /**
   * The page's whole answer. The stored values come from
   * `mail_connection_view()` in the caller's own transaction, so a write
   * answers with what it has just written; `inForce` (read over the unscoped
   * pool, and so as last committed) adds what the view cannot know: the env
   * file's values, and whether the stored secret opens.
   */
  private async describe(
    db: Db,
    roles: readonly string[],
    inForce: MailSettingsResolved,
    now: Date = new Date(),
  ): Promise<MailSettings> {
    const answer = await db.execute(sql`select * from ecapital.mail_connection_view()`);
    const row = (answer.rows as unknown as ViewRow[])[0];
    const unreadable = Boolean(row?.secret_set) && inForce.secretUnreadable;
    const settings: MailSettingsResolved = row
      ? {
          source: "database",
          configured: row.secret_set && !unreadable,
          tenantId: row.tenant_id,
          clientId: row.client_id,
          sender: row.sender,
          clientSecret: null,
          secretSet: row.secret_set,
          secretUnreadable: unreadable,
          secretExpires: row.secret_expires,
          sendEnabled: row.send_enabled,
          proxyUrl: row.proxy_url,
          issues: [],
          revision: row.connection_revision,
        }
      : inForce;
    const testedSinceChange = row?.tested_since_change ?? false;
    const sendBlockedBy: MailSendBlock | null = !row
      ? "notStored"
      : !settings.configured
        ? "notConfigured"
        : !testedSinceChange
          ? "notTested"
          : null;

    return {
      ...publicView(settings, now),
      secretUpdatedAt: iso(row?.secret_updated_at),
      canStoreSecret: this.connection.canStoreSecret,
      sendBlockedBy,
      lastTest: row?.last_test_at
        ? { at: iso(row.last_test_at) as string, ok: row.last_test_ok === true, code: row.last_test_code }
        : null,
      testedSinceChange,
      updatedAt: iso(row?.updated_at),
      updatedBy: row?.updated_by_name ?? null,
      // RULE (ADR-0041): recipients, subjects, failures and even the counts
      // are the administrator's. Anybody else gets null, from here, not a
      // figure the page is trusted to hide.
      ...(roles.includes("admin") ? await this.queue(db) : { counts: null, failures: null }),
    };
  }

  /** The counts and the latest failures, as the caller's own policy reads them. */
  private async queue(db: Db): Promise<Pick<MailSettings, "counts" | "failures">> {
    const o = schema.emailOutbox;
    const waiting = sql`${o.sentAt} is null and ${o.failedAt} is null and ${o.skippedAt} is null`;

    const [counts] = await db
      .select({
        pending: sql<number>`count(*) filter (where ${waiting})::int`,
        // The sender's own test (`email_skip_stale`, 0038).
        pendingStale: sql<number>`count(*) filter (where ${waiting}
          and greatest(${o.createdAt}, coalesce(${o.requeuedAt}, ${o.createdAt})) < now() - make_interval(days => ${MAIL_MAX_AGE_DAYS}::int))::int`,
        sent: sql<number>`count(*) filter (where ${o.sentAt} is not null)::int`,
        failed: sql<number>`count(*) filter (where ${o.sentAt} is null and ${o.failedAt} is not null)::int`,
        skipped: sql<number>`count(*) filter (where ${o.sentAt} is null and ${o.skippedAt} is not null)::int`,
      })
      .from(o);

    const rows = await db
      .select({
        id: o.id,
        toEmail: o.toEmail,
        subject: o.subjectEl,
        entityType: o.entityType,
        attempts: o.attempts,
        lastErrorCode: o.lastErrorCode,
        lastError: o.error,
        createdAt: o.createdAt,
        failedAt: o.failedAt,
        skippedAt: o.skippedAt,
        nextAttemptAt: o.nextAttemptAt,
      })
      .from(o)
      .where(sql`${o.sentAt} is null and (${o.failedAt} is not null or ${o.skippedAt} is not null or ${o.lastErrorCode} is not null)`)
      // Skipped rows last: a backlog of them must not push a real failure off the list.
      .orderBy(sql`(${o.skippedAt} is not null), coalesce(${o.failedAt}, ${o.skippedAt}, ${o.nextAttemptAt}) desc`)
      .limit(FAILURES_SHOWN);

    return {
      counts: {
        pending: counts?.pending ?? 0,
        pendingStale: counts?.pendingStale ?? 0,
        sent: counts?.sent ?? 0,
        failed: counts?.failed ?? 0,
        skipped: counts?.skipped ?? 0,
      },
      failures: rows.map(toFailure),
    };
  }

  /**
   * PUT /admin/mail/connection — «Αποθήκευση».
   *
   * RULE (ADR-0041): the body holds the client secret. It is checked with the
   * shared schema, whose messages are keys and never quote a value, sealed
   * here, and leaves this method only as ciphertext. A database error is
   * answered without its text, because a failed query quotes its parameters.
   */
  async save(body: unknown): Promise<MailSettings> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    const parsed = MailConnectionWrite.safeParse(body);
    if (!parsed.success) throw refused(parsed.error.issues[0]?.message);
    if (!this.connection.canStoreSecret) throw AppError.conflict("errors.mailNoSessionSecret");

    const input = parsed.data;
    const inForce = await this.connection.current();
    // An empty field keeps the secret in force. From the server file, that
    // one is sealed into the row: once something is saved the row is the
    // whole connection and the MSGRAPH_* lines no longer count.
    let secret = input.clientSecret;
    if (secret === null && inForce.source !== "database") secret = inForce.clientSecret;
    if (secret === null && (!inForce.secretSet || inForce.secretUnreadable)) throw refused("secretRequired");
    const sealed = secret === null ? null : this.connection.seal(secret);

    await this.write(
      tx.db,
      sql`select ecapital.mail_connection_save(
        ${input.tenantId}::text, ${input.clientId}::text, ${input.sender}::text, ${input.proxyUrl}::text,
        ${input.secretExpires}::date, ${sealed}::text) as ok`,
    );
    this.logger.log(`mail connection saved${sealed === null ? "" : ", with a new client secret"}`);
    return this.describe(tx.db, tx.context.roles, sealed === null ? inForce : { ...inForce, secretUnreadable: false });
  }

  /** DELETE /admin/mail/connection/secret — «Διαγραφή μυστικού κλειδιού». The queue goes off with it. */
  async clearSecret(): Promise<MailSettings> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    const inForce = await this.connection.current();
    // One in the server file is not this page's to delete.
    if (inForce.source !== "database") throw AppError.conflict("errors.mailSecretNotStored");
    await this.write(tx.db, sql`select ecapital.mail_connection_clear_secret() as ok`);
    this.logger.log("mail connection: client secret deleted, sending switched off");
    return this.describe(tx.db, tx.context.roles, inForce);
  }

  /** PUT /admin/mail/sending — «Αποστολή της ουράς», the administrator's. */
  async setSending(enabled: boolean): Promise<MailSettings> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    const inForce = await this.connection.current();
    // The database knows that a secret is stored, not that it opens.
    if (enabled && inForce.secretUnreadable) throw AppError.conflict("errors.mailSendingNotConfigured");
    const answer = await tx.db.execute(sql`select ecapital.mail_connection_set_sending(${enabled}::boolean) as outcome`);
    switch ((answer.rows[0] as { outcome?: string } | undefined)?.outcome) {
      case "ok":
        break;
      case "notStored":
        throw AppError.conflict("errors.mailSendingNotStored");
      case "notConfigured":
        throw AppError.conflict("errors.mailSendingNotConfigured");
      case "notTested":
        throw AppError.conflict("errors.mailSendingNotTested");
      default:
        throw AppError.forbidden();
    }
    this.logger.log(`mail outbox: sending switched ${enabled ? "on" : "off"}`);
    return this.describe(tx.db, tx.context.roles, inForce);
  }

  private async write(db: Db, query: ReturnType<typeof sql>): Promise<void> {
    let ok: boolean | undefined;
    try {
      ok = ((await db.execute(query)).rows[0] as { ok?: boolean } | undefined)?.ok;
    } catch (error) {
      this.logger.error(`mail connection not saved: ${sqlState(error) ?? "unknown error"}`);
      throw AppError.internal();
    }
    if (!ok) throw AppError.forbidden();
  }

  /** POST /admin/mail/outbox/:id/retry. */
  async requeue(id: string): Promise<MailOutboxFailure> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    if (!UUID.test(id)) throw AppError.notFound("errors.mailOutboxNotFound");
    const o = schema.emailOutbox;
    const [existing] = await tx.db.select({ sentAt: o.sentAt }).from(o).where(eq(o.id, id)).limit(1);
    if (!existing) throw AppError.notFound("errors.mailOutboxNotFound");
    if (existing.sentAt) throw AppError.unprocessable("errors.mailAlreadySent");

    const answer = await tx.db.execute(sql`select ecapital.email_outbox_requeue(${id}::uuid) as ok`);
    if (!(answer.rows[0] as { ok?: boolean } | undefined)?.ok) throw AppError.forbidden();

    const [row] = await tx.db
      .select({
        id: o.id,
        toEmail: o.toEmail,
        subject: o.subjectEl,
        entityType: o.entityType,
        attempts: o.attempts,
        lastErrorCode: o.lastErrorCode,
        lastError: o.error,
        createdAt: o.createdAt,
        failedAt: o.failedAt,
        skippedAt: o.skippedAt,
        nextAttemptAt: o.nextAttemptAt,
      })
      .from(o)
      .where(eq(o.id, id))
      .limit(1);
    return toFailure(row);
  }

  /**
   * POST /admin/mail/test. One e-mail, straight to Graph and not through the
   * queue, to the caller's own address and nobody else's. Works with the
   * queue switched off: that is what it is for. The result is kept with the
   * connection it ran on, and a success is what lets the administrator switch
   * the queue on.
   */
  async sendTest(): Promise<MailTestResult> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    const lease = await this.connection.acquire();
    try {
      const { settings, client } = lease;
      if (!settings.configured) throw AppError.conflict("errors.mailNotConfigured");

      const [me] = await tx.db
        .select({ email: schema.appUser.email, name: schema.appUser.name })
        .from(schema.appUser)
        .where(eq(schema.appUser.subject, tx.context.userId))
        .limit(1);
      if (!me?.email) throw AppError.unprocessable("errors.mailNoOwnAddress");

      const ranAt = new Date();
      const when = new Intl.DateTimeFormat("el-GR", {
        timeZone: "Europe/Nicosia",
        dateStyle: "short",
        timeStyle: "short",
      }).format(ranAt);
      const answer = await client.send({
        to: me.email,
        toName: me.name,
        subject: "eCapital — δοκιμαστικό μήνυμα",
        body: [
          `Το μήνυμα αυτό στάλθηκε από τη σελίδα «E-mail (Microsoft 365)» του eCapital, ${when}.`,
          `Αποστολέας: ${settings.sender ?? ""}.`,
          "Αν το διαβάζετε, η σύνδεση με το Microsoft 365 λειτουργεί.",
          "",
          "This message was sent from eCapital's «E-mail (Microsoft 365)» page. If you can read it, the Microsoft 365 connection works.",
        ].join("\n"),
      });

      const ok = answer.outcome === "sent";
      const code = answer.outcome === "sent" ? null : answer.code;
      if (settings.revision !== null) {
        await tx.db.execute(
          sql`select ecapital.mail_connection_record_test(${settings.revision}::int, ${ok}::boolean, ${code}::text)`,
        );
      }
      if (ok) this.logger.log("mail test: Graph accepted the test e-mail");
      else this.logger.warn(`mail test: ${code}`);
      return {
        ok,
        to: me.email,
        status: answer.status,
        code,
        message: answer.outcome === "sent" ? null : answer.message,
        ranAt: ranAt.toISOString(),
      };
    } finally {
      lease.release();
    }
  }
}

/** A refused field: the issue's own sentence, under a key the form maps back to its input. */
function refused(message: string | undefined): AppError {
  const issue = MailConnectionIssue.safeParse(message);
  return AppError.badRequest(issue.success ? `mailConnection.${issue.data}` : "errors.badRequest");
}

function iso(value: Date | string | null | undefined): string | null {
  return value ? new Date(value).toISOString() : null;
}

function toFailure(row: {
  id: string;
  toEmail: string;
  subject: string;
  entityType: string;
  attempts: number;
  lastErrorCode: string | null;
  lastError: string | null;
  createdAt: Date;
  failedAt: Date | null;
  skippedAt: Date | null;
  nextAttemptAt: Date;
}): MailOutboxFailure {
  return {
    id: row.id,
    state: row.failedAt ? "failed" : row.skippedAt ? "skipped" : "retrying",
    toEmail: row.toEmail,
    subject: row.subject,
    entityType: row.entityType,
    attempts: row.attempts,
    lastErrorCode: row.lastErrorCode,
    lastError: row.lastError,
    createdAt: row.createdAt.toISOString(),
    failedAt: row.failedAt ? row.failedAt.toISOString() : null,
    skippedAt: row.skippedAt ? row.skippedAt.toISOString() : null,
    nextAttemptAt: row.failedAt || row.skippedAt ? null : row.nextAttemptAt.toISOString(),
  };
}
