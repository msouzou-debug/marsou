import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";
import { renderWithIntl } from "@/test/render";
import { buildMailFailure, buildMailSettings, buildMailSettingsNotConfigured, buildMailTestResult } from "@/mocks/mail";
import { MailAdmin } from "./MailAdmin";

describe("MailAdmin (S24m, ADR-0040)", () => {
  it("shows the non-secret values as they are, and only whether the secret is set", () => {
    renderWithIntl(<MailAdmin state="default" data={buildMailSettings()} onTest={vi.fn()} onRequeue={vi.fn()} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("E-mail (Microsoft 365)");
    expect(screen.getByTestId("mail-configured")).toHaveTextContent("Η σύνδεση έχει ρυθμιστεί.");
    expect(screen.getByTestId("mail-tenant")).toHaveTextContent("00000000-0000-4000-8000-000000000001");
    expect(screen.getByTestId("mail-client")).toHaveTextContent("00000000-0000-4000-8000-000000000002");
    expect(screen.getByTestId("mail-sender")).toHaveTextContent("ecapital-noreply@ecapital.test");
    expect(screen.getByTestId("mail-secret")).toHaveTextContent("Ορίστηκε");
    expect(screen.getByTestId("mail-sending")).toHaveTextContent("Ενεργή");
    expect(screen.queryByTestId("mail-expiry-warning")).not.toBeInTheDocument();
  });

  it("says plainly that nothing is configured, and disables «Δοκιμή»", () => {
    renderWithIntl(<MailAdmin state="default" data={buildMailSettingsNotConfigured()} onTest={vi.fn()} onRequeue={vi.fn()} />);
    expect(screen.getByTestId("mail-configured")).toHaveTextContent(
      "Η σύνδεση δεν έχει ρυθμιστεί σε αυτόν τον διακομιστή. Τα μηνύματα μπαίνουν στην ουρά και δεν στέλνεται κανένα.",
    );
    expect(screen.getByTestId("mail-secret")).toHaveTextContent("Δεν ορίστηκε");
    expect(screen.getByTestId("mail-tenant")).toHaveTextContent("Δεν ορίστηκε");
    expect(screen.getByText(/\/etc\/ecapital\/api\.env/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Δοκιμή" })).toBeDisabled();
    expect(screen.getByText("Δεν υπάρχουν αποτυχίες ή παραλείψεις.")).toBeInTheDocument();
  });

  it("keeps one filled blue button, «Δοκιμή», and calls it", () => {
    const onTest = vi.fn();
    renderWithIntl(<MailAdmin state="default" data={buildMailSettings()} onTest={onTest} onRequeue={vi.fn()} />);
    const test = screen.getByRole("button", { name: "Δοκιμή" });
    expect(test.className).toContain("bg-k-blue");
    fireEvent.click(test);
    expect(onTest).toHaveBeenCalledTimes(1);
    for (const retry of screen.getAllByRole("button", { name: /^Επανάληψη/ })) {
      expect(retry.className).not.toContain("bg-k-blue");
    }
  });

  it("warns within thirty days of the secret's expiry, and once it has passed", () => {
    const { unmount } = renderWithIntl(
      <MailAdmin
        state="default"
        data={buildMailSettings({ secretExpires: "2027-01-10", secretExpiresInDays: 13, secretExpiryWarning: true })}
        onTest={vi.fn()}
        onRequeue={vi.fn()}
      />,
    );
    expect(screen.getByTestId("mail-expiry-warning")).toHaveTextContent("Το μυστικό κλειδί λήγει σε 13 ημέρες.");
    expect(screen.getByTestId("mail-secret-expires")).toHaveTextContent("10/01/2027, σε 13 ημέρες");
    unmount();
    renderWithIntl(
      <MailAdmin
        state="default"
        data={buildMailSettings({ secretExpires: "2026-12-01", secretExpiresInDays: -27, secretExpiryWarning: true })}
        onTest={vi.fn()}
        onRequeue={vi.fn()}
      />,
    );
    expect(screen.getByTestId("mail-expiry-warning")).toHaveTextContent("Το μυστικό κλειδί έχει λήξει.");
  });

  it("says when sending of the queue is off", () => {
    renderWithIntl(
      <MailAdmin state="default" data={buildMailSettings({ sendEnabled: false })} onTest={vi.fn()} onRequeue={vi.fn()} />,
    );
    expect(screen.getByTestId("mail-sending")).toHaveTextContent("Ανενεργή");
    expect(screen.getByText(/MSGRAPH_SEND_ENABLED/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Δοκιμή" })).toBeEnabled();
  });

  it("shows the counts and the latest failures with their error, and «Επανάληψη» calls back with the id", () => {
    const onRequeue = vi.fn();
    renderWithIntl(<MailAdmin state="default" data={buildMailSettings()} onTest={vi.fn()} onRequeue={onRequeue} />);
    expect(screen.getByText("Σε αναμονή")).toBeInTheDocument();
    expect(screen.getByText("128")).toBeInTheDocument();
    const list = screen.getByTestId("mail-failures");
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("ErrorInvalidRecipients: At least one recipient is not valid.");
    expect(rows[0]).toHaveTextContent("Δεν θα ξαναδοκιμαστεί αυτόματα.");
    expect(rows[1]).toHaveTextContent("2 προσπάθειες");
    expect(rows[1]).toHaveTextContent("Νέα προσπάθεια");
    // Owner decision 29/12/2026: an old message is skipped, stays visible, and can still be sent.
    expect(screen.getByText("Παραλείφθηκαν")).toBeInTheDocument();
    expect(screen.getByText(/πάνω από 7 ημέρες δεν στέλνεται/)).toBeInTheDocument();
    expect(rows[2]).toHaveTextContent("επειδή ήταν παλιό");
    expect(rows[2]).not.toHaveTextContent("Νέα προσπάθεια");
    expect(within(rows[2]).getByRole("button", { name: /^Επανάληψη/ })).toBeEnabled();
    fireEvent.click(within(rows[0]).getByRole("button", { name: /^Επανάληψη/ }));
    expect(onRequeue).toHaveBeenCalledWith(buildMailFailure().id);
  });

  it("shows the test's result, or Graph's code and sentence", () => {
    const { unmount } = renderWithIntl(
      <MailAdmin state="default" data={buildMailSettings()} testResult={buildMailTestResult()} onTest={vi.fn()} onRequeue={vi.fn()} />,
    );
    expect(screen.getByTestId("mail-test-ok")).toHaveTextContent("admin@ecapital.test");
    unmount();
    renderWithIntl(
      <MailAdmin
        state="default"
        data={buildMailSettings()}
        testResult={buildMailTestResult({ ok: false, status: 403, code: "ErrorAccessDenied", message: "Access is denied." })}
        onTest={vi.fn()}
        onRequeue={vi.fn()}
      />,
    );
    expect(screen.getByTestId("mail-test-failed")).toHaveTextContent(
      "Το Microsoft 365 δεν δέχτηκε το μήνυμα (ErrorAccessDenied). Access is denied.",
    );
  });

  it("has loading, error and offline states", () => {
    const { unmount } = renderWithIntl(<MailAdmin state="loading" onTest={vi.fn()} onRequeue={vi.fn()} />);
    expect(screen.getByTestId("mail-loading")).toBeInTheDocument();
    unmount();
    const onReload = vi.fn();
    const second = renderWithIntl(
      <MailAdmin state="error" loadError="Δεν έχετε πρόσβαση." onReload={onReload} onTest={vi.fn()} onRequeue={vi.fn()} />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Δεν έχετε πρόσβαση.");
    fireEvent.click(screen.getByRole("button", { name: "Νέα φόρτωση" }));
    expect(onReload).toHaveBeenCalled();
    second.unmount();
    renderWithIntl(<MailAdmin state="offline" data={buildMailSettings()} onTest={vi.fn()} onRequeue={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Δοκιμή" })).toBeDisabled();
    for (const retry of screen.getAllByRole("button", { name: /^Επανάληψη/ })) expect(retry).toBeDisabled();
  });

  it("has English parity", () => {
    renderWithIntl(<MailAdmin state="default" data={buildMailSettingsNotConfigured()} onTest={vi.fn()} onRequeue={vi.fn()} />, {
      locale: "en",
    });
    expect(screen.getByTestId("mail-configured")).toHaveTextContent("The connection is not configured on this server.");
    expect(screen.getByRole("button", { name: "Test" })).toBeDisabled();
  });
});
