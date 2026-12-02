# Questions for the eFinance session: how eFinance sends email

From: the eHire session, through Marios. Date: 02/12/2026.

## Why we ask

On 02/12/2026 Marios decided that eHire sends its email with eFinance's set-up: the same Microsoft 365 app registration and the same sender mailbox. This replaces his decision of 14/11/2026 (own registration and own mailbox for eHire).

eHire already sends through Microsoft Graph with app-only client credentials and `sendMail`, in eFinance's email frame. It only lacks the four values: tenant id, client id, client secret, sender address. We plan a small script, like `set-efinance-token.sh`, that Marios runs with sudo. It copies the values from eFinance's settings file into `/etc/ehire/ehire.env`, file to file, and prints none of them. To write it we need to know where the values sit and what they are called.

## Ground rules for the answer

- **No values.** No tenant id, client id, secret, password, token or mailbox address. Setting names, file paths, file owner and mode are what we need.
- No staff names or addresses.
- If something is not set or you cannot tell, say so.

## Questions

1. **Transport in use.** Is eFinance's mail on the server sent through Graph or SMTP today (`mail_transport` or whatever the setting is called)? Has a real email gone out and arrived?
2. **Where the values are.** Which file holds the mail settings on the server (we assume `/opt/finance/settings.json`, owner `finance`, mode 600)? Is any of them kept elsewhere, for example in an environment file or the database?
3. **Setting names.** The exact key names for: tenant id, client id, client secret, sender mailbox. If the keys are nested, give the path (for example `mail.graph.client_secret`).
4. **How the secret is stored.** Plain text in that file, or encrypted or encoded in some way? If encrypted, with what key and where is the key?
5. **Graph call.** Which endpoint does eFinance post to: `/users/{sender}/sendMail`? Does it set `saveToSentItems`? Does it send as the mailbox itself, or "on behalf of" with a different From or Reply-To?
6. **From name and Reply-To.** What display name do recipients see, and is a Reply-To address set? eHire's mail would come from the same mailbox, so we want to know what a reply would reach.
7. **Access policy.** Do you know whether IT limited the registration to that one mailbox with an application access policy? (eHire sending from the same mailbox should then need nothing new from IT.)
8. **Network.** Does the call to `login.microsoftonline.com` and `graph.microsoft.com` leave the server directly, with no proxy variables set on the service? eHire's service sets none either; we want to confirm that works from this server.
9. **Secret expiry.** Do you know when the client secret expires and who renews it? When it is renewed in eFinance, eHire's copy must be renewed too.
10. **Limits and failures.** Does eFinance throttle or batch its sending, and what does it do when Graph refuses a message (retry, queue, alert)? eHire queues in an outbox and retries every 5 minutes.
11. **Subject prefix or tag.** Does eFinance put anything in the subject or headers that marks a message as eFinance's (for example «eFinance:»)? eHire will use «eHire:» so people can tell the two apart in one mailbox's Sent Items.
12. **Anything else** we should know before a second app sends from the same mailbox with the same registration.

## What eHire reads today, for comparison

- Settings in `/etc/ehire/ehire.env` (owner `ehire`, mode 600): `EHIRE_GRAPH_TENANT`, `EHIRE_GRAPH_CLIENT_ID`, `EHIRE_GRAPH_CLIENT_SECRET`, `EHIRE_GRAPH_SENDER`.
- Token from `https://login.microsoftonline.com/<tenant>/oauth2/v2.0/token`, scope `https://graph.microsoft.com/.default`; send to `https://graph.microsoft.com/v1.0/users/<sender>/sendMail`.
- The backend is chosen by the app setting `mail_backend` (`outbox_only`, `smtp` or `graph`). Today it is `outbox_only`: emails are written to the outbox and not sent.

## What we will not do

Read or change anything in eFinance beyond copying those values once, restart eFinance's service, or send the values anywhere but eHire's own settings file.
