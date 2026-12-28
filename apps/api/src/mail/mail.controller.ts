/**
 * ADR-0040 — «Ρυθμίσεις › E-mail (Microsoft 365)».
 *
 *   GET  /admin/mail                      the connection as configured on the
 *                                         server, and the outbox counts
 *   POST /admin/mail/test                 one test e-mail to the caller
 *   POST /admin/mail/outbox/:id/retry     «Επανάληψη» on one queued e-mail
 *
 * The administrator's: the role matrix's `efinance` row at MANAGE — the
 * row of the server's connections to other systems, which only the
 * administrator holds by default — and underneath it the outbox's own read
 * policy (0011, admin and auditor) and the requeue function's role check
 * (0037). No new row in the matrix.
 *
 * Nothing here ever answers with the client secret, the access token or the
 * proxy address: the settings come from `publicView`, and every Graph error
 * has been through the client's `redact` before it reaches a response.
 */
import { Controller, Get, HttpCode, Param, Post, UseGuards } from "@nestjs/common";
import { ApiBearerAuth, ApiOperation, ApiParam, ApiTags } from "@nestjs/swagger";
import { MailOutboxFailure, MailSettings, MailTestResult } from "@ecapital/shared";
import { ApiZodError, ApiZodResponse } from "../common/openapi";
import { RolesGuard } from "../common/roles.guard";
import { Needs } from "../permissions/needs.guard";
import { MailService } from "./mail.service";

@ApiTags("mail")
@ApiBearerAuth()
@UseGuards(RolesGuard)
@Controller("admin/mail")
export class MailController {
  constructor(private readonly mail: MailService) {}

  @Get()
  @Needs("efinance", "MANAGE")
  @ApiOperation({ summary: "The Microsoft Graph connection as this server has it, and the e-mail queue" })
  @ApiZodResponse(200, MailSettings, "Configured or not, the non-secret values, the counts and the latest failures")
  @ApiZodError(403, "A role that is not the administrator")
  overview(): Promise<MailSettings> {
    return this.mail.overview();
  }

  /**
   * RULE (ADR-0040): the test goes to the caller's own address and nowhere
   * else, and works with MSGRAPH_SEND_ENABLED off. Graph refusing it is an
   * answer (`ok: false` with Graph's code), not an error response: the
   * attempt itself worked.
   */
  @Post("test")
  @HttpCode(200)
  @Needs("efinance", "MANAGE")
  @ApiOperation({ summary: "Send one test e-mail to the signed-in administrator" })
  @ApiZodResponse(200, MailTestResult, "Sent, or Graph's code and message, redacted")
  @ApiZodError(403, "A role that is not the administrator")
  @ApiZodError(409, "The connection is not configured on this server")
  sendTest(): Promise<MailTestResult> {
    return this.mail.sendTest();
  }

  @Post("outbox/:id/retry")
  @HttpCode(200)
  @Needs("efinance", "MANAGE")
  @ApiOperation({ summary: "Put a failed or waiting e-mail back at the front of the queue" })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiZodResponse(200, MailOutboxFailure, "The e-mail, queued again")
  @ApiZodError(403, "A role that is not the administrator")
  @ApiZodError(404, "No such e-mail")
  @ApiZodError(422, "That e-mail has already been sent")
  requeue(@Param("id") id: string): Promise<MailOutboxFailure> {
    return this.mail.requeue(id);
  }
}
