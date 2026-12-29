import { randomUUID } from "node:crypto";
import { Module, type MiddlewareConsumer, type NestModule } from "@nestjs/common";
import { APP_FILTER, APP_GUARD, APP_INTERCEPTOR } from "@nestjs/core";
import { LoggerModule } from "nestjs-pino";
import { AdminUsersModule } from "./admin-users/admin-users.module";
import { AuditModule } from "./audit/audit.module";
import { AreasModule } from "./areas/areas.module";
import { AssetsModule } from "./assets/assets.module";
import { AuthGuard } from "./auth/auth.guard";
import { AuthModule } from "./auth/auth.module";
import { BudgetCodesModule } from "./budget-codes/budget-codes.module";
import { HttpExceptionFilter } from "./common/http-exception.filter";
import { MutationInterceptor } from "./common/mutation.interceptor";
import { RlsInterceptor } from "./common/rls.interceptor";
import { SecurityHeadersMiddleware } from "./common/security-headers.middleware";
import { CONFIG, type AppConfig } from "./config";
import { ContractorsModule } from "./contractors/contractors.module";
import { ContractsModule } from "./contracts/contracts.module";
import { CoreModule } from "./core.module";
import { CostModule } from "./cost/cost.module";
import { DefectsModule } from "./defects/defects.module";
import { DocumentsModule } from "./documents/documents.module";
import { EFinanceModule } from "./efinance/efinance.module";
import { ExportsModule } from "./exports/exports.module";
import { HealthModule } from "./health/health.module";
import { IcraModule } from "./icra/icra.module";
import { LinksModule } from "./links/links.module";
import { MailModule } from "./mail/mail.module";
import { MaintenanceModule } from "./maintenance/maintenance.module";
import { OrgUnitsModule } from "./org-units/org-units.module";
import { ItSupportGuard } from "./permissions/it-support.guard";
import { NeedsGuard } from "./permissions/needs.guard";
import { PermissionsModule } from "./permissions/permissions.module";
import { PermitsModule } from "./permits/permits.module";
import { PortfolioModule } from "./portfolio/portfolio.module";
import { ProjectsModule } from "./projects/projects.module";
import { ReportsModule } from "./reports/reports.module";
import { RfisModule } from "./rfis/rfis.module";
import { SiteInstructionsModule } from "./site-instructions/site-instructions.module";
import { SystemFeedsModule } from "./system-feeds/system-feeds.module";

@Module({
  imports: [
    CoreModule,
    LoggerModule.forRootAsync({
      imports: [CoreModule],
      inject: [CONFIG],
      useFactory: (config: AppConfig) => ({
        pinoHttp: {
          level: config.LOG_LEVEL,
          // Structured JSON, one line per request, with an id that joins the
          // lines of one request together. Bodies are never logged: a body
          // can carry a staff email, and logs travel further than data does.
          genReqId: (req: { headers: Record<string, unknown> }) =>
            (req.headers["x-request-id"] as string) || randomUUID(),
          autoLogging: true,
          redact: {
            paths: ["req.headers.authorization", "req.headers.cookie", "req.body", "res.body"],
            remove: true,
          },
          serializers: {
            req: (req: { id: string; method: string; url: string }) => ({
              id: req.id,
              method: req.method,
              url: req.url,
            }),
            res: (res: { statusCode: number }) => ({ statusCode: res.statusCode }),
          },
        },
      }),
    }),
    AuthModule,
    PermissionsModule,
    OrgUnitsModule,
    AreasModule,
    AssetsModule,
    MaintenanceModule,
    ProjectsModule,
    ContractorsModule,
    ContractsModule,
    BudgetCodesModule,
    EFinanceModule,
    CostModule,
    RfisModule,
    SiteInstructionsModule,
    DefectsModule,
    DocumentsModule,
    MailModule,
    IcraModule,
    SystemFeedsModule,
    PermitsModule,
    PortfolioModule,
    ReportsModule,
    ExportsModule,
    HealthModule,
    LinksModule,
    AuditModule,
    AdminUsersModule,
  ],
  providers: [
    // Order matters. The guard verifies the token, then the RLS interceptor
    // opens the transaction that carries the caller's identity, and only then
    // does the mutation interceptor get to check that it is inside one.
    { provide: APP_GUARD, useClass: AuthGuard },
    // ADR-0041: an account that is IT and nothing else is refused every route
    // that is not on its short list, before any other question is asked.
    { provide: APP_GUARD, useClass: ItSupportGuard },
    // ADR-0033: after the token is verified, the route's `@Needs` row of the
    // role matrix, read from PermissionsService.
    { provide: APP_GUARD, useClass: NeedsGuard },
    { provide: APP_INTERCEPTOR, useClass: RlsInterceptor },
    { provide: APP_INTERCEPTOR, useClass: MutationInterceptor },
    { provide: APP_FILTER, useClass: HttpExceptionFilter },
  ],
})
export class AppModule implements NestModule {
  configure(consumer: MiddlewareConsumer): void {
    // Every route, every answer, before any handler (security-headers.middleware.ts).
    consumer.apply(SecurityHeadersMiddleware).forRoutes("*path");
  }
}
