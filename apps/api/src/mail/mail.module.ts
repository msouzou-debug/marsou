import { Module } from "@nestjs/common";
import { GraphMailClient } from "./graph-client";
import { MailConnection } from "./mail-connection";
import { MailController } from "./mail.controller";
import { MailService } from "./mail.service";
import type { MailSettingsResolved } from "./mail-settings";
import { GRAPH_CLIENT_FACTORY } from "./mail-tokens";

/**
 * ADR-0040, ADR-0041 — e-mail through Microsoft Graph.
 *
 * The connection is read from the database when it is needed, with the
 * MSGRAPH_* lines of the server's env file as the fallback, so a save on the
 * page takes effect at once and nothing is restarted (mail-connection.ts). The
 * timer needs `ScheduleModule.forRoot()`, which DocumentsModule registers for
 * the whole application.
 */
@Module({
  controllers: [MailController],
  providers: [
    {
      provide: GRAPH_CLIENT_FACTORY,
      useValue: (settings: MailSettingsResolved): GraphMailClient => new GraphMailClient(settings),
    },
    MailConnection,
    MailService,
  ],
  exports: [MailService],
})
export class MailModule {}
