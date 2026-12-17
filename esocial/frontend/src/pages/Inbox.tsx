import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDT, useApp } from "../ctx";
import { Empty, Field, Modal } from "../ui";

const ST: Record<string, [string, string, string]> = {
  new: ["Νέο", "New", "review"], progress: ["Σε εξέλιξη", "In progress", "scheduled"], answered: ["Απαντήθηκε", "Answered", "approved"],
  referred: ["Παραπέμφθηκε", "Referred", "changes"], closed: ["Έκλεισε", "Closed", "draft"],
};
const CAT: Record<string, [string, string]> = {
  "": ["Χωρίς κατηγορία", "No category"], question: ["Ερώτηση", "Question"], complaint: ["Παράπονο", "Complaint"], clinical: ["Ιατρική ερώτηση", "Clinical question"],
  praise: ["Ευχαριστίες", "Thanks"], spam: ["Ανεπιθύμητο", "Spam"], other: ["Άλλο", "Other"],
};
const KIND: Record<string, [string, string]> = { comment: ["Σχόλιο", "Comment"], mention: ["Αναφορά σε δίκτυο", "Mention on a network"], news: ["Είδηση", "News item"] };
// Ready replies. The agent copies one to the network and adapts it; nothing is sent from eSocial.
const READY: Record<string, [string, string]> = {
  clinical: ["Σας ευχαριστούμε για το μήνυμά σας. Δεν μπορούμε να δώσουμε ιατρικές οδηγίες μέσα από τα κοινωνικά δίκτυα. Απευθυνθείτε στον προσωπικό σας ιατρό και, σε επείγουσα ανάγκη, στο Τμήμα Ατυχημάτων και Επειγόντων Περιστατικών ή στο 112.",
    "Thank you for your message. We cannot give medical advice on social media. Please speak to your personal doctor and, in an emergency, go to the Accident and Emergency Department or call 112."],
  complaint: ["Λυπούμαστε για την εμπειρία σας. Για να εξεταστεί το θέμα χωρίς να δημοσιευτούν προσωπικά σας στοιχεία, επικοινωνήστε με το Γραφείο Δικαιωμάτων Ασθενών του νοσοκομείου.",
    "We are sorry about your experience. So that the matter can be looked into without your personal details being made public, please contact the hospital's Patient Rights Office."],
};

function Copy({ text }: { text: string }) {
  const { L, toast } = useApp();
  return <button type="button" className="btn sm" onClick={() => navigator.clipboard?.writeText(text).then(() => toast(L("Αντιγράφηκε. Επικολλήστε το στο δίκτυο.", "Copied. Paste it on the network.")), () => toast(L("Η αντιγραφή δεν έγινε. Επιλέξτε το κείμενο με το χέρι.", "Copy failed. Select the text by hand.")))}>{L("Αντιγραφή", "Copy")}</button>;
}

function Item({ it, agents, onChange, open }: { it: any; agents: any[]; onChange: (x: any) => void; open: boolean }) {
  const { L, B, meta, err, toast } = useApp();
  const [note, setNote] = useState("");
  const [refer, setRefer] = useState<string | null>(null);
  const [sug, setSug] = useState<any>(null);
  const acc = meta.accounts.find((a: any) => a.id === it.account_id);
  const put = (body: any) => api.put(`/inbox/${it.id}`, body).then(onChange).catch(err);
  const done = it.status === "answered" || it.status === "closed";
  const ready = READY[it.category];
  return <article className="card stack" id={"item-" + it.id} style={open ? { outline: "3px solid var(--blue)" } : undefined}>
    <div className="row">
      {it.network && <span className="net" title={meta.nets[it.network].n}>{meta.nets[it.network].s}<span className="sr"> {meta.nets[it.network].n}</span></span>}
      <b>{L(...KIND[it.kind])}</b><span className={"pill " + ST[it.status][2]}>{L(ST[it.status][0], ST[it.status][1])}</span>
      {it.category && <span className="pill draft">{L(...CAT[it.category])}</span>}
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
      {it.can.assign && <label className="small">{L("Ανάθεση σε", "Assign to")} <select value={it.assignee?.id || 0} onChange={e => put({ assignee_id: +e.target.value })}><option value={0}>{L("Κανέναν", "Nobody")}</option>{agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>}
    </div>}
    {it.can.act && <div className="row">
      {it.status === "new" && <button className="btn sm" onClick={() => put({ status: "progress" })}>{L("Το αναλαμβάνω", "I'll take it")}</button>}
      {!done && it.kind !== "news" && <button className="btn sm g" onClick={() => put({ status: "answered" })}>{L("Απαντήθηκε στο δίκτυο", "Answered on the network")}</button>}
      {!done && it.kind !== "news" && <button className="btn sm" onClick={() => api.post(`/inbox/${it.id}/suggest`).then(setSug).catch(err)}>{L("Πρόταση από τον βοηθό", "Suggestion from the assistant")}</button>}
      {!done && it.can.assign && it.status !== "referred" && it.kind !== "news" && <button className="btn sm" onClick={() => setRefer("")}>{L("Παραπομπή", "Refer")}</button>}
      {!done && <button className="btn sm" onClick={() => put({ status: "closed" })}>{it.kind === "comment" ? L("Κλείσιμο χωρίς απάντηση", "Close without a reply") : L("Το είδα, κλείσιμο", "Seen, close")}</button>}
      {done && <button className="btn sm" onClick={() => put({ status: "progress" })}>{L("Άνοιγμα ξανά", "Reopen")}</button>}
    </div>}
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

function Board({ listen, arg }: { listen: boolean; arg?: string }) {
  const { L, can, err, toast } = useApp();
  const [data, setData] = useState<any>(null);
  const [agents, setAgents] = useState<any[]>([]);
  const [status, setStatus] = useState(arg ? "all" : "open");
  const [mine, setMine] = useState(false);
  const [q, setQ] = useState("");
  const [add, setAdd] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = () => api.get(`/inbox?view=${listen ? "listen" : "inbox"}&status=${status}&mine=${mine ? 1 : 0}&q=${encodeURIComponent(q)}`).then(setData).catch(err);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [status, mine, q]);
  useEffect(() => { if (can("inbox.assign")) api.get("/inbox/agents").then(setAgents).catch(() => { }); }, []);
  useEffect(() => { if (arg && data) document.getElementById("item-" + arg)?.scrollIntoView({ block: "center" }); }, [arg, !!data]);
  if (!data) return <p role="status">…</p>;
  const c = data.counts, open = c.new + c.progress + c.referred, all = open + c.answered + c.closed;
  const tabs: [string, string, number][] = [["open", L("Ανοιχτά", "Open"), open], ["new", L("Νέα", "New"), c.new], ["referred", L("Παραπομπές", "Referred"), c.referred],
    ["answered", L("Απαντημένα", "Answered"), c.answered], ["closed", L("Κλειστά", "Closed"), c.closed], ["all", L("Όλα", "All"), all]];
  const run = data.run, part = (x: any) => !x ? L("ανενεργή", "off") : L(`${x.added} νέα`, `${x.added} new`) + (x.errors.length ? L(`, ${x.errors.length} σφάλματα`, `, ${x.errors.length} errors`) : "");
  return <div className="stack">
    <div className="card stack">
      <p className="muted" style={{ margin: 0 }}>{listen
        ? L(`Αναρτήσεις τρίτων που αναφέρουν λογαριασμό του ΟΚΥπΥ και ειδήσεις με τις λέξεις: ${data.keywords}. Δεν φαίνονται ιδιωτικά προφίλ και κλειστές ομάδες.`, `Other people's posts that mention an SHSO account, and news items with the words: ${data.keywords}. Private profiles and closed groups are not visible.`)
        : L("Δημόσια σχόλια κάτω από τις αναρτήσεις του ΟΚΥπΥ. Η απάντηση γράφεται στο δίκτυο· εδώ φαίνεται ποιος τη χειρίζεται και σε ποιο στάδιο βρίσκεται. Προσωπικά μηνύματα δεν έρχονται στο eSocial.", "Public comments under SHSO posts. The reply is written on the network; this screen shows who handles it and where it stands. Private messages do not come into eSocial.")}</p>
      {listen && <div className="row"><span className="small muted">{run ? L(`Τελευταία συλλογή ${fmtDT(run.at)}. Ειδήσεις: ${part(run.feeds)}. Meta: ${part(run.meta)}.`, `Last collection ${fmtDT(run.at)}. News: ${part(run.feeds)}. Meta: ${part(run.meta)}.`) : L("Δεν έχει γίνει ακόμη συλλογή.", "No collection has run yet.")}</span>
        <span className="sp" />{can("inbox.assign") && <button className="btn sm" disabled={busy} onClick={() => { setBusy(true); api.post("/inbox/collect").then((r: any) => { toast(L(`Ειδήσεις: ${part(r.feeds)}. Meta: ${part(r.meta)}.`, `News: ${part(r.feeds)}. Meta: ${part(r.meta)}.`)); load(); }).catch(err).finally(() => setBusy(false)); }}>{L("Συλλογή τώρα", "Collect now")}</button>}</div>}
      {listen && run && [...(run.feeds?.errors || []), ...(run.meta?.errors || [])].length > 0 && <details className="small"><summary>{L("Τι δεν διαβάστηκε", "What could not be read")}</summary><ul style={{ margin: "6px 0", paddingLeft: 18 }}>{[...(run.feeds?.errors || []), ...(run.meta?.errors || [])].map((e: string, i: number) => <li key={i}>{e}</li>)}</ul></details>}
      <div className="row">
        <div className="seg" role="group" aria-label={L("Κατάσταση", "Status")} style={{ flexWrap: "wrap", maxWidth: "100%" }}>{tabs.map(([k, label, n]) => <button key={k} aria-pressed={status === k} onClick={() => setStatus(k)}>{label} ({n})</button>)}</div>
        <label className="check" style={{ padding: 0 }}><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} /><span>{L("Μόνο όσα χειρίζομαι", "Only mine")}</span></label>
        <span className="sp" />
        <input className="w" style={{ maxWidth: 220 }} value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση", "Search")} aria-label={L("Αναζήτηση στο κείμενο", "Search the text")} />
        {data.can_add && <button className="btn" onClick={() => setAdd(true)}>{listen ? L("Καταχώριση αναφοράς", "Record a mention") : L("Καταχώριση σχολίου", "Record a comment")}</button>}
      </div>
    </div>
    {data.items.length === 0 && <div className="card"><Empty>{listen ? L("Καμία αναφορά με αυτά τα φίλτρα.", "No mentions with these filters.") : L("Κανένα σχόλιο με αυτά τα φίλτρα.", "No comments with these filters.")}</Empty></div>}
    {data.items.map((it: any) => <Item key={it.id} it={it} agents={agents} open={String(it.id) === arg} onChange={() => load()} />)}
    {add && <AddForm listen={listen} onClose={() => setAdd(false)} onDone={() => { setAdd(false); setStatus("open"); load(); }} />}
  </div>;
}

export const Inbox = ({ arg }: { arg?: string }) => <Board listen={false} arg={arg} />;
export const Listening = ({ arg }: { arg?: string }) => <Board listen arg={arg} />;
