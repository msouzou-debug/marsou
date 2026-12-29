# ADR-0041 — IT sets up the e-mail connection inside eCapital, with a role that reaches nothing else

**Status:** accepted · 29/12/2026 · replaces points 3, 5 and 7 of
[ADR-0040](ADR-0040-microsoft-graph-mail.md)

## Context

ADR-0040 put the Microsoft Graph connection in the server's env file: Marios
types the client secret in with `sudoedit`, restarts the API, and a page
shows what the server has. It gave a reason for having no form: a secret a
web form can write is a secret a web form can read.

The people who make the app registration are ΟΚΥπΥ's IT, and they have no
shell on the eCapital server. Under ADR-0040 the secret has to pass from them
to Marios some other way, and again every time it is renewed. The owner
decided (29/12/2026) that an IT person signs in to eCapital and enters the
connection there. The owner knows what that costs: the secret passes through
a browser once and is stored, encrypted, in the database.

## Decisions

1. **A tenth role, `it_support`**, «Πληροφορική» / "IT", and a row of the
   matrix, `mailConnection`, «Σύνδεση e-mail». The administrator has MANAGE,
   IT has WRITE, everybody else NONE. Two guardrails keep it that way, in the
   SQL trigger and in `levelBounds` alike: IT is NONE on every other row and
   never above WRITE on its own, and no other role can be given that row.
   The second one is there because the database functions answer to those two
   roles by name, so a level for anybody else would promise what it cannot do.

2. **The role has no units.** `RoleScope` gains `none`. An account with only
   this role carries no unit id: not in the assignment, and not in the token
   either, whatever an old assignment or a directory group left behind. So
   nothing that belongs to a unit is readable through the row policies.

3. **Deny by default in the API.** The other roles are held by `@Needs` and by
   the row policies. That is not enough for a role that must see nothing:
   many reads have no `@Needs`, and a few tables are readable by anybody
   signed in (budget codes, SAP's asset classes, the ICRA matrix, the role
   matrix itself). One global guard (`it-support.guard.ts`) refuses an
   account that is IT and nothing else on every route except six: `/me`, the
   role matrix the web session reads, and the four connection routes. The
   test walks every path in `openapi.json`, so a route added later is closed
   to IT until somebody opens it on purpose. With a second role beside it the
   person has both roles' access, as with any two roles.

4. **The connection is one row, `ecapital.mail_connection`**, that the
   application role cannot touch: row-level security on, no policy, no table
   grant. Six SECURITY DEFINER functions are the only way in. The page reads
   `mail_connection_view()`, which has no column for the secret. The
   ciphertext comes only out of `mail_connection_runtime()`, and only for a
   session with nobody signed in: the background sender's.

5. **The secret is encrypted in the API, never in SQL.** AES-256-GCM, a random
   IV for every write, a versioned envelope (`v1.<iv>.<tag>.<ciphertext>`),
   with the column's name authenticated alongside. The key is derived with
   HKDF-SHA256 from the server's existing `SESSION_SECRET` under a fixed
   label, so there is nothing new to place on the server. Without a
   `SESSION_SECRET` the page refuses to save and says why; it does not fall
   back to the development default, which is in the repository.

   What this protects against: a copy of the database alone, such as a backup
   file, a dump or a restored test copy, does not give the secret away. What
   it does not: somebody who has both the database and
   `/etc/ecapital/api.env` can decrypt it, and so can anybody who can run
   code as the API. IT's restriction to one mailbox (ADR-0040 §2) is still
   what bounds the damage of a leak.

   **A changed `SESSION_SECRET` means the secret has to be entered again.**
   The page says so, nothing crashes, and the queue waits. The same holds for
   a database restored on another server.

6. **The secret goes one way.** The form's input is not in React state, the
   query cache or a mutation's variables; it is emptied once the save has
   succeeded. No answer, error, log line or audit row holds the secret or its
   ciphertext. Every validation message is a key and never quotes a value.
   The audit trail records that the secret changed, when and by whom, the way
   it records a password (0021).

7. **A saved row is the whole connection; the env file is the fallback.** The
   `MSGRAPH_*` lines count only while nothing is saved. The first save with
   the secret left empty takes the one from the file along, and deleting the
   secret afterwards does not bring the file's back.

8. **Changes take effect at once.** The connection is read when it is needed.
   When a value changes the Graph client is rebuilt and its token goes with
   it; the old proxy connection is closed when its last request is over. A
   pass that is under way asks again before every message, and hands back
   what it had claimed, untried, if something has changed.

9. **The queue is the administrator's.** IT's answer from the API has null
   counts and null failures: no recipients, no subjects, not even how many.
   Only the administrator requeues a message and turns «Αποστολή της ουράς»
   on. It can be turned on only when a test has succeeded since the tenant,
   the application, the sender, the secret or the proxy last changed. The
   dialog says how many messages will go and how many are too old (0038).
   Changing the tenant, the application, the sender or the proxy turns it off,
   because a wrong sender would mark every waiting message failed. Renewing
   the secret or its date leaves it on. Deleting the secret turns it off, so
   that the next secret does not start sending on its own.

## What is not done

- No screen for a user to change their own password (ADR-0030). The IT
  person's first password is set by the administrator, who therefore knows
  it; once sign-in is by Active Directory this no longer applies.
- No key rotation. Changing `SESSION_SECRET` is the rotation, and it asks for
  the secret again.
- The env fallback stays. It can be dropped once the connection has been
  saved on the production server.

## Consequences

- Migration `0039_mail_connection.sql`: the enum value, the two CHECK lists,
  the guard trigger's two rules, the seeded cells, the table, its redacted
  audit trigger and the functions. No existing policy changes.
- The mail routes move from the `efinance` row to `mailConnection`. New:
  `PUT /admin/mail/connection`, `DELETE /admin/mail/connection/secret`,
  `PUT /admin/mail/sending`.
- The web sends an IT account to `/admin/mail` from any other page, in
  `src/proxy.ts`, before that page renders. That is a convenience; the API's
  guard is the control.
- The person who sets the connection needs a real address on their account,
  because «Δοκιμή» goes there and nowhere else.
