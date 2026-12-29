import { readFileSync } from "node:fs";
import type { INestApplication } from "@nestjs/common";
import { MatrixArea, Me, RolePermissionsResponse } from "@ecapital/shared";
import { Client } from "pg";
import request from "supertest";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { OPENAPI_PATH } from "../scripts/generate-openapi";
import { IT_SUPPORT_ROUTES } from "../src/permissions/it-support.guard";
import { USERS, bearer, createTestApp, tokenFor } from "./app";

/**
 * ADR-0041 — the IT role reaches the e-mail connection and nothing else.
 *
 * The walk below reads the routes out of openapi.json, which a test of its
 * own keeps equal to the controllers. So a route added next year is asked
 * here as an IT user the day it exists, and fails this file if it answers.
 */

/** Answered before anybody is known: no token is read, so no role is. */
const PUBLIC = new Set(["GET /health", "POST /auth/login", "POST /auth/dev-token", "POST /api/v1/dms/events"]);

const PLACEHOLDER = "00000000-0000-4000-8000-000000000000";

interface Route {
  method: string;
  /** As the document writes it: /projects/{id}. */
  path: string;
  /** As the router writes it: GET /projects/:id. */
  key: string;
}

function documented(): Route[] {
  const document = JSON.parse(readFileSync(OPENAPI_PATH, "utf8")) as { paths: Record<string, Record<string, unknown>> };
  return Object.entries(document.paths).flatMap(([path, methods]) =>
    Object.keys(methods)
      .filter((m) => ["get", "post", "put", "patch", "delete"].includes(m))
      .map((m) => ({ method: m.toUpperCase(), path, key: `${m.toUpperCase()} ${path.replace(/\{(\w+)\}/g, ":$1")}` })),
  );
}

describe("it_support (ADR-0041)", () => {
  let app: INestApplication;
  let owner: Client;
  let token: string;

  const http = () => request(app.getHttpServer());
  const call = (route: Route, bearerToken: string) => {
    const url = route.path.replace(/\{\w+\}/g, PLACEHOLDER);
    const verb = route.method.toLowerCase() as "get" | "post" | "put" | "patch" | "delete";
    return http()[verb](url).set(bearer(bearerToken));
  };

  beforeAll(async () => {
    app = await createTestApp();
    owner = new Client({ connectionString: process.env.MIGRATION_DATABASE_URL });
    await owner.connect();
    token = await tokenFor(app, USERS.it);
  });
  afterAll(async () => {
    await owner.query("delete from ecapital.app_user where email like 'it.%@ecapital.test'");
    await owner.end();
    await app.close();
  });

  it("signs in with no units, one area at WRITE and every other at NONE", async () => {
    const me = Me.parse((await http().get("/me").set(bearer(token))).body);
    expect(me.roles).toEqual(["it_support"]);
    expect(me.orgUnitIds).toEqual([]);
    for (const area of MatrixArea.options) {
      expect({ area, level: me.permissions[area] }).toEqual({ area, level: area === "mailConnection" ? "WRITE" : "NONE" });
    }
    // What the web's session needs beside /me.
    const matrix = await http().get("/admin/roles/permissions").set(bearer(token));
    expect(matrix.status).toBe(200);
    expect(RolePermissionsResponse.safeParse(matrix.body).success).toBe(true);
  });

  it("is refused every route of openapi.json that is not on its list", async () => {
    const routes = documented();
    expect(routes.length).toBeGreaterThan(150);
    // The list names routes that exist, and no more than the six.
    const keys = new Set(routes.map((r) => r.key));
    for (const open of IT_SUPPORT_ROUTES) expect(keys.has(open), open).toBe(true);
    expect(IT_SUPPORT_ROUTES).toHaveLength(6);
    for (const open of PUBLIC) expect(keys.has(open), open).toBe(true);

    const open = new Set(IT_SUPPORT_ROUTES);
    const answered: string[] = [];
    for (const route of routes) {
      if (open.has(route.key) || PUBLIC.has(route.key)) continue;
      const response = await call(route, token);
      if (response.status !== 403 || response.body.key !== "errors.itSupportOnlyMail") {
        answered.push(`${route.key}: ${response.status} ${response.body?.key ?? ""}`);
      }
    }
    expect(answered).toEqual([]);
  });

  it("says why in the caller's language", async () => {
    const el = await http().get("/projects").set(bearer(token));
    expect(el.status).toBe(403);
    expect(el.body.message).toContain("Ο ρόλος Πληροφορική ανοίγει μόνο τη σελίδα");
    const en = await http().get("/projects").set(bearer(token)).set("Accept-Language", "en");
    expect(en.body.message).toContain("The IT role opens only");
  });

  it("is refused the tables any signed-in user reads", async () => {
    // Open through the row policies (`using (true)` or «is somebody signed
    // in»); closed to IT by the guard alone, so named here one by one.
    for (const path of ["/budget-codes", "/assets/sap-classes", "/icra/matrix", "/icra/matrix/versions", "/config/links", "/org-units"]) {
      expect((await http().get(path).set(bearer(token))).status, path).toBe(403);
      expect((await http().get(path).set(bearer(await tokenFor(app, USERS.admin)))).status, path).toBe(200);
    }
  });

  it("reads nothing unit-scoped through the row policies either", async () => {
    const client = new Client({ connectionString: process.env.DATABASE_URL });
    await client.connect();
    try {
      await client.query("begin");
      await client.query("select set_config('app.user_id', 'dev-it', true), set_config('app.roles', 'it_support', true), set_config('app.org_unit_ids', '', true)");
      for (const table of ["org_unit", "project", "contract", "asset", "shutdown_permit", "work_order", "building", "email_outbox", "audit_log"]) {
        const { rows } = await client.query<{ n: number }>(`select count(*)::int as n from ecapital.${table}`);
        expect({ table, n: rows[0].n }).toEqual({ table, n: 0 });
      }
      const { rows: people } = await client.query<{ subject: string }>("select subject from ecapital.app_user");
      expect(people.map((p) => p.subject)).toEqual(["dev-it"]);
      await client.query("rollback");
    } finally {
      await client.end();
    }
  });

  it("is given by the administrator without a unit, and carries none even if one was sent", async () => {
    const admin = await tokenFor(app, USERS.admin);
    const roles = await http().get("/admin/roles").set(bearer(admin));
    expect(roles.body).toContainEqual({ role: "it_support", scope: "none" });

    const created = await http()
      .post("/admin/users")
      .set(bearer(admin))
      .send({ username: "it.new", name: "IT", roles: ["it_support"], orgUnitIds: ["nicosia-general"] });
    expect(created.status).toBe(201);
    expect(created.body).toMatchObject({ roles: ["it_support"], orgUnitIds: [] });

    // An assignment left behind by hand does not come back in the token.
    await owner.query("insert into ecapital.app_user_org_unit (app_user_id, org_unit_id) values ($1, 'nicosia-general')", [created.body.id]);
    const me = await http().get("/me").set(bearer(await tokenFor(app, created.body.email)));
    expect(me.body.orgUnitIds).toEqual([]);
  });

  it("gives the union beside another role, as any two roles do", async () => {
    const admin = await tokenFor(app, USERS.admin);
    const refused = await http()
      .post("/admin/users")
      .set(bearer(admin))
      .send({ username: "it.engineer", name: "Both", roles: ["it_support", "project_engineer"], orgUnitIds: [] });
    expect(refused.status).toBe(422);
    expect(refused.body.key).toBe("errors.unitRequired");

    const created = await http()
      .post("/admin/users")
      .set(bearer(admin))
      .send({ username: "it.engineer", name: "Both", roles: ["it_support", "project_engineer"], orgUnitIds: ["larnaca-general"] });
    expect(created.status).toBe(201);
    const both = await tokenFor(app, created.body.email);
    expect((await http().get("/projects").set(bearer(both))).status).toBe(200);
    const page = await http().get("/admin/mail").set(bearer(both));
    expect(page.status).toBe(200);
    // The queue is the administrator's, whatever else the account holds.
    expect(page.body.counts).toBeNull();
    expect(page.body.failures).toBeNull();
  });
});
