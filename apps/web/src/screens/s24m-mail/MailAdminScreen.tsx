"use client";

// S24m — ADR-0040, ADR-0041
//
/**
 * MailAdminScreen — the network-aware wrapper around `MailAdmin`. Reads
 * `GET /admin/mail` through the same-origin proxy (the API token never
 * reaches this code, ADR-0013), owns the writes, and re-reads the page after
 * each so what it shows is the server's, not a guess.
 *
 * | Prop    | Type    | Notes                                                   |
 * |---------|---------|---------------------------------------------------------|
 * | canEdit | boolean | WRITE on `mailConnection`; decided on the server.       |
 * | isAdmin | boolean | The queue and its switch.                               |
 *
 * RULE (ADR-0041): the save is a plain `apiMutate` call and not a
 * `useMutation`. TanStack keeps a mutation's variables in its cache, where the
 * devtools and any persister can read them, and these hold the client secret.
 * The answer, which goes into the query cache, has no field for it.
 */
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import {
  MailConnectionIssue,
  MailOutboxFailure,
  MailSettings,
  MailTestResult,
  type MailConnectionWrite,
} from "@ecapital/shared";
import { ApiError, apiMutate } from "@/data/client";
import { useMailSettings } from "@/data/queries";
import type { SaveOutcome } from "./ConnectionForm";
import { MailAdmin } from "./MailAdmin";

function useOnlineStatus(): boolean {
  const [online, setOnline] = useState(() => typeof navigator === "undefined" || navigator.onLine);
  useEffect(() => {
    const goOnline = () => setOnline(true);
    const goOffline = () => setOnline(false);
    window.addEventListener("online", goOnline);
    window.addEventListener("offline", goOffline);
    return () => {
      window.removeEventListener("online", goOnline);
      window.removeEventListener("offline", goOffline);
    };
  }, []);
  return online;
}

function sentenceOf(error: unknown): string {
  return error instanceof ApiError ? error.message : String(error);
}

/** The field's issue behind `mailConnection.<issue>`, when that is what the API answered. */
function issueOf(error: unknown): MailConnectionIssue | undefined {
  if (!(error instanceof ApiError) || !error.key?.startsWith("mailConnection.")) return undefined;
  const parsed = MailConnectionIssue.safeParse(error.key.slice("mailConnection.".length));
  return parsed.success ? parsed.data : undefined;
}

export function MailAdminScreen({ canEdit, isAdmin }: { canEdit: boolean; isAdmin: boolean }) {
  const t = useTranslations("screens.s24m");
  const online = useOnlineStatus();
  const query = useMailSettings();
  const queryClient = useQueryClient();
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string | undefined>(undefined);
  const [saveError, setSaveError] = useState<string | undefined>(undefined);
  const [switching, setSwitching] = useState(false);
  const [switchError, setSwitchError] = useState<string | undefined>(undefined);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<MailTestResult | undefined>(undefined);
  const [testError, setTestError] = useState<string | undefined>(undefined);
  const [requeueingId, setRequeueingId] = useState<string | null>(null);
  const [requeueError, setRequeueError] = useState<string | undefined>(undefined);

  const show = (settings: MailSettings) => queryClient.setQueryData(["admin-mail"], settings);

  async function save(values: MailConnectionWrite): Promise<SaveOutcome> {
    setSaving(true);
    setSaved(undefined);
    setSaveError(undefined);
    const wasSending = query.data?.sendEnabled ?? false;
    try {
      const settings = await apiMutate("/admin/mail/connection", "PUT", values, MailSettings);
      show(settings);
      setTestResult(undefined);
      setTestError(undefined);
      setSwitchError(undefined);
      setSaved(t(wasSending && !settings.sendEnabled ? "savedSendingOff" : "saved"));
      return { ok: true };
    } catch (error) {
      const issue = issueOf(error);
      if (!issue) setSaveError(sentenceOf(error));
      return { ok: false, issue };
    } finally {
      setSaving(false);
    }
  }

  async function clearSecret(): Promise<void> {
    setSaving(true);
    setSaved(undefined);
    setSaveError(undefined);
    try {
      show(await apiMutate("/admin/mail/connection/secret", "DELETE", undefined, MailSettings));
      setTestResult(undefined);
      setSaved(t("secretCleared"));
    } catch (error) {
      setSaveError(sentenceOf(error));
    } finally {
      setSaving(false);
    }
  }

  async function switchSending(enabled: boolean): Promise<void> {
    setSwitching(true);
    setSwitchError(undefined);
    try {
      show(await apiMutate("/admin/mail/sending", "PUT", { enabled }, MailSettings));
    } catch (error) {
      setSwitchError(sentenceOf(error));
      await query.refetch();
    } finally {
      setSwitching(false);
    }
  }

  async function runTest(): Promise<void> {
    setTesting(true);
    setTestError(undefined);
    setTestResult(undefined);
    try {
      setTestResult(await apiMutate("/admin/mail/test", "POST", undefined, MailTestResult));
      // The result is kept with the connection, and may have unlocked the switch.
      await queryClient.invalidateQueries({ queryKey: ["admin-mail"] });
    } catch (error) {
      setTestError(sentenceOf(error));
    } finally {
      setTesting(false);
    }
  }

  async function requeue(id: string): Promise<void> {
    setRequeueingId(id);
    setRequeueError(undefined);
    try {
      await apiMutate(`/admin/mail/outbox/${encodeURIComponent(id)}/retry`, "POST", undefined, MailOutboxFailure);
      await queryClient.invalidateQueries({ queryKey: ["admin-mail"] });
    } catch (error) {
      setRequeueError(sentenceOf(error));
    } finally {
      setRequeueingId(null);
    }
  }

  const state = query.isPending ? "loading" : query.isError ? "error" : online ? "default" : "offline";

  return (
    <MailAdmin
      state={state}
      data={query.data}
      loadError={query.error ? sentenceOf(query.error) : undefined}
      canEdit={canEdit}
      isAdmin={isAdmin}
      onReload={() => void query.refetch()}
      saving={saving}
      saved={saved}
      saveError={saveError}
      onSave={save}
      onClear={() => void clearSecret()}
      switching={switching}
      switchError={switchError}
      onSwitch={(enabled) => void switchSending(enabled)}
      testing={testing}
      testResult={testResult}
      testError={testError}
      onTest={() => void runTest()}
      requeueingId={requeueingId}
      requeueError={requeueError}
      onRequeue={(id) => void requeue(id)}
    />
  );
}
