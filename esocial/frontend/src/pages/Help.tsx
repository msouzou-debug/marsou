import { useEffect, useState } from "react";
import { api } from "../api";
import { fsz, useApp } from "../ctx";
import { Empty } from "../ui";

/** Short help for each screen, shown by the "?" button and listed on the Manuals page. */
export const HELP: Record<string, { el: [string, string]; en: [string, string] }> = {
  overview: { el: ["Επισκόπηση", "Δείχνει τι βγαίνει τις επόμενες επτά ημέρες, τι περιμένει έγκριση και τι χρειάζεται προσοχή: συγκαταθέσεις που λήγουν, αναρτήσεις που σας επιστράφηκαν, ημέρες χωρίς ανάρτηση. Πατήστε μια ανάρτηση για να την ανοίξετε."],
    en: ["Overview", "Shows what goes out in the next seven days, what is waiting for approval and what needs attention: consents about to expire, posts returned to you, days with no post. Click a post to open it."] },
  calendar: { el: ["Ημερολόγιο", "Τρεις προβολές: Μήνας, Εβδομάδα, Λίστα. Φιλτράρετε ανά δίκτυο, λογαριασμό, νοσοκομείο, εκστρατεία και κατάσταση. Σύρετε μια ανάρτηση σε άλλη ημέρα για να αλλάξετε ημερομηνία. Αν είχε εγκριθεί, επιστρέφει για έγκριση."],
    en: ["Calendar", "Three views: Month, Week, List. Filter by network, account, hospital, campaign and status. Drag a post to another day to change its date. If it was approved, it goes back for approval."] },
  compose: { el: ["Νέα ανάρτηση", "Επιλέξτε λογαριασμούς, γράψτε το κείμενο ή ξεκινήστε από πρότυπο, ορίστε ημερομηνία, προσθέστε αρχεία και σημειώστε τους ελέγχους. Το κίτρινο πλαίσιο δίπλα στο κουμπί λέει τι λείπει. Ό,τι είναι σε αγκύλες [ ] το συμπληρώνετε εσείς. Οι συντάκτες και οι υπεύθυνοι έγκρισης φτιάχνουν και αλλάζουν πρότυπα από το «Πρότυπα: νέο ή αλλαγή». Το «Δημιουργία κάρτας» φτιάχνει την εικόνα για προφίλ γιατρού ή νέο εξοπλισμό και τη βάζει στην ανάρτηση. Ο «Σύντομος σύνδεσμος» προσθέτει τα στοιχεία της εκστρατείας σε έναν σύνδεσμο και μετρά τα κλικ."],
    en: ["New post", "Choose accounts, write the text or start from a template, set the date, add files and tick the checks. The yellow box next to the button says what is missing. Fill in anything in square brackets [ ]. Editors and approvers add and change templates under “Templates: new or edit”. “Make a card” draws the image for a doctor profile or new equipment and adds it to the post. “Short link” adds the campaign's tags to a link and counts its clicks."] },
  approvals: { el: ["Εγκρίσεις", "Όσες αναρτήσεις περιμένουν έγκριση. Έγκριση, αίτημα αλλαγών ή απόρριψη, πάντα με σχόλιο στις δύο τελευταίες. Κανείς δεν εγκρίνει δική του ανάρτηση. Οι ευαίσθητες αναρτήσεις χρειάζονται έγκριση και από δεύτερο υπεύθυνο έγκρισης."],
    en: ["Approvals", "Every post waiting for approval. Approve, request changes or reject, always with a comment for the last two. Nobody approves their own post. Sensitive posts need approval from a second approver as well."] },
  inbox: { el: ["Εισερχόμενα", "Τα δημόσια σχόλια κάτω από τις αναρτήσεις του ΟΚΥπΥ. Αναλάβετε ένα σχόλιο, βάλτε κατηγορία, απαντήστε στο ίδιο το δίκτυο και πατήστε «Απαντήθηκε στο δίκτυο». Παράπονο για συγκεκριμένο περιστατικό παραπέμπεται στο Γραφείο Δικαιωμάτων Ασθενών. Ο βοηθός μόνο προτείνει απάντηση· το eSocial δεν στέλνει τίποτα στα δίκτυα. Προσωπικά μηνύματα δεν έρχονται εδώ."],
    en: ["Inbox", "Public comments under SHSO posts. Take a comment, give it a category, reply on the network itself and click “Answered on the network”. A complaint about a specific case is referred to the Patient Rights Office. The assistant only suggests a reply; eSocial sends nothing to the networks. Private messages do not come here."] },
  listen: { el: ["Παρακολούθηση αναφορών", "Αναρτήσεις τρίτων που αναφέρουν λογαριασμό του ΟΚΥπΥ και ειδήσεις που περιέχουν τις λέξεις παρακολούθησης. Οι ειδήσεις συλλέγονται κάθε ώρα. Κλείστε ό,τι έχετε δει και αναθέστε ό,τι χρειάζεται ενέργεια. Τα κουμπιά θεμάτων ξεχωρίζουν τις αναφορές ανά θέμα. Η «Καταγραφή δήλωσης» κάτω από μια είδηση γράφει στο αρχείο δηλώσεων, που βρίσκεται στην οθόνη «Εκπρόσωπος Τύπου». Ιδιωτικά προφίλ και κλειστές ομάδες δεν φαίνονται."],
    en: ["Listening", "Other people's posts that mention an SHSO account, and news items that contain the listening keywords. News is collected every hour. Close what you have seen and assign what needs action. The subject buttons sort items by subject. “Record a statement” under a news item writes to the statements log, which is on the “Spokesperson” screen. Private profiles and closed groups are not visible."] },
  spokes: { el: ["Εκπρόσωπος Τύπου", "Τέσσερις καρτέλες. Η «Ενημέρωση» δείχνει τι γράφεται για τον ΟΚΥπΥ σε 24 ώρες, 7 ή 30 ημέρες, με τη διαφορά από την προηγούμενη περίοδο. Οι «Δηλώσεις» κρατούν τι ειπώθηκε στα μέσα. Οι «Ερωτήσεις και απαντήσεις» έχουν, ανά θέμα, την απάντηση που έχει συμφωνηθεί. Τα «Ερωτήματα δημοσιογράφων» καταγράφονται με προθεσμία και όσα την έχουν περάσει σημειώνονται εκπρόθεσμα. Η ημερήσια ενημέρωση, η ειδοποίηση για αρνητικές αναφορές και η εβδομαδιαία σύνοψη για τη Διοίκηση ενεργοποιούνται στις ρυθμίσεις. Μην γράφετε στοιχεία ασθενών."],
    en: ["Spokesperson", "Four tabs. “Briefing” shows what is being said about SHSO over 24 hours, 7 or 30 days, against the period before. “Statements” keeps what was said to the media. “Questions and answers” holds the agreed answer by subject. “Journalists' enquiries” are logged with a deadline and marked overdue once it passes. The daily brief, the alert on negative mentions and the weekly summary for management are switched on in the settings. Do not write patient details."] },
  campaigns: { el: ["Εκστρατείες", "Κάθε εκστρατεία έχει στόχο, ημερομηνίες, λογαριασμούς και προϋπολογισμό ανά δίκτυο. Η οθόνη της δείχνει την πρόοδο σε σχέση με τον χρόνο, το υπόλοιπο και το κόστος ανά κλικ. Η δαπάνη γράφεται με το χέρι ή έρχεται από αρχείο της διαφημιστικής πλατφόρμας: «Δαπάνη διαφημίσεων», ανεβάζετε την αναφορά, αντιστοιχίζετε κάθε καμπάνια με εκστρατεία μία φορά και αποθηκεύετε. Η δαπάνη από αρχείο κλειδώνει."],
    en: ["Campaigns", "Each campaign has a target, dates, accounts and a budget per network. Its screen shows progress against time, the remaining budget and the cost per click. Spend is typed by hand or comes from an ad platform file: “Ad spend”, upload the report, pair each ad campaign with a campaign once, and save. Spend from a file is locked."] },
  ideas: { el: ["Ιδέες", "Κρατήστε ιδέες και παραδείγματα, ψηφίστε όσες αξίζουν και μετατρέψτε μια ιδέα σε πρόχειρη ανάρτηση με ένα πάτημα."],
    en: ["Ideas", "Keep ideas and examples, vote for the ones worth doing and turn an idea into a draft post in one click."] },
  library: { el: ["Βιβλιοθήκη πολυμέσων", "Κάθε αρχείο έχει περιγραφή και, όταν εικονίζονται πρόσωπα, έντυπο συγκατάθεσης με ημερομηνία λήξης. Αρχείο με συγκατάθεση που έληξε δεν μπαίνει σε ανάρτηση. Για φωτογραφίες προσωπικού του ΟΚΥπΥ αρκεί το σημάδι «Είναι προσωπικό του ΟΚΥπΥ», χωρίς έντυπο. Μπορείτε να σύρετε αρχεία ή φακέλους πάνω στην οθόνη· το όνομα του φακέλου γίνεται ετικέτα. Το «Δημιουργία κάρτας» φτιάχνει κάρτα προφίλ γιατρού ή νέου εξοπλισμού από φωτογραφία της βιβλιοθήκης. Το «Γραφιστικό υλικό» δείχνει μόνο λογότυπα, πλαίσια και πρότυπα."],
    en: ["Media library", "Every file has a description and, when people appear, a consent form with an expiry date. A file whose consent has expired cannot go into a post. For photos of SHSO staff the “They are SHSO staff” tick is enough, with no form. You can drag files or folders onto the screen; the folder's name becomes a tag. “Make a card” draws a doctor profile or new equipment card from a library photo. “Brand kit” shows only logos, frames and templates."] },
  stats: { el: ["Στατιστικά και αναφορές", "Τα στοιχεία έρχονται από τα αρχεία CSV των δικτύων: «Εισαγωγή CSV», έλεγχος, αποθήκευση. Η αναφορά κατεβαίνει σε Excel, PDF, PowerPoint και HTML. Μπορείτε να ορίσετε αποστολή με email ή να δώσετε σύνδεσμο κοινοποίησης που ανοίγει χωρίς σύνδεση."],
    en: ["Statistics and reports", "Figures come from the networks' CSV files: Import CSV, check, save. The report downloads as Excel, PDF, PowerPoint and HTML. You can schedule it by e-mail or give out a share link that opens without sign-in."] },
  admin: { el: ["Διαχείριση", "Χρήστες και ρόλοι, λογαριασμοί δικτύων, πρότυπα αναρτήσεων, αποστολή αναφορών, έλεγχος πρόσβασης κάθε τρίμηνο, ημερολόγιο ελέγχου και ημέρες υγείας. Κάθε χρήστης βλέπει όσες καρτέλες του επιτρέπει ο ρόλος του."],
    en: ["Administration", "Users and roles, network accounts, post templates, reports by e-mail, the quarterly access review, the audit log and health days. Each user sees the tabs their role allows."] },
  help: { el: ["Εγχειρίδια", "Ο οδηγός χρήστη και το αρχείο ελέγχου αποδοχής, για κατέβασμα."], en: ["Manuals", "The user guide and the acceptance-test workbook, to download."] },
};

export function Help() {
  const { L, B, lang, err } = useApp();
  const [docs, setDocs] = useState<any[] | null>(null);
  useEffect(() => { api.get("/docs-list").then(setDocs).catch(err); }, []);
  return <div className="stack">
    <section className="card"><h2>{L("Εγχειρίδια", "Manuals")}</h2>
      <div className="list">
        {docs && docs.length === 0 && <Empty>{L("Δεν υπάρχουν αρχεία.", "No files.")}</Empty>}
        {(docs || []).map(d => <div key={d.name} className="item"><div className="body"><b>{B(d, "title")}</b><div className="small muted">{d.name}, {fsz(d.size)}</div></div>
          <a className="btn" href={`/api/docs-file/${d.name}`} download>{L("Κατεβάστε το αρχείο", "Download the file")}</a></div>)}
      </div></section>
    <section className="card"><h2>{L("Σύντομη βοήθεια ανά οθόνη", "Short help for each screen")}</h2>
      <dl style={{ margin: "10px 0 0" }}>{Object.entries(HELP).filter(([k]) => k !== "help").map(([k, h]) => <div key={k} style={{ marginBottom: 12 }}>
        <dt style={{ fontWeight: "bold" }}><a href={"#/" + k}>{h[lang][0]}</a></dt><dd style={{ margin: "2px 0 0" }}>{h[lang][1]}</dd></div>)}</dl></section>
  </div>;
}
