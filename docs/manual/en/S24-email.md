# E-mail (Microsoft 365)

eCapital sends its system messages, such as cost warnings and shutdown permit overruns, through Microsoft 365, from one shared mailbox. Here IT fills in and tests the connection, and the system administrator switches sending on.

## Setting up the connection (IT or the administrator)

1. IT sees the page straight after signing in. The administrator opens «Administration» and the «E-mail» tab.
2. Read «What is needed from Microsoft 365» and prepare what is missing.
3. Fill in the directory (tenant) ID, the application (client) ID and the sender mailbox.
4. Under «Client secret», paste the «Value» column from Entra ID, not the «Secret ID». The secret is stored encrypted and is not shown to anybody again.
5. Enter the secret's expiry date, so that the page can warn you 30 days before. Fill in a proxy only if the server cannot reach the internet directly.
6. Press «Save». The change applies at once.
7. Press «Test». One message goes to your own e-mail address and to no other. Check your inbox.

For a new secret, enter it in the same field with its new expiry date, save, and run a test. If you leave the field empty, the current secret stays. «Delete client secret» stops the connection and switches sending off.

## Sending the queue (administrator)

1. Once a test has succeeded, turn on «Sending of the queue». If the switch cannot be pressed, the reason is written under it.
2. Read how many messages will be sent and how many older ones will be skipped, and confirm. A message that has waited more than 7 days is not sent.
3. Under «Message queue», see how many are waiting, sent, failed and skipped.
4. Under «Messages not sent», read the cause. Once it is fixed, or if you want an old message to go, press «Retry».

If the directory, the application, the mailbox or the proxy changes, sending switches itself off. Run a new test and switch it on again. A new client secret does not stop it.

IT sees whether sending is on, but not the queue, the recipients or the subjects of the messages.

## What can go wrong

- **«This is the secret's identifier (Secret ID)».** You copied the wrong column. The «Value» is needed. If Entra ID no longer shows it, issue a new secret.
- **The test says the client secret is not right (TOKEN_invalid_client).** Copy the whole of it again, or issue a new one if it has expired.
- **The test says the application may not send (ErrorAccessDenied).** Check in Exchange Online that the permission to send covers this mailbox. A change can take a while to apply.
- **The test says the server did not reach Microsoft 365.** Outbound 443 is closed, or the proxy is not right.
- **«Test» cannot be pressed.** There are unsaved changes, or the client secret is missing.
- **«The stored client secret can no longer be read».** The server's encryption key has changed. Enter the client secret again. The messages are waiting, not lost.
- **A message says «It will not be tried again on its own».** Microsoft 365 refused it, for example because the recipient's address does not exist. Fix the cause and press «Retry».
- **You do not see the «E-mail» tab, or the page does not open.** Only the system administrator and IT have it.
