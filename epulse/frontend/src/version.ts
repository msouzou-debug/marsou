/** The version this front end was built as, and what changed in each release. The server's VERSION must match the
 *  first entry (a test checks it). When they differ in a running app, the phone is showing an old copy. */
export const LOG: { v: string; date: string; el: string[]; en: string[] }[] = [
  { v: "1.6.0", date: "30/12/2026",
    el: ["Αυτόματη αποστολή αναφορών στις «Αναφορές»: το ePulse ετοιμάζει την αναφορά και τη στέλνει με email σε χρήστες του, κάθε μήνα ή κάθε εβδομάδα.", "Η μηνιαία φεύγει μόλις φορτωθούν τα στοιχεία του μήνα. Η εβδομαδιαία χρειάζεται σύνδεση με το Google Analytics.", "Κάθε αυτόματη αποστολή δείχνει την κατάστασή της και έχει κουμπί «Αποστολή τώρα»."],
    en: ["Reports sent automatically, under Reports: ePulse prepares the report and e-mails it to its users, every month or every week.", "The monthly one leaves as soon as the month's figures are loaded. The weekly one needs the Google Analytics connection.", "Each automatic report shows its status and has a Send now button."] },
  { v: "1.5.3", date: "30/12/2026",
    el: ["Όταν τα στοιχεία προέρχονται μόνο από μηνιαία αρχεία, περίοδοι όπως «Τελευταίες 90 ημέρες» και «Από την αρχή του έτους» δείχνουν τους ολόκληρους μήνες που περιέχουν, με σημείωση για το ποιοι είναι.", "Σαφές μήνυμα όταν η περίοδος δεν περιέχει ολόκληρο μήνα με αρχείο."],
    en: ["When the figures come from monthly files only, periods such as Last 90 days and Year to date show the whole months they contain, with a note saying which.", "A clear message when the period holds no whole month with a file."] },
  { v: "1.5.2", date: "22/12/2026",
    el: ["Το αποτέλεσμα της φόρτωσης αρχείων φαίνεται ακριβώς κάτω από το κουμπί «Επιλογή αρχείων», με την πρόοδο όσο φορτώνουν."],
    en: ["The result of a file upload shows right under the Choose files button, with progress while the files load."] },
  { v: "1.5.1", date: "22/12/2026",
    el: ["Φόρτωση πολλών αρχείων μαζί στις «Πηγές δεδομένων», με αποτέλεσμα για κάθε αρχείο.", "Νέα αρχεία του Google Analytics: «User acquisition» (χρήστες ανά πηγή) και «Traffic acquisition» (επισκέψεις ανά πηγή).", "Ένα αρχείο μπορεί να έχει πολλούς μήνες, με τη στήλη «Month».", "Η «Επισκόπηση» δείχνει χρήστες, νέους και επαναλαμβανόμενους και από πού έρχονται, όταν υπάρχει αρχείο πηγών για τον μήνα."],
    en: ["Several files can be uploaded at once under Data sources, with a result for each file.", "New Google Analytics files: User acquisition (users per source) and Traffic acquisition (sessions per source).", "One file can hold many months, with the Month column.", "Overview shows users, new and returning users and where they come from, when the month has a sources file."] },
  { v: "1.5.0", date: "21/12/2026",
    el: ["Νέα εμφάνιση: πιο καθαρές οθόνες, μεγαλύτεροι τίτλοι και αριθμοί.", "Το μενού σε τέσσερις ομάδες, χωρίς γράμματα. «Πηγές δεδομένων», «Διαχείριση» και «Εκδόσεις» μαζί στις «Ρυθμίσεις».", "Στο κινητό, μόνιμη γραμμή κάτω: «Εικόνα», «Ευρήματα», «Αναφορές», «Μενού».", "Τα φίλτρα ανοίγουν σε ένα παράθυρο με το κουμπί «Φίλτρα».", "Κάθε δείκτης γράφει με τι συγκρίνεται η μεταβολή του.", "Ο ρόλος «Διοίκηση» βλέπει πρώτα την «Επισκόπηση»."],
    en: ["New look: calmer screens, larger titles and figures.", "The menu in four groups, without letters. Data sources, Administration and Versions together under Settings.", "On a phone, a bar that stays at the bottom: Overview, Findings, Reports, Menu.", "Filters open in one panel from the Filters button.", "Each indicator says what its change is compared with.", "The Management role sees Overview first."] },
  { v: "1.4.0", date: "18/12/2026",
    el: ["Αποστολή αναφοράς με email σε χρήστες του ePulse, με το PDF συνημμένο.", "Ο προσωρινός κωδικός στέλνεται και με email στον χρήστη, όταν έχει ρυθμιστεί η αλληλογραφία.", "Ρυθμίσεις αλληλογραφίας και «Δοκιμή email» στις Πηγές δεδομένων.", "Με φίλτρο γλώσσας, συσκευής ή πηγής, μήνας από αρχείο δείχνει «δεν μετριέται» αντί για μηδέν.", "Αρχεία για εγκατάσταση με Docker."],
    en: ["Send a report by e-mail to ePulse users, with the PDF attached.", "The temporary password is also e-mailed to the user, once mail is set up.", "Mail settings and “Test e-mail” under Data sources.", "With a language, device or source filter, a month loaded from a file shows “not measured” and not zero.", "Files for installing with Docker."] },
  { v: "1.3.0", date: "18/12/2026",
    el: ["Το ePulse ανοίγει ως εφαρμογή σε iPhone και Android, από εικονίδιο στην αρχική οθόνη.", "Νέα οθόνη «Εκδόσεις» με το ιστορικό αλλαγών.", "Κουμπί «Ανανέωση εφαρμογής», που φορτώνει ξανά την τελευταία έκδοση.", "Ειδοποίηση όταν η συσκευή δείχνει παλιά έκδοση."],
    en: ["ePulse opens as an app on iPhone and Android, from an icon on the home screen.", "New “Versions” screen with the change history.", "“Refresh the app” button, which loads the latest version again.", "A notice when the device shows an old version."] },
  { v: "1.2.1", date: "15/12/2026",
    el: ["Προαιρετικό πεδίο για το developer token του Google Ads.", "Πιο καθαρό μήνυμα όταν η δοκιμή του ψηφιακού βοηθού αποτυγχάνει."],
    en: ["Optional field for the Google Ads developer token.", "Clearer message when the assistant test fails."] },
  { v: "1.2.0", date: "15/12/2026",
    el: ["Φόρτωση πραγματικών στοιχείων από μηνιαίο αρχείο του Google Analytics (Σελίδες και οθόνες).", "Τα δοκιμαστικά δεδομένα σβήνονται μόλις φορτωθεί πραγματικό αρχείο.", "Ό,τι δεν περιέχει το αρχείο εμφανίζεται ως «δεν μετριέται», ποτέ ως μηδέν."],
    en: ["Real figures loaded from a monthly Google Analytics file (Pages and screens).", "Demo data is deleted once a real file is loaded.", "Whatever the file lacks shows as “not measured”, never as zero."] },
  { v: "1.1.1", date: "03/12/2026",
    el: ["Σενάρια ελέγχου για κινητό και ενότητα για το κινητό στο εγχειρίδιο."],
    en: ["Phone test scenarios and a phone section in the manual."] },
  { v: "1.1.0", date: "03/12/2026",
    el: ["Όλες οι οθόνες προσαρμόζονται σε κινητό (iPhone και Android)."],
    en: ["Every screen adapts to phones (iPhone and Android)."] },
  { v: "1.0.2", date: "03/12/2026",
    el: ["Εμφάνιση και απόκρυψη του κωδικού στα πεδία κωδικού."],
    en: ["Show and hide the password in password fields."] },
  { v: "1.0.1", date: "03/12/2026",
    el: ["Πρώτη εγκατάσταση στον διακομιστή των e-apps."],
    en: ["First installation on the e-apps server."] },
];
export const APP_VERSION = LOG[0].v;

/** Drops anything the browser kept from an older build, then loads the app again from the server. */
export async function hardRefresh() {
  try { if ("caches" in window) await Promise.all((await caches.keys()).map((k) => caches.delete(k))); } catch { /* not available on plain HTTP */ }
  try { if (navigator.serviceWorker) await Promise.all((await navigator.serviceWorker.getRegistrations()).map((r) => r.unregister())); } catch { /* same */ }
  try { await fetch("/", { cache: "reload", credentials: "same-origin" }); } catch { /* offline: the reload below reports it */ }
  location.replace("/?r=" + Date.now() + location.hash);
}

/** True when the page runs from a home-screen icon and not in a browser tab. */
export const installed = () => matchMedia("(display-mode: standalone)").matches || (navigator as any).standalone === true;
