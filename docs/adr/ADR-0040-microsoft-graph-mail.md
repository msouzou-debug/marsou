# ADR-0040 — The e-mail queue is sent through Microsoft Graph, from one mailbox

**Status:** accepted · 28/12/2026 · points 3, 5 and 7 superseded by
[ADR-0041](ADR-0041-mail-connection-in-ecapital.md) (29/12/2026)

## Context

eCapital has queued its system e-mails since M2. The R31 cost warnings, the
permit overruns and clashes, and eArchive's refusals all write a row to
`ecapital.email_outbox` through `ecapital.queue_email`, in Greek and in
English, and nothing has ever sent them: there was no mail server for
eCapital (ADR-0021, ADR-0023 §3). The rows have been piling up on the
server since go-live.

ΟΚΥπΥ's mail is Microsoft 365. The owner decided (28/12/2026) to send the
queue through Microsoft Graph, with the connection's settings in the
server's env file and a settings screen that shows them, says whether the
queue is being sent, and sends one test e-mail.

## Decisions

1. **Microsoft Graph with an application permission, not SMTP and not a
   person's mailbox.** IT registers one application in Entra ID with the
   `Mail.Send` application permission and a client secret. eCapital asks
   `login.microsoftonline.com/{tenant}/oauth2/v2.0/token` for a token with
   the client-credentials grant and scope `https://graph.microsoft.com/.default`,
   and sends with `POST graph.microsoft.com/v1.0/users/{sender}/sendMail`,
   plain text, `saveToSentItems: true`. A background job has nobody signed in
   behind it, so a delegated permission would need a stored user password or
   refresh token; SMTP AUTH with a basic password is what Microsoft is
   switching off. No SDK: `fetch` from undici (already Node's own) is enough
   for two requests, and undici's `ProxyAgent` carries them when a proxy is
   needed.

2. **One sender mailbox, enforced on IT's side.** `Mail.Send` as an
   application permission can send as anyone in the tenant. IT limits it to
   the one shared mailbox in `MSGRAPH_SENDER` with an Exchange Online
   Application Access Policy (or its RBAC for Applications successor). That
   is the control that matters: eCapital always sends from
   `MSGRAPH_SENDER`, but a leaked secret without the policy would be a
   tenant-wide sender. The test e-mail goes only to the signed-in
   administrator's own address, so «Δοκιμή» cannot be used to mail anybody
   else.

3. *(Superseded by ADR-0041: IT enters the values on the page and the
   secret is stored encrypted in the database. The lines below are the
   fallback while nothing is saved.)*
   **The secret is placed file to file on the server, like every other
   one.** Seven lines in `/etc/ecapital/api.env`: `MSGRAPH_TENANT_ID`,
   `MSGRAPH_CLIENT_ID`, `MSGRAPH_CLIENT_SECRET`, `MSGRAPH_SENDER`,
   `MSGRAPH_SECRET_EXPIRES`, `MSGRAPH_SEND_ENABLED`, `MSGRAPH_PROXY_URL`.
   Marios types the secret in himself with `sudoedit` (RUNBOOK §12). It is
   never in the repository, a ticket, an e-mail or a chat, the same rule as
   the eFinance and eArchive tokens and the SAP connector key. It is read
   at boot by `GraphMailClient` and nothing else; it is not stored in the
   database and there is no screen that could edit it, because a secret a
   web form can write is a secret a web form can read. Unset, blank and
   `CHANGE-ME` all mean «not configured», never a boot failure; a value that
   is there but malformed (a tenant ID that is not a GUID) is named on the
   settings page and also means «not configured».

4. **Nothing secret leaves the client.** The settings page gets the tenant
   ID, the application ID and the sender as they are, «Μυστικό κλειδί:
   ορίστηκε / δεν ορίστηκε», the expiry date if `MSGRAPH_SECRET_EXPIRES`
   gives one (a warning from 30 days before), and whether a proxy is set but
   not its address, which can carry a password. Every error text Graph or
   the identity platform sends back goes through one `redact` before it is
   written to the outbox row, a response or a log line: the secret's value,
   the current access token, anything shaped like a JWT, a bearer header or
   a form-encoded `client_secret` become `[redacted]`. The browser reaches
   the three routes through the same-origin proxy (ADR-0013), so the API
   token never reaches page JavaScript either.

5. *(Superseded by ADR-0041: the switch is on the page, off by default, and
   needs a successful test.)* **`MSGRAPH_SEND_ENABLED` defaults off.** The queue has held every
   system e-mail since go-live. Placing the four values and restarting must
   not send that backlog to forty people at once, some of it months old.
   With the switch off the connection works for «Δοκιμή» and the sender
   claims nothing; the administrator reads the «σε αναμονή» count, decides,
   and turns it on (RUNBOOK §12.4). The same two-step shape as
   `EFINANCE_PUSH_ENABLED` (ADR-0029 addendum).

6. **The sender copies the eArchive outbox (ADR-0023).** A timer, once a
   minute, claims at most ten due rows through SECURITY DEFINER functions
   (migration 0037) over the unscoped pool, because it has no caller and no
   row policy to run under. A claim is a fifteen-minute lease. Each row is
   sent in Greek: the outbox holds both languages and eCapital keeps no
   language preference per person, so the language the screens open in
   (ADR-0002) is the one sent; when a preference exists, the sender is the
   one place that reads it.
   - 2xx (Graph answers 202): `sent_at`.
   - 429: back to waiting until `Retry-After`, and the rest of the batch is
     released untouched with no attempt counted, because Exchange throttles
     the mailbox, not the message.
   - 401: the cached token is thrown away and a new one asked for once; a
     second 401 is a retry on the backoff.
   - 408, 5xx, a timeout, no connection, no token: back to waiting at 1, 5,
     15, 60 minutes, then hourly, until it goes or is too old.
   - Waiting more than seven days (owner decision, 29/12/2026, migration
     0038): `skipped_at`, not sent. An overrun alert from last month is not
     news, and the queue held weeks of them when sending was first switched
     on. The same limit covers a long outage. The row stays, the page counts
     and lists it, and «Επανάληψη» sends it after all: the seven days then
     count from the moment it was pressed.
   - Any other 4xx: `failed_at`, Graph's code and sentence, and no further
     attempt until an administrator presses «Επανάληψη». This includes a
     403 or 404 about the sender mailbox, which would fail every row; that
     is why the test e-mail comes first and the switch second.

   The access token is cached until five minutes before it expires.

7. *(Superseded by ADR-0041: the page is the administrator's and IT's,
   through a matrix row of its own; the queue stays the administrator's.)*
   **Access is the administrator's.** The three routes ask for the role
   matrix's `efinance` row at MANAGE, the row of the server's connections
   to other systems, which only the administrator holds by default, and the
   page is gated with `isAdmin` as «eFinance» is. Underneath, the outbox's
   read policy stays 0011's (administrator and auditor), there is still no
   write policy, and the requeue function checks `has_role('admin')`
   itself. No new row in the matrix; no policy widened.

## What is not done

- RFIs and site instructions still go out as the Outlook `.eml` draft the
  engineer opens and sends from their own mailbox (ADR-0017, UAT
  25/11/2026). That mail is the engineer's correspondence with the
  contractor and belongs in their Sent Items; this connection carries only
  the system's own messages.
- No attachments. eCapital sends text only; a document goes to eArchive and
  the message names it.
- No inbound mail. Nothing reads a mailbox, and a reply to the sender
  mailbox reaches whoever IT gives that mailbox to.
- No per-person language or opt-out, and no digest. Each queued row is one
  e-mail.
- The secret is not rotated by eCapital. IT issues a new one before the
  expiry date and enters it on the page (ADR-0041).

## Consequences

- Migration `0037_email_outbox_delivery.sql` adds `attempts`,
  `next_attempt_at`, `last_error_code` and `failed_at` to `email_outbox`
  (`error`, from 0011, becomes the last error's redacted sentence), two
  partial indexes and six SECURITY DEFINER functions. No policy changes.
- The API gains `undici` as a direct dependency, for `ProxyAgent`; it is
  the library Node's own `fetch` is built on.
- Two outbound hosts must be reachable from the server on 443,
  `login.microsoftonline.com` and `graph.microsoft.com`, directly or through
  `MSGRAPH_PROXY_URL`. The systemd unit does not read `/etc/environment`'s
  `http_proxy`, so if the host needs Squid for the internet the proxy goes in
  `MSGRAPH_PROXY_URL`; the loopback calls to eFinance and eArchive never use
  it.
- Settings screen S24m «E-mail (Microsoft 365)» in Διαχείριση, after
  «eFinance»; manual page `S24-email`, tier optional, admin persona.
