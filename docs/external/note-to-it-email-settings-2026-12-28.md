# Note to IT: entering the Microsoft Graph mail values in eHire

Drafted 28/12/2026 for Marios to send with rc15 installed. Greek first, English below. No values in it.

## Ελληνικά

**Θέμα:** eHire: πού μπαίνουν οι ρυθμίσεις email (Microsoft Graph)

Λεονάρδε, καλημέρα.

Το eHire έχει πλέον σελίδα για τις ρυθμίσεις email. Τις συμπληρώνεις εσύ, μέσα από την εφαρμογή. Δεν χρειάζεσαι πρόσβαση στον διακομιστή και δεν στέλνουμε κωδικούς με email.

Σου έχω δώσει ρόλο διαχειριστή στο https://ehire.shso.online. Τα βήματα:

1. Συνδέσου και άνοιξε «Ρυθμίσεις» και μετά «Email».
2. Στο πλαίσιο «Τιμές» συμπλήρωσε: «Αναγνωριστικό tenant (tenant ID)», «Αναγνωριστικό εφαρμογής (client ID)», «Γραμματοκιβώτιο αποστολέα» και «Μυστικό κλειδί (client secret)». Αν ξέρεις πότε λήγει το κλειδί, βάλε και την «Ημερομηνία λήξης του μυστικού κλειδιού».
3. Πάτησε «Αποθήκευση». Το μυστικό κλειδί δεν εμφανίζεται ξανά. Η σελίδα δείχνει μόνο πότε ορίστηκε.
4. Πάτησε «Αποστολή δοκιμαστικού email». Έρχεται στη δική σου διεύθυνση. Η σελίδα γράφει «Πέτυχε» ή το σφάλμα που έδωσε η Microsoft.
5. Όταν η δοκιμή πετύχει, πες μου. Την «Ενεργοποίηση αποστολής» θα την πατήσω εγώ, αφού σβήσουμε τα δοκιμαστικά δεδομένα.

Από την πλευρά της Microsoft χρειάζονται: καταχώριση εφαρμογής στο Microsoft Entra, δικαίωμα εφαρμογής Mail.Send με συναίνεση διαχειριστή (admin consent), ένα client secret και το γραμματοκιβώτιο αποστολέα. Μπορείς να βάλεις τα στοιχεία του eFinance ή ξεχωριστά για το eHire, όπως κρίνεις. Ο διακομιστής 10.227.56.22 πρέπει να φτάνει στα login.microsoftonline.com και graph.microsoft.com στη θύρα 443.

Αν η δοκιμή αποτύχει, στείλε μου το μήνυμα που γράφει η σελίδα.

Ευχαριστώ,
Μάριος

## English

**Subject:** eHire: where the email settings go (Microsoft Graph)

Leonardos, good morning.

eHire now has a page for the email settings. You fill them in yourself, inside the application. You need no access to the server, and no passwords travel by email.

I have given you the administrator role at https://ehire.shso.online. The steps:

1. Sign in and open **Settings**, then **Email**.
2. In the **Values** panel fill in **Tenant ID**, **Application (client) ID**, **Sender mailbox** and **Client secret**. If you know when the secret expires, add the **Client secret expiry date** too.
3. Press **Save**. The client secret is not shown again. The page only says when it was set.
4. Press **Send a test email**. It comes to your own address. The page says whether it passed, or shows the error Microsoft returned.
5. When the test passes, tell me. I will press **Turn sending on** myself, after we clear the test data.

On the Microsoft side you need: an app registration in Microsoft Entra, the application permission Mail.Send with admin consent, a client secret and the sender mailbox. You can enter eFinance's details or separate ones for eHire, as you judge best. The server 10.227.56.22 must reach login.microsoftonline.com and graph.microsoft.com on port 443.

If the test fails, send me the message the page shows.

Thank you,
Marios
