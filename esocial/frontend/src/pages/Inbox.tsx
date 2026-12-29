import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, fmtDT, useApp } from "../ctx";
import { Empty, Field, Modal, More, WordList, ask } from "../ui";

const ST: Record<string, [string, string, string]> = {
  new: ["Νέο", "New", "review"], progress: ["Σε εξέλιξη", "In progress", "scheduled"], answered: ["Απαντήθηκε", "Answered", "approved"],
  referred: ["Παραπέμφθηκε", "Referred", "changes"], closed: ["Έκλεισε", "Closed", "draft"],
};
const CAT: Record<string, [string, string]> = {
  "": ["Χωρίς κατηγορία", "No category"], question: ["Ερώτηση", "Question"], complaint: ["Παράπονο", "Complaint"], clinical: ["Ιατρική ερώτηση", "Clinical question"],
  praise: ["Ευχαριστίες", "Thanks"], spam: ["Ανεπιθύμητο", "Spam"], other: ["Άλλο", "Other"],
};
const TONE: Record<string, [string, string, string]> = { pos: ["Θετικός", "Positive", "#3F6B0F"], neu: ["Ουδέτερος", "Neutral", "#9AA7B4"], neg: ["Αρνητικός", "Negative", "#B3261E"], "": ["Χωρίς εκτίμηση", "Not rated", "#E3E8ED"] };
const AIR: Record<string, [string, string]> = { tv: ["Τηλεόραση", "Television"], radio: ["Ραδιόφωνο", "Radio"] };
const KIND: Record<string, [string, string]> = { comment: ["Σχόλιο", "Comment"], mention: ["Αναφορά σε δίκτυο", "Mention on a network"], news: ["Είδηση", "News item"] };
// Ready replies. The agent copies one to the network and adapts it; nothing is sent from eSocial.
const READY: Record<string, [string, string]> = {
  clinical: ["Σας ευχαριστούμε για το μήνυμά σας. Δεν μπορούμε να δώσουμε ιατρικές οδηγίες μέσα από τα κοινωνικά δίκτυα. Απευθυνθείτε στον προσωπικό σας ιατρό και, σε επείγουσα ανάγκη, στο Τμήμα Ατυχημάτων και Επειγόντων Περιστατικών ή στο 112.",
    "Thank you for your message. We cannot give medical advice on social media. Please speak to your personal doctor and, in an emergency, go to the Accident and Emergency Department or call 112."],
  complaint: ["Λυπούμαστε για την εμπειρία σας. Για να εξεταστεί το θέμα χωρίς να δημοσιευτούν προσωπικά σας στοιχεία, επικοινωνήστε με το Γραφείο Δικαιωμάτων Ασθενών του νοσοκομείου.",
    "We are sorry about your experience. So that the matter can be looked into without your personal details being made public, please contact the hospital's Patient Rights Office."],
};

export const CHAN: Record<string, [string, string]> = { tv: ["Τηλεόραση", "Television"], radio: ["Ραδιόφωνο", "Radio"], press: ["Έντυπος Τύπος", "Print press"], online: ["Ειδησεογραφική ιστοσελίδα", "News website"],
  social: ["Κοινωνικά δίκτυα", "Social media"], release: ["Δελτίο Τύπου", "Press release"], other: ["Άλλο", "Other"] };
/** The tone of one record, as a label. A star marks the assistant's estimate. */
export function TonePill({ r }: { r: any }) {
  const { L } = useApp();
  const t = TONE[r.tone || ""];
  if (!r.tone) return <span className="small muted">{L(t[0], t[1])}</span>;
  return <span className={"pill " + ({ pos: "approved", neg: "changes", neu: "draft" } as any)[r.tone]} title={r.tone_by === "ai" ? L("Εκτίμηση του βοηθού", "Rated by the assistant") : L("Ορίστηκε από χρήστη", "Set by a user")}>{L(t[0], t[1])}{r.tone_by === "ai" && <span aria-hidden="true"> *</span>}</span>;
}
/** Tone on a form: left at "not rated", the assistant rates the record within a minute of saving, when it is connected. */
export function ToneField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { L } = useApp();
  return <Field label={L("Τόνος", "Tone")} opt={L("κενό: τον εκτιμά ο βοηθός", "blank: the assistant rates it")}><select value={value || ""} onChange={e => onChange(e.target.value)}>{["", "pos", "neu", "neg"].map(k => <option key={k} value={k}>{L(TONE[k][0], TONE[k][1])}</option>)}</select></Field>;
}
/** The tone filter above a list. */
export function ToneFilter({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { L } = useApp();
  return <label className="small">{L("Τόνος", "Tone")} <select value={value} onChange={e => onChange(e.target.value)}><option value="">{L("Όλοι", "All")}</option>{["pos", "neu", "neg"].map(k => <option key={k} value={k}>{L(TONE[k][0], TONE[k][1])}</option>)}<option value="none">{L(TONE[""][0], TONE[""][1])}</option></select></label>;
}
export const TONE_NOTE: [string, string] = ["Κάντε κλικ σε μια γραμμή για να δείτε το περιεχόμενο. Ο τόνος με αστερίσκο (*) είναι εκτίμηση του βοηθού· τον αλλάζετε από την «Αλλαγή».", "Click a row to see the content. A tone with a star (*) is the assistant's estimate; change it from “Edit”."];

export const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

/** What the Organisation said, where and when. Kept so the next answer on the same subject agrees with the last one. */
export function StatementForm({ st, onDone, onClose }: { st: any; onDone: () => void; onClose: () => void }) {
  const { L, err, toast } = useApp();
  const [f, setF] = useState<any>(st);
  const [doc, setDoc] = useState<File | null>(null);   // kept with the record when the form is saved
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const WHY: Record<string, [string, string]> = {
    NOT_DOC: ["Δεκτά είναι αρχεία Word (.docx) και PDF.", "Word (.docx) and PDF files are accepted."],
    OLD_DOC: ["Το παλιό αρχείο Word (.doc) δεν διαβάζεται. Αποθηκεύστε το ως .docx ή PDF.", "The old Word format (.doc) cannot be read. Save it as .docx or PDF."],
    NO_TEXT: ["Το αρχείο δεν έχει κείμενο που διαβάζεται (π.χ. σαρωμένο PDF). Επισυνάπτεται στην καταγραφή, αλλά τα πεδία τα γράφετε εσείς.", "The file has no readable text (for example a scanned PDF). It is attached to the record, but you type the fields."],
    LOCKED: ["Το PDF είναι κλειδωμένο με κωδικό.", "The PDF is locked with a password."],
    NO_PDF_READER: ["Η ανάγνωση PDF δεν έχει εγκατασταθεί στον διακομιστή. Το αρχείο επισυνάπτεται, τα πεδία τα γράφετε εσείς.", "PDF reading is not installed on the server. The file is attached; you type the fields."] };
  const read = async (file?: File | null) => { if (!file) return;
    if ((f.text || "").trim() && !await ask(L("Να αντικατασταθούν το θέμα και το κείμενο με όσα γράφει το έγγραφο;", "Replace the subject and the text with what the document says?"))) { setDoc(file); return; }
    const fd = new FormData(); fd.append("file", file); setBusy(true);
    api.post("/statements/read", fd).then((r: any) => { setDoc(file); setF((x: any) => ({ ...x, topic: r.topic || x.topic, text: r.text || x.text, said_on: r.said_on || x.said_on, channel: r.channel || x.channel }));
      toast(r.cut ? L("Το έγγραφο ήταν μακρύ· στο κείμενο μπήκαν οι πρώτοι 6.000 χαρακτήρες. Ολόκληρο το αρχείο μένει στην καταγραφή.", "The document was long; the first 6,000 characters went into the text. The whole file stays with the record.") : L("Τα πεδία συμπληρώθηκαν από το έγγραφο. Ελέγξτε τα πριν αποθηκεύσετε.", "The fields were filled in from the document. Check them before saving.")); })
      .catch((e: any) => { const w = WHY[e?.message]; if (["NO_TEXT", "NO_PDF_READER"].includes(e?.message)) setDoc(file); w ? toast(L(w[0], w[1])) : err(e); }).finally(() => setBusy(false)); };
  const save = (e: any) => {
    e.preventDefault();
    const body = { said_on: f.said_on, channel: f.channel, outlet: f.outlet || "", topic: f.topic, text: f.text, url: f.url || "", speaker: f.speaker || "", inbox_item_id: f.inbox_item_id || null, tone: f.tone || "" };
    (f.id ? api.put(`/statements/${f.id}`, body) : api.post("/statements", body)).then(async (s: any) => {
      if (doc) { const fd = new FormData(); fd.append("file", doc); await api.put(`/statements/${s.id}/file`, fd).catch(err); }
      toast(L("Η δήλωση καταγράφηκε.", "The statement is recorded.")); onDone(); }).catch(err);
  };
  return <Modal wide title={f.id ? L("Αλλαγή δήλωσης", "Edit statement") : L("Καταγραφή δήλωσης", "Record a statement")} onClose={onClose}><form className="stack" onSubmit={save}>
    <label className="maildrop" data-over={over || undefined} onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); setOver(false); read(e.dataTransfer.files?.[0]); }}>
      <b>{busy ? "…" : L("Ανέβασμα της δήλωσης σε Word ή PDF", "Upload the statement as Word or PDF")}</b>
      <span className="small muted">{L("Σύρετε εδώ το αρχείο ή πατήστε για να το επιλέξετε. Το θέμα, το κείμενο και η ημερομηνία συμπληρώνονται από το έγγραφο, και το αρχείο μένει στην καταγραφή.", "Drag the file here or click to choose it. Subject, text and date are filled in from the document, and the file stays with the record.")}</span>
      {(doc || f.file_name) && <span className="small"><b>{L("Έγγραφο: ", "Document: ")}{doc ? doc.name : f.file_name}</b>{doc && f.file_name ? L(" (θα αντικαταστήσει το " + f.file_name + ")", " (will replace " + f.file_name + ")") : ""}</span>}
      <input type="file" accept=".docx,.pdf" style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} disabled={busy} onChange={e => { read(e.target.files?.[0]); e.target.value = ""; }} /></label>
    <div className="row">
      <Field label={L("Ημερομηνία", "Date")}><input type="date" value={f.said_on} max={today()} onChange={set("said_on")} required /></Field>
      <Field label={L("Μέσο", "Channel")}><select value={f.channel} onChange={set("channel")}>{Object.keys(CHAN).map(k => <option key={k} value={k}>{L(...CHAN[k])}</option>)}</select></Field>
      <Field label={L("Σταθμός, εφημερίδα ή εκπομπή", "Station, paper or programme")} opt={L("προαιρετικό", "optional")}><input type="text" value={f.outlet || ""} onChange={set("outlet")} maxLength={200} /></Field>
    </div>
    <div className="row">
      <Field label={L("Θέμα", "Subject")}><input type="text" value={f.topic} onChange={set("topic")} required minLength={2} maxLength={200} /></Field>
      <Field label={L("Ποιος μίλησε", "Who spoke")} opt={L("κενό: ο Εκπρόσωπος Τύπου", "blank: the spokesperson")}><input type="text" value={f.speaker || ""} onChange={set("speaker")} maxLength={200} /></Field>
      <ToneField value={f.tone} onChange={v => setF({ ...f, tone: v })} />
    </div>
    <Field label={L("Τι ειπώθηκε", "What was said")} opt={L("η θέση του Οργανισμού, όπως δόθηκε", "the Organisation's position, as given")}><textarea lang="el" value={f.text} onChange={set("text")} required minLength={5} maxLength={6000} style={{ minHeight: 120 }} /></Field>
    <Field label={L("Σύνδεσμος", "Link")} opt={L("προαιρετικό", "optional")}><input className="w" type="url" value={f.url || ""} onChange={set("url")} placeholder="https://" maxLength={500} /></Field>
    <p className="small muted" style={{ margin: 0 }}>{L("Μην γράφετε στοιχεία ασθενών. Η καταγραφή φαίνεται σε όσους βλέπουν τα στατιστικά.", "Do not write patient details. The record is visible to everyone who sees the statistics.")}</p>
    <div className="row"><span className="sp" /><button type="button" className="btn" onClick={onClose}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
  </form></Modal>;
}

export function Statements() {
  const { L, err, toast } = useApp();
  const [d, setD] = useState<any>(null);
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<any>(null);
  const [tone, setTone] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const load = () => api.get(`/statements?tone=${tone}&q=${encodeURIComponent(q)}`).then(setD).catch(err);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [q, tone]);
  if (!d) return <p role="status">…</p>;
  const del = async (s: any) => { if (await ask(L(`Διαγραφή της δήλωσης για «${s.topic}»;`, `Delete the statement on “${s.topic}”?`))) api.del(`/statements/${s.id}`).then(load).catch(err); };
  return <div className="stack">
    <div className="card stack">
      <div className="row"><input className="w" style={{ maxWidth: 280 }} value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση σε θέμα, κείμενο, μέσο", "Search subject, text, outlet")} aria-label={L("Αναζήτηση στις δηλώσεις", "Search the statements")} />
        <ToneFilter value={tone} onChange={setTone} />
        <span className="sp" />{d.can_edit && <button className="btn p" onClick={() => setEdit({ said_on: today(), channel: "press", topic: "", text: "" })}>+ {L("Καταγραφή δήλωσης", "Record a statement")}</button>}</div>
    </div>
    {d.items.length === 0 && <div className="card"><Empty>{q || tone ? L("Καμία δήλωση με αυτή την αναζήτηση.", "No statement matches this search.") : L("Δεν έχει καταγραφεί ακόμη δήλωση.", "No statement has been recorded yet.")}</Empty></div>}
    {d.items.length > 0 && <div className="card stack"><table className="t resp rows">
      <thead><tr><th>{L("Ποιος μίλησε", "Who spoke")}</th><th>{L("Ημερομηνία", "Date")}</th><th>{L("Θέμα", "Subject")}</th><th>{L("Τόνος", "Tone")}</th></tr></thead>
      <tbody>{d.items.map((s: any) => { const on = open === s.id || !!q; return [
        <tr key={s.id} className="pick" data-open={on || undefined} onClick={() => setOpen(open === s.id ? null : s.id)}>
          <td data-l={L("Ποιος μίλησε", "Who spoke")}><span>{s.speaker || "–"}<br /><span className="small muted">{[L(...(CHAN[s.channel] || CHAN.other)), s.outlet].filter(Boolean).join(" · ")}</span></span></td>
          <td data-l={L("Ημερομηνία", "Date")} style={{ whiteSpace: "nowrap" }}>{fmtDay(s.said_on)}</td>
          <td data-l={L("Θέμα", "Subject")}><span><button type="button" className="rowbtn" aria-expanded={on} onClick={e => { e.stopPropagation(); setOpen(open === s.id ? null : s.id); }}>{s.topic}</button>{s.file_name && <span className="small muted"> · {L("με έγγραφο", "with document")}</span>}</span></td>
          <td data-l={L("Τόνος", "Tone")}><TonePill r={s} /></td></tr>,
        on && <tr key={s.id + "d"} className="detail"><td colSpan={4}><div className="stack">
          <div lang="el" style={{ whiteSpace: "pre-wrap" }}>{s.text}</div>
          <div className="row">{s.file_name && <a className="btn sm" href={`/api/statements/${s.id}/file`} download>{L("Έγγραφο: ", "Document: ")}{s.file_name}</a>}{s.url && <a className="btn sm" href={s.url} target="_blank" rel="noopener noreferrer">{L("Άνοιγμα συνδέσμου", "Open the link")}</a>}
            {s.inbox_item_id && <a className="btn sm" href={`#/listen/${s.inbox_item_id}`}>{L("Η είδηση που την προκάλεσε", "The item it answers")}</a>}
            <span className="sp" />{d.can_edit && <button className="btn sm" onClick={() => setEdit({ ...s })}>{L("Αλλαγή", "Edit")}</button>}
            <More label={L("Περισσότερες ενέργειες", "More actions")} items={[[L("Αντιγραφή κειμένου", "Copy the text"), () => navigator.clipboard?.writeText(s.text).then(() => toast(L("Αντιγράφηκε.", "Copied.")), () => toast(L("Η αντιγραφή δεν έγινε.", "Copy failed.")))], d.can_edit && [L("Διαγραφή", "Delete"), () => del(s), true]]} /></div>
        </div></td></tr>]; })}</tbody></table>
      <p className="small muted" style={{ margin: 0 }}>{L(...TONE_NOTE)}</p></div>}
    {edit && <StatementForm st={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); load(); }} />}
  </div>;
}

function Copy({ text }: { text: string }) {
  const { L, toast } = useApp();
  return <button type="button" className="btn sm" onClick={() => navigator.clipboard?.writeText(text).then(() => toast(L("Αντιγράφηκε. Επικολλήστε το στο δίκτυο.", "Copied. Paste it on the network.")), () => toast(L("Η αντιγραφή δεν έγινε. Επιλέξτε το κείμενο με το χέρι.", "Copy failed. Select the text by hand.")))}>{L("Αντιγραφή", "Copy")}</button>;
}

function Item({ it, agents, onChange, open }: { it: any; agents: any[]; onChange: (x: any) => void; open: boolean }) {
  const { L, B, meta, err, toast } = useApp();
  const [note, setNote] = useState("");
  const [refer, setRefer] = useState<string | null>(null);
  const [sug, setSug] = useState<any>(null);
  const [st, setSt] = useState<any>(null);
  const acc = meta.accounts.find((a: any) => a.id === it.account_id);
  const put = (body: any) => api.put(`/inbox/${it.id}`, body).then(onChange).catch(err);
  const done = it.status === "answered" || it.status === "closed";
  const ready = READY[it.category];
  return <article className="card stack" id={"item-" + it.id} style={open ? { outline: "3px solid var(--blue)" } : undefined}>
    <div className="row">
      {it.network && <span className="net" title={meta.nets[it.network].n}>{meta.nets[it.network].s}<span className="sr"> {meta.nets[it.network].n}</span></span>}
      <b>{L(...(AIR[it.source] || KIND[it.kind]))}</b><span className={"pill " + ST[it.status][2]}>{L(ST[it.status][0], ST[it.status][1])}</span>
      {it.category && <span className="pill draft">{L(...CAT[it.category])}</span>}
      {it.tone && <span className="pill" style={{ borderColor: TONE[it.tone][2], color: it.tone === "neu" ? "var(--text)" : TONE[it.tone][2], background: "var(--white)" }} title={it.tone_by === "ai" ? L("Εκτίμηση του βοηθού", "Rated by the assistant") : L("Ορίστηκε από χρήστη", "Set by a user")}>{L("Τόνος", "Tone")}: {L(TONE[it.tone][0], TONE[it.tone][1])}{it.tone_by === "ai" && <span aria-hidden="true"> *</span>}</span>}
      <span className="sp" /><span className="muted small">{it.author}{it.author && ", "}{fmtDT(it.received_at)}{acc && <> · {B(acc)}</>}</span></div>
    <div className="prev"><div className="txt" style={{ margin: 0 }}>{it.text}</div></div>
    <div className="row">
      {it.url && <a className="btn sm" href={it.url} target="_blank" rel="noopener noreferrer">{it.kind === "news" ? L("Άνοιγμα της είδησης", "Open the news item") : L("Άνοιγμα στο δίκτυο", "Open on the network")}</a>}
      <span className="muted small">{it.assignee ? L(`Το χειρίζεται: ${it.assignee.name}`, `Handled by: ${it.assignee.name}`) : L("Δεν έχει ανατεθεί", "Not assigned")}</span>
      {it.source === "manual" && <span className="muted small">· {L("καταχωρίστηκε με το χέρι", "added by hand")}</span>}
      {it.source === "sample" && <span className="muted small">· {L("δείγμα", "sample")}</span>}</div>
    {it.category === "clinical" && !done && <div className="box warn" role="note"><b>{L("Δεν δίνουμε ιατρικές οδηγίες δημόσια.", "We do not give medical advice in public.")}</b> {L("Χρησιμοποιήστε την έτοιμη απάντηση.", "Use the ready reply.")}</div>}
    {it.category === "complaint" && it.status !== "referred" && !done && <div className="box warn" role="note">{L("Αν το παράπονο αφορά συγκεκριμένο περιστατικό, παραπέμψτε το στο Γραφείο Δικαιωμάτων Ασθενών.", "If the complaint is about a specific case, refer it to the Patient Rights Office.")}</div>}
    {ready && !done && it.kind !== "news" && <div className="box info"><div className="small muted">{L("Έτοιμη απάντηση", "Ready reply")}</div><div lang="el">{ready[0]}</div><div className="row" style={{ marginTop: 6 }}><Copy text={ready[0]} /><button type="button" className="btn sm" onClick={() => navigator.clipboard?.writeText(ready[1]).then(() => toast("Copied."))}>Copy in English</button></div></div>}
    {it.status === "referred" && <div className="box info"><b>{L("Παραπέμφθηκε στο Γραφείο Δικαιωμάτων Ασθενών", "Referred to the Patient Rights Office")}</b>, {fmtDT(it.referred_at)}: {it.referral_note}</div>}
    {sug && <div className="box info" aria-live="polite"><div className="small muted">{L("Πρόταση του βοηθού. Διαβάστε τη, αλλάξτε ό,τι χρειάζεται και γράψτε την εσείς στο δίκτυο.", "The assistant's suggestion. Read it, change what is needed and post it on the network yourself.")}</div>
      <div style={{ whiteSpace: "pre-wrap" }}>{sug.text}</div><div className="row" style={{ marginTop: 6 }}><Copy text={sug.text} /><button type="button" className="btn sm" onClick={() => setSug(null)}>{L("Κλείσιμο", "Dismiss")}</button></div></div>}
    {it.can.act && <div className="row">
      <label className="small">{L("Κατηγορία", "Category")} <select value={it.category} onChange={e => put({ category: e.target.value })}>{Object.keys(CAT).map(k => <option key={k} value={k}>{L(...CAT[k])}</option>)}</select></label>
      <label className="small">{L("Τόνος", "Tone")} <select value={it.tone} onChange={e => put({ tone: e.target.value })}>{["", "pos", "neu", "neg"].map(k => <option key={k} value={k}>{L(TONE[k][0], TONE[k][1])}</option>)}</select></label>
      {it.can.assign && <label className="small">{L("Ανάθεση σε", "Assign to")} <select value={it.assignee?.id || 0} onChange={e => put({ assignee_id: +e.target.value })}><option value={0}>{L("Κανέναν", "Nobody")}</option>{agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>}
    </div>}
    {it.can.act && <div className="row">
      {it.status === "new" && <button className="btn sm" onClick={() => put({ status: "progress" })}>{L("Το αναλαμβάνω", "I'll take it")}</button>}
      {!done && it.kind !== "news" && <button className="btn sm g" onClick={() => put({ status: "answered" })}>{L("Απαντήθηκε στο δίκτυο", "Answered on the network")}</button>}
      {!done && it.kind !== "news" && <button className="btn sm" onClick={() => api.post(`/inbox/${it.id}/suggest`).then(setSug).catch(err)}>{L("Πρόταση από τον βοηθό", "Suggestion from the assistant")}</button>}
      {!done && it.can.assign && it.status !== "referred" && it.kind !== "news" && <button className="btn sm" onClick={() => setRefer("")}>{L("Παραπομπή", "Refer")}</button>}
      {!done && <button className="btn sm" onClick={() => put({ status: "closed" })}>{it.kind === "comment" ? L("Κλείσιμο χωρίς απάντηση", "Close without a reply") : L("Το είδα, κλείσιμο", "Seen, close")}</button>}
      {done && <button className="btn sm" onClick={() => put({ status: "progress" })}>{L("Άνοιγμα ξανά", "Reopen")}</button>}
      {it.kind !== "comment" && meta.me.perms["spokes.edit"] && <button className="btn sm" onClick={() => setSt({ said_on: today(), channel: "press", topic: "", text: "", url: "", inbox_item_id: it.id })}>{L("Καταγραφή δήλωσης", "Record a statement")}</button>}
    </div>}
    {st && <StatementForm st={st} onClose={() => setSt(null)} onDone={() => setSt(null)} />}
    {(it.notes.length > 0 || it.can.act) && <details open={it.notes.length > 0}><summary className="small">{L("Εσωτερικές σημειώσεις", "Internal notes")} ({it.notes.length})</summary>
      {it.notes.length > 0 && <ul className="small" style={{ margin: "6px 0", paddingLeft: 18 }}>{it.notes.map((n: any, i: number) => <li key={i}><b>{n.by}</b>, {fmtDT(n.at)}: {n.text}</li>)}</ul>}
      {it.can.act && <form className="row" onSubmit={e => { e.preventDefault(); if (note.trim()) put({ note }).then(() => setNote("")); }}>
        <input className="w" style={{ flex: 1, minWidth: 180 }} value={note} onChange={e => setNote(e.target.value)} maxLength={2000} aria-label={L("Νέα σημείωση", "New note")} placeholder={L("Σημείωση για την ομάδα. Δεν φαίνεται στο δίκτυο.", "A note for the team. It is not shown on the network.")} />
        <button className="btn sm" disabled={!note.trim()}>{L("Προσθήκη", "Add")}</button></form>}</details>}
    {refer !== null && <Modal title={L("Παραπομπή στο Γραφείο Δικαιωμάτων Ασθενών", "Refer to the Patient Rights Office")} onClose={() => setRefer(null)}>
      <p className="muted" style={{ marginTop: 0 }}>{L("Το Γραφείο λαμβάνει τη σημείωσή σας και τον σύνδεσμο προς το σχόλιο. Το κείμενο και το όνομα όποιου το έγραψε δεν μπαίνουν στο email.", "The Office receives your note and the link to the comment. The text and the name of whoever wrote it are left out of the e-mail.")}</p>
      <Field label={L("Τι αφορά και τι ζητάτε", "What it is about and what you ask for")}><textarea autoFocus value={refer} onChange={e => setRefer(e.target.value)} maxLength={2000} /></Field>
      <div className="row" style={{ marginTop: 12 }}><span className="sp" /><button className="btn" onClick={() => setRefer(null)}>{L("Ακύρωση", "Cancel")}</button>
        <button className="btn p" disabled={refer.trim().length < 5} onClick={() => api.post(`/inbox/${it.id}/refer`, { note: refer }).then((r: any) => { setRefer(null); onChange(r);
          toast(r.mailed ? L("Η παραπομπή στάλθηκε στο Γραφείο Δικαιωμάτων Ασθενών.", "The referral went to the Patient Rights Office.") : L("Η παραπομπή καταγράφηκε. Δεν στάλθηκε email, γιατί δεν έχει οριστεί διεύθυνση στις Ρυθμίσεις.", "The referral is recorded. No e-mail went out, because no address is set in Settings.")); }).catch(err)}>{L("Παραπομπή", "Refer")}</button></div></Modal>}
  </article>;
}

function AddForm({ listen, onDone, onClose }: { listen: boolean; onDone: () => void; onClose: () => void }) {
  const { L, B, meta, err } = useApp();
  return <Modal title={listen ? L("Καταχώριση αναφοράς", "Record a mention") : L("Καταχώριση σχολίου", "Record a comment")} onClose={onClose}>
    <form className="stack" onSubmit={e => {
      e.preventDefault(); const f = new FormData(e.currentTarget);
      api.post("/inbox", { kind: listen ? "mention" : "comment", account_id: +(f.get("account_id") || 0) || null, url: f.get("url"), author: f.get("author"), text: f.get("text") }).then(onDone).catch(err);
    }}>
      <p className="muted" style={{ margin: 0 }}>{L("Για ό,τι είδατε σε δίκτυο που δεν έχει συνδεθεί ακόμη. Μην αντιγράφετε προσωπικά μηνύματα· μόνο δημόσια σχόλια και αναρτήσεις.", "For anything you saw on a network that is not connected yet. Do not copy private messages; public comments and posts only.")}</p>
      <Field label={L("Λογαριασμός του ΟΚΥπΥ", "SHSO account")} opt={listen ? L("προαιρετικό", "optional") : undefined}><select name="account_id" required={!listen} defaultValue="">
        <option value="">{L("Επιλέξτε", "Choose")}</option>{meta.accounts.filter((a: any) => a.active !== false).map((a: any) => <option key={a.id} value={a.id}>{meta.nets[a.network].n}: {B(a)}</option>)}</select></Field>
      <Field label={L("Σύνδεσμος προς το σχόλιο ή την ανάρτηση", "Link to the comment or post")}><input className="w" name="url" type="url" required pattern="https://.+" placeholder="https://" /></Field>
      <Field label={L("Ποιος το έγραψε", "Who wrote it")} opt={L("προαιρετικό", "optional")}><input className="w" name="author" maxLength={200} /></Field>
      <Field label={L("Κείμενο", "Text")}><textarea name="text" required minLength={2} maxLength={4000} /></Field>
      <div className="row"><span className="sp" /><button type="button" className="btn" onClick={onClose}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Καταχώριση", "Record")}</button></div>
    </form></Modal>;
}

function AirForm({ onDone, onClose }: { onDone: () => void; onClose: () => void }) {
  const { L, err } = useApp();
  const [known, setKnown] = useState<any>({ channels: [], programmes: [] });
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/inbox/channels").then(setKnown).catch(() => { }); }, []);
  const p2 = (n: number) => String(n).padStart(2, "0"), d = new Date();
  const nowLocal = `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}`;
  return <Modal title={L("Αναφορά σε τηλεόραση ή ραδιόφωνο", "Mention on television or radio")} onClose={onClose}>
    <form className="stack" onSubmit={e => {
      e.preventDefault(); const f = new FormData(e.currentTarget); setBusy(true);
      api.post("/inbox/broadcast", { medium: f.get("medium"), channel: f.get("channel"), programme: f.get("programme") || "", heard_at: new Date(String(f.get("heard_at"))).toISOString(),
        text: f.get("text"), tone: f.get("tone") || "", url: f.get("url") || "" }).then(onDone).catch(err).finally(() => setBusy(false));
    }}>
      <p className="muted" style={{ margin: 0 }}>{L("Το eSocial δεν ακούει τα κανάλια. Γράψτε εδώ ό,τι ακούσατε, για να μπει στην Παρακολούθηση αναφορών, στην ενημέρωση και στο Σημείωμα ΔΣ.", "eSocial does not listen to the channels. Write here what you heard, so it goes into Listening, the briefing and the Board note.")}</p>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <Field label={L("Μέσο", "Medium")}><select name="medium" defaultValue="tv"><option value="tv">{L("Τηλεόραση", "Television")}</option><option value="radio">{L("Ραδιόφωνο", "Radio")}</option></select></Field>
        <Field label={L("Ημερομηνία και ώρα μετάδοσης", "Date and time aired")}><input name="heard_at" type="datetime-local" required defaultValue={nowLocal} max={nowLocal} /></Field>
        <Field label={L("Τόνος", "Tone")} opt={L("αλλιώς τον εκτιμά ο βοηθός", "else the assistant rates it")}><select name="tone" defaultValue=""><option value="">–</option>{["pos", "neu", "neg"].map(k => <option key={k} value={k}>{L(TONE[k][0], TONE[k][1])}</option>)}</select></Field>
      </div>
      <Field label={L("Κανάλι ή σταθμός", "Channel or station")}><input className="w" name="channel" required minLength={2} maxLength={80} list="air-ch" placeholder={L("π.χ. ΡΙΚ1", "e.g. RIK1")} /></Field>
      <datalist id="air-ch">{known.channels.map((c: string) => <option key={c} value={c} />)}</datalist>
      <Field label={L("Εκπομπή", "Programme")} opt={L("προαιρετικό", "optional")}><input className="w" name="programme" maxLength={100} list="air-pr" placeholder={L("π.χ. Ειδήσεις 20:00", "e.g. News at 20:00")} /></Field>
      <datalist id="air-pr">{known.programmes.map((c: string) => <option key={c} value={c} />)}</datalist>
      <Field label={L("Τι ειπώθηκε για τον Οργανισμό", "What was said about the Organisation")}><textarea name="text" required minLength={5} maxLength={4000} rows={4} /></Field>
      <Field label={L("Σύνδεσμος προς το βίντεο ή το ηχητικό", "Link to the video or audio")} opt={L("προαιρετικό", "optional")}><input className="w" name="url" type="url" pattern="https://.+" placeholder="https://" /></Field>
      <div className="row"><span className="sp" /><button type="button" className="btn" onClick={onClose}>{L("Ακύρωση", "Cancel")}</button><button className="btn p" disabled={busy}>{L("Καταχώριση", "Record")}</button></div>
    </form></Modal>;
}

function Trends({ listen }: { listen: boolean }) {
  const { L, meta, err } = useApp();
  const [weeks, setWeeks] = useState(12);
  const [d, setD] = useState<any>(null);
  useEffect(() => { api.get(`/inbox/trends?view=${listen ? "listen" : "inbox"}&weeks=${weeks}`).then(setD).catch(err); }, [weeks]);
  if (!d) return <p role="status">…</p>;
  const n = d.weeks.length, keys = ["neg", "neu", "pos", ""], lab = (w: string) => `${w.slice(8, 10)}/${w.slice(5, 7)}`;
  const tot = d.weeks.map((_: string, i: number) => keys.reduce((a, k) => a + d.tone[k][i], 0)), max = Math.max(...tot, 1);
  const W = 720, slot = 640 / n, bw = Math.min(34, slot * 0.62), y = (v: number) => 170 - (v / max) * 140, x = (i: number) => 56 + slot * (i + 0.5), every = Math.ceil(n / 13);
  const sum = (k: string) => d.tone[k].reduce((a: number, b: number) => a + b, 0), share = (v: number) => d.total ? Math.round(100 * v / d.total) + "%" : "–";
  const srcName = (k: string) => AIR[k] ? L(...AIR[k]) : k === "news" ? L("Ειδήσεις", "News") : k === "other" ? L("Άλλο", "Other") : meta.nets[k]?.n || k;
  const bars = (rows: [string, number][]) => { const m = Math.max(...rows.map(r => r[1]), 1); return <table className="small" style={{ borderCollapse: "collapse", width: "100%" }}><tbody>{rows.map(([name, v]) => <tr key={name}>
    <td style={{ padding: "3px 8px 3px 0", whiteSpace: "nowrap" }}>{name}</td><td style={{ width: "100%" }}><div style={{ background: "var(--blue-deep)", height: 12, borderRadius: 3, width: `${Math.max(1, 100 * v / m)}%` }} /></td>
    <td className="num" style={{ padding: "3px 0 3px 8px", whiteSpace: "nowrap" }}>{v} ({share(v)})</td></tr>)}</tbody></table>; };
  const title = L(`${listen ? "Αναφορές" : "Σχόλια"} ανά εβδομάδα και τόνο`, `${listen ? "Mentions" : "Comments"} per week by tone`), r = d.response;
  const hrs = (h: number) => h < 48 ? L(`${String(h).replace(".", ",")} ώρες`, `${h} hours`) : L(`${String(Math.round(h / 2.4) / 10).replace(".", ",")} ημέρες`, `${Math.round(h / 2.4) / 10} days`);
  return <div className="stack">
    <div className="row"><b>{title}</b><span className="sp" /><div className="seg" role="group" aria-label={L("Περίοδος", "Period")}>{[12, 26, 52].map(w => <button key={w} aria-pressed={weeks === w} onClick={() => setWeeks(w)}>{L(`${w} εβδομάδες`, `${w} weeks`)}</button>)}</div></div>
    {d.total === 0 ? <Empty>{L("Δεν υπάρχουν στοιχεία για αυτή την περίοδο.", "No data for this period.")}</Empty> : <>
      <svg viewBox={`0 0 ${W} 210`} role="img" aria-label={title} style={{ width: "100%", maxHeight: 280 }}>
        {[0, 0.5, 1].map(f => <g key={f}><line x1={56} x2={700} y1={y(max * f)} y2={y(max * f)} stroke="var(--line)" /><text x={50} y={y(max * f) + 4} textAnchor="end" fontSize={12} fill="var(--muted)">{Math.round(max * f)}</text></g>)}
        {d.weeks.map((w: string, i: number) => { let base = 0; return <g key={w}>{keys.map(k => { const v = d.tone[k][i]; if (!v) return null; const top = y(base + v), h = y(base) - top; base += v;
          return <rect key={k} x={x(i) - bw / 2} y={top} width={bw} height={Math.max(h - 1, 1)} fill={TONE[k][2]} stroke={k === "" ? "#9AA7B4" : "none"}><title>{L(`Εβδομάδα από ${lab(w)}`, `Week of ${lab(w)}`)}, {L(TONE[k][0], TONE[k][1])}: {v}</title></rect>; })}
          {i % every === 0 && <text x={x(i)} y={190} textAnchor="middle" fontSize={12} fill="var(--muted)">{lab(w)}</text>}</g>; })}
      </svg>
      <div className="row small" style={{ gap: 16 }}>{["pos", "neu", "neg", ""].map(k => <span key={k}><svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="2" fill={TONE[k][2]} stroke={k === "" ? "#9AA7B4" : "none"} /></svg> {L(TONE[k][0], TONE[k][1])}: {sum(k)} ({share(sum(k))})</span>)}</div>
      <p className="small muted" style={{ margin: 0 }}>{L("Οι εβδομάδες αρχίζουν Δευτέρα. Ο τόνος είναι εκτίμηση του βοηθού, εκτός αν τον άλλαξε χρήστης, και δείχνει τάση· δεν είναι μέτρηση.", "Weeks start on Monday. The tone is the assistant's estimate unless a user changed it, and it shows a trend; it is not a measurement.")}</p>
      <div className="row" style={{ alignItems: "flex-start", gap: 24 }}>
        <div style={{ flex: "1 1 220px", minWidth: 0 }}><b className="small">{listen ? L("Ανά πηγή", "By source") : L("Ανά δίκτυο", "By network")}</b>{bars(Object.entries(d.source).map(([k, v]: any) => [srcName(k), v.reduce((a: number, b: number) => a + b, 0)] as [string, number]).sort((a, b) => b[1] - a[1]))}</div>
        <div style={{ flex: "1 1 220px", minWidth: 0 }}><b className="small">{L("Ανά κατηγορία", "By category")}</b>{bars(Object.entries(d.category).map(([k, v]: any) => [L(...(CAT[k] || CAT.other)), v] as [string, number]).sort((a, b) => b[1] - a[1]))}</div>
      </div>
      {!listen && <p style={{ margin: 0 }}>{r.answered ? L(`Απαντήθηκαν ${r.answered} από τα ${d.total} σχόλια. Διάμεσος χρόνος απάντησης: ${hrs(r.median_all)}. Μέσα σε 24 ώρες απαντήθηκαν ${r.within_24h} (${Math.round(100 * r.within_24h / r.answered)}% όσων απαντήθηκαν).`, `${r.answered} of ${d.total} comments were answered. Median time to answer: ${hrs(r.median_all)}. ${r.within_24h} were answered within 24 hours (${Math.round(100 * r.within_24h / r.answered)}% of those answered).`) : L("Κανένα σχόλιο της περιόδου δεν έχει σημειωθεί ως απαντημένο.", "No comment in this period is marked as answered.")}</p>}
      <details className="small"><summary>{L("Οι αριθμοί σε πίνακα", "The figures as a table")}</summary><div style={{ overflowX: "auto" }}><table className="small" style={{ borderCollapse: "collapse", marginTop: 6 }}>
        <thead><tr><th style={{ textAlign: "left", padding: "2px 10px 2px 0" }}>{L("Εβδομάδα από", "Week of")}</th>{["pos", "neu", "neg", ""].map(k => <th key={k} style={{ padding: "2px 10px", textAlign: "right" }}>{L(TONE[k][0], TONE[k][1])}</th>)}<th style={{ padding: "2px 10px", textAlign: "right" }}>{L("Σύνολο", "Total")}</th></tr></thead>
        <tbody>{d.weeks.map((w: string, i: number) => <tr key={w}><td style={{ padding: "2px 10px 2px 0" }}>{lab(w)}/{w.slice(0, 4)}</td>{["pos", "neu", "neg", ""].map(k => <td key={k} className="num" style={{ padding: "2px 10px", textAlign: "right" }}>{d.tone[k][i]}</td>)}<td className="num" style={{ padding: "2px 10px", textAlign: "right" }}><b>{tot[i]}</b></td></tr>)}</tbody></table></div></details>
    </>}
  </div>;
}

function Board({ listen, arg }: { listen: boolean; arg?: string }) {
  const { L, can, err, toast } = useApp();
  const [data, setData] = useState<any>(null);
  const [agents, setAgents] = useState<any[]>([]);
  const [status, setStatus] = useState(arg ? "all" : "open");
  const [mine, setMine] = useState(false);
  const [q, setQ] = useState("");
  const [add, setAdd] = useState(false);
  const [link, setLink] = useState(false);
  const [air, setAir] = useState(false);
  const [busy, setBusy] = useState(false);
  const [tone, setTone] = useState("");
  const [showTrends, setShowTrends] = useState(false);
  const [topic, setTopic] = useState("");
  const [since, setSince] = useState(""); const [until, setUntil] = useState("");
  const load = () => api.get(`/inbox?view=${listen ? "listen" : "inbox"}&status=${status}&mine=${mine ? 1 : 0}&tone=${tone}&topic=${encodeURIComponent(topic)}&q=${encodeURIComponent(q)}${since ? "&since=" + since : ""}${until ? "&until=" + until : ""}`).then(setData).catch(err);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [status, mine, q, tone, topic, since, until]);
  useEffect(() => { if (can("inbox.assign")) api.get("/inbox/agents").then(setAgents).catch(() => { }); }, []);
  useEffect(() => { if (arg && data) document.getElementById("item-" + arg)?.scrollIntoView({ block: "center" }); }, [arg, !!data]);
  if (!data) return <p role="status">…</p>;
  const c = data.counts, open = c.new + c.progress + c.referred, all = open + c.answered + c.closed;
  const tabs: [string, string, number][] = [["open", L("Ανοιχτά", "Open"), open], ["new", L("Νέα", "New"), c.new], ["referred", L("Παραπομπές", "Referred"), c.referred],
    ["answered", L("Απαντημένα", "Answered"), c.answered], ["closed", L("Κλειστά", "Closed"), c.closed], ["all", L("Όλα", "All"), all]];
  const sp = data.spokesperson, hh = sp ? String(sp.hour).padStart(2, "0") + ":00" : "";
  const run = data.run, part = (x: any) => !x ? L("ανενεργή", "off") : L(`${x.added} νέα`, `${x.added} new`) + (x.abroad ? L(`, ${x.abroad} εκτός Κύπρου δεν κρατήθηκαν`, `, ${x.abroad} from outside Cyprus not kept`) : "") + (x.other ? L(`, ${x.other} άσχετα με την υγεία δεν κρατήθηκαν`, `, ${x.other} not about health were left out`) : "") + (x.errors.length ? L(`, ${x.errors.length} σφάλματα`, `, ${x.errors.length} errors`) : "");
  return <div className="stack">
    {link && <LinkCheck canSave={data.can_add} onClose={() => setLink(false)} onSaved={load} />}
    <div className="card stack">
      {listen && <Words onSaved={load} />}
      {listen && <div className="row"><span className="small muted">{run ? L(`Τελευταία συλλογή ${fmtDT(run.at)}. Ειδήσεις: ${part(run.feeds)}. Meta: ${part(run.meta)}.`, `Last collection ${fmtDT(run.at)}. News: ${part(run.feeds)}. Meta: ${part(run.meta)}.`) : L("Δεν έχει γίνει ακόμη συλλογή.", "No collection has run yet.")}</span>
        <span className="sp" />{can("inbox.assign") && <button className="btn sm" disabled={busy} onClick={() => { setBusy(true); api.post("/inbox/collect").then((r: any) => { toast(L(`Ειδήσεις: ${part(r.feeds)}. Meta: ${part(r.meta)}.`, `News: ${part(r.feeds)}. Meta: ${part(r.meta)}.`)); load(); }).catch(err).finally(() => setBusy(false)); }}>{L("Συλλογή τώρα", "Collect now")}</button>}</div>}
      {listen && run && [...(run.feeds?.errors || []), ...(run.meta?.errors || [])].length > 0 && <details className="small"><summary>{L("Τι δεν διαβάστηκε", "What could not be read")}</summary><ul style={{ margin: "6px 0", paddingLeft: 18 }}>{[...(run.feeds?.errors || []), ...(run.meta?.errors || [])].map((e: string, i: number) => <li key={i}>{e}</li>)}</ul></details>}
      {listen && sp && <div className="row"><span className="small">{!sp.email ? L("Δεν έχει οριστεί email Εκπροσώπου Τύπου. Η ημερήσια ενημέρωση και οι ειδοποιήσεις δεν στέλνονται. Ορίζεται στις Ρυθμίσεις.", "No spokesperson e-mail is set. The daily brief and the alerts are not sent. It is set in Settings.")
        : L(`Εκπρόσωπος Τύπου${sp.name ? ": " + sp.name : ""}. Ημερήσια ενημέρωση: ${sp.brief ? "κάθε μέρα μετά τις " + hh : "ανενεργή"}. Ειδοποίηση για αρνητικές αναφορές: ${sp.alert ? "ενεργή" : "ανενεργή"}.`, `Spokesperson${sp.name ? ": " + sp.name : ""}. Daily brief: ${sp.brief ? "every day after " + hh : "off"}. Alert on negative mentions: ${sp.alert ? "on" : "off"}.`)}</span>
        <span className="sp" />{can("spokes.view") && <a className="btn sm" href="#/spokes">{L("Οθόνη Εκπροσώπου Τύπου", "Spokesperson's screen")}</a>}</div>}
      {listen && data.topics?.length > 0 && <div className="row" role="group" aria-label={L("Θέμα", "Subject")} style={{ gap: 6 }}><span className="small muted">{L("Θέμα", "Subject")}:</span>
        {data.topics.map((t: string) => <button key={t} className="btn sm" aria-pressed={topic === t} style={topic === t ? { background: "var(--blue-deep)", color: "#fff", borderColor: "var(--blue-deep)" } : undefined} onClick={() => setTopic(topic === t ? "" : t)}>{t}</button>)}</div>}
      <div className="row">
        <div className="seg" role="group" aria-label={L("Κατάσταση", "Status")}>{tabs.map(([k, label, n]) => <button key={k} aria-pressed={status === k} onClick={() => setStatus(k)}>{label} ({n})</button>)}</div>
        <label className="check" style={{ padding: 0 }}><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} /><span>{L("Μόνο όσα χειρίζομαι", "Only mine")}</span></label>
        <label className="small">{L("Τόνος", "Tone")} <select value={tone} onChange={e => setTone(e.target.value)}><option value="">{L("Όλοι", "All")}</option>{["pos", "neu", "neg"].map(k => <option key={k} value={k}>{L(TONE[k][0], TONE[k][1])}</option>)}<option value="none">{L(TONE[""][0], TONE[""][1])}</option></select></label>
        {<><label className="small">{L("Από", "From")} <input type="date" value={since} max={until || undefined} onChange={e => setSince(e.target.value)} /></label>
          <label className="small">{L("Έως", "To")} <input type="date" value={until} min={since || undefined} onChange={e => setUntil(e.target.value)} /></label>
          {(since || until) && <button className="btn sm" onClick={() => { setSince(""); setUntil(""); }}>{L("Όλες οι ημερομηνίες", "All dates")}</button>}</>}
        <span className="sp" />
        <button className="btn" aria-expanded={showTrends} onClick={() => setShowTrends(!showTrends)}>{showTrends ? L("Απόκρυψη τάσεων", "Hide trends") : L("Τάσεις", "Trends")}</button>
        <input className="w" style={{ maxWidth: 220 }} value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση", "Search")} aria-label={L("Αναζήτηση στο κείμενο", "Search the text")} />
        {listen && <button className="btn" onClick={() => setLink(true)}>{L("Έλεγχος άρθρου", "Check an article")}</button>}
        {data.can_air && <button className="btn" onClick={() => setAir(true)}>{L("Τηλεόραση / ραδιόφωνο", "TV / radio")}</button>}
        {data.can_add && <button className="btn" onClick={() => setAdd(true)}>{listen ? L("Καταχώριση αναφοράς", "Record a mention") : L("Καταχώριση σχολίου", "Record a comment")}</button>}
      </div>
    </div>
    {showTrends && <div className="card"><Trends listen={listen} /></div>}
    {data.items.length === 0 && <div className="card"><Empty>{listen ? L("Καμία αναφορά με αυτά τα φίλτρα.", "No mentions with these filters.") : L("Κανένα σχόλιο με αυτά τα φίλτρα.", "No comments with these filters.")}</Empty></div>}
    {data.items.map((it: any) => <Item key={it.id} it={it} agents={agents} open={String(it.id) === arg} onChange={() => load()} />)}
    {air && <AirForm onClose={() => setAir(false)} onDone={() => { setAir(false); setStatus("open"); load(); toast(L("Καταχωρίστηκε.", "Recorded.")); }} />}
    {add && <AddForm listen={listen} onClose={() => setAdd(false)} onDone={() => { setAdd(false); setStatus("open"); load(); }} />}
  </div>;
}

export const Inbox = ({ arg }: { arg?: string }) => <Board listen={false} arg={arg} />;
export const Listening = ({ arg }: { arg?: string }) => <Board listen arg={arg} />;


/** The words the listening searches for and the subjects it sorts by, as two tables the spokesperson keeps. */
function Words({ onSaved }: { onSaved: () => void }) {
  const { L, err, toast } = useApp();
  const [d, setD] = useState<any>(null); const [kw, setKw] = useState<string[]>([]); const [tp, setTp] = useState<string[]>([]); const [busy, setBusy] = useState(false);
  const take = (r: any) => { setD(r); setKw(r.keywords); setTp(r.topics); };
  useEffect(() => { api.get("/inbox/words").then(take).catch(err); }, []);
  if (!d) return null;
  const dirty = kw.join("|") !== d.keywords.join("|") || tp.join("|") !== d.topics.join("|");
  const save = () => { setBusy(true); api.put("/inbox/words", { keywords: kw, topics: tp }).then((r: any) => { take(r); toast(L("Αποθηκεύτηκε. Ισχύει από την επόμενη συλλογή.", "Saved. In force from the next collection.")); onSaved(); }).catch(err).finally(() => setBusy(false)); };
  return <details className="wlwrap">
    <summary>{L(`Λέξεις και θέματα παρακολούθησης (${d.keywords.length} λέξεις, ${d.topics.length} θέματα)`, `Listening keywords and subjects (${d.keywords.length} keywords, ${d.topics.length} subjects)`)}{dirty && <span className="pill review" style={{ marginLeft: 8 }}>{L("Δεν έχει αποθηκευτεί", "Not saved")}</span>}</summary>
    <div className="wlgrid">
      <WordList label={L("Λέξεις παρακολούθησης", "Listening keywords")} words={kw} onChange={setKw} max={d.max_keywords} readOnly={!d.can_edit} places={d.places} fix="ΟΚΥπΥ"
        help={L("Για κάθε λέξη γίνεται αναζήτηση στις ειδήσεις. Τα ονόματα αναζητούνται ακριβώς όπως τα γράφετε. Θέμα μαζί με «ΟΚΥπΥ», π.χ. «Παράπονα ΟΚΥπΥ», φέρνει άρθρα που αναφέρουν τον Οργανισμό και μιλούν για το θέμα.",
          "Each word is searched for in the news. Names are searched exactly as written. A subject with “ΟΚΥπΥ”, e.g. “Παράπονα ΟΚΥπΥ”, brings articles that name the Organisation and are about that subject.")
          + " " + (d.cyprus_only ? L("Κρατιούνται μόνο άρθρα κυπριακών μέσων, ή άρθρα που αναφέρουν τον Οργανισμό ή τόπο της Κύπρου.", "Only articles from Cypriot outlets, or that name the Organisation or a place in Cyprus, are kept.") : "")} />
      <WordList label={L("Θέματα για φίλτρο", "Subjects to filter by")} words={tp} onChange={setTp} max={d.max_topics} readOnly={!d.can_edit}
        help={L("Δεν φέρνουν νέα άρθρα. Ταξινομούν όσα έφεραν οι λέξεις: εμφανίζονται ως φίλτρο στη λίστα.", "They bring no new articles. They sort what the keywords brought: they appear as a filter on the list.") + " " + L("Εδώ το «ΟΚΥπΥ» δεν χρειάζεται: όλα τα άρθρα της λίστας αφορούν ήδη τον Οργανισμό. Αν το γράψετε, αγνοείται.", "“ΟΚΥπΥ” is not needed here: every article on the list is already about the Organisation. If written, it is ignored.")} />
    </div>
    {d.can_edit && <div className="row" style={{ marginTop: 10 }}><span className="sp" />{dirty && <button className="btn" onClick={() => { setKw(d.keywords); setTp(d.topics); }}>{L("Αναίρεση αλλαγών", "Undo changes")}</button>}
      <button className="btn p" disabled={!dirty || busy || !kw.length} onClick={save}>{L("Αποθήκευση", "Save")}</button></div>}
  </details>;
}

/** Paste an article's address: eSocial reads it on the server and says which listening keywords it holds. */
function LinkCheck({ canSave, onClose, onSaved }: { canSave: boolean; onClose: () => void; onSaved: () => void }) {
  const { L, err, toast } = useApp();
  const [url, setUrl] = useState(""); const [r, setR] = useState<any>(null); const [busy, setBusy] = useState(false); const [fail, setFail] = useState("");
  const go = (save: boolean) => { setBusy(true); setFail(""); api.post("/inbox/link", { url: url.trim(), save }).then((x: any) => { setR(x); if (x.saved) { toast(L("Καταχωρίστηκε στην παρακολούθηση.", "Filed under listening.")); onSaved(); onClose(); } })
    .catch((e: any) => { const c = e?.detail?.code; setR(null); if (c === "BAD_LINK") setFail(L("Χρειάζεται δημόσια διεύθυνση που αρχίζει με https://.", "It needs a public address that starts with https://."));
      else if (c === "NOT_READ") setFail(L(`Ο διακομιστής δεν μπόρεσε να διαβάσει τη σελίδα (${e.detail.why}). Ίσως ο ιστότοπος δεν επιτρέπεται από το δίκτυο του Οργανισμού.`, `The server could not read the page (${e.detail.why}). The site may not be allowed by the Organisation's network.`)); else err(e); }).finally(() => setBusy(false)); };
  return <Modal title={L("Έλεγχος άρθρου", "Check an article")} onClose={onClose}>
    <form className="stack" onSubmit={e => { e.preventDefault(); go(false); }}>
      <p className="small muted" style={{ margin: 0 }}>{L("Επικολλήστε τη διεύθυνση ενός άρθρου που δεν εμφανίστηκε. Το eSocial το διαβάζει και σας λέει ποιες λέξεις παρακολούθησης περιέχει.", "Paste the address of an article that did not show up. eSocial reads it and tells you which listening keywords it holds.")}</p>
      <Field label={L("Διεύθυνση άρθρου", "Article address")}><input className="w" type="url" required value={url} onChange={e => { setUrl(e.target.value); setR(null); }} placeholder="https://" /></Field>
      {fail && <div className="box err" role="alert">{fail}</div>}
      {r && <div className={"box " + (r.found.length ? "ok" : "info")} role="status">
        <b>{r.title || r.host}</b>
        <p style={{ margin: "6px 0" }}>{r.found.length ? L(`Περιέχει: ${r.found.join(", ")}.`, `It holds: ${r.found.join(", ")}.`)
          : L("Δεν περιέχει καμία από τις λέξεις παρακολούθησης, γι' αυτό δεν βρέθηκε. Προσθέστε στη λίστα τη λέξη με την οποία το άρθρο αναφέρεται στον Οργανισμό.", "It holds none of the listening keywords, which is why it was not found. Add to the list the word the article uses for the Organisation.")}</p>
        {r.found.length > 0 && !r.known && <p className="small" style={{ margin: "6px 0" }}>{L("Οι λέξεις υπάρχουν, άρα η αναζήτηση ειδήσεων δεν επέστρεψε το άρθρο. Συμβαίνει με στήλες σχολίων και παλαιότερα άρθρα. Μπορείτε να το καταχωρίσετε εδώ.", "The words are there, so the news search did not return the article. It happens with opinion columns and older articles. You can file it here.")}</p>}
        {r.known && <p className="small" style={{ margin: "6px 0" }}>{L("Το άρθρο βρίσκεται ήδη στην παρακολούθηση.", "The article is already under listening.")}</p>}
        <p className="small muted" style={{ margin: 0 }}>{r.extract}</p></div>}
      <div className="row"><span className="sp" /><button type="button" className="btn" onClick={onClose}>{L("Κλείσιμο", "Close")}</button>
        {r && !r.known && canSave && <button type="button" className="btn" disabled={busy} onClick={() => go(true)}>{L("Καταχώριση στην παρακολούθηση", "File under listening")}</button>}
        <button className="btn p" disabled={busy}>{busy ? "…" : L("Έλεγχος", "Check")}</button></div>
    </form>
  </Modal>;
}
