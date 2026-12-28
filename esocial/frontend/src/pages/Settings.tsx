import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDT, useApp } from "../ctx";
import { WordList } from "../ui";

type F = { key: string; group: string; type: string; source: string; value?: any; set?: boolean; unreadable?: boolean; choices?: string[]; min?: number; max?: number; updated_by?: string; updated_at?: string };

// [Greek, English, optional hint in Greek, hint in English]
const LABEL: Record<string, string[]> = {
  mail_mode: ["Τρόπος αποστολής", "How mail is sent"],
  graph_tenant: ["Tenant ID", "Tenant ID"],
  graph_client: ["Client ID της καταχώρισης εφαρμογής", "Client ID of the app registration"],
  graph_secret: ["Client secret", "Client secret", "Το δίνει το Τμήμα Πληροφορικής. Χρειάζεται και το δικαίωμα Mail.Send.", "Issued by the IT Department. The Mail.Send permission is needed too."],
  graph_send_from: ["Θυρίδα αποστολέα", "Sender mailbox"],
  gateway_key: ["Κλειδί API (Anthropic)", "API key (Anthropic)", "Χωρίς κλειδί ο βοηθός δίνει δοκιμαστικές απαντήσεις.", "Without a key the assistant gives canned test answers."],
  gateway_model: ["Μοντέλο", "Model"],
  ai_proxy: ["Proxy για τον βοηθό", "Proxy for the assistant", "Μόνο οι κλήσεις του βοηθού περνούν από εδώ.", "Only the assistant's calls go through it."],
  meta_token: ["Κλειδί πρόσβασης Meta (Facebook και Instagram)", "Meta access key (Facebook and Instagram)", "Το εκδίδει ο διαχειριστής του Meta Business για τον χρήστη συστήματος «eSocial». Δίνει μόνο ανάγνωση στατιστικών.", "Issued by the Meta Business administrator for the system user “eSocial”. It only reads statistics."],
  meta_api_version: ["Έκδοση του Graph API", "Graph API version", "Αφήστε το κενό για την προεπιλογή της Meta. Αλλιώς, π.χ. v25.0.", "Leave empty for Meta's default. Otherwise, for example v25.0."],
  net_proxy: ["Proxy για τα δίκτυα", "Proxy for the networks", "Αν μείνει κενό, χρησιμοποιείται ο proxy του βοηθού.", "Left empty, the assistant's proxy is used."],
  meta_ads: ["Δαπάνη διαφημίσεων απευθείας από τη Meta", "Ad spend straight from Meta", "Ενεργοποιήστε τη μόνο αφού το κλειδί της Meta πάρει και το δικαίωμα ανάγνωσης διαφημίσεων. Μέχρι τότε η δαπάνη φορτώνεται με αρχείο.", "Switch it on only after the Meta key also carries the permission to read ads. Until then spend is loaded by file."],
  meta_ad_account: ["Αριθμός διαφημιστικού λογαριασμού Meta", "Meta ad account number", "Μόνο τα ψηφία, όπως φαίνονται στο Ads Manager.", "Digits only, as shown in Ads Manager."],
  meta_collect: ["Συλλογή σχολίων και αναφορών από τη Meta", "Collect comments and mentions from Meta", "Ενεργοποιήστε τη μόνο αφού η δοκιμή σύνδεσης με τη Meta δείξει «ok» στις γραμμές inbox. Διαβάζει μόνο δημόσια σχόλια, ποτέ προσωπικά μηνύματα.", "Switch it on only after the Meta link test shows “ok” on the inbox lines. It reads public comments only, never private messages."],
  patient_rights_email: ["Email του Γραφείου Δικαιωμάτων Ασθενών", "Patient Rights Office e-mail", "Εδώ στέλνονται οι παραπομπές. Αν μείνει κενό, η παραπομπή μόνο καταγράφεται.", "Referrals are sent here. Left empty, a referral is only recorded."],
  tone_auto: ["Ο βοηθός εκτιμά τον τόνο κάθε νέου σχολίου και αναφοράς", "The assistant rates the tone of each new comment and mention", "Στέλνεται μόνο το κείμενο, ποτέ το όνομα όποιου το έγραψε. Χρειάζεται το κλειδί του βοηθού. Αν το κλείσετε, τον τόνο τον ορίζουν οι χρήστες.", "Only the text is sent, never the name of whoever wrote it. It needs the assistant's key. If you switch it off, users set the tone."],
  inbox_keep_months: ["Μήνες διατήρησης", "Months kept", "Όσα έχουν απαντηθεί ή κλείσει διαγράφονται μετά από αυτό το διάστημα. Τα ανοιχτά μένουν.", "Answered and closed items are deleted after this time. Open ones stay."],
  listen_keywords: ["Λέξεις παρακολούθησης", "Listening keywords", "Χωρισμένες με κόμμα. Κεφαλαία, πεζά και τόνοι δεν μετρούν. Για κάθε λέξη γίνεται και αναζήτηση στις ειδήσεις (Google News), έως 80 λέξεις. Τα ονόματα αναζητούνται ακριβώς όπως τα γράφετε, π.χ. «Μακάρειο Νοσοκομείο» και «Μακαρείου Νοσοκομείου». Για θέμα γράψτε το μαζί με το όνομα του Οργανισμού, π.χ. «Παράπονα ΟΚΥπΥ»: βρίσκει άρθρα που αναφέρουν τον ΟΚΥπΥ και μιλούν για παράπονα.", "Separated by commas. Case and accents do not matter. Each word is also searched for in the news (Google News), up to 80 words. Names are searched exactly as written. For a subject, write it with the Organisation's name, e.g. “Παράπονα ΟΚΥπΥ”: it finds articles that name ΟΚΥπΥ and are about complaints."],
  listen_feeds: ["Ροές ειδήσεων (RSS)", "News feeds (RSS)", "Επιπλέον ροές, αν θέλετε· οι λέξεις παρακολούθησης αναζητούνται ήδη μόνες τους. Διευθύνσεις που ξεκινούν με https://, χωρισμένες με κενό. Ο διακομιστής πρέπει να μπορεί να τις ανοίξει.", "Extra feeds, if you want any; the listening keywords are already searched for on their own. Addresses that start with https://, separated by a space. The server must be able to reach them."],
  listen_cyprus_only: ["Μόνο ειδήσεις που αφορούν την Κύπρο", "Only news about Cyprus", "Ένα άρθρο κρατιέται όταν το δημοσίευσε κυπριακό μέσο, ή όταν ο τίτλος του αναφέρει τον Οργανισμό ή τόπο της Κύπρου. Τα υπόλοιπα, π.χ. ειδήσεις από την Ελλάδα, δεν κρατιούνται.", "An article is kept when a Cypriot outlet published it, or when its headline names the Organisation or a place in Cyprus. The rest, e.g. news from Greece, is not kept."],
  listen_outlets: ["Κυπριακά μέσα ενημέρωσης", "Cypriot news outlets", "Οι διευθύνσεις των μέσων, π.χ. philenews.com. Όσες λήγουν σε .cy αναγνωρίζονται μόνες τους. Προσθέστε ένα μέσο αν λείπουν άρθρα του από την Παρακολούθηση.", "The outlets' addresses, e.g. philenews.com. Those ending in .cy are recognised by themselves. Add an outlet if its articles are missing from Listening."],
  listen_topics: ["Θέματα για φίλτρο", "Subjects to filter by", "Χωρισμένα με κόμμα. Δεν φέρνουν νέες αναφορές· ξεχωρίζουν όσες ήρθαν.", "Separated by commas. They bring in nothing new; they sort what has come in."],
  spokesperson_name: ["Όνομα Εκπροσώπου Τύπου", "Spokesperson's name", "Το όνομα προστίθεται στις λέξεις παρακολούθησης και σε αναζήτηση στις ειδήσεις Google. Γράψτε το όπως το γράφουν τα μέσα.", "The name is added to the listening keywords and to a Google News search. Write it the way the media write it."],
  spokesperson_email: ["Email Εκπροσώπου Τύπου", "Spokesperson's e-mail", "Εδώ στέλνονται η ημερήσια ενημέρωση και οι ειδοποιήσεις.", "The daily brief and the alerts are sent here."],
  brief_daily: ["Ημερήσια ενημέρωση για τα μέσα", "Daily media brief", "Ένα email την ημέρα με τις αναφορές και τις ειδήσεις των τελευταίων 24 ωρών.", "One e-mail a day with the mentions and news of the last 24 hours."],
  brief_hour: ["Ώρα αποστολής (0–23)", "Hour to send it (0–23)", "Ώρα Κύπρου. Φεύγει με την πρώτη συλλογή μετά την ώρα αυτή.", "Cyprus time. It goes out with the first collection after this hour."],
  alert_negative: ["Ειδοποίηση για αρνητικές αναφορές", "Alert on negative mentions", "Email στον Εκπρόσωπο Τύπου μόλις ο βοηθός κρίνει μια αναφορά ή είδηση αρνητική. Χρειάζεται κλειδί του βοηθού.", "An e-mail to the spokesperson as soon as the assistant rates a mention or news item negative. It needs the assistant's key."],
  board_note: ["Εβδομαδιαίο σημείωμα ΔΣ: αυτόματο προσχέδιο", "Weekly Board note: automatic draft", "Κάθε Πέμπτη το eSocial ετοιμάζει το προσχέδιο από την Παρακολούθηση αναφορών και το στέλνει με email στον Εκπρόσωπο Τύπου, με το έγγραφο Word συνημμένο. Δεν στέλνεται ποτέ στο Διοικητικό Συμβούλιο από το eSocial.", "Every Thursday eSocial prepares the draft from Listening and e-mails it to the spokesperson with the Word document attached. eSocial never sends it to the Board."],
  board_note_hour: ["Ώρα ετοιμασίας του σημειώματος (0–23)", "Hour to prepare the note (0–23)", "Ώρα Κύπρου. Το Γραφείο Τύπου το στέλνει έως τις 12:00.", "Cyprus time. The Press Office sends it by 12:00."],
  weekly_summary: ["Εβδομαδιαία σύνοψη για τη Διοίκηση", "Weekly summary for management", "Κάθε Δευτέρα, μετά την ώρα της ημερήσιας ενημέρωσης: η εβδομάδα σε σύγκριση με την προηγούμενη.", "Every Monday, after the daily brief's hour: the week against the one before."],
  keydate_remind: ["Υπενθύμιση για ημέρες του ημερολογίου", "Reminder for calendar dates", "Όταν πλησιάζει ημέρα του ημερολογίου (π.χ. Παγκόσμια Ημέρα) χωρίς ανάρτηση: γραμμή στην Επισκόπηση και email σε συντάκτες και υπευθύνους έγκρισης.", "When a calendar date (for example a World Day) is near and has no post: a line on the Overview and an e-mail to editors and approvers."],
  keydate_days: ["Πόσες ημέρες πριν", "How many days before", "Αριθμοί χωρισμένοι με κόμμα, π.χ. 7,2. Το email φεύγει μία φορά για κάθε αριθμό.", "Numbers separated by commas, for example 7,2. The e-mail goes out once for each number."],
  weekly_summary_to: ["Παραλήπτες της εβδομαδιαίας σύνοψης", "Weekly summary recipients", "Διευθύνσεις email χωρισμένες με κόμμα.", "E-mail addresses separated by commas."],
  earchive_url: ["Διεύθυνση καταχώρισης", "Ingest address", "Αν μείνει κενή, δεν στέλνεται τίποτα στο eArchive.", "Left empty, nothing is sent to eArchive."],
  earchive_token: ["Κλειδί του eSocial στο eArchive", "eSocial's key in eArchive"],
  earchive_category: ["Κατηγορία", "Category", "Όπως ακριβώς τη γράφει το eArchive.", "Exactly as eArchive spells it."],
  earchive_site: ["Κωδικός μονάδας", "Site code"],
  earchive_sender: ["Αποστολέας", "Sender"],
  password_min: ["Ελάχιστο μήκος κωδικού", "Shortest password", "Ισχύει για νέους κωδικούς. Όσοι υπάρχουν μένουν ως έχουν μέχρι να αλλάξουν.", "Applies to new passwords. Existing ones stay until changed."],
  login_max_fails: ["Λάθος προσπάθειες πριν από το κλείδωμα", "Wrong attempts before the lock"],
  login_lock_minutes: ["Λεπτά κλειδώματος", "Minutes locked"],
  ad_enabled: ["Σύνδεση με τον κωδικό των Windows (Active Directory)", "Sign-in with the Windows password (Active Directory)", "Όποιος έχει κωδικό στο eSocial συνεχίζει να μπαίνει με αυτόν.", "Anyone with an eSocial password keeps signing in with it."],
  ad_server: ["Domain controller", "Domain controller"],
  ad_port: ["Θύρα", "Port"],
  ad_use_ssl: ["LDAPS (αλλιώς StartTLS στη θύρα 389)", "LDAPS (otherwise StartTLS on port 389)"],
  ad_ca_file: ["Αρχείο πιστοποιητικού CA στον διακομιστή", "CA certificate file on the server"],
  ad_domain: ["Domain", "Domain"],
};
const GROUP: Record<string, string[]> = {
  mail: ["Αποστολή email", "E-mail"], assistant: ["Βοηθός σύνταξης", "Writing assistant"], networks: ["Στατιστικά από τα δίκτυα", "Statistics from the networks"],
  inbox: ["Εισερχόμενα και παρακολούθηση αναφορών", "Inbox and listening"],
  calendar: ["Υπενθυμίσεις ημερολογίου", "Calendar reminders"],
  archive: ["Καταχώριση στο eArchive", "Filing in eArchive"], signin: ["Σύνδεση χρηστών", "Sign-in"],
};
const CHOICE: Record<string, string[]> = { graph: ["Microsoft Graph", "Microsoft Graph"], outbox: ["Μόνο καταγραφή, χωρίς αποστολή", "Record only, send nothing"] };

export function Settings() {
  const { L, err, toast, reloadMeta } = useApp();
  const [data, setData] = useState<{ groups: string[]; fields: F[]; refresh_seconds: number } | null>(null);
  const [edit, setEdit] = useState<Record<string, any>>({});
  const [show, setShow] = useState<Record<string, boolean>>({});
  const [test, setTest] = useState<Record<string, any>>({});
  const load = () => api.get("/admin/settings").then(d => { setData(d); setEdit({}); }).catch(err);
  useEffect(() => { load(); }, []);
  if (!data) return <p role="status">…</p>;
  const dirty = Object.keys(edit).length > 0;
  const save = async () => {
    try { const r = await api.put("/admin/settings", { values: edit }); setData({ ...data, fields: r.fields }); setEdit({}); reloadMeta();
      toast(r.changed.length ? L("Αποθηκεύτηκε. Ισχύει παντού σε μισό λεπτό το πολύ.", "Saved. In force everywhere within half a minute.") : L("Δεν άλλαξε τίποτα.", "Nothing changed.")); } catch (e) { err(e); }
  };
  const reset = async (key: string) => { try { const r = await api.put("/admin/settings", { reset: [key] }); setData({ ...data, fields: r.fields }); setEdit(({ [key]: _, ...rest }) => rest); reloadMeta(); } catch (e) { err(e); } };
  const run = async (what: string) => {
    setTest({ ...test, [what]: "…" });
    try { setTest({ ...test, [what]: await api.post(`/admin/settings/test/${what}`) }); } catch (e) { setTest({ ...test, [what]: null }); err(e); }
  };
  const val = (f: F) => f.key in edit ? edit[f.key] : f.value;
  const put = (key: string, v: any) => setEdit({ ...edit, [key]: v });
  const testMsg = (what: string) => {
    const t = test[what]; if (!t) return null; if (t === "…") return <span className="muted small" role="status">…</span>;
    if (what === "networks") return t.ok ? <div className="box ok" role="status">
      <b>{L("Η Meta απάντησε.", "Meta answered.")}</b> {L("Αντιγράψτε το κείμενο που ακολουθεί και στείλτε το σε όποιον στήνει τη σύνδεση. Δεν περιέχει το κλειδί.", "Copy the text below and send it to whoever is setting up the link. It does not contain the key.")}
      <textarea readOnly className="w" rows={14} style={{ marginTop: 8, fontFamily: "monospace", fontSize: 13 }} value={JSON.stringify({ api: t.api, pages: t.pages }, null, 1)} onFocus={e => e.currentTarget.select()} /></div>
      : <div className="box err" role="alert">{t.error === "no_key" ? L("Δεν έχει οριστεί κλειδί πρόσβασης Meta.", "No Meta access key is set.") : t.error === "no_pages" ? L("Το κλειδί ισχύει, αλλά δεν βλέπει καμία σελίδα. Ελέγξτε ότι ο χρήστης συστήματος έχει πρόσβαση στη σελίδα.", "The key is valid but sees no page. Check that the system user has access to the page.") : L(`Δεν πέτυχε: ${t.error}`, `It failed: ${t.error}`)}</div>;
    if (t.ok) return <div className="box ok" role="status">{what === "mail" ? L(`Στάλθηκε δοκιμαστικό μήνυμα στο ${t.to}. Ελέγξτε τα εισερχόμενά σας.`, `A test message went to ${t.to}. Check your inbox.`) : L(`Ο βοηθός απάντησε: ${t.text}`, `The assistant answered: ${t.text}`)}</div>;
    return <div className="box err" role="alert">{t.error === "outbox" ? L("Ο τρόπος αποστολής είναι «Μόνο καταγραφή». Επιλέξτε Microsoft Graph και αποθηκεύστε.", "Mail is set to “Record only”. Choose Microsoft Graph and save.")
      : t.error === "no_key" ? L("Δεν έχει οριστεί κλειδί API.", "No API key is set.") : L(`Δεν πέτυχε: ${t.error}`, `It failed: ${t.error}`)}</div>;
  };
  return <>
    <div className="box info" style={{ marginBottom: 12 }}>{L("Ό,τι αποθηκεύετε εδώ υπερισχύει του αρχείου ρυθμίσεων του διακομιστή. Κλειδιά και κωδικοί αποθηκεύονται κρυπτογραφημένα και δεν εμφανίζονται ξανά: η οθόνη δείχνει μόνο αν έχουν οριστεί. Κάθε αλλαγή γράφεται στο ημερολόγιο ελέγχου, χωρίς τις τιμές των κλειδιών.",
      "What you save here wins over the server's settings file. Keys and secrets are stored encrypted and are never shown again: the screen only says whether one is set. Every change goes to the audit log, without the keys' values.")}</div>
    {data.groups.map(g => <fieldset key={g} className="setg">
      <legend>{L(GROUP[g][0], GROUP[g][1])}</legend>
      {data.fields.filter(f => f.group === g).map(f => { const lb = LABEL[f.key]; const id = "set-" + f.key; const wl = f.key === "listen_keywords" || f.key === "listen_topics" || f.key === "listen_outlets"; return <div key={f.key} className={"setf" + (wl ? " wide" : "")}>
        {f.type === "bool" ? <label className="check"><input id={id} type="checkbox" checked={!!val(f)} onChange={e => put(f.key, e.target.checked)} /><span>{L(lb[0], lb[1])}</span></label>
          : <><label htmlFor={id}>{L(lb[0], lb[1])}</label>
            {f.type === "choice" ? <select id={id} value={val(f)} onChange={e => put(f.key, e.target.value)}>{f.choices!.map(c => <option key={c} value={c}>{L(CHOICE[c][0], CHOICE[c][1])}</option>)}</select>
              : f.type === "secret" ? <span className="pw" style={{ marginTop: 0 }}><input id={id} className="w" type={show[f.key] ? "text" : "password"} autoComplete="new-password" value={edit[f.key] || ""} onChange={e => put(f.key, e.target.value)}
                placeholder={f.set ? L("Έχει οριστεί. Αφήστε το κενό για να μείνει ως έχει.", "Set. Leave empty to keep it.") : L("Δεν έχει οριστεί", "Not set")} />
                <button type="button" aria-pressed={!!show[f.key]} onClick={() => setShow({ ...show, [f.key]: !show[f.key] })} aria-label={show[f.key] ? L("Απόκρυψη", "Hide") : L("Εμφάνιση όσων γράφετε", "Show what you type")}>
                  <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />{show[f.key] && <path d="M4 4l16 16" />}</svg></button></span>
                : wl ? <WordList label="" words={String(val(f) ?? "").split(",").map(s => s.trim()).filter(Boolean)} onChange={w => put(f.key, w.join(", "))} max={f.key === "listen_topics" ? 40 : f.key === "listen_outlets" ? 150 : 80} />
                : <input id={id} className="w" type={f.type === "int" ? "number" : "text"} min={f.min} max={f.max} value={val(f) ?? ""} onChange={e => put(f.key, e.target.value)} autoCapitalize="off" spellCheck={false} />}</>}
        <div className="small muted seth">
          {f.unreadable && <span className="pill review">{L("Πρέπει να γραφτεί ξανά", "Must be typed again")}</span>}{" "}
          {f.type === "secret" && <span className={"pill " + (f.set ? "approved" : "draft")}>{f.set ? L("Έχει οριστεί", "Set") : L("Δεν έχει οριστεί", "Not set")}</span>}{" "}
          {f.source === "screen" ? <>{L("Αποθηκεύτηκε από την οθόνη", "Saved on this screen")}{f.updated_by ? ` · ${f.updated_by}, ${fmtDT(f.updated_at!)}` : ""} · <button type="button" className="link" onClick={() => reset(f.key)}>{L("Επαναφορά στο αρχείο ρυθμίσεων", "Back to the settings file")}</button></>
            : f.source === "file" ? L("Από το αρχείο ρυθμίσεων του διακομιστή", "From the server's settings file") : ""}
          {lb[2] && <div>{L(lb[2], lb[3])}</div>}
        </div></div>; })}
      {(g === "mail" || g === "assistant" || g === "networks") && <div className="row" style={{ marginTop: 8 }}>
        <button type="button" className="btn" disabled={dirty} onClick={() => run(g)}>{g === "mail" ? L("Αποστολή δοκιμαστικού μηνύματος σε εμένα", "Send me a test message") : g === "networks" ? L("Δοκιμή σύνδεσης με τη Meta", "Test the link with Meta") : L("Δοκιμή του βοηθού", "Test the assistant")}</button>
        {dirty && <span className="small muted">{L("Αποθηκεύστε πρώτα τις αλλαγές.", "Save your changes first.")}</span>}</div>}
      {(g === "mail" || g === "assistant" || g === "networks") && <div style={{ marginTop: 8 }}>{testMsg(g)}</div>}
    </fieldset>)}
    <div className="row savebar"><span className="sp" /><button className="btn" disabled={!dirty} onClick={() => setEdit({})}>{L("Ακύρωση αλλαγών", "Discard changes")}</button>
      <button className="btn p" disabled={!dirty} onClick={save}>{L("Αποθήκευση", "Save")}</button></div>
  </>;
}
