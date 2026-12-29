/**
 * ADR-0040 — the outbox sender and what the settings page asks of it.
 *
 * The sender, once a minute: only when the connection is configured AND
 * MSGRAPH_SEND_ENABLED is on, take a small batch of due rows off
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
 */
import { Inject, Injectable, Logger, type OnModuleInit } from "@nestjs/common";
import { Interval } from "@nestjs/schedule";
import { MAIL_MAX_AGE_DAYS, type MailOutboxFailure, type MailSettings, type MailTestResult } from "@ecapital/shared";
import { eq, sql } from "drizzle-orm";
import { UUID } from "../common/actor";
import { AppError } from "../common/errors";
import { CONFIG, type AppConfig } from "../config";
import { DatabaseService, currentTx } from "../db/client";
import * as schema from "../db/schema";
import { backoffMinutes } from "../documents/earchive-contract";
import { GraphMailClient } from "./graph-client";
import { MAIL_SETTINGS, GRAPH_MAIL_CLIENT } from "./mail-tokens";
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
    @Inject(GRAPH_MAIL_CLIENT) private readonly client: GraphMailClient,
    @Inject(MAIL_SETTINGS) private readonly settings: MailSettingsResolved,
    @Inject(CONFIG) private readonly config: AppConfig,
  ) {}

  onModuleInit(): void {
    // Which state the server is in, never the values that put it there.
    if (!this.settings.configured) {
      this.logger.warn("Microsoft Graph mail is not configured (MSGRAPH_*). E-mails are queued and nothing is sent.");
    } else if (!this.settings.sendEnabled) {
      this.logger.warn("Microsoft Graph mail is configured; MSGRAPH_SEND_ENABLED is off, so the queue is held.");
    }
    if (this.settings.issues.length) {
      this.logger.warn(`Microsoft Graph mail settings to check: ${this.settings.issues.join(", ")}`);
    }
  }

  get willSend(): boolean {
    return this.settings.configured && this.settings.sendEnabled;
  }

  @Interval("ecapital.mail.drain", MAIL_DRAIN_INTERVAL_MS)
  async drainTick(): Promise<void> {
    if (this.config.NODE_ENV === "test") return;
    try {
      await this.drain();
    } catch (error) {
      this.logger.error(`mail outbox pass did not complete: ${this.client.redact(messageOf(error))}`);
    }
  }

  /** One pass. `ids` narrows it to those rows (tests, a repair). */
  async drain(options: { limit?: number; ids?: string[] } = {}): Promise<DrainResult> {
    const result: DrainResult = { claimed: 0, sent: 0, failed: 0, skipped: 0, retrying: 0 };
    if (!this.willSend || this.draining) return result;
    this.draining = true;
    try {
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
        const answer = await this.client.send({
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
          for (const rest of rows.slice(index + 1)) {
            await this.database.unscoped.execute(
              sql`select ecapital.email_release(${rest.id}::uuid, ${next.toISOString()}::timestamptz)`,
            );
          }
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
      this.draining = false;
    }
  }

  private async markRetry(id: string, code: string, message: string, next: Date): Promise<void> {
    await this.database.unscoped.execute(
      sql`select ecapital.email_mark_retry(${id}::uuid, ${code}::text, ${message}::text, ${next.toISOString()}::timestamptz)`,
    );
  }

  // ------------------------------------------------------ the settings --

  /** GET /admin/mail, inside the caller's transaction: the counts are what their policy reads. */
  async overview(now: Date = new Date()): Promise<MailSettings> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    const o = schema.emailOutbox;

    const [counts] = await tx.db
      .select({
        pending: sql<number>`count(*) filter (where ${o.sentAt} is null and ${o.failedAt} is null and ${o.skippedAt} is null)::int`,
        sent: sql<number>`count(*) filter (where ${o.sentAt} is not null)::int`,
        failed: sql<number>`count(*) filter (where ${o.sentAt} is null and ${o.failedAt} is not null)::int`,
        skipped: sql<number>`count(*) filter (where ${o.sentAt} is null and ${o.skippedAt} is not null)::int`,
      })
      .from(o);

    const rows = await tx.db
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
      ...publicView(this.settings, now),
      counts: {
        pending: counts?.pending ?? 0,
        sent: counts?.sent ?? 0,
        failed: counts?.failed ?? 0,
        skipped: counts?.skipped ?? 0,
      },
      failures: rows.map(toFailure),
    };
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
   * queue, to the signed-in administrator's own address and nobody else's.
   * Works with MSGRAPH_SEND_ENABLED off: that is what it is for.
   */
  async sendTest(): Promise<MailTestResult> {
    const tx = currentTx();
    if (!tx) throw AppError.internal();
    if (!this.settings.configured) throw AppError.conflict("errors.mailNotConfigured");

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
    const answer = await this.client.send({
      to: me.email,
      toName: me.name,
      subject: "eCapital — δοκιμαστικό μήνυμα",
      body: [
        `Το μήνυμα αυτό στάλθηκε από τη σελίδα «E-mail (Microsoft 365)» του eCapital, ${when}.`,
        `Αποστολέας: ${this.settings.sender ?? ""}.`,
        "Αν το διαβάζετε, η σύνδεση με το Microsoft 365 λειτουργεί.",
        "",
        "This message was sent from eCapital's «E-mail (Microsoft 365)» page. If you can read it, the Microsoft 365 connection works.",
      ].join("\n"),
    });

    if (answer.outcome === "sent") {
      this.logger.log("mail test: Graph accepted the test e-mail");
      return { ok: true, to: me.email, status: answer.status, code: null, message: null, ranAt: ranAt.toISOString() };
    }
    this.logger.warn(`mail test: ${answer.code}`);
    return {
      ok: false,
      to: me.email,
      status: answer.status,
      code: answer.code,
      message: answer.message,
      ranAt: ranAt.toISOString(),
    };
  }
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

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
