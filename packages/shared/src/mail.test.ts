import { describe, expect, it } from "vitest";
import { calendarDaysBetween, nicosiaDateOf } from "./calendar-date";
import { MAIL_ISSUE_FIELD, MailConnectionIssue, MailConnectionWrite, mailTestHint } from "./mail";

const GUID_A = "00000000-0000-4000-8000-00000000000a";
const GUID_B = "00000000-0000-4000-8000-00000000000b";
const good = {
  tenantId: GUID_A,
  clientId: GUID_B,
  sender: "ecapital@ecapital.test",
  clientSecret: "dummy-secret-value",
  secretExpires: "2099-01-01",
  proxyUrl: "",
};

function issuesOf(overrides: Record<string, unknown>): Record<string, string> {
  const parsed = MailConnectionWrite.safeParse({ ...good, ...overrides });
  if (parsed.success) return {};
  return Object.fromEntries(parsed.error.issues.map((i) => [String(i.path[0]), i.message]));
}

describe("ADR-0041 — the connection form's rules", () => {
  it("trims, lower-cases the two identifiers and turns blanks into null", () => {
    expect(
      MailConnectionWrite.parse({
        tenantId: `  ${GUID_A.toUpperCase()}\n`,
        clientId: GUID_B,
        sender: " ecapital@ecapital.test ",
        clientSecret: "  dummy-secret-value\t",
        secretExpires: "",
        proxyUrl: " http://proxy.test:3128/ ",
      }),
    ).toEqual({
      tenantId: GUID_A,
      clientId: GUID_B,
      sender: "ecapital@ecapital.test",
      clientSecret: "dummy-secret-value",
      secretExpires: null,
      proxyUrl: "http://proxy.test:3128",
    });
    expect(MailConnectionWrite.parse({ ...good, clientSecret: "   " }).clientSecret).toBeNull();
    const { clientSecret: _left, ...without } = good;
    expect(MailConnectionWrite.parse(without).clientSecret).toBeNull();
  });

  it("names what is missing or malformed, field by field", () => {
    expect(issuesOf({ tenantId: "", clientId: "contoso", sender: "nobody" })).toEqual({
      tenantId: "tenantIdRequired",
      clientId: "clientIdNotGuid",
      sender: "senderNotEmail",
    });
    expect(issuesOf({ tenantId: undefined, sender: "" })).toEqual({ tenantId: "tenantIdRequired", sender: "senderRequired" });
  });

  it("refuses the Secret ID pasted in place of the secret's Value", () => {
    expect(issuesOf({ clientSecret: ` ${GUID_A} ` })).toEqual({ clientSecret: "secretLooksLikeId" });
    expect(issuesOf({ clientSecret: "two words" })).toEqual({ clientSecret: "secretNotValid" });
  });

  it("wants an expiry after today, in Nicosia", () => {
    const today = nicosiaDateOf();
    const tomorrow = nicosiaDateOf(new Date(Date.now() + 86_400_000));
    expect(calendarDaysBetween(today, tomorrow)).toBe(1);
    expect(issuesOf({ secretExpires: today })).toEqual({ secretExpires: "secretExpiresNotFuture" });
    expect(issuesOf({ secretExpires: tomorrow })).toEqual({});
    expect(issuesOf({ secretExpires: "2099-02-30" })).toEqual({ secretExpires: "secretExpiresNotDate" });
  });

  it("takes an http or https proxy and refuses credentials in its address", () => {
    expect(issuesOf({ proxyUrl: "http://proxy.test:3128" })).toEqual({});
    expect(issuesOf({ proxyUrl: "https://proxy.test" })).toEqual({});
    expect(issuesOf({ proxyUrl: "http://user:pw@proxy.test:3128" })).toEqual({ proxyUrl: "proxyUrlHasCredentials" });
    expect(issuesOf({ proxyUrl: "http://user@proxy.test:3128" })).toEqual({ proxyUrl: "proxyUrlHasCredentials" });
    for (const proxyUrl of ["ftp://proxy.test", "proxy.test:3128", "::::", "http://proxy.test/path"]) {
      expect(issuesOf({ proxyUrl })).toEqual({ proxyUrl: "proxyUrlNotValid" });
    }
  });

  it("never quotes a value back: every message is one of the known issues", () => {
    const parsed = MailConnectionWrite.safeParse({
      tenantId: 5,
      clientId: {},
      sender: [],
      clientSecret: 12345678,
      secretExpires: false,
      proxyUrl: 1,
    });
    expect(parsed.success).toBe(false);
    for (const issue of parsed.error?.issues ?? []) {
      expect(MailConnectionIssue.safeParse(issue.message).success, issue.message).toBe(true);
    }
    expect(Object.keys(MAIL_ISSUE_FIELD).sort()).toEqual([...MailConnectionIssue.options].sort());
  });
});

describe("mailTestHint", () => {
  it("reads Microsoft's number first and the code when there is none", () => {
    expect(mailTestHint("TOKEN_invalid_client", "AADSTS7000215: Invalid client secret provided.")).toBe("wrongSecret");
    expect(mailTestHint("TOKEN_invalid_client", "AADSTS7000222: The provided client secret keys are expired.")).toBe("expiredSecret");
    expect(mailTestHint("TOKEN_invalid_request", "AADSTS90002: Tenant not found.")).toBe("wrongTenant");
    expect(mailTestHint("TOKEN_unauthorized_client", "AADSTS700016: Application not found.")).toBe("unknownApp");
    expect(mailTestHint("TOKEN_invalid_client")).toBe("wrongSecret");
    expect(mailTestHint("ErrorAccessDenied", "Access is denied.")).toBe("accessDenied");
    expect(mailTestHint("ErrorInvalidUser")).toBe("mailboxNotFound");
    expect(mailTestHint("TOKEN_TIMEOUT")).toBe("network");
    expect(mailTestHint("ErrorSomethingElse")).toBeNull();
    expect(mailTestHint(null)).toBeNull();
  });
});
