import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MailConnectionIssue } from "@ecapital/shared";
import { renderWithIntl } from "@/test/render";
import {
  buildMailFailure,
  buildMailSettings,
  buildMailSettingsForIt,
  buildMailSettingsNotConfigured,
  buildMailTestResult,
} from "@/mocks/mail";
import el from "@/i18n/el.json";
import en from "@/i18n/en.json";
import { MailAdmin, type MailAdminProps } from "./MailAdmin";

const GUID = "00000000-0000-4000-8000-0000000000aa";

function props(overrides: Partial<MailAdminProps> = {}): MailAdminProps {
  return {
    state: "default",
    data: buildMailSettings(),
    canEdit: true,
    isAdmin: true,
    onSave: vi.fn(async () => ({ ok: true }) as const),
    onClear: vi.fn(),
    onSwitch: vi.fn(),
    onTest: vi.fn(),
    onRequeue: vi.fn(),
    ...overrides,
  };
}
const asIt = (overrides: Partial<MailAdminProps> = {}) => props({ data: buildMailSettingsForIt(), isAdmin: false, ...overrides });

const secretField = () => screen.getByLabelText("Μυστικό κλειδί (client secret)") as HTMLInputElement;
const saveButton = () => screen.getByRole("button", { name: "Αποθήκευση" });
const testButton = () => screen.getByRole("button", { name: "Δοκιμή" });

describe("MailAdmin — the form (S24m, ADR-0041)", () => {
  it("fills in what is saved, and never the secret: only when it was set", () => {
    renderWithIntl(<MailAdmin {...props()} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("E-mail (Microsoft 365)");
    expect(screen.getByTestId("mail-configured")).toHaveTextContent("Η σύνδεση έχει ρυθμιστεί.");
    expect(screen.getByLabelText("Αναγνωριστικό οργανισμού (tenant ID)")).toHaveValue("00000000-0000-4000-8000-000000000001");
    expect(screen.getByLabelText("Αναγνωριστικό εφαρμογής (application ID)")).toHaveValue("00000000-0000-4000-8000-000000000002");
    expect(screen.getByLabelText("Γραμματοκιβώτιο αποστολής")).toHaveValue("ecapital-noreply@ecapital.test");
    expect(secretField()).toHaveValue("");
    expect(secretField()).toHaveAttribute("type", "password");
    expect(secretField()).toHaveAttribute("autocomplete", "new-password");
    expect(secretField()).not.toHaveAttribute("name");
    expect(secretField()).toHaveAccessibleDescription("Ορίστηκε στις 29/12/2026. Αφήστε το πεδίο κενό για να μείνει το ίδιο.");
    expect(screen.getByText("Λήγει στις 01/12/2027.")).toBeInTheDocument();
    expect(screen.getByTestId("mail-updated")).toHaveTextContent("Σωτήρης Ιακώβου");
  });

  it("saves the trimmed values, an empty secret as «keep it», and wipes what was typed", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async () => ({ ok: true }) as const);
    renderWithIntl(<MailAdmin {...props({ onSave })} />);
    expect(saveButton()).toBeDisabled();
    await user.clear(screen.getByLabelText("Γραμματοκιβώτιο αποστολής"));
    await user.type(screen.getByLabelText("Γραμματοκιβώτιο αποστολής"), "new@ecapital.test");
    await user.click(saveButton());
    expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ sender: "new@ecapital.test", clientSecret: null, proxyUrl: null }));

    await user.type(secretField(), " dummy-secret-value ");
    await user.click(saveButton());
    expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ clientSecret: "dummy-secret-value" }));
    await waitFor(() => expect(secretField()).toHaveValue(""));
    expect(document.body.innerHTML).not.toContain("dummy-secret-value");
  });

  it("keeps the typed secret after a refusal, so the next save does not silently keep the old one", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async () => ({ ok: false, issue: "senderNotEmail" }) as const);
    renderWithIntl(<MailAdmin {...props({ onSave })} />);
    await user.type(secretField(), "dummy-secret-value");
    await user.click(saveButton());
    expect(await screen.findByText(el.screens.s24m.fieldErrors.senderNotEmail)).toBeInTheDocument();
    expect(screen.getByLabelText("Γραμματοκιβώτιο αποστολής")).toHaveFocus();
    expect(secretField()).toHaveValue("dummy-secret-value");
  });

  it("refuses the Secret ID in place of the Value, beside the field, before anything is sent", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async () => ({ ok: true }) as const);
    renderWithIntl(<MailAdmin {...props({ onSave })} />);
    await user.type(secretField(), GUID);
    await user.click(saveButton());
    expect(screen.getByText(/Αυτό είναι το αναγνωριστικό του κλειδιού \(Secret ID\)/)).toBeInTheDocument();
    expect(secretField()).toHaveAttribute("aria-invalid", "true");
    expect(secretField()).toHaveFocus();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("names every wrong field at once, and asks for the secret when none is held", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async () => ({ ok: true }) as const);
    renderWithIntl(<MailAdmin {...asIt({ data: { ...buildMailSettingsNotConfigured(), counts: null, failures: null }, onSave })} />);
    await user.type(screen.getByLabelText("Αναγνωριστικό οργανισμού (tenant ID)"), "contoso");
    await user.type(screen.getByLabelText("Διακομιστής μεσολάβησης (proxy)"), "http://user:pw@proxy.test:3128");
    await user.click(saveButton());
    const errors = el.screens.s24m.fieldErrors;
    for (const key of ["tenantIdNotGuid", "clientIdRequired", "senderRequired", "secretRequired", "proxyUrlHasCredentials"] as const) {
      expect(screen.getByText(errors[key])).toBeInTheDocument();
    }
    expect(onSave).not.toHaveBeenCalled();
  });

  it("has a sentence for every issue in both languages", () => {
    for (const catalogue of [el, en]) {
      expect(Object.keys(catalogue.screens.s24m.fieldErrors).sort()).toEqual([...MailConnectionIssue.options].sort());
    }
  });

  it("asks before deleting the secret, and offers it only for one saved here", async () => {
    const user = userEvent.setup();
    const onClear = vi.fn();
    const { unmount } = renderWithIntl(<MailAdmin {...props({ onClear })} />);
    await user.click(screen.getAllByRole("button", { name: "Διαγραφή μυστικού κλειδιού" })[0]);
    expect(onClear).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("η αποστολή της ουράς απενεργοποιείται");
    await user.click(within(dialog).getByRole("button", { name: "Διαγραφή μυστικού κλειδιού" }));
    expect(onClear).toHaveBeenCalledTimes(1);
    unmount();
    renderWithIntl(<MailAdmin {...props({ data: buildMailSettings({ source: "server", secretUpdatedAt: null }) })} />);
    expect(screen.queryByRole("button", { name: "Διαγραφή μυστικού κλειδιού" })).not.toBeInTheDocument();
    expect(screen.getByTestId("mail-source")).toHaveTextContent("αρχείο ρυθμίσεων του διακομιστή");
  });

  it("says when the stored secret cannot be read, and when the server cannot store one", () => {
    const { unmount } = renderWithIntl(
      <MailAdmin {...asIt({ data: buildMailSettingsForIt({ configured: false, secretUnreadable: true, sendBlockedBy: "notConfigured" }) })} />,
    );
    expect(screen.getByTestId("mail-unreadable")).toHaveTextContent("Καταχωρίστε το κλειδί ξανά.");
    expect(testButton()).toBeDisabled();
    unmount();
    renderWithIntl(<MailAdmin {...asIt({ data: buildMailSettingsForIt({ canStoreSecret: false }) })} />);
    expect(screen.getByTestId("mail-no-key")).toHaveTextContent("SESSION_SECRET");
    expect(saveButton()).toBeDisabled();
    expect(secretField()).toBeDisabled();
  });

  it("shows the checklist open until the connection works", () => {
    const { unmount } = renderWithIntl(<MailAdmin {...asIt({ data: buildMailSettingsForIt({ configured: false }) })} />);
    const list = screen.getByTestId("mail-checklist");
    expect(list).toHaveAttribute("open");
    expect(within(list).getAllByRole("listitem")).toHaveLength(5);
    unmount();
    renderWithIntl(<MailAdmin {...asIt()} />);
    expect(screen.getByTestId("mail-checklist")).not.toHaveAttribute("open");
  });
});

describe("MailAdmin — «Δοκιμή»", () => {
  it("is the one blue button once everything is saved, and waits while something is not", async () => {
    const user = userEvent.setup();
    const onTest = vi.fn();
    renderWithIntl(<MailAdmin {...props({ onTest })} />);
    expect(testButton().className).toContain("bg-k-blue ");
    expect(saveButton().className).not.toContain("bg-k-blue ");
    await user.click(testButton());
    expect(onTest).toHaveBeenCalledTimes(1);

    await user.type(secretField(), "x");
    expect(testButton()).toBeDisabled();
    expect(testButton().className).not.toContain("bg-k-blue ");
    expect(saveButton().className).toContain("bg-k-blue ");
    expect(screen.getByText(/Αποθηκεύστε πρώτα τις αλλαγές/)).toBeInTheDocument();
  });

  it("explains a failure in words, with Microsoft's code beside it", () => {
    const { unmount } = renderWithIntl(<MailAdmin {...props({ testResult: buildMailTestResult() })} />);
    expect(screen.getByTestId("mail-test-ok")).toHaveTextContent("admin@ecapital.test");
    unmount();
    renderWithIntl(
      <MailAdmin
        {...props({ testResult: buildMailTestResult({ ok: false, status: 403, code: "ErrorAccessDenied", message: "Access is denied." }) })}
      />,
    );
    const failed = screen.getByTestId("mail-test-failed");
    expect(failed).toHaveTextContent("Η εφαρμογή δεν έχει δικαίωμα να στέλνει από αυτό το γραμματοκιβώτιο.");
    expect(failed).toHaveTextContent("(ErrorAccessDenied). Access is denied.");
  });

  it("remembers the last test, and says when the details have changed since", () => {
    const { unmount } = renderWithIntl(<MailAdmin {...props({ data: buildMailSettings({ testedSinceChange: false }) })} />);
    expect(screen.getByTestId("mail-last-test")).toHaveTextContent("επιτυχημένη");
    expect(screen.getByTestId("mail-last-test")).toHaveTextContent("Κάντε νέα δοκιμή.");
    unmount();
    renderWithIntl(
      <MailAdmin {...props({ data: buildMailSettings({ lastTest: { at: "2026-12-29T09:05:00.000Z", ok: false, code: "TOKEN_invalid_client" } }) })} />,
    );
    expect(screen.getByTestId("mail-last-test")).toHaveTextContent("απέτυχε (TOKEN_invalid_client)");
    expect(screen.getByTestId("mail-test-hint")).toHaveTextContent("Το μυστικό κλειδί δεν είναι σωστό.");
  });
});

describe("MailAdmin — the queue's switch", () => {
  it("RULE: writes the reason under the switch when it cannot be turned on", () => {
    for (const [sendBlockedBy, text] of [
      ["notStored", "Αποθηκεύστε πρώτα τη σύνδεση"],
      ["notConfigured", "Λείπει το μυστικό κλειδί."],
      ["notTested", "Χρειάζεται πρώτα μια επιτυχημένη δοκιμή"],
    ] as const) {
      const { unmount } = renderWithIntl(<MailAdmin {...props({ data: buildMailSettings({ sendEnabled: false, sendBlockedBy }) })} />);
      const toggle = screen.getByRole("switch", { name: "Αποστολή της ουράς" });
      expect(toggle).toBeDisabled();
      expect(toggle).not.toHaveAttribute("title");
      expect(screen.getByTestId("mail-sending-reason")).toHaveTextContent(text);
      expect(toggle).toHaveAccessibleDescription(expect.stringContaining(text));
      unmount();
    }
  });

  it("asks before turning on, with how many go and how many are too old; turning off does not ask", async () => {
    const user = userEvent.setup();
    const onSwitch = vi.fn();
    const onReload = vi.fn();
    const { unmount } = renderWithIntl(
      <MailAdmin
        {...props({
          onSwitch,
          onReload,
          data: buildMailSettings({ sendEnabled: false, counts: { pending: 42, pendingStale: 30, sent: 0, failed: 0, skipped: 0 } }),
        })}
      />,
    );
    const toggle = screen.getByRole("switch", { name: "Αποστολή της ουράς" });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    await user.click(toggle);
    expect(onReload).toHaveBeenCalledTimes(1);
    expect(onSwitch).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Θα σταλούν 12 μηνύματα που περιμένουν έως 7 ημέρες.");
    expect(dialog).toHaveTextContent("30 παλαιότερα θα παραλειφθούν και δεν θα σταλούν.");
    await user.click(within(dialog).getByRole("button", { name: "Έναρξη αποστολής" }));
    expect(onSwitch).toHaveBeenCalledWith(true);
    unmount();

    renderWithIntl(<MailAdmin {...props({ onSwitch })} />);
    await user.click(screen.getByRole("switch", { name: "Αποστολή της ουράς" }));
    expect(onSwitch).toHaveBeenLastCalledWith(false);
  });

  it("stays on after a new secret, can be turned off, and asks for a test", () => {
    renderWithIntl(<MailAdmin {...props({ data: buildMailSettings({ sendBlockedBy: "notTested", testedSinceChange: false }) })} />);
    expect(screen.getByRole("switch")).toBeEnabled();
    expect(screen.getByTestId("mail-sending-reason")).toHaveTextContent("Το μυστικό κλειδί άλλαξε και η αποστολή συνεχίζεται.");
  });
});

describe("MailAdmin — what IT sees", () => {
  it("RULE: the state of the switch as text, and no queue", () => {
    renderWithIntl(<MailAdmin {...asIt()} />);
    expect(saveButton()).toBeInTheDocument();
    expect(testButton()).toBeEnabled();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    expect(screen.getByTestId("mail-sending")).toHaveTextContent("Ενεργή");
    expect(screen.getByTestId("mail-sending-reason")).toHaveTextContent("ο Διαχειριστής");
    expect(screen.queryByText("Ουρά μηνυμάτων")).not.toBeInTheDocument();
    expect(screen.queryByTestId("mail-failures")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Επανάληψη/ })).not.toBeInTheDocument();
  });

  it("reads only, when the matrix gives no more", () => {
    renderWithIntl(<MailAdmin {...asIt({ canEdit: false })} />);
    expect(screen.queryByRole("button", { name: "Αποθήκευση" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Δοκιμή" })).not.toBeInTheDocument();
    expect(secretField()).toBeDisabled();
  });
});

describe("MailAdmin — the rest of the page (ADR-0040)", () => {
  it("warns within thirty days of the secret's expiry, and once it has passed", () => {
    const { unmount } = renderWithIntl(
      <MailAdmin {...props({ data: buildMailSettings({ secretExpires: "2027-01-10", secretExpiresInDays: 13, secretExpiryWarning: true }) })} />,
    );
    expect(screen.getByTestId("mail-expiry-warning")).toHaveTextContent("Το μυστικό κλειδί λήγει σε 13 ημέρες.");
    unmount();
    renderWithIntl(
      <MailAdmin {...props({ data: buildMailSettings({ secretExpires: "2026-12-01", secretExpiresInDays: -27, secretExpiryWarning: true }) })} />,
    );
    expect(screen.getByTestId("mail-expiry-warning")).toHaveTextContent("Το μυστικό κλειδί έχει λήξει.");
  });

  it("shows the administrator the counts and the latest failures, and «Επανάληψη» calls back with the id", () => {
    const onRequeue = vi.fn();
    renderWithIntl(<MailAdmin {...props({ onRequeue })} />);
    expect(screen.getByText("Σε αναμονή")).toBeInTheDocument();
    expect(screen.getByText("128")).toBeInTheDocument();
    const rows = within(screen.getByTestId("mail-failures")).getAllByRole("listitem");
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
    for (const row of rows) expect(within(row).getByRole("button").className).not.toContain("bg-k-blue ");
    fireEvent.click(within(rows[0]).getByRole("button", { name: /^Επανάληψη/ }));
    expect(onRequeue).toHaveBeenCalledWith(buildMailFailure().id);
  });

  it("has loading, error and offline states", () => {
    const { unmount } = renderWithIntl(<MailAdmin {...props({ state: "loading", data: undefined })} />);
    expect(screen.getByTestId("mail-loading")).toBeInTheDocument();
    unmount();
    const onReload = vi.fn();
    const second = renderWithIntl(<MailAdmin {...props({ state: "error", data: undefined, loadError: "Δεν έχετε πρόσβαση.", onReload })} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Δεν έχετε πρόσβαση.");
    fireEvent.click(screen.getByRole("button", { name: "Νέα φόρτωση" }));
    expect(onReload).toHaveBeenCalled();
    second.unmount();
    renderWithIntl(<MailAdmin {...props({ state: "offline" })} />);
    expect(testButton()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
    expect(screen.getByRole("switch")).toBeDisabled();
    for (const retry of screen.getAllByRole("button", { name: /^Επανάληψη/ })) expect(retry).toBeDisabled();
  });

  it("has English parity", () => {
    renderWithIntl(<MailAdmin {...props({ data: buildMailSettingsNotConfigured() })} />, { locale: "en" });
    expect(screen.getByTestId("mail-configured")).toHaveTextContent("The connection is not configured.");
    expect(screen.getByRole("button", { name: "Test" })).toBeDisabled();
    expect(screen.getByLabelText("Client secret")).toHaveAccessibleDescription(expect.stringContaining("not the “Secret ID”"));
  });
});
