import { describe, expect, it } from "vitest";
import { loadConfig } from "../config";
import { retryAfterMs } from "./graph-client";
import { publicView, resolveMailSettings } from "./mail-settings";

const BASE = {
  MSGRAPH_TENANT_ID: "00000000-0000-4000-8000-000000000001",
  MSGRAPH_CLIENT_ID: "00000000-0000-4000-8000-000000000002",
  MSGRAPH_CLIENT_SECRET: "dummy-secret-value",
  MSGRAPH_SENDER: "ecapital@ecapital.test",
  MSGRAPH_SECRET_EXPIRES: undefined as string | undefined,
  MSGRAPH_SEND_ENABLED: undefined as string | undefined,
  MSGRAPH_PROXY_URL: undefined as string | undefined,
};

describe("ADR-0040 — the MSGRAPH_* settings", () => {
  it("are never a boot failure, whatever they hold", () => {
    expect(() =>
      loadConfig({
        DATABASE_URL: "postgres://x@localhost/x",
        AUTH_MODE: "dev",
        DEV_AUTH: "1",
        MSGRAPH_TENANT_ID: "not a guid",
        MSGRAPH_SECRET_EXPIRES: "next year",
        MSGRAPH_PROXY_URL: "::::",
      }),
    ).not.toThrow();
  });

  it("unset, blank and CHANGE-ME are all «not placed»", () => {
    for (const value of [undefined, "", "   ", "CHANGE-ME", "change-me"]) {
      const s = resolveMailSettings({ ...BASE, MSGRAPH_CLIENT_SECRET: value });
      expect(s.configured).toBe(false);
      expect(s.clientSecret).toBeNull();
      expect(publicView(s).secretSet).toBe(false);
    }
    expect(resolveMailSettings(BASE).configured).toBe(true);
  });

  it("a value that is there but unusable is an issue, and the connection is not configured", () => {
    const s = resolveMailSettings({ ...BASE, MSGRAPH_TENANT_ID: "contoso", MSGRAPH_SENDER: "nobody" });
    expect(s.configured).toBe(false);
    expect(s.issues).toEqual(["tenantIdNotGuid", "senderNotEmail"]);
  });

  it("a bad expiry date or proxy address is named, and dropped", () => {
    const s = resolveMailSettings({ ...BASE, MSGRAPH_SECRET_EXPIRES: "2026-02-30", MSGRAPH_PROXY_URL: "ftp://proxy" });
    expect(s.issues).toEqual(["secretExpiresNotDate", "proxyUrlNotValid"]);
    expect(s.secretExpires).toBeNull();
    expect(s.proxyUrl).toBeNull();
    // The expiry is only a reminder: a bad one does not stop the connection.
    expect(resolveMailSettings({ ...BASE, MSGRAPH_SECRET_EXPIRES: "soon" }).configured).toBe(true);
  });

  it("sending is off unless it is 1 or true", () => {
    expect(resolveMailSettings(BASE).sendEnabled).toBe(false);
    expect(resolveMailSettings({ ...BASE, MSGRAPH_SEND_ENABLED: "0" }).sendEnabled).toBe(false);
    expect(resolveMailSettings({ ...BASE, MSGRAPH_SEND_ENABLED: "yes" }).sendEnabled).toBe(false);
    expect(resolveMailSettings({ ...BASE, MSGRAPH_SEND_ENABLED: "1" }).sendEnabled).toBe(true);
    expect(resolveMailSettings({ ...BASE, MSGRAPH_SEND_ENABLED: "TRUE" }).sendEnabled).toBe(true);
  });

  it("warns from thirty days before the secret expires, counted in Nicosia", () => {
    const now = new Date("2026-12-28T10:00:00Z");
    const at = (date: string) => publicView(resolveMailSettings({ ...BASE, MSGRAPH_SECRET_EXPIRES: date }), now);
    expect(at("2027-01-28")).toMatchObject({ secretExpiresInDays: 31, secretExpiryWarning: false });
    expect(at("2027-01-27")).toMatchObject({ secretExpiresInDays: 30, secretExpiryWarning: true });
    expect(at("2026-12-01")).toMatchObject({ secretExpiresInDays: -27, secretExpiryWarning: true });
  });

  it("the public view has no field the secret could be in, and hides a proxy address with a password", () => {
    const view = publicView(resolveMailSettings({ ...BASE, MSGRAPH_PROXY_URL: "http://user:pw@proxy.local:3128" }));
    const text = JSON.stringify(view);
    expect(text).not.toContain("dummy-secret-value");
    expect(text).not.toContain("pw@proxy");
    expect(view.proxySet).toBe(true);
    expect(view.proxyUrl).toBeNull();
    const plain = publicView(resolveMailSettings({ ...BASE, MSGRAPH_PROXY_URL: "http://proxy.local:3128" }));
    expect(plain.proxyUrl).toBe("http://proxy.local:3128");
  });

  it("say where they come from: the server file, or nowhere", () => {
    expect(resolveMailSettings(BASE).source).toBe("server");
    expect(
      resolveMailSettings({
        ...BASE,
        MSGRAPH_TENANT_ID: "",
        MSGRAPH_CLIENT_ID: undefined,
        MSGRAPH_CLIENT_SECRET: "CHANGE-ME",
        MSGRAPH_SENDER: " ",
      }).source,
    ).toBe("none");
  });
});

describe("Retry-After", () => {
  it("is seconds, or an HTTP date, or a minute when it is neither", () => {
    expect(retryAfterMs("120")).toBe(120_000);
    const now = Date.parse("2026-12-28T10:00:00Z");
    expect(retryAfterMs("Mon, 28 Dec 2026 10:00:30 GMT", now)).toBe(30_000);
    expect(retryAfterMs(null)).toBe(60_000);
    expect(retryAfterMs("soon")).toBe(60_000);
  });
});
