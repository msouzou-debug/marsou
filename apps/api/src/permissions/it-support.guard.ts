import { type CanActivate, type ExecutionContext, Injectable } from "@nestjs/common";
import { isItSupportOnly } from "@ecapital/shared";
import { AppError } from "../common/errors";
import type { AuthenticatedRequest } from "../common/request-context";

/**
 * Every route an account with the IT role alone may call, as the router knows
 * it: method, then path with its parameters. Nothing else is open to it, and
 * a new route is not either until somebody adds it here on purpose.
 *
 * The public routes (sign-in, /health) are not listed: they are answered
 * before anybody is known. There is no route for changing one's own password;
 * if one is ever added, it belongs here.
 */
export const IT_SUPPORT_ROUTES: readonly string[] = [
  // The session: who am I, and the matrix the web's own checks read.
  "GET /me",
  "GET /admin/roles/permissions",
  // The e-mail connection. The queue's two routes are absent: they are the
  // administrator's.
  "GET /admin/mail",
  "PUT /admin/mail/connection",
  "DELETE /admin/mail/connection/secret",
  "POST /admin/mail/test",
];

const OPEN = new Set(IT_SUPPORT_ROUTES);

/**
 * ADR-0041 — deny by default for `it_support`.
 *
 * The other roles are held by two things: `@Needs` on the routes that have
 * it, and the row policies underneath all of them. Neither is enough for a
 * role that must see nothing. Many reads carry no `@Needs` and lean on the
 * policies, and a handful of tables (budget codes, SAP's asset classes, the
 * ICRA matrix) are readable by anybody signed in. So this guard comes first
 * and asks the opposite question: not «is this forbidden» but «is this one of
 * the six».
 *
 * RULE: only an account whose every role is `it_support`. With another role
 * beside it, the person has that role's access as well, as with any two roles.
 *
 * Registered globally between the token guard and `NeedsGuard`
 * (app.module.ts). test/it-support.test.ts walks every path of openapi.json.
 */
@Injectable()
export class ItSupportGuard implements CanActivate {
  canActivate(context: ExecutionContext): boolean {
    const request = context.switchToHttp().getRequest<AuthenticatedRequest & { route?: { path?: unknown } }>();
    if (!request.claims || !isItSupportOnly(request.claims.roles)) return true;
    // No matched path would be a route this list cannot name: refused.
    if (typeof request.route?.path === "string" && OPEN.has(`${request.method} ${request.route.path}`)) return true;
    throw AppError.forbidden("errors.itSupportOnlyMail");
  }
}
