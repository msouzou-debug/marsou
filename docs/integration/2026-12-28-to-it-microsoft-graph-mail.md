# To IT: a Microsoft 365 mailbox and Graph access for eCapital to send e-mail

28 December 2026, revised 29 December 2026: you now enter the details in
eCapital yourself. This replaces the earlier version. A request from the
eCapital side.

## What this is for

eCapital needs to send short system e-mails from one shared mailbox:

- permit overrun alerts to the head of estates and the area owner;
- cost warnings on capital projects;
- a test message when the administrator checks the connection.

The volume is low: alerts and notices, no bulk mail and no newsletters. The
e-mails carry no patient data. eCapital does not read any mailbox, does not
receive mail and does not touch anyone's personal mailbox. It sends through
Microsoft Graph, using an application identity with no signed-in user.

## What we ask IT to set up

### 1. A shared mailbox to send from

For example `ecapital@<your domain>`, display name «eCapital ΟΚΥπΥ». The name
is yours to choose. A shared mailbox needs no licence. Replies to it can go
to whoever you decide, or nowhere.

### 2. An app registration in Entra ID

- Name: «eCapital mail sender». Single tenant. No redirect URI.
- One client secret, valid for 12 or 24 months. Please tell us its expiry
  date so eCapital can warn 30 days before it runs out.

### 3. Permission to send, limited to that one mailbox

eCapital must be able to send as the shared mailbox and nothing else. Please
use whichever of these two your tenant policy prefers:

- **Exchange Online RBAC for Applications (Microsoft's current method).**
  Create a management scope for the shared mailbox and assign the role
  «Application Mail.Send» to the app's service principal, scoped to it. In
  this case do not also grant Mail.Send in Entra ID, because a tenant-wide
  consent there would override the scope.
- **Application Access Policy (the older method).** Grant the Microsoft Graph
  *application* permission `Mail.Send` with admin consent, then restrict it
  with `New-ApplicationAccessPolicy -AccessRight RestrictAccess` to a
  mail-enabled security group that holds only the shared mailbox.

Without one of these limits, `Mail.Send` as an application permission lets
the app send as any mailbox in the organisation. We do not want that.

### 4. Network access from the eCapital server

Outbound HTTPS (port 443) from the eCapital server, `10.227.56.22`, to:

- `login.microsoftonline.com` (to get a token);
- `graph.microsoft.com` (to send).

If this server must go through a proxy to reach the internet, please give us
the proxy address and port. eCapital can use it for these two hosts only.

## How you enter the details

You enter them yourself, in eCapital. Marios creates an account for you with
the role «Πληροφορική» and gives you the password in person or by phone. That
account opens one page, «E-mail (Microsoft 365)», and nothing else: no
projects, contracts, costs or user accounts.

On that page you fill in:

| Field | Secret |
|---|---|
| Directory (tenant) ID | No |
| Application (client) ID | No |
| Sender mailbox address | No |
| Client secret: the **Value**, not the Secret ID | **Yes** |
| Client secret expiry date | No |
| Proxy address and port, if the server needs one | No |

Then press «Δοκιμή». eCapital sends one test e-mail to your own address and
shows Microsoft's answer, so you can see at once whether the permission and
the network openings work. Your eCapital account therefore needs your real
e-mail address.

**Please do not send the client secret by e-mail, Teams or chat**, to Marios
or to anyone. Copy it straight from Entra ID into the page.

## What eCapital does with them

- The secret is stored encrypted. The page never shows it again, to anyone,
  and it is not written to any log. To change it, you enter a new one.
- eCapital is published through Cloudflare over HTTPS, so what you type
  passes through that connection, as every sign-in does. If your policy does
  not allow a secret to be entered that way, tell us before you start and we
  will place it on the server together instead.
- You can test, but you cannot switch the sending of alerts on. The eCapital
  administrator does that, after your test has succeeded.
- Each message is saved in the shared mailbox's Sent Items, so you keep a
  record of what eCapital sent.

When you have finished, Marios can switch your account off. It is needed again
only when the secret is renewed.

## Contact

Reply through Marios. Tell Marios who will do the set-up and
their e-mail address, so the account can be created. If your
tenant uses different naming or a different scoping method, tell us and we
will follow it.
