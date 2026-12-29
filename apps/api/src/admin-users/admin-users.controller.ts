import { Body, Controller, Get, HttpCode, Param, Patch, Post, Put, Query, UseGuards } from "@nestjs/common";
import { ApiBearerAuth, ApiBody, ApiOperation, ApiParam, ApiQuery, ApiTags } from "@nestjs/swagger";
import {
  AdminUser,
  AdminUserCreate,
  AdminUserList,
  AdminUserUpdate,
  ApproverScopes,
  PasswordSet,
  RoleCatalogue,
} from "@ecapital/shared";
import { AppError } from "../common/errors";
import { ApiZodError, ApiZodResponse, jsonSchema } from "../common/openapi";
import { sentKeysOnly } from "../common/patch";
import { Roles, RolesGuard } from "../common/roles.guard";
import { parseAdminUserListQuery } from "./admin-user-query";
import { AdminUsersService } from "./admin-users.service";
import { ApproverScopesService } from "./approver-scopes.service";

/**
 * ADR-0020 — Διαχείριση › Χρήστες. R01 (who may see what), R02 (the eight
 * personas), R42 (every change audited).
 *
 * Administrator only, and said twice: `@Roles("admin")` closes the routes,
 * and the row policies on `app_user`, `app_user_role` and `app_user_org_unit`
 * close the tables underneath them (ADR-0010). Neither is decoration — the
 * guard is what turns a head of estates away with 403 instead of 404, and the
 * policies are what would still refuse the write if this decorator were ever
 * deleted.
 */
@ApiTags("admin-users")
@ApiBearerAuth()
@Controller("admin")
@UseGuards(RolesGuard)
@Roles("admin")
export class AdminUsersController {
  constructor(
    private readonly users: AdminUsersService,
    private readonly scopes: ApproverScopesService,
  ) {}

  /**
   * The roles with their scope, so the screen does not hardcode which
   * of them carry units and which reach every unit anyway.
   */
  @Get("roles")
  @ApiOperation({ summary: "The roles, and whether each carries units, reaches them all or has none" })
  @ApiZodResponse(200, RoleCatalogue, "The role catalogue")
  @ApiZodError(403, "The caller is not an administrator")
  roles(): RoleCatalogue {
    return this.users.catalogue();
  }

  @Get("users")
  @ApiOperation({ summary: "The accounts, filtered, searched and paged" })
  @ApiQuery({ name: "q", required: false, schema: { type: "string" }, description: "Matches the name, the account name and the address" })
  @ApiQuery({ name: "role", required: false, isArray: true, schema: { type: "array", items: { type: "string" } } })
  @ApiQuery({ name: "unit", required: false, isArray: true, schema: { type: "array", items: { type: "string" } } })
  @ApiQuery({ name: "active", required: false, schema: { type: "boolean" }, description: "Left out, both" })
  @ApiQuery({ name: "page", required: false, schema: { type: "integer", default: 1 } })
  @ApiQuery({ name: "pageSize", required: false, schema: { type: "integer", default: 50 } })
  @ApiZodResponse(200, AdminUserList, "One page of accounts, with the total behind it")
  @ApiZodError(400, "A filter or a page number is not usable")
  @ApiZodError(403, "The caller is not an administrator")
  list(@Query() query: unknown): Promise<AdminUserList> {
    const parsed = parseAdminUserListQuery(query);
    if (!parsed.success) throw AppError.badRequest("errors.adminUserQueryNotValid");
    return this.users.list(parsed.data);
  }

  @Get("users/:id")
  @ApiOperation({ summary: "One account, with its roles and its units" })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiZodResponse(200, AdminUser, "The account")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(404, "No such account")
  detail(@Param("id") id: string): Promise<AdminUser> {
    return this.users.detail(id);
  }

  /**
   * Pre-register an Active Directory account before it has ever signed in.
   * The subject is `ad:<username>` until the first bind adopts the
   * objectGUID (ADR-0020), so the roles set here are in force the moment the
   * person arrives.
   */
  @Post("users")
  @HttpCode(201)
  @ApiOperation({ summary: "Pre-register an account, with its roles and units" })
  @ApiBody({ schema: jsonSchema(AdminUserCreate) as never })
  @ApiZodResponse(201, AdminUser, "The account as stored")
  @ApiZodError(400, "The body is not a valid account")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(422, "That account name is taken, a unit is missing, or the auditor was asked for")
  create(@Body() body: unknown): Promise<AdminUser> {
    const parsed = AdminUserCreate.safeParse(body);
    if (!parsed.success) throw AppError.badRequest("errors.adminUserNotValid");
    return this.users.create(parsed.data);
  }

  /**
   * The four rules are in the service, each with its own sentence.
   *
   * Owner decision 26/11/2026: the sheet's one «Αποθήκευση» sends the
   * approver scopes here too (`approverScopes`, optional), checked against
   * the roles of the same body and written in the same transaction. The
   * account's pending approval lines it can no longer decide move to the next
   * holder in that transaction as well.
   */
  @Patch("users/:id")
  @ApiOperation({
    summary: "Change an account's roles, units, name, whether it is on, and its approver scopes",
  })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiBody({ schema: jsonSchema(AdminUserUpdate) as never })
  @ApiZodResponse(200, AdminUser, "The account after the change")
  @ApiZodError(400, "The body is not a valid change")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(404, "No such account, or no such area or unit in the scopes")
  @ApiZodError(
    422,
    "errors.selfLockout, errors.lastAdmin, errors.auditorProtected, errors.unitRequired, errors.approverScopesNeedRole or errors.approverScopesNeedTechnicalRole",
  )
  update(@Param("id") id: string, @Body() body: unknown): Promise<AdminUser> {
    const parsed = AdminUserUpdate.safeParse(body);
    if (!parsed.success) throw AppError.badRequest("errors.adminUserNotValid");
    return this.users.update(id, sentKeysOnly(parsed.data, body));
  }

  /**
   * ADR-0030, `AUTH_MODE=local` only. The administrator gives an account the
   * password it signs in with while the directory is not reachable. The
   * password is hashed in the service and never stored or returned as typed;
   * the audit row says a password was set, by whom and when, and no more.
   * In every other mode the route answers 404, like `/auth/login` outside
   * ldap and local: it is not the way in for this deployment.
   */
  @Put("users/:id/password")
  @ApiOperation({ summary: "Set the eCapital password of an account (local mode only)" })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiBody({ schema: jsonSchema(PasswordSet) as never })
  @ApiZodResponse(200, AdminUser, "The account, with hasPassword true")
  @ApiZodError(400, "The password is shorter than eight characters")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(404, "No such account, or AUTH_MODE is not local")
  setPassword(@Param("id") id: string, @Body() body: unknown): Promise<AdminUser> {
    const parsed = PasswordSet.safeParse(body);
    if (!parsed.success) throw AppError.badRequest("errors.passwordNotValid");
    return this.users.setPassword(id, parsed.data.password);
  }

  /**
   * M3, §6.4 and §9 — which rooms and which units this clinical approver
   * answers for. The routing resolves an approval line through these, and §9
   * decides what they can see through the same rows (ADR-0026).
   */
  @Get("users/:id/approver-scopes")
  @ApiOperation({ summary: "The areas and units this account approves for" })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiZodResponse(200, ApproverScopes, "The scopes, areas first")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(404, "No such account")
  approverScopes(@Param("id") id: string): Promise<ApproverScopes> {
    return this.scopes.read(id);
  }

  /**
   * The whole picture in and the whole picture out, in one transaction.
   * Kept for compatibility: the sheet now sends the scopes with the roles
   * through `PATCH /admin/users/:id` (owner decision 26/11/2026).
   */
  @Put("users/:id/approver-scopes")
  @ApiOperation({ summary: "Replace the areas and units this account approves for" })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiBody({ schema: jsonSchema(ApproverScopes) as never })
  @ApiZodResponse(200, ApproverScopes, "The scopes as stored")
  @ApiZodError(400, "The body is not a valid set of scopes")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(404, "No such account, area or unit")
  @ApiZodError(422, "The account does not hold the clinical approver role")
  setApproverScopes(@Param("id") id: string, @Body() body: unknown): Promise<ApproverScopes> {
    const parsed = ApproverScopes.safeParse(body);
    if (!parsed.success) throw AppError.badRequest("errors.approverScopesNotValid");
    return this.scopes.replace(id, parsed.data);
  }
}
