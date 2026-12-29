/**
 * ADR-0040, ADR-0041 — «Διαχείριση › E-mail (Microsoft 365)».
 *
 *   GET    /admin/mail                     the connection, without its secret;
 *                                          for the administrator, the queue too
 *   PUT    /admin/mail/connection          save the values
 *   DELETE /admin/mail/connection/secret   delete the client secret
 *   POST   /admin/mail/test                one test e-mail to the caller
 *   PUT    /admin/mail/sending             the queue's switch
 *   POST   /admin/mail/outbox/:id/retry    «Επανάληψη» on one queued e-mail
 *
 * The first four belong to the administrator and to IT: the role matrix's
 * `mailConnection` row, READ to see and WRITE to change. The last two are the
 * administrator's, by identity as well as by MANAGE on that row, because the
 * queue is not IT's to see or to start (owner decision 29/12/2026). The
 * database functions underneath check the same roles again (0037, 0039).
 *
 * RULE: nothing here answers with the client secret, its ciphertext or an
 * access token. The one body that carries the secret in is never logged
 * (app.module.ts redacts `req.body` outright) and never quoted in an error.
 */
import { Body, Controller, Delete, Get, HttpCode, Param, Post, Put, UseGuards } from "@nestjs/common";
import { ApiBearerAuth, ApiBody, ApiOperation, ApiParam, ApiTags } from "@nestjs/swagger";
import { MailOutboxFailure, MailSendingWrite, MailSettings, MailTestResult } from "@ecapital/shared";
import { AppError } from "../common/errors";
import { ApiZodError, ApiZodResponse, jsonSchema } from "../common/openapi";
import { Roles, RolesGuard } from "../common/roles.guard";
import { Needs } from "../permissions/needs.guard";
import { MailService } from "./mail.service";

@ApiTags("mail")
@ApiBearerAuth()
@UseGuards(RolesGuard)
@Controller("admin/mail")
export class MailController {
  constructor(private readonly mail: MailService) {}

  @Get()
  @Needs("mailConnection", "READ")
  @ApiOperation({ summary: "The Microsoft Graph connection, and for the administrator the e-mail queue" })
  @ApiZodResponse(200, MailSettings, "The values without the secret; counts and failures are null for IT")
  @ApiZodError(403, "Neither the administrator nor IT")
  overview(): Promise<MailSettings> {
    return this.mail.overview();
  }

  @Put("connection")
  @Needs("mailConnection", "WRITE")
  @ApiOperation({ summary: "Save the connection. An empty client secret keeps the one that is held" })
  @ApiBody({
    schema: {
      type: "object",
      properties: {
        tenantId: { type: "string", format: "uuid" },
        clientId: { type: "string", format: "uuid" },
        sender: { type: "string", format: "email" },
        clientSecret: { type: "string", format: "password", nullable: true },
        secretExpires: { type: "string", format: "date", nullable: true },
        proxyUrl: { type: "string", format: "uri", nullable: true },
      },
      required: ["tenantId", "clientId", "sender"],
    },
  })
  @ApiZodResponse(200, MailSettings, "The connection as saved, in force from the next message")
  @ApiZodError(400, "mailConnection.<issue>: one field is missing or malformed, in a sentence that does not quote it")
  @ApiZodError(403, "Neither the administrator nor IT")
  @ApiZodError(409, "errors.mailNoSessionSecret: the server has no key to encrypt the secret with")
  save(@Body() body: unknown): Promise<MailSettings> {
    return this.mail.save(body);
  }

  @Delete("connection/secret")
  @Needs("mailConnection", "WRITE")
  @ApiOperation({ summary: "Delete the stored client secret. The queue is switched off with it" })
  @ApiZodResponse(200, MailSettings, "The connection without a secret")
  @ApiZodError(403, "Neither the administrator nor IT")
  @ApiZodError(409, "Nothing is stored here to delete")
  clearSecret(): Promise<MailSettings> {
    return this.mail.clearSecret();
  }

  /**
   * RULE (ADR-0040): the test goes to the caller's own address and nowhere
   * else, and works with the queue switched off. Graph refusing it is an
   * answer (`ok: false` with Graph's code), not an error response: the
   * attempt itself worked.
   */
  @Post("test")
  @HttpCode(200)
  @Needs("mailConnection", "WRITE")
  @ApiOperation({ summary: "Send one test e-mail to the signed-in user" })
  @ApiZodResponse(200, MailTestResult, "Sent, or Graph's code and message, redacted")
  @ApiZodError(403, "Neither the administrator nor IT")
  @ApiZodError(409, "The connection is not configured")
  sendTest(): Promise<MailTestResult> {
    return this.mail.sendTest();
  }

  @Put("sending")
  @Roles("admin")
  @Needs("mailConnection", "MANAGE")
  @ApiOperation({ summary: "Switch the sending of the queue on or off" })
  @ApiBody({ schema: jsonSchema(MailSendingWrite) as never })
  @ApiZodResponse(200, MailSettings, "The page's state after the change")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(409, "Not saved, not configured, or no test has succeeded since the connection changed")
  setSending(@Body() body: unknown): Promise<MailSettings> {
    const parsed = MailSendingWrite.safeParse(body);
    if (!parsed.success) throw AppError.badRequest("errors.badRequest");
    return this.mail.setSending(parsed.data.enabled);
  }

  @Post("outbox/:id/retry")
  @HttpCode(200)
  @Roles("admin")
  @Needs("mailConnection", "MANAGE")
  @ApiOperation({ summary: "Put a failed or waiting e-mail back at the front of the queue" })
  @ApiParam({ name: "id", schema: { type: "string", format: "uuid" } })
  @ApiZodResponse(200, MailOutboxFailure, "The e-mail, queued again")
  @ApiZodError(403, "The caller is not an administrator")
  @ApiZodError(404, "No such e-mail")
  @ApiZodError(422, "That e-mail has already been sent")
  requeue(@Param("id") id: string): Promise<MailOutboxFailure> {
    return this.mail.requeue(id);
  }
}
