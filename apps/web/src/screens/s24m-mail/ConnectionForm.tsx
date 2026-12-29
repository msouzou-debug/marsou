"use client";

// S24m «E-mail (Microsoft 365)» › the connection's values — ADR-0041
//
/**
 * ConnectionForm — the six values of the Microsoft 365 connection, for the
 * administrator and IT.
 *
 * | Prop       | Type                                        | Notes                                                      |
 * |------------|---------------------------------------------|------------------------------------------------------------|
 * | data       | MailSettings                                | Fills the fields. There is no secret in it.                |
 * | canEdit    | boolean                                     | False: the fields are read-only and nothing can be saved.  |
 * | disabled   | boolean                                     | Offline.                                                   |
 * | saving     | boolean                                     | A save is in flight.                                       |
 * | onSave     | (values) => Promise<SaveOutcome>            | Saved, or not, and which field when it was a field.        |
 * | onClear    | () => void                                  | «Διαγραφή μυστικού κλειδιού», after the ConfirmDialog.     |
 * | onDirty    | (dirty: boolean) => void                    | «Δοκιμή» waits while something here is unsaved.            |
 *
 * RULE (ADR-0041): the client secret is never in React state, in a query or a
 * mutation cache, or in a prop. The input is uncontrolled: what is typed lives
 * in the DOM node and nowhere else, is read once on submit, and is wiped the
 * moment the save has succeeded. After a refusal it stays, on purpose: an
 * empty field means «keep the stored one», so wiping it would turn the next
 * attempt into a save of the old secret. The field is empty on every load,
 * because the API never says what is stored.
 *
 * RULE: no input here has a `name`, so nothing typed could end up in an
 * address if the browser ever submitted the form by itself.
 *
 * RULE: the checks are `MailConnectionWrite` from the shared package, the same
 * the API runs. The API's own refusal comes back as one of the same issues
 * and lands beside its field.
 *
 * The parent gives it a `key` made of the saved row's dates, so the fields
 * start again from what was saved and not from what was typed.
 */
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useTranslations } from "next-intl";
import { LoaderCircle } from "lucide-react";
import {
  MAIL_ISSUE_FIELD,
  MailConnectionIssue,
  MailConnectionWrite,
  type MailConnectionField,
  type MailSettings,
} from "@ecapital/shared";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { formatDate } from "@/lib/format";

export type SaveOutcome = { ok: true } | { ok: false; issue?: MailConnectionIssue };

export interface ConnectionFormProps {
  data: MailSettings;
  canEdit: boolean;
  disabled: boolean;
  saving: boolean;
  onSave: (values: MailConnectionWrite) => Promise<SaveOutcome>;
  onClear: () => void;
  onDirty: (dirty: boolean) => void;
}

type PlainField = Exclude<MailConnectionField, "clientSecret">;
type PlainValues = Record<PlainField, string>;
type Errors = Partial<Record<MailConnectionField, MailConnectionIssue>>;

const INPUT =
  "h-11 w-full rounded-k border border-k-grey bg-k-white px-s-3 text-fs-16 text-k-ink disabled:bg-k-surface disabled:text-k-text aria-invalid:border-k-red";

function plainValuesOf(data: MailSettings): PlainValues {
  return {
    tenantId: data.tenantId ?? "",
    clientId: data.clientId ?? "",
    sender: data.sender ?? "",
    secretExpires: data.secretExpires ?? "",
    proxyUrl: data.proxyUrl ?? "",
  };
}

function Field({
  id,
  label,
  help,
  error,
  children,
}: {
  id: string;
  label: string;
  help?: ReactNode;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="grid gap-s-1">
      <label htmlFor={id} className="text-fs-14 text-k-text">
        {label}
      </label>
      {children}
      {help && (
        <p id={`${id}-help`} className="text-fs-14 text-k-text">
          {help}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-fs-14 text-k-red">
          {error}
        </p>
      )}
    </div>
  );
}

export function ConnectionForm({ data, canEdit, disabled, saving, onSave, onClear, onDirty }: ConnectionFormProps) {
  const t = useTranslations("screens.s24m");
  const tb = useTranslations("buttons");
  const uid = useId();
  const [values, setValues] = useState<PlainValues>(() => plainValuesOf(data));
  const [secretTyped, setSecretTyped] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [confirming, setConfirming] = useState(false);
  const secretRef = useRef<HTMLInputElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  const saved = plainValuesOf(data);
  const locked = !canEdit || disabled || saving || !data.canStoreSecret;
  const dirty = secretTyped || (Object.keys(saved) as PlainField[]).some((field) => values[field] !== saved[field]);
  // Values from the server file may be saved here as they are.
  const savable = dirty || data.source !== "database";

  const idOf = (field: MailConnectionField) => `${uid}-${field}`;
  const errorText = (field: MailConnectionField) => {
    const issue = errors[field];
    return issue ? t(`fieldErrors.${issue}`) : undefined;
  };
  const described = (field: MailConnectionField, help: boolean) =>
    [help ? `${idOf(field)}-help` : "", errors[field] ? `${idOf(field)}-error` : ""].filter(Boolean).join(" ") || undefined;

  function change(field: PlainField, value: string) {
    const next = { ...values, [field]: value };
    setValues(next);
    setErrors((current) => ({ ...current, [field]: undefined }));
    onDirty(secretTyped || (Object.keys(saved) as PlainField[]).some((f) => next[f] !== saved[f]));
  }

  function show(next: Errors) {
    setErrors(next);
    const first = (["tenantId", "clientId", "sender", "clientSecret", "secretExpires", "proxyUrl"] as const).find((f) => next[f]);
    if (first) formRef.current?.querySelector<HTMLInputElement>(`[id="${idOf(first)}"]`)?.focus();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (locked) return;
    const parsed = MailConnectionWrite.safeParse({ ...values, clientSecret: secretRef.current?.value ?? "" });
    const found: Errors = {};
    if (!parsed.success) {
      for (const issue of parsed.error.issues) {
        const known = MailConnectionIssue.safeParse(issue.message);
        if (known.success) found[MAIL_ISSUE_FIELD[known.data]] ??= known.data;
      }
    }
    // An empty field keeps the secret that is held; with none to keep, it is missing.
    if (!secretRef.current?.value.trim() && (!data.secretSet || data.secretUnreadable)) found.clientSecret = "secretRequired";
    if (!parsed.success || Object.keys(found).length > 0) {
      show(found);
      return;
    }
    setErrors({});
    const outcome = await onSave(parsed.data);
    if (outcome.ok) {
      if (secretRef.current) secretRef.current.value = "";
      setSecretTyped(false);
      onDirty(false);
    } else if (outcome.issue) {
      show({ [MAIL_ISSUE_FIELD[outcome.issue]]: outcome.issue });
    }
  }

  const secretHelp = data.secretUnreadable
    ? t("secretHelpUnreadable")
    : data.secretUpdatedAt
      ? t("secretHelpSet", { date: formatDate(data.secretUpdatedAt) })
      : data.secretSet
        ? t("secretHelpServer")
        : t("secretHelpNew");

  return (
    <form ref={formRef} onSubmit={(event) => void submit(event)} method="post" noValidate className="grid gap-s-4" data-testid="mail-form">
      <Field id={idOf("tenantId")} label={t("tenantId")} error={errorText("tenantId")}>
        <input
          id={idOf("tenantId")}
          type="text"
          autoComplete="off"
          spellCheck={false}
          value={values.tenantId}
          disabled={locked}
          aria-invalid={errors.tenantId ? "true" : undefined}
          aria-describedby={described("tenantId", false)}
          onChange={(event) => change("tenantId", event.target.value)}
          className={`font-k-mono ${INPUT}`}
        />
      </Field>
      <Field id={idOf("clientId")} label={t("clientId")} error={errorText("clientId")}>
        <input
          id={idOf("clientId")}
          type="text"
          autoComplete="off"
          spellCheck={false}
          value={values.clientId}
          disabled={locked}
          aria-invalid={errors.clientId ? "true" : undefined}
          aria-describedby={described("clientId", false)}
          onChange={(event) => change("clientId", event.target.value)}
          className={`font-k-mono ${INPUT}`}
        />
      </Field>
      <Field id={idOf("sender")} label={t("sender")} help={t("senderHelp")} error={errorText("sender")}>
        <input
          id={idOf("sender")}
          type="email"
          autoComplete="off"
          spellCheck={false}
          value={values.sender}
          disabled={locked}
          aria-invalid={errors.sender ? "true" : undefined}
          aria-describedby={described("sender", true)}
          onChange={(event) => change("sender", event.target.value)}
          className={INPUT}
        />
      </Field>
      <Field id={idOf("clientSecret")} label={t("secret")} help={secretHelp} error={errorText("clientSecret")}>
        {/* RULE (ADR-0041): uncontrolled, always empty on load. */}
        <input
          ref={secretRef}
          id={idOf("clientSecret")}
          type="password"
          autoComplete="new-password"
          autoCapitalize="none"
          spellCheck={false}
          disabled={locked}
          aria-invalid={errors.clientSecret ? "true" : undefined}
          aria-describedby={described("clientSecret", true)}
          onChange={(event) => {
            const typed = event.target.value !== "";
            setSecretTyped(typed);
            setErrors((current) => ({ ...current, clientSecret: undefined }));
            onDirty(typed || (Object.keys(saved) as PlainField[]).some((f) => values[f] !== saved[f]));
          }}
          className={INPUT}
        />
      </Field>
      <Field
        id={idOf("secretExpires")}
        label={t("secretExpires")}
        help={values.secretExpires ? t("secretExpiresOn", { date: formatDate(values.secretExpires) }) : t("secretExpiresHelp")}
        error={errorText("secretExpires")}
      >
        <input
          id={idOf("secretExpires")}
          type="date"
          value={values.secretExpires}
          disabled={locked}
          aria-invalid={errors.secretExpires ? "true" : undefined}
          aria-describedby={described("secretExpires", true)}
          onChange={(event) => change("secretExpires", event.target.value)}
          className={`num ${INPUT} tablet:max-w-[220px]`}
        />
      </Field>
      <Field
        id={idOf("proxyUrl")}
        label={t("proxy")}
        help={data.proxySet && !data.proxyUrl ? t("proxyHidden") : t("proxyHelp")}
        error={errorText("proxyUrl")}
      >
        <input
          id={idOf("proxyUrl")}
          type="text"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          value={values.proxyUrl}
          disabled={locked}
          aria-invalid={errors.proxyUrl ? "true" : undefined}
          aria-describedby={described("proxyUrl", true)}
          onChange={(event) => change("proxyUrl", event.target.value)}
          className={INPUT}
        />
      </Field>

      {canEdit && (
        <div className="flex flex-wrap items-center gap-s-3">
          {/* RULE (UI instructions §4): one filled blue button per view. It is
              this one while there is something to save, «Δοκιμή» after that. */}
          <button
            type="submit"
            disabled={locked || !savable}
            className={
              savable
                ? "flex min-h-[44px] items-center gap-s-2 rounded-k bg-k-blue px-s-5 text-fs-14 font-bold text-k-white shadow-k disabled:opacity-60"
                : "flex min-h-[44px] items-center gap-s-2 rounded-k border border-k-grey px-s-5 text-fs-14 font-bold text-k-blue-deep disabled:opacity-60"
            }
          >
            {saving && <LoaderCircle size={20} strokeWidth={1.5} aria-hidden="true" className="animate-spin" />}
            {tb("save")}
          </button>
          {data.source === "database" && data.secretSet && (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              disabled={disabled || saving}
              className="min-h-[44px] rounded-k border border-k-grey px-s-5 text-fs-14 font-bold text-k-red disabled:opacity-60"
            >
              {t("clearSecret")}
            </button>
          )}
        </div>
      )}

      <ConfirmDialog
        open={confirming}
        title={t("clearSecretTitle")}
        consequence={t("clearSecretConsequence")}
        destructiveLabel={t("clearSecret")}
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          onClear();
        }}
      />
    </form>
  );
}
