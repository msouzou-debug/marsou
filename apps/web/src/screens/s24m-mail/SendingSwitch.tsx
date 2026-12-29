"use client";

// S24m «E-mail (Microsoft 365)» › «Αποστολή της ουράς» — ADR-0041
//
/**
 * SendingSwitch — whether the queue is being sent. The administrator turns it
 * on and off; IT reads it.
 *
 * | Prop     | Type                       | Notes                                                        |
 * |----------|----------------------------|--------------------------------------------------------------|
 * | data     | MailSettings               | `sendEnabled`, `sendBlockedBy` and, for the dialog, the counts. |
 * | canSwitch| boolean                    | The administrator. False: the state as text.                 |
 * | busy     | boolean                    | A change is in flight, or the page is offline.               |
 * | error    | string?                    | The API's sentence when the change was refused.              |
 * | onAsk    | () => void                 | Before the dialog opens: read the counts again.              |
 * | onSwitch | (enabled: boolean) => void | `PUT /admin/mail/sending`.                                   |
 *
 * RULE (ADR-0041): when the switch cannot be turned on, the reason is a
 * sentence under it, never a tooltip.
 *
 * RULE: turning it on sends real e-mails to real people, so it asks first and
 * says how many will go and how many are too old. Turning it off does not ask.
 */
import { useId, useState } from "react";
import { useTranslations } from "next-intl";
import { CircleCheck, CircleSlash } from "lucide-react";
import { MAIL_MAX_AGE_DAYS, type MailSettings } from "@ecapital/shared";
import { ConfirmDialog } from "@/components/confirm-dialog";

export interface SendingSwitchProps {
  data: MailSettings;
  canSwitch: boolean;
  busy: boolean;
  error?: string;
  onAsk: () => void;
  onSwitch: (enabled: boolean) => void;
}

export function SendingSwitch({ data, canSwitch, busy, error, onAsk, onSwitch }: SendingSwitchProps) {
  const t = useTranslations("screens.s24m");
  const id = useId();
  const [confirming, setConfirming] = useState(false);
  const on = data.sendEnabled;
  // The server file's switch is not this page's to turn, either way.
  const blocked = data.sendBlockedBy === "notStored" || (!on && data.sendBlockedBy !== null);
  const Icon = on ? CircleCheck : CircleSlash;

  const reason = !canSwitch
    ? t("sendingAdminOnly")
    : data.sendBlockedBy === null
      ? t(on ? "sendingOnHelp" : "sendingOffHelp")
      : on && data.sendBlockedBy === "notTested"
        ? t("sendingOnUntested")
        : t(`sendBlocked.${data.sendBlockedBy}`);

  const stale = data.counts?.pendingStale ?? 0;
  const fresh = Math.max(0, (data.counts?.pending ?? 0) - stale);

  return (
    <div className="grid gap-s-2">
      <h2 id={`${id}-title`} className="text-fs-16 font-bold text-k-ink">
        {t("sending")}
      </h2>
      <div className="flex min-h-[44px] items-center gap-s-3 text-fs-14 text-k-ink">
        {canSwitch && (
          <button
            type="button"
            role="switch"
            aria-checked={on}
            aria-labelledby={`${id}-title`}
            aria-describedby={`${id}-reason`}
            disabled={busy || blocked}
            onClick={() => {
              if (on) {
                onSwitch(false);
                return;
              }
              onAsk();
              setConfirming(true);
            }}
            className="group flex h-11 items-center disabled:opacity-60"
          >
            <span
              aria-hidden="true"
              className={`flex h-6 w-11 items-center rounded-full border px-[2px] ${
                on ? "justify-end border-k-green bg-k-green" : "justify-start border-k-text-muted bg-k-grey"
              }`}
            >
              <span className="h-[18px] w-[18px] rounded-full bg-k-white shadow-k" />
            </span>
          </button>
        )}
        <span data-testid="mail-sending" className="inline-flex items-center gap-s-1">
          <Icon size={16} strokeWidth={1.5} aria-hidden="true" className={on ? "text-k-green" : "text-k-text"} />
          {t(on ? "sendingOn" : "sendingOff")}
        </span>
      </div>
      <p id={`${id}-reason`} data-testid="mail-sending-reason" className="text-fs-14 text-k-text">
        {reason}
      </p>
      {error && (
        <p role="alert" className="text-fs-14 text-k-red">
          {error}
        </p>
      )}
      <ConfirmDialog
        open={confirming}
        title={t("sendingConfirmTitle")}
        consequence={t("sendingConfirm", { fresh, stale, days: MAIL_MAX_AGE_DAYS })}
        destructiveLabel={t("sendingConfirmYes")}
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          onSwitch(true);
        }}
      />
    </div>
  );
}
