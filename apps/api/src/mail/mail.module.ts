import { Module } from "@nestjs/common";
import { CONFIG, type AppConfig } from "../config";
import { GraphMailClient } from "./graph-client";
import { MailController } from "./mail.controller";
import { MailService } from "./mail.service";
import { type MailSettingsResolved, resolveMailSettings } from "./mail-settings";
import { GRAPH_MAIL_CLIENT, MAIL_SETTINGS } from "./mail-tokens";

/**
 * ADR-0040 — e-mail through Microsoft Graph.
 *
 * The settings are read once, at boot, from the MSGRAPH_* lines of the
 * server's env file, as the eFinance and eArchive clients are: a restart
 * after Marios has typed the values in is what turns the connection on, and
 * a restart after MSGRAPH_SEND_ENABLED=1 is what starts the queue. The timer
 * needs `ScheduleModule.forRoot()`, which DocumentsModule registers for the
 * whole application.
 */
@Module({
  controllers: [MailController],
  providers: [
    {
      provide: MAIL_SETTINGS,
      inject: [CONFIG],
      useFactory: (config: AppConfig): MailSettingsResolved => resolveMailSettings(config),
    },
    {
      provide: GRAPH_MAIL_CLIENT,
      inject: [MAIL_SETTINGS],
      useFactory: (settings: MailSettingsResolved): GraphMailClient => new GraphMailClient(settings),
    },
    MailService,
  ],
  exports: [MailService],
})
export class MailModule {}
