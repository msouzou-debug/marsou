import { describe, expect, it } from "vitest";
import { isItSupportPath, landingFor, rolesInToken } from "./it-support";

function token(payload: unknown): string {
  return `x.${Buffer.from(JSON.stringify(payload)).toString("base64url")}.y`;
}

describe("ADR-0041 — where the IT role may go", () => {
  it("is its page, the guides and nothing else", () => {
    for (const path of ["/admin/mail", "/help", "/guides/it_support.el.pdf"]) expect(isItSupportPath(path)).toBe(true);
    for (const path of ["/", "/admin", "/admin/users", "/admin/mailbox", "/projects", "/helpdesk"]) {
      expect(isItSupportPath(path), path).toBe(false);
    }
  });

  it("lands on its page after sign-in, whatever page was asked for", () => {
    expect(landingFor(["it_support"], "/")).toBe("/admin/mail");
    expect(landingFor(["it_support"], "/projects?unit=hq")).toBe("/admin/mail");
    expect(landingFor(["it_support"], "/help")).toBe("/help");
    expect(landingFor(["it_support", "admin"], "/projects")).toBe("/projects");
    expect(landingFor([], "/")).toBe("/");
  });

  it("reads the roles out of a token and gives none for anything else", () => {
    expect(rolesInToken(token({ roles: ["it_support"] }))).toEqual(["it_support"]);
    for (const bad of [undefined, "", "a-token", "x.%%%.y", token({ roles: "admin" }), token(null)]) expect(rolesInToken(bad)).toEqual([]);
  });
});
