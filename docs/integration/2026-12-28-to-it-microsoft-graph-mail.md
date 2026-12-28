# To IT: a Microsoft 365 mailbox and Graph access for eCapital to send e-mail

28 December 2026. A request from the eCapital side.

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

## What we need back

| Item | Secret | How to send it |
|---|---|---|
| Directory (tenant) ID | No | E-mail is fine |
| Application (client) ID | No | E-mail is fine |
| Sender mailbox address | No | E-mail is fine |
| Client secret expiry date | No | E-mail is fine |
| Proxy address and port, if any | No | E-mail is fine |
| **Client secret** | **Yes** | **Not by e-mail, Teams or chat.** Please arrange with Marios to enter it directly on the eCapital server. |

## What eCapital does with them

- The values go in the server's own configuration file
  (`/etc/ecapital/api.env`). The secret never passes through a browser, is not
  stored in eCapital's database, does not appear on any screen and is not
  written to any log.
- Sending stays switched off until the administrator has sent a test message
  from «Ρυθμίσεις» and switched the queue on.
- Each message is saved in the shared mailbox's Sent Items, so you keep a
  record of what eCapital sent.

## Contact

Reply through Marios. A short "set up, these are the IDs" is enough. If your
tenant uses different naming or a different scoping method, tell us and we
will follow it.
