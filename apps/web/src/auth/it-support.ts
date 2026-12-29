// ADR-0041 — where an account that holds the IT role and nothing else may go.
//
// It has one page, «E-mail (Microsoft 365)», the guides and sign-out. The API
// refuses it everything else (apps/api/src/permissions/it-support.guard.ts);
// this keeps it from landing on a screen that could only come back 403.
//
// Read by `src/proxy.ts`, before any page renders, and by the sign-in action.
import { isItSupportOnly } from "@ecapital/shared";

/** Where the role lands after signing in, and where every other path sends it. */
export const IT_SUPPORT_HOME = "/admin/mail";

const OPEN_PATHS = [IT_SUPPORT_HOME, "/help", "/guides"] as const;

export function isItSupportPath(pathname: string): boolean {
  return OPEN_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/**
 * The roles the session token says it carries. Not verified: the API does
 * that on every request, and this only decides which page to offer. Anything
 * unreadable is no roles, which changes nothing for anybody.
 */
export function rolesInToken(token: string | undefined): string[] {
  try {
    const payload = token?.split(".")[1];
    if (!payload) return [];
    const { roles } = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as { roles?: unknown };
    return Array.isArray(roles) ? roles.filter((role): role is string => typeof role === "string") : [];
  } catch {
    return [];
  }
}

/** `path`, or the IT person's own page when `path` is not theirs. */
export function landingFor(roles: readonly string[], path: string): string {
  if (!isItSupportOnly(roles)) return path;
  return isItSupportPath(path.split(/[?#]/)[0]) ? path : IT_SUPPORT_HOME;
}
