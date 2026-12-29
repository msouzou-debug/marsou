# E-mail (Microsoft 365)

This tab shows how eCapital sends its system messages, such as cost warnings and shutdown permit overruns. It sends them through Microsoft 365, from one shared mailbox. Only the system administrator has it.

The connection's values are not changed here. They are set in the server's settings file and take effect after the service restarts.

## Steps

1. Open «Administration», then the «E-mail» tab.
2. Under «Connection», see whether the connection is configured, the directory (tenant) ID, the application (client) ID and the sender, and whether a client secret is set. The secret's value is never shown.
3. Press «Test». The system sends one test message to your own e-mail address and says under the button whether Microsoft 365 accepted it. Check your inbox.
4. Under «Message queue», see how many messages are waiting, how many were sent, how many failed and how many were skipped. A message that has waited more than 7 days is skipped and not sent.
5. Under «Messages not sent», read why each one was not sent. Once the cause is fixed, or if you want an old message to go, press «Retry».

Sending the queue stays off until it is switched on on the server, so setting up and testing the connection does not suddenly send everything that has piled up. «Test» works with sending off.

## What can go wrong

- **It says «The connection is not configured».** The server does not have the Microsoft 365 values yet. Messages stay in the queue. When sending starts, those up to 7 days old are sent and older ones are skipped. «Test» is disabled until the values are set.
- **«Test» says «Microsoft 365 did not accept the message» with a code starting TOKEN_.** The client secret or the IDs are wrong, or the secret has expired. Ask IT to check them.
- **«Test» says ErrorAccessDenied or ErrorInvalidUser.** The application may not send from the sender's mailbox, or the mailbox does not exist. IT sets this up.
- **A warning says the client secret is about to expire.** Ask IT for a new secret before it does. After it expires no message is sent.
- **A message says «It will not be tried again on its own».** Microsoft 365 refused it, for example because the recipient's address does not exist. Fix the cause and press «Retry».
- **You do not see the «E-mail» tab.** Only the system administrator has access.
