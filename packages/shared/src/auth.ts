import { z } from "zod";
import { AccessLevel, MatrixArea } from "./access";

// CAPEX-01 §10 — the roles. `technical_approver` is the ninth (ADR-0039,
// owner decision 26/11/2026): it decides the TECHNICAL and SAFETY permit
// lines without the clinical approver's rights. `it_support` is the tenth
// (ADR-0041, owner decision 29/12/2026): it sets up the e-mail connection and
// reaches nothing else. Row access is by org unit; `admin`,
// `executive_readonly` and `auditor_readonly` see every unit, and
// `auditor_readonly` writes nothing, enforced by the database policies
// rather than by the controllers (ADR-0010).
export const AppRole = z.enum([
  "admin",
  "estates_head",
  "project_engineer",
  "technician",
  "finance",
  "clinical_approver",
  "technical_approver",
  "executive_readonly",
  "auditor_readonly",
  "it_support",
]);
export type AppRole = z.infer<typeof AppRole>;

// ADR-0018. How this deployment authenticates people.
//
//   dev   the seeded-account stub, development and tests only (ADR-0009)
//   ldap  a simple bind against the ΟΚΥπΥ Active Directory — what the ΟΚΥπΥ
//         server estate actually runs, alongside eMAP and eFinance
//   oidc  Entra ID, as ADR-0009 built it; kept, not used today
//   local a username and a password that eCapital itself holds (ADR-0030):
//         the way in while the directory is not reachable from the server,
//         and nothing else. An account made here is adopted by its Active
//         Directory account on the first bind, the same way a pre-registered
//         one is (ADR-0020).
//
// All four end in the same signed session token and the same claims.
export const AuthMode = z.enum(["dev", "ldap", "oidc", "local"]);
export type AuthMode = z.infer<typeof AuthMode>;

// PUT /admin/users/:id/password — an administrator giving an account its
// password in `local` mode (ADR-0030). Eight characters is the floor; the
// API hashes it and never returns it.
export const PASSWORD_MIN_LENGTH = 8;
export const PasswordSet = z.object({
  password: z.string().min(PASSWORD_MIN_LENGTH).max(128),
});
export type PasswordSet = z.infer<typeof PasswordSet>;

// POST /auth/login — what the sign-in screen sends in `ldap` and `local` mode. The
// username is either a bare sAMAccountName or a full UPN; the API works out
// which. RULE (ADR-0018): the password is never logged, never stored and
// never echoed back.
export const LoginRequest = z.object({
  username: z.string().min(1),
  password: z.string().min(1),
});
export type LoginRequest = z.infer<typeof LoginRequest>;

// What the bearer token carries, in the token's own spelling. Entra ID, the
// AD bind and the development stub issue the same claims (ADR-0009,
// ADR-0018), so nothing downstream can tell them apart.
export const TokenClaims = z.object({
  sub: z.string().min(1),
  name: z.string().min(1),
  email: z.string().email(),
  roles: z.array(AppRole),
  org_unit_ids: z.array(z.string()),
});
export type TokenClaims = z.infer<typeof TokenClaims>;

// What GET /me answers. Same facts, camelCase like every other response.
export const Me = z.object({
  sub: z.string(),
  // The app_user row id. Records that name a person (variation.raisedById,
  // sponsorId, …) carry this, not the token subject, so the client compares
  // against it — the API's own check is still what enforces anything.
  userId: z.string(),
  name: z.string(),
  email: z.string(),
  roles: z.array(AppRole),
  orgUnitIds: z.array(z.string()),
  // ADR-0033: the caller's effective level on every area of the role matrix,
  // the highest any of their roles holds, read from the stored matrix when
  // the request was answered. Not in the token on purpose: a change the
  // administrator makes applies at the next request, not at the next sign-in.
  permissions: z.record(MatrixArea, AccessLevel),
});
export type Me = z.infer<typeof Me>;

// What POST /auth/login and POST /auth/dev-token both answer: the token the
// web app puts in its httpOnly cookie, and the claims that go with it.
export const SessionResponse = z.object({ token: z.string().min(1), claims: Me });
export type SessionResponse = z.infer<typeof SessionResponse>;
