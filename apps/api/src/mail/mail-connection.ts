/**
 * ADR-0041 — which Microsoft 365 connection is in force, and the Graph client
 * built from it.
 *
 * The values are read from the database each time they are needed, not at
 * boot: a save on the page is what the next e-mail uses, with no restart. A
 * row in `ecapital.mail_connection` is the whole answer; the MSGRAPH_* lines
 * of api.env count only while there is none (`resolveMailSettings`).
 *
 * RULE: the row is read here over the unscoped pool, with nobody signed in,
 * because that is the only kind of session `mail_connection_runtime()` hands
 * the ciphertext to. The page reads `mail_connection_view()` instead, which
 * has no such column (mail.service.ts).
 *
 * The client is kept while the connection's values stay the same, so its
 * access token is cached across passes, and replaced the moment one changes;
 * the token goes with the old client. Whoever is sending holds a lease: a
 * replaced client's proxy connection is closed when its last lease is
 * returned, never under a request in flight.
 */
import { Inject, Injectable, Logger, type OnModuleDestroy } from "@nestjs/common";
import { sql } from "drizzle-orm";
import { CONFIG, type AppConfig } from "../config";
import { DatabaseService } from "../db/client";
import type { GraphMailClient } from "./graph-client";
import { type MailSettingsResolved, resolveMailSettings } from "./mail-settings";
import { GRAPH_CLIENT_FACTORY, type GraphClientFactory } from "./mail-tokens";
import { SecretBox } from "./secret-box";

interface RuntimeRow {
  tenant_id: string;
  client_id: string;
  sender: string;
  proxy_url: string | null;
  secret_encrypted: string | null;
  secret_expires: string | null;
  send_enabled: boolean;
  connection_revision: number;
}

/** The connection as it is now, and a key that changes when any value the client is built from does. */
interface Snapshot {
  key: string;
  settings: MailSettingsResolved;
}

interface HeldClient {
  key: string;
  client: GraphMailClient;
  leases: number;
  retired: boolean;
}

export interface MailLease {
  readonly settings: MailSettingsResolved;
  readonly client: GraphMailClient;
  /** True while the same connection is in force and its queue is still on. Asked before every message of a pass. */
  stillSending(): Promise<boolean>;
  release(): void;
}

@Injectable()
export class MailConnection implements OnModuleDestroy {
  private readonly logger = new Logger(MailConnection.name);
  private readonly fromEnv: MailSettingsResolved;
  private readonly box: SecretBox | null;
  private held: HeldClient | null = null;
  private opened: { envelope: string; secret: string | null } | null = null;

  constructor(
    @Inject(CONFIG) config: AppConfig,
    private readonly database: DatabaseService,
    @Inject(GRAPH_CLIENT_FACTORY) private readonly makeClient: GraphClientFactory,
  ) {
    this.fromEnv = resolveMailSettings(config);
    // RULE (ADR-0041): SESSION_SECRET itself, not `config.sessionSecret`,
    // which falls back to a development default anybody can read in the
    // repository.
    this.box = config.SESSION_SECRET ? new SecretBox(config.SESSION_SECRET) : null;
  }

  /** False: there is no key to encrypt with, so the page cannot save. */
  get canStoreSecret(): boolean {
    return this.box !== null;
  }

  /** The envelope for a secret. Callers check `canStoreSecret` first. */
  seal(secret: string): string {
    if (!this.box) throw new Error("no SESSION_SECRET to encrypt with");
    return this.box.seal(secret);
  }

  /** The values in force. */
  async current(): Promise<MailSettingsResolved> {
    return (await this.snapshot()).settings;
  }

  /** The values in force and the client for them, until `release()`. */
  async acquire(): Promise<MailLease> {
    const { key, settings } = await this.snapshot();
    if (this.held?.key !== key) {
      const previous = this.held;
      this.held = { key, client: this.makeClient(settings), leases: 0, retired: false };
      if (previous) {
        previous.retired = true;
        this.closeIfIdle(previous);
      }
    }
    const held = this.held;
    held.leases += 1;
    let released = false;
    return {
      settings,
      client: held.client,
      stillSending: async () => {
        const now = await this.snapshot();
        return now.key === key && now.settings.configured && now.settings.sendEnabled;
      },
      release: () => {
        if (released) return;
        released = true;
        held.leases -= 1;
        this.closeIfIdle(held);
      },
    };
  }

  async onModuleDestroy(): Promise<void> {
    if (!this.held) return;
    this.held.retired = true;
    this.closeIfIdle(this.held);
    this.held = null;
  }

  private closeIfIdle(held: HeldClient): void {
    if (!held.retired || held.leases > 0) return;
    held.client.close().catch(() => undefined);
  }

  private async snapshot(): Promise<Snapshot> {
    const answer = await this.database.unscoped.execute(sql`select * from ecapital.mail_connection_runtime()`);
    const row = (answer.rows as unknown as RuntimeRow[])[0];
    if (!row) return { key: "server", settings: this.fromEnv };

    const clientSecret = this.openSecret(row.secret_encrypted);
    return {
      // The envelope stands in for the secret: its IV is new on every write.
      key: JSON.stringify([row.tenant_id, row.client_id, row.sender, row.proxy_url, row.secret_encrypted]),
      settings: {
        source: "database",
        configured: clientSecret !== null,
        tenantId: row.tenant_id,
        clientId: row.client_id,
        sender: row.sender,
        clientSecret,
        secretSet: row.secret_encrypted !== null,
        secretUnreadable: row.secret_encrypted !== null && clientSecret === null,
        secretExpires: row.secret_expires,
        sendEnabled: row.send_enabled,
        proxyUrl: row.proxy_url,
        issues: [],
        revision: row.connection_revision,
      },
    };
  }

  /** Opened once per envelope. One that does not open is said once in the log and is null from then on. */
  private openSecret(envelope: string | null): string | null {
    if (envelope === null) return null;
    if (this.opened?.envelope === envelope) return this.opened.secret;
    let secret: string | null = null;
    try {
      secret = this.box ? this.box.open(envelope) : null;
    } catch {
      secret = null;
    }
    if (secret === null) {
      this.logger.error(
        "the stored Microsoft 365 client secret does not open: SESSION_SECRET is missing or has changed. The queue waits until the secret is entered again on the e-mail page.",
      );
    }
    this.opened = { envelope, secret };
    return secret;
  }
}
