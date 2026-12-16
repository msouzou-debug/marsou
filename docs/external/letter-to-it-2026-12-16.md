# Letter to IT (Leonardos): what eHire needs

Drafted 16/12/2026 for Marios to send. Greek first, English below. No values, names of staff or secrets in it.

## Ελληνικά

**Θέμα:** eHire: τι χρειαζόμαστε από την Πληροφορική για email και σύνδεση χρηστών

Λεονάρδε, καλημέρα.

Το eHire (αιτήματα έγκρισης θέσεων) τρέχει στον ίδιο διακομιστή με το eFinance, στο 10.227.56.22, και είναι σε δοκιμές αποδοχής. Για να μπει σε λειτουργία χρειάζομαι τέσσερα πράγματα από εσάς.

**1. Αποστολή email.** Το eHire θα στέλνει όπως το eFinance: μέσω Microsoft Graph, με την ίδια εγγραφή εφαρμογής στο Microsoft 365 και από το ίδιο γραμματοκιβώτιο. Δεν ζητώ νέα εγγραφή ούτε νέο γραμματοκιβώτιο. Χρειάζομαι:

- επιβεβαίωση ότι η εγγραφή του eFinance (δικαίωμα Mail.Send) μπορεί να χρησιμοποιείται και από το eHire,
- επιβεβαίωση ότι ο διακομιστής φτάνει στα login.microsoftonline.com και graph.microsoft.com (θύρα 443), απευθείας ή μέσω του proxy,
- την ημερομηνία λήξης του client secret, και ειδοποίηση πριν το ανανεώσετε, για να ενημερώσω και τις δύο εφαρμογές.

**2. Σύνδεση με λογαριασμό Active Directory.** Το eHire κάνει ό,τι και το eFinance: LDAPS, με έλεγχο του πιστοποιητικού. Χρειάζομαι:

- το όνομα του domain controller και τη θύρα (636),
- το όνομα του domain, όπως το γράφει ο χρήστης (χρήστης@domain),
- το base DN για την αναζήτηση χρηστών,
- το αρχείο πιστοποιητικού της αρχής (CA) που υπογράφει το πιστοποιητικό του domain controller,
- άνοιγμα της θύρας 636 από τον διακομιστή προς τον domain controller, αν δεν είναι ήδη ανοιχτή.

**3. Τείχος προστασίας.** Το eHire ακούει στη θύρα 5008 με απλό HTTP και δημοσιεύεται ως https://ehire.shso.online μέσω του Cloudflare tunnel. Η θύρα 5008 πρέπει να δέχεται συνδέσεις μόνο από το μηχάνημα του tunnel. Χρειάζομαι τη διεύθυνση αυτού του μηχανήματος, ή να βάλετε εσείς τον κανόνα.

**4. Αντίγραφα ασφαλείας.** Το eHire παίρνει αντίγραφο κάθε βράδυ, αλλά το κρατά στον ίδιο δίσκο. Χρειάζομαι έναν προορισμό εκτός διακομιστή (κοινόχρηστο φάκελο ή ό,τι χρησιμοποιείτε) για να αντιγράφεται εκεί.

Μην στείλεις κωδικούς ή secrets με email. Τις τιμές τις περνώ εγώ στον διακομιστή, από αρχείο σε αρχείο.

Αν βολεύει, τα βλέπουμε μαζί σε ένα τέταρτο.

Ευχαριστώ,
Μάριος

## English

**Subject:** eHire: what we need from IT for email and user sign-in

Leonardos, good morning.

eHire (position approval requests) runs on the same server as eFinance, 10.227.56.22, and is in acceptance testing. To go live I need four things from your side.

**1. Sending email.** eHire will send the way eFinance does: through Microsoft Graph, with the same Microsoft 365 app registration and from the same mailbox. I am not asking for a new registration or a new mailbox. I need:

- confirmation that eFinance's registration (Mail.Send permission) may also be used by eHire,
- confirmation that the server reaches login.microsoftonline.com and graph.microsoft.com (port 443), directly or through the proxy,
- the expiry date of the client secret, and a warning before you renew it, so I can update both applications.

**2. Sign-in with an Active Directory account.** eHire does what eFinance does: LDAPS, with the certificate checked. I need:

- the domain controller's name and port (636),
- the domain name as users type it (user@domain),
- the base DN for looking up users,
- the certificate file of the authority (CA) that signs the domain controller's certificate,
- port 636 opened from the server to the domain controller, if it is not open already.

**3. Firewall.** eHire listens on port 5008 in plain HTTP and is published as https://ehire.shso.online through the Cloudflare tunnel. Port 5008 should accept connections only from the tunnel's machine. I need that machine's address, or for you to add the rule.

**4. Backups.** eHire takes a backup every night but keeps it on the same disk. I need a destination off the server (a shared folder, or whatever you use) to copy it to.

Please do not send passwords or secrets by email. I put the values on the server myself, file to file.

If it is easier, we can go through this together in fifteen minutes.

Thank you,
Marios
