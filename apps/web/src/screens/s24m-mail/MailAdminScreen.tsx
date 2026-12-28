"use client";

// S24m — ADR-0040
//
/**
 * MailAdminScreen — the network-aware wrapper around `MailAdmin`. Reads
 * `GET /admin/mail` through the same-origin proxy (the API token never
 * reaches this code, ADR-0013), owns the two writes, and re-reads the page
 * after each so the counts and the failures are the server's, not a guess.
 */
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MailOutboxFailure, MailTestResult } from "@ecapital/shared";
import { ApiError, apiMutate } from "@/data/client";
import { useMailSettings } from "@/data/queries";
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

export function MailAdminScreen() {
  const online = useOnlineStatus();
  const query = useMailSettings();
  const queryClient = useQueryClient();
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<MailTestResult | undefined>(undefined);
  const [testError, setTestError] = useState<string | undefined>(undefined);
  const [requeueingId, setRequeueingId] = useState<string | null>(null);
  const [requeueError, setRequeueError] = useState<string | undefined>(undefined);

  async function runTest(): Promise<void> {
    setTesting(true);
    setTestError(undefined);
    setTestResult(undefined);
    try {
      setTestResult(await apiMutate("/admin/mail/test", "POST", undefined, MailTestResult));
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
      onReload={() => void query.refetch()}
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
