import { AuthMode } from "@ecapital/shared";
import { z } from "zod";

// Every environment variable the API reads, in one place, validated at boot.
// A missing or malformed variable stops the process with a message naming it
// rather than failing later inside a request. apps/api/.env.example documents
// each one in a line.

const booleanish = z
  .union([z.boolean(), z.string()])
  .transform((v) => v === true || v === "1" || v === "true")
  .pipe(z.boolean());

const EnvSchema = z
  .object({
    NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
    PORT: z.coerce.number().int().positive().default(3001),
    LOG_LEVEL: z
      .enum(["fatal", "error", "warn", "info", "debug", "trace", "silent"])
      .default("info"),

    DATABASE_URL: z.string().min(1),
    MIGRATION_DATABASE_URL: z.string().optional(),
    DATABASE_POOL_MAX: z.coerce.number().int().positive().default(10),

    // ADR-0018. Left unset it is derived from DEV_AUTH, so every environment
    // written before ADR-0018 keeps working unchanged: DEV_AUTH=1 means dev,
    // anything else means oidc.
    AUTH_MODE: AuthMode.optional(),
    DEV_AUTH: booleanish.default(false),
    DEV_AUTH_SECRET: z.string().min(16).default("ecapital-dev-auth-secret-not-for-production"),
    // The key the session token is signed with in dev and ldap mode. Falls
    // back to DEV_AUTH_SECRET, which is what it used to be called.
    SESSION_SECRET: z.string().min(16).optional(),
    // Production hardening (ADR-0018 §5): the stub must not be reachable on
    // the ΟΚΥπΥ server. Refusing the boot is louder than a log line nobody
    // reads, and the escape hatch exists only for the hour after a migration
    // when somebody genuinely needs it.
    ALLOW_DEV_AUTH_IN_PRODUCTION: booleanish.default(false),

    OIDC_ISSUER: z.string().optional(),
    OIDC_CLIENT_ID: z.string().optional(),
    OIDC_AUDIENCE: z.string().optional(),
    OIDC_JWKS_URI: z.string().optional(),

    // ADR-0018 — the ΟΚΥπΥ Active Directory, the same one eMAP and eFinance
    // bind against (ihcis.local, simple bind with the user's UPN).
    LDAP_URL: z.string().optional(),
    LDAP_BASE_DN: z.string().optional(),
    LDAP_DOMAIN: z.string().optional(),
    LDAP_START_TLS: booleanish.default(false),
    LDAP_UID_ATTRIBUTE: z.string().default("sAMAccountName"),
    LDAP_TIMEOUT_MS: z.coerce.number().int().positive().default(8000),

    // ADR-0019 §4 — the sibling systems on the same server. Optional: with
    // neither set, the link-outs simply do not appear.
    EMAP_URL: z.string().optional(),
    EFINANCE_URL: z.string().optional(),
    // ADR-0022 §5, ADR-0029 — the bearer token eFinance issues eCapital as
    // its one caller on the loopback contract. **Never in the repo**: it is
    // generated on the server with eFinance's own script and captured into
    // /etc/ecapital/api.env (RUNBOOK §3). Read only by `EFinanceClient`.
    // Unset, blank or the template's CHANGE-ME means «not placed yet»: the
    // client reports `configured: false`, nothing is pushed or read, and
    // every caller degrades instead of failing — not a boot failure.
    EFINANCE_TOKEN: z.string().optional(),
    // ADR-0022 §1 — where eFinance answers the loopback contract. Fixed by
    // that contract to the same host's port 5004 in production; overridable
    // so a UAT box that runs eFinance elsewhere can still be pointed at it.
    EFINANCE_API_URL: z.string().url().default("http://127.0.0.1:5004"),
    // ADR-0029 addendum, 02/10/2026 — the write direction has its own switch.
    // Off, eCapital still reads invoices, requisitions and the budget
    // position, but never calls PUT /api/v1/capital/contracts: a UAT server
    // seeded with sample contracts must not fill eFinance's contract picker
    // with fiction, and production turns it on deliberately, once, when the
    // real register is in. "1" or "true" enables it; anything else is off.
    EFINANCE_PUSH_ENABLED: z
      .string()
      .optional()
      .transform((v) => v === "1" || v?.toLowerCase() === "true"),

    // ADR-0036 — SAP administration's connector for the capital spending
    // lines (`sap_capex_lineitem_export`). Both optional. The key is
    // **never in the repo**: it is placed on the server file to file like the
    // eArchive token and read only by `SapMcpReader`, which never logs it.
    // Without both (or with a blank or CHANGE-ME key) the connector reports
    // errors.costSourceNotConfigured and the file upload is the way in.
    SAP_CONNECTOR_URL: z.string().optional(),
    SAP_CONNECTOR_KEY: z.string().optional(),

    // ADR-0023 — eArchive, ΟΚΥπΥ's protocol and records system (formerly
    // eMetroon), on the loopback beside eCapital's own API.
    EARCHIVE_URL: z.string().default("http://127.0.0.1:5011"),
    // The bearer token eArchive issues eCapital. **Never in the repo.**
    // Marios generates it on the server and writes it into both .env files
    // himself; it is never sent in email or chat. Left unset, the API wires
    // the NullClient: documents are recorded and queued and nothing is sent,
    // which is the «hold until the token is placed» rule.
    // A blank value, or the CHANGE-ME the template ships with, counts as
    // «not placed yet» rather than as a boot failure: the server is meant to
    // run with the queue holding until the real token lands.
    ECAPITAL_INGEST_TOKEN: z
      .string()
      .optional()
      .transform((value) => {
        const token = value?.trim();
        return token && token !== "CHANGE-ME" && token.length >= 16 ? token : undefined;
      }),
    EARCHIVE_TIMEOUT_MS: z.coerce.number().int().positive().default(30_000),
    // Where the bytes wait until eArchive has them. eCapital is not an
    // archive (INTEGRATION §6): this is the operational copy a multipart
    // upload needs in hand, and nothing else. `/var/lib/ecapital/documents`
    // on the ΟΚΥπΥ server (RUNBOOK §11).
    DOCUMENT_STORE_DIR: z.string().min(1).default("./var/documents"),

    // ADR-0040 — Microsoft Graph, for the e-mails eCapital queues in
    // `email_outbox`. Since ADR-0041 the connection is entered on the page
    // «E-mail (Microsoft 365)» and stored encrypted; these lines are the
    // fallback and count only while nothing has been saved there.
    // All optional and all read as plain strings here:
    // mail/mail-settings.ts decides what each one means, and an unset, blank
    // or CHANGE-ME value is «not configured», never a boot failure, the same
    // hold EFINANCE_TOKEN and ECAPITAL_INGEST_TOKEN keep.
    //   MSGRAPH_TENANT_ID, MSGRAPH_CLIENT_ID  the two GUIDs of the app
    //     registration IT makes in Entra ID. Not secret.
    //   MSGRAPH_CLIENT_SECRET  **never in the repo**, never logged, never in a
    //     response. Normally empty: IT enters it on the page (RUNBOOK §12).
    //   MSGRAPH_SENDER  the mailbox the mail is sent from (a shared mailbox).
    //   MSGRAPH_SECRET_EXPIRES  YYYY-MM-DD, only to warn on the settings page.
    //   MSGRAPH_SEND_ENABLED  "1" or "true" drains the queue, while nothing is
    //     saved on the page. Off by default, so placing the values and pressing «Δοκιμή» sends one test e-mail
    //     and not the backlog the queue has held since go-live.
    //   MSGRAPH_PROXY_URL  an outbound HTTPS proxy for the two Microsoft
    //     hosts only, when the server cannot reach them directly.
    MSGRAPH_TENANT_ID: z.string().optional(),
    MSGRAPH_CLIENT_ID: z.string().optional(),
    MSGRAPH_CLIENT_SECRET: z.string().optional(),
    MSGRAPH_SENDER: z.string().optional(),
    MSGRAPH_SECRET_EXPIRES: z.string().optional(),
    MSGRAPH_SEND_ENABLED: z.string().optional(),
    MSGRAPH_PROXY_URL: z.string().optional(),

    // Production hardening (ADR-0018 §5). Behind cloudflared the API is
    // reached only over the loopback, so it should not listen anywhere else.
    BIND_HOST: z.string().optional(),
    // Trust X-Forwarded-For / -Proto / -Host. On only behind a proxy that
    // sets them: trusting them on a directly reachable port lets a caller
    // write whatever address it likes into the audit log.
    TRUST_PROXY: booleanish.default(false),

    // CAPEX-01 §6.4 — «Hospital Director for anything above a threshold
    // duration or any Class V». The brief names no threshold, so 72 hours is
    // an ASSUMPTION (ADR-0026) and it is a setting rather than a constant, so
    // a hospital that wants the Director on anything over two days changes it
    // without a release. Stricter readings are safe: lowering it adds an
    // approver, it never removes one.
    PERMIT_DIRECTOR_THRESHOLD_HOURS: z.coerce.number().int().positive().default(72),

    DEFAULT_LOCALE: z.enum(["el", "en"]).default("el"),
    CORS_ORIGINS: z.string().default("http://localhost:3000"),
  })
  .superRefine((env, ctx) => {
    const mode = env.AUTH_MODE ?? (env.DEV_AUTH ? "dev" : "oidc");

    // Production must not fall back to the stub, and whichever directory it
    // does use, it must know where that directory is. Getting either wrong is
    // an access-control failure, so it is a boot failure (R01, ADR-0018).
    if (env.NODE_ENV === "production" && (mode === "dev" || env.DEV_AUTH)) {
      if (!env.ALLOW_DEV_AUTH_IN_PRODUCTION) {
        ctx.addIssue({
          code: "custom",
          path: ["DEV_AUTH"],
          message:
            "DEV_AUTH cannot be on in production. Set AUTH_MODE=ldap (or oidc), or set ALLOW_DEV_AUTH_IN_PRODUCTION=1 if you really mean it.",
        });
      }
    }
    if (mode === "oidc" && (!env.OIDC_ISSUER || !env.OIDC_AUDIENCE)) {
      ctx.addIssue({
        code: "custom",
        path: ["OIDC_ISSUER"],
        message: "OIDC_ISSUER and OIDC_AUDIENCE are required when AUTH_MODE is oidc",
      });
    }
    if (mode === "ldap" && (!env.LDAP_URL || !env.LDAP_BASE_DN || !env.LDAP_DOMAIN)) {
      ctx.addIssue({
        code: "custom",
        path: ["LDAP_URL"],
        message: "LDAP_URL, LDAP_BASE_DN and LDAP_DOMAIN are required when AUTH_MODE is ldap",
      });
    }
  });

export type AppConfig = Readonly<z.infer<typeof EnvSchema>> & {
  readonly migrationDatabaseUrl: string;
  readonly corsOrigins: string[];
  /** dev | ldap | oidc, after the DEV_AUTH fallback has been applied. */
  readonly authMode: AuthMode;
  /** The key the dev and ldap session tokens are signed with. */
  readonly sessionSecret: string;
  /** True when DEV_AUTH is on in production because somebody insisted. */
  readonly devAuthForcedInProduction: boolean;
};

export function loadConfig(source: NodeJS.ProcessEnv = process.env): AppConfig {
  const parsed = EnvSchema.safeParse(source);
  if (!parsed.success) {
    const lines = parsed.error.issues.map((i) => `  ${i.path.join(".") || "(root)"}: ${i.message}`);
    throw new Error(`Environment is not usable:\n${lines.join("\n")}`);
  }
  const env = parsed.data;
  const authMode: AuthMode = env.AUTH_MODE ?? (env.DEV_AUTH ? "dev" : "oidc");
  return Object.freeze({
    ...env,
    migrationDatabaseUrl: env.MIGRATION_DATABASE_URL ?? env.DATABASE_URL,
    corsOrigins: env.CORS_ORIGINS.split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    authMode,
    sessionSecret: env.SESSION_SECRET ?? env.DEV_AUTH_SECRET,
    devAuthForcedInProduction:
      env.NODE_ENV === "production" &&
      (authMode === "dev" || env.DEV_AUTH) &&
      env.ALLOW_DEV_AUTH_IN_PRODUCTION,
  });
}

export const CONFIG = Symbol("ecapital.config");
