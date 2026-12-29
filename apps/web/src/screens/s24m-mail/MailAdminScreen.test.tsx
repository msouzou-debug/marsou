import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderWithIntl } from "@/test/render";
import { buildMailSettings, buildMailSettingsForIt } from "@/mocks/mail";
import { MailAdminScreen } from "./MailAdminScreen";

const SECRET = "dummy-secret-value";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("MailAdminScreen — the secret's way through the browser (ADR-0041)", () => {
  let client: QueryClient;
  const sent: { url: string; method: string; body: string | null }[] = [];
  let answer: (url: string, method: string) => Response;

  beforeEach(() => {
    client = new QueryClient();
    sent.length = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const method = init?.method ?? "GET";
      sent.push({ url: String(input), method, body: (init?.body as string | undefined) ?? null });
      return answer(String(input), method);
    });
  });
  afterEach(() => {
    client.clear();
    vi.restoreAllMocks();
  });

  function open() {
    return renderWithIntl(
      <QueryClientProvider client={client}>
        <MailAdminScreen canEdit isAdmin={false} />
      </QueryClientProvider>,
    );
  }
  const cached = () =>
    JSON.stringify([
      client.getQueryCache().getAll().map((q) => q.state),
      client.getMutationCache().getAll().map((m) => m.state),
    ]);

  it("is sent once, in one request body, and is in no cache, no storage and no element afterwards", async () => {
    const user = userEvent.setup();
    answer = (_url, method) =>
      json(buildMailSettingsForIt(method === "PUT" ? { updatedAt: "2026-12-29T10:00:00.000Z", testedSinceChange: false } : {}));
    open();
    await user.type(await screen.findByLabelText("Μυστικό κλειδί (client secret)"), SECRET);
    await user.click(screen.getByRole("button", { name: "Αποθήκευση" }));
    expect(await screen.findByTestId("mail-saved")).toHaveTextContent("Η σύνδεση αποθηκεύτηκε");

    const carrying = sent.filter((r) => r.body?.includes(SECRET) || r.url.includes(SECRET));
    expect(carrying).toHaveLength(1);
    expect(carrying[0]).toMatchObject({ method: "PUT", url: "/api/proxy/admin/mail/connection" });
    expect(cached()).not.toContain(SECRET);
    expect(screen.getByLabelText("Μυστικό κλειδί (client secret)")).toHaveValue("");
    expect(document.documentElement.outerHTML).not.toContain(SECRET);
    expect(JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage })).not.toContain(SECRET);
  });

  it("puts the API's own refusal beside its field, and any other above the form's end", async () => {
    const user = userEvent.setup();
    answer = (_url, method) =>
      method === "PUT" ? json({ key: "mailConnection.secretLooksLikeId", message: "x", requestId: null }, 400) : json(buildMailSettingsForIt());
    open();
    await user.type(await screen.findByLabelText("Μυστικό κλειδί (client secret)"), SECRET);
    await user.click(screen.getByRole("button", { name: "Αποθήκευση" }));
    await waitFor(() => expect(screen.getByLabelText("Μυστικό κλειδί (client secret)")).toHaveAttribute("aria-invalid", "true"));

    answer = (_url, method) =>
      method === "PUT" ? json({ key: "errors.mailNoSessionSecret", message: "Δεν αποθηκεύτηκε τίποτα.", requestId: null }, 409) : json(buildMailSettingsForIt());
    await user.click(screen.getByRole("button", { name: "Αποθήκευση" }));
    expect(await screen.findByText("Δεν αποθηκεύτηκε τίποτα.")).toBeInTheDocument();
  });

  it("says so when a save has switched the queue off", async () => {
    const user = userEvent.setup();
    answer = (_url, method) =>
      json(buildMailSettings(method === "PUT" ? { sendEnabled: false, updatedAt: "2026-12-29T10:00:00.000Z", sendBlockedBy: "notTested" } : {}));
    open();
    await user.type(await screen.findByLabelText("Γραμματοκιβώτιο αποστολής"), "x");
    await user.click(screen.getByRole("button", { name: "Αποθήκευση" }));
    expect(await screen.findByTestId("mail-saved")).toHaveTextContent("η αποστολή της ουράς απενεργοποιήθηκε");
  });
});
