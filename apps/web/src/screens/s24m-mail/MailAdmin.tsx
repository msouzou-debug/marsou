"use client";

// S24m «E-mail (Microsoft 365)» — ADR-0040, ADR-0041
//
/**
 * MailAdmin — the Microsoft 365 connection. The administrator and IT fill in
 * the values and send a test; the administrator also turns the queue on and
 * reads it.
 *
 * | Prop          | Type                        | Notes                                                        |
 * |---------------|-----------------------------|--------------------------------------------------------------|
 * | state         | MailAdminState              | default, loading, error, offline.                            |
 * | data          | MailSettings?               | `GET /admin/mail`. Ignored in loading and error.             |
 * | canEdit       | boolean                     | WRITE on the matrix's `mailConnection` row.                  |
 * | isAdmin       | boolean                     | The switch and the queue. IT gets neither.                   |
 * | loadError     | string?                     | The API's sentence when the page did not load.               |
 * | onReload      | () => void                  | Retry after a load error; the counts again before the switch. |
 * | saving        | boolean                     | The form or the deletion is in flight.                       |
 * | saved         | string?                     | One sentence after a save or a deletion.                     |
 * | saveError     | string?                     | A refusal that belongs to no single field.                   |
 * | onSave        | (values) => Promise<…>      | `PUT /admin/mail/connection`.                                |
 * | onClear       | () => void                  | `DELETE /admin/mail/connection/secret`.                      |
 * | switching     | boolean                     | The switch is in flight.                                     |
 * | switchError   | string?                     | The API's sentence when the switch was refused.              |
 * | onSwitch      | (enabled) => void           | `PUT /admin/mail/sending`.                                   |
 * | testing       | boolean                     | The test e-mail is in flight.                                |
 * | testResult    | MailTestResult?             | The last «Δοκιμή» made from this page.                       |
 * | testError     | string?                     | The call itself failed (409 not configured, the network).    |
 * | onTest        | () => void                  | `POST /admin/mail/test`.                                     |
 * | requeueingId  | string?                     | The failure whose «Επανάληψη» is in flight.                  |
 * | requeueError  | string?                     | The API's sentence when a requeue was refused.               |
 * | onRequeue     | (id) => void                | `POST /admin/mail/outbox/:id/retry`.                         |
 *
 * RULE (ADR-0041): the page never receives the client secret. The API answers
 * «set» or «not set», when, and the expiry date. What is typed stays in the
 * form's own input (ConnectionForm).
 *
 * RULE (ADR-0041): IT's `counts` and `failures` are null in the API's answer.
 * The queue block is drawn from them, so there is nothing here to hide.
 *
 * RULE (UI instructions §4): one filled blue button per view: «Αποθήκευση»
 * while something is unsaved, «Δοκιμή» otherwise.
 *
 * A role that may not open the page gets the route's NoPermission, so
 * no-permission is not one of this component's states. «No failures» is a
 * line inside the failures block, not an empty state of the page.
 */
import { useState } from "react";
import { useTranslations } from "next-intl";
import { AlertTriangle, ChevronRight, CircleCheck, LoaderCircle } from "lucide-react";
import {
  MAIL_MAX_AGE_DAYS,
  mailTestHint,
  type MailConnectionWrite,
  type MailOutboxFailure,
  type MailSettings,
  type MailTestResult,
} from "@ecapital/shared";
import { KpiTile } from "@/components/kpi-tile";
import { formatDateTime, formatInt } from "@/lib/format";
import { ConnectionForm, type SaveOutcome } from "./ConnectionForm";
import { SendingSwitch } from "./SendingSwitch";

export type MailAdminState = "default" | "loading" | "error" | "offline";

export interface MailAdminProps {
  state: MailAdminState;
  data?: MailSettings;
  canEdit?: boolean;
  isAdmin?: boolean;
  loadError?: string;
  onReload?: () => void;
  saving?: boolean;
  saved?: string;
  saveError?: string;
  onSave: (values: MailConnectionWrite) => Promise<SaveOutcome>;
  onClear: () => void;
  switching?: boolean;
  switchError?: string;
  onSwitch: (enabled: boolean) => void;
  testing?: boolean;
  testResult?: MailTestResult;
  testError?: string;
  onTest: () => void;
  requeueingId?: string | null;
  requeueError?: string;
  onRequeue: (id: string) => void;
}

const WARNING = "rounded-k border border-k-amber bg-k-amber-bg p-s-3 text-fs-14 text-k-ink";
const PANEL = "grid max-w-[880px] gap-s-5 rounded-k border border-k-grey bg-k-white p-s-5";

/** The steps on Microsoft's side, in the order they are done. */
const CHECKLIST = ["mailbox", "app", "secret", "permission", "network"] as const;

export function MailAdmin({
  state,
  data,
  canEdit = false,
  isAdmin = false,
  loadError,
  onReload,
  saving = false,
  saved,
  saveError,
  onSave,
  onClear,
  switching = false,
  switchError,
  onSwitch,
  testing = false,
  testResult,
  testError,
  onTest,
  requeueingId,
  requeueError,
  onRequeue,
}: MailAdminProps) {
  const [dirty, setDirty] = useState(false);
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
      <section aria-labelledby="mail-admin-title" aria-busy="true" className={PANEL}>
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
      <section aria-labelledby="mail-admin-title" className={PANEL}>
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
    <section aria-labelledby="mail-admin-title" className={PANEL}>
      {header}
      {offline && <p className="text-fs-14 text-k-text">{tStates("offline.readOnly")}</p>}

      <div className="grid gap-s-3">
        <p
          data-testid="mail-configured"
          className={`flex items-center gap-s-2 rounded-k p-s-3 text-fs-14 text-k-ink ${data.configured ? "bg-k-green-bg" : "bg-k-amber-bg"}`}
        >
          {data.configured ? (
            <CircleCheck size={20} strokeWidth={1.5} aria-hidden="true" className="shrink-0 text-k-green" />
          ) : (
            <AlertTriangle size={20} strokeWidth={1.5} aria-hidden="true" className="shrink-0 text-k-amber" />
          )}
          {data.configured ? t("configured") : t("notConfigured")}
        </p>
        {!data.canStoreSecret && (
          <p role="alert" data-testid="mail-no-key" className={WARNING}>
            {t("noSessionSecret")}
          </p>
        )}
        {data.secretUnreadable && (
          <p role="alert" data-testid="mail-unreadable" className={WARNING}>
            {t("secretUnreadable")}
          </p>
        )}
        {data.secretExpiryWarning && (
          <p role="status" data-testid="mail-expiry-warning" className={WARNING}>
            {expired ? t("secretExpiredWarning") : t("secretExpiryWarning", { days: days ?? 0 })}
          </p>
        )}
        {data.source === "server" && (
          <p data-testid="mail-source" className="text-fs-14 text-k-text">
            {t("fromServerFile")}
          </p>
        )}
        {data.issues.length > 0 && (
          <div role="status" className={WARNING}>
            <p className="font-bold">{t("issuesTitle")}</p>
            <ul className="mt-s-1 list-disc pl-s-5">
              {data.issues.map((issue) => (
                <li key={issue}>{t(`issues.${issue}`)}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Open until the connection works, then out of the way. */}
      <details open={!data.configured} data-testid="mail-checklist" className="group rounded-k border border-k-grey p-s-3 text-fs-14">
        <summary className="flex min-h-[44px] cursor-pointer items-center gap-s-2 font-bold text-k-ink">
          <ChevronRight size={20} strokeWidth={1.5} aria-hidden="true" className="shrink-0 transition-transform group-open:rotate-90" />
          {t("checklistTitle")}
        </summary>
        <ol className="mt-s-2 grid list-decimal gap-s-2 pl-s-5 text-k-text">
          {CHECKLIST.map((item) => (
            <li key={item}>{t(`checklist.${item}`)}</li>
          ))}
        </ol>
      </details>

      <div className="grid gap-s-3">
        <h2 className="text-fs-16 font-bold text-k-ink">{t("connection")}</h2>
        <ConnectionForm
          key={`${data.source}:${data.updatedAt ?? ""}`}
          data={data}
          canEdit={canEdit}
          disabled={offline}
          saving={saving}
          onSave={onSave}
          onClear={onClear}
          onDirty={setDirty}
        />
        <div aria-live="polite" className="text-fs-14">
          {saveError && (
            <p role="alert" className="text-k-red">
              {saveError}
            </p>
          )}
          {saved && !dirty && (
            <p data-testid="mail-saved" className="text-k-ink">
              {saved}
            </p>
          )}
        </div>
        {data.updatedAt && (
          <p data-testid="mail-updated" className="text-fs-14 text-k-text">
            {data.updatedBy
              ? t("updatedBy", { when: formatDateTime(data.updatedAt), name: data.updatedBy })
              : t("updated", { when: formatDateTime(data.updatedAt) })}
          </p>
        )}
      </div>

      {/* «Δοκιμή»: one e-mail, to the person who presses it, now. */}
      <div className="grid gap-s-2">
        <h2 className="text-fs-16 font-bold text-k-ink">{t("testTitle")}</h2>
        <p className="text-fs-14 text-k-text">{t("testHelp")}</p>
        {canEdit && (
          <button
            type="button"
            onClick={onTest}
            disabled={testing || saving || offline || dirty || !data.configured}
            className={`flex min-h-[44px] w-fit items-center gap-s-2 rounded-k px-s-5 text-fs-14 font-bold disabled:opacity-60 ${
              data.configured && !dirty && data.source === "database"
                ? "bg-k-blue text-k-white shadow-k"
                : "border border-k-grey text-k-blue-deep"
            }`}
          >
            {testing && <LoaderCircle size={20} strokeWidth={1.5} aria-hidden="true" className="animate-spin" />}
            {t("test")}
          </button>
        )}
        {dirty && <p className="text-fs-14 text-k-text">{t("testAfterSave")}</p>}
        <div aria-live="polite" className="grid gap-s-1 text-fs-14">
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
            <div role="alert" data-testid="mail-test-failed" className="grid gap-s-1">
              <TestHint code={testResult.code} message={testResult.message} />
              <p className="text-k-red">
                {t("testFailed", {
                  code: testResult.code ?? (testResult.status === null ? "—" : String(testResult.status)),
                  message: testResult.message ?? "",
                })}
              </p>
            </div>
          )}
          {!testResult && data.lastTest && (
            <div data-testid="mail-last-test" className="grid gap-s-1 text-k-text">
              <p>
                {data.lastTest.ok
                  ? t("lastTestOk", { when: formatDateTime(data.lastTest.at) })
                  : t("lastTestFailed", { when: formatDateTime(data.lastTest.at), code: data.lastTest.code ?? "—" })}
              </p>
              {!data.lastTest.ok && <TestHint code={data.lastTest.code} message={null} />}
              {data.lastTest.ok && !data.testedSinceChange && <p>{t("lastTestStale")}</p>}
            </div>
          )}
        </div>
      </div>

      <SendingSwitch
        data={data}
        canSwitch={isAdmin && canEdit}
        busy={switching || saving || offline}
        error={switchError}
        onAsk={() => onReload?.()}
        onSwitch={onSwitch}
      />

      {/* The queue, only when the API sent one: the administrator's. */}
      {data.counts && data.failures && (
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
      )}
    </section>
  );
}

/** What the code most likely means and what to do about it; nothing for a code nobody has written a sentence for. */
function TestHint({ code, message }: { code: string | null; message: string | null }) {
  const t = useTranslations("screens.s24m.testHints");
  const hint = mailTestHint(code, message);
  return hint ? (
    <p data-testid="mail-test-hint" className="text-k-ink">
      {t(hint)}
    </p>
  ) : null;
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
