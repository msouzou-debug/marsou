"use client";

// S24m «E-mail (Microsoft 365)» — ADR-0040
//
/**
 * MailAdmin — the administrator's view of the Microsoft 365 connection: what
 * the server has in its env file, whether the queue is being sent, the queue
 * counts and the latest failures, a «Δοκιμή» button and «Επανάληψη» per
 * failure.
 *
 * | Prop          | Type                     | Notes                                                        |
 * |---------------|--------------------------|--------------------------------------------------------------|
 * | state         | MailAdminState           | default, loading, error, offline.                            |
 * | data          | MailSettings?            | `GET /admin/mail`. Ignored in loading and error.             |
 * | loadError     | string?                  | The API's sentence when the page did not load.               |
 * | onReload      | () => void               | Retry after a load error.                                    |
 * | testing       | boolean                  | The test e-mail is in flight.                                |
 * | testResult    | MailTestResult?          | The last «Δοκιμή» made from this page.                       |
 * | testError     | string?                  | The call itself failed (409 not configured, the network).    |
 * | onTest        | () => void               | `POST /admin/mail/test`.                                     |
 * | requeueingId  | string?                  | The failure whose «Επανάληψη» is in flight.                  |
 * | requeueError  | string?                  | The API's sentence when a requeue was refused.               |
 * | onRequeue     | (id) => void             | `POST /admin/mail/outbox/:id/retry`.                         |
 *
 * RULE (ADR-0040): the page never holds the client secret. The API answers
 * «set» or «not set» and the expiry date; there is no field for the value
 * and so nothing here can show it. The proxy address is not shown either,
 * because it can carry a password: only whether one is set.
 *
 * RULE: the values are changed on the server, not here. The page says where
 * they live; it has no form, so it cannot suggest otherwise.
 *
 * RULE (UI instructions §4): one filled blue button per view, «Δοκιμή».
 * «Επανάληψη» in each failure row is secondary.
 *
 * The page is admin-only (the route's NoPermission), so no-permission is not
 * one of this component's states. «No failures» is a line inside the
 * failures block, not an empty state of the page.
 */
import { useTranslations } from "next-intl";
import { AlertTriangle, CircleCheck, CircleSlash, LoaderCircle } from "lucide-react";
import { MAIL_MAX_AGE_DAYS, type MailOutboxFailure, type MailSettings, type MailTestResult } from "@ecapital/shared";
import { KpiTile } from "@/components/kpi-tile";
import { formatDate, formatDateTime, formatInt } from "@/lib/format";

export type MailAdminState = "default" | "loading" | "error" | "offline";

export interface MailAdminProps {
  state: MailAdminState;
  data?: MailSettings;
  loadError?: string;
  onReload?: () => void;
  testing?: boolean;
  testResult?: MailTestResult;
  testError?: string;
  onTest: () => void;
  requeueingId?: string | null;
  requeueError?: string;
  onRequeue: (id: string) => void;
}

function Row({ label, children, testId }: { label: string; children: React.ReactNode; testId?: string }) {
  return (
    <div className="grid gap-s-1 border-b border-k-grey py-s-2 last:border-b-0 tablet:grid-cols-[260px_1fr] tablet:gap-s-3">
      <dt className="text-k-text">{label}</dt>
      <dd className="break-all text-k-ink" data-testid={testId}>
        {children}
      </dd>
    </div>
  );
}

function YesNo({ on, yes, no }: { on: boolean; yes: string; no: string }) {
  const Icon = on ? CircleCheck : CircleSlash;
  return (
    <span className="inline-flex items-center gap-s-1">
      <Icon size={16} strokeWidth={1.5} aria-hidden="true" className={on ? "text-k-green" : "text-k-text"} />
      {on ? yes : no}
    </span>
  );
}

export function MailAdmin({
  state,
  data,
  loadError,
  onReload,
  testing = false,
  testResult,
  testError,
  onTest,
  requeueingId,
  requeueError,
  onRequeue,
}: MailAdminProps) {
  const t = useTranslations("screens.s24m");
  const tStates = useTranslations("states");
  const offline = state === "offline";

  const header = (
    <div>
      <h1 id="mail-admin-title" className="text-fs-20">
        {t("title")}
      </h1>
      <p className="mt-s-1 text-fs-14 text-k-text">{t("intro")}</p>
    </div>
  );

  if (state === "loading") {
    return (
      <section aria-labelledby="mail-admin-title" aria-busy="true" className="grid max-w-[880px] gap-s-4 rounded-k border border-k-grey bg-k-white p-s-5">
        {header}
        <div className="grid gap-s-2" data-testid="mail-loading">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-[20px] animate-pulse rounded-k bg-k-grey" />
          ))}
        </div>
      </section>
    );
  }

  if (state === "error" || !data) {
    return (
      <section aria-labelledby="mail-admin-title" className="grid max-w-[880px] gap-s-4 rounded-k border border-k-grey bg-k-white p-s-5">
        {header}
        <p role="alert" className="text-fs-14 text-k-red">
          {loadError ?? tStates("error.loadFailed")}
        </p>
        {onReload && (
          <button
            type="button"
            onClick={onReload}
            className="min-h-[44px] w-fit rounded-k border border-k-grey px-s-5 text-fs-14 font-bold text-k-blue-deep"
          >
            {t("reload")}
          </button>
        )}
      </section>
    );
  }

  const days = data.secretExpiresInDays;
  const expired = days !== null && days < 0;

  return (
    <section aria-labelledby="mail-admin-title" className="grid max-w-[880px] gap-s-5 rounded-k border border-k-grey bg-k-white p-s-5">
      {header}
      {offline && <p className="text-fs-14 text-k-text">{tStates("offline.readOnly")}</p>}

      {/* The connection, as the server has it. */}
      <div className="grid gap-s-2">
        <h2 className="text-fs-16 font-bold text-k-ink">{t("connection")}</h2>
        <p
          data-testid="mail-configured"
          className={
            data.configured
              ? "flex items-center gap-s-2 rounded-k bg-k-green-bg p-s-3 text-fs-14 text-k-ink"
              : "flex items-center gap-s-2 rounded-k bg-k-amber-bg p-s-3 text-fs-14 text-k-ink"
          }
        >
          {data.configured ? (
            <CircleCheck size={20} strokeWidth={1.5} aria-hidden="true" className="text-k-green" />
          ) : (
            <AlertTriangle size={20} strokeWidth={1.5} aria-hidden="true" className="text-k-amber" />
          )}
          {data.configured ? t("configured") : t("notConfigured")}
        </p>

        <dl className="text-fs-14">
          <Row label={t("tenantId")} testId="mail-tenant">
            {data.tenantId ?? <span className="text-k-text">{t("notSet")}</span>}
          </Row>
          <Row label={t("clientId")} testId="mail-client">
            {data.clientId ?? <span className="text-k-text">{t("notSet")}</span>}
          </Row>
          <Row label={t("sender")} testId="mail-sender">
            {data.sender ?? <span className="text-k-text">{t("notSet")}</span>}
          </Row>
          <Row label={t("secret")} testId="mail-secret">
            {t(data.secretSet ? "secretSet" : "secretNotSet")}
          </Row>
          <Row label={t("secretExpires")} testId="mail-secret-expires">
            {data.secretExpires === null ? (
              <span className="text-k-text">{t("secretExpiresUnknown")}</span>
            ) : expired ? (
              t("secretExpired", { date: formatDate(data.secretExpires) })
            ) : (
              t("secretExpiresIn", { date: formatDate(data.secretExpires), days: days ?? 0 })
            )}
          </Row>
          <Row label={t("proxy")} testId="mail-proxy">
            {t(data.proxySet ? "proxySet" : "proxyNotSet")}
          </Row>
          <Row label={t("sending")} testId="mail-sending">
            <YesNo on={data.sendEnabled} yes={t("sendingOn")} no={t("sendingOff")} />
          </Row>
        </dl>

        {data.secretExpiryWarning && (
          <p role="status" data-testid="mail-expiry-warning" className="rounded-k border border-k-amber bg-k-amber-bg p-s-3 text-fs-14 text-k-ink">
            {expired ? t("secretExpiredWarning") : t("secretExpiryWarning", { days: days ?? 0 })}
          </p>
        )}
        {data.issues.length > 0 && (
          <div role="status" className="rounded-k border border-k-amber bg-k-amber-bg p-s-3 text-fs-14 text-k-ink">
            <p className="font-bold">{t("issuesTitle")}</p>
            <ul className="mt-s-1 list-disc pl-s-5">
              {data.issues.map((issue) => (
                <li key={issue}>{t(`issues.${issue}`)}</li>
              ))}
            </ul>
          </div>
        )}
        {!data.configured && <p className="text-fs-14 text-k-text">{t("whereValuesLive")}</p>}
        {data.configured && !data.sendEnabled && <p className="text-fs-14 text-k-text">{t("sendingOffHelp")}</p>}
      </div>

      {/* «Δοκιμή»: one e-mail, to the administrator, now. */}
      <div className="grid gap-s-2">
        <h2 className="text-fs-16 font-bold text-k-ink">{t("testTitle")}</h2>
        <p className="text-fs-14 text-k-text">{t("testHelp")}</p>
        <button
          type="button"
          onClick={onTest}
          disabled={testing || offline || !data.configured}
          className="flex min-h-[44px] w-fit items-center gap-s-2 rounded-k bg-k-blue px-s-5 text-fs-14 font-bold text-k-white shadow-k disabled:opacity-60"
        >
          {testing && <LoaderCircle size={20} strokeWidth={1.5} aria-hidden="true" className="animate-spin" />}
          {t("test")}
        </button>
        <div aria-live="polite" className="text-fs-14">
          {testError && (
            <p role="alert" className="text-k-red">
              {testError}
            </p>
          )}
          {testResult?.ok && (
            <p data-testid="mail-test-ok" className="text-k-ink">
              {t("testOk", { to: testResult.to, when: formatDateTime(testResult.ranAt) })}
            </p>
          )}
          {testResult && !testResult.ok && (
            <p role="alert" data-testid="mail-test-failed" className="text-k-red">
              {t("testFailed", {
                code: testResult.code ?? (testResult.status === null ? "—" : String(testResult.status)),
                message: testResult.message ?? "",
              })}
            </p>
          )}
        </div>
      </div>

      {/* The queue. */}
      <div className="grid gap-s-3">
        <h2 className="text-fs-16 font-bold text-k-ink">{t("queueTitle")}</h2>
        <div className="grid gap-s-3 tablet:grid-cols-4">
          <KpiTile label={t("pending")} value={formatInt(data.counts.pending)} />
          <KpiTile label={t("sent")} value={formatInt(data.counts.sent)} />
          <KpiTile label={t("failed")} value={formatInt(data.counts.failed)} />
          <KpiTile label={t("skipped")} value={formatInt(data.counts.skipped)} />
        </div>
        <p className="text-fs-14 text-k-text">{t("skipHelp", { days: MAIL_MAX_AGE_DAYS })}</p>

        <h3 className="text-fs-14 font-bold text-k-ink">{t("failuresTitle")}</h3>
        {requeueError && (
          <p role="alert" className="text-fs-14 text-k-red">
            {requeueError}
          </p>
        )}
        {data.failures.length === 0 ? (
          <p className="text-fs-14 text-k-text">{t("noFailures")}</p>
        ) : (
          <ul className="grid gap-s-2" data-testid="mail-failures">
            {data.failures.map((failure) => (
              <FailureRow
                key={failure.id}
                failure={failure}
                busy={requeueingId === failure.id}
                disabled={offline || Boolean(requeueingId)}
                onRequeue={onRequeue}
              />
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function FailureRow({
  failure,
  busy,
  disabled,
  onRequeue,
}: {
  failure: MailOutboxFailure;
  busy: boolean;
  disabled: boolean;
  onRequeue: (id: string) => void;
}) {
  const t = useTranslations("screens.s24m");
  return (
    <li className="grid gap-s-2 rounded-k border border-k-grey p-s-3 text-fs-14 tablet:grid-cols-[1fr_auto] tablet:items-start">
      <div className="grid gap-s-1">
        <p className="font-bold text-k-ink">{failure.subject}</p>
        <p className="text-k-text">
          {t("failureTo", { to: failure.toEmail })} · {t("attempts", { count: failure.attempts })}
        </p>
        {(failure.lastErrorCode || failure.lastError) && (
          <p className="text-k-red">
            {failure.lastErrorCode ? `${failure.lastErrorCode}: ` : ""}
            {failure.lastError ?? ""}
          </p>
        )}
        <p className="text-k-text">
          {failure.state === "failed"
            ? t("stateFailed", { when: formatDateTime(failure.failedAt ?? failure.createdAt) })
            : failure.state === "skipped"
              ? t("stateSkipped", {
                  created: formatDateTime(failure.createdAt),
                  when: formatDateTime(failure.skippedAt ?? failure.createdAt),
                })
              : t("stateRetrying", { when: formatDateTime(failure.nextAttemptAt ?? failure.createdAt) })}
        </p>
      </div>
      <button
        type="button"
        onClick={() => onRequeue(failure.id)}
        disabled={disabled}
        aria-label={t("retryFor", { subject: failure.subject })}
        className="flex min-h-[44px] items-center gap-s-2 rounded-k border border-k-grey px-s-4 font-bold text-k-blue-deep disabled:opacity-60"
      >
        {busy && <LoaderCircle size={16} strokeWidth={1.5} aria-hidden="true" className="animate-spin" />}
        {t("retry")}
      </button>
    </li>
  );
}
