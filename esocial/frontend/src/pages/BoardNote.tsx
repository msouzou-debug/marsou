import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, fmtDT, useApp } from "../ctx";
import { Empty, Field, Modal, ask } from "../ui";

const DAYS: [string, string][] = [["Δευτέρα", "Monday"], ["Τρίτη", "Tuesday"], ["Τετάρτη", "Wednesday"], ["Πέμπτη", "Thursday"], ["Παρασκευή", "Friday"], ["Σάββατο", "Saturday"], ["Κυριακή", "Sunday"]];
const NA = "Δ/Ε";

/** The weekly note to the Board: a draft from the week's press, corrected here and taken out as Word or PDF. */
export function BoardNotes() {
  const { L, err, toast } = useApp();
  const [d, setD] = useState<any>(null); const [id, setId] = useState<number | null>(null); const [busy, setBusy] = useState(false); const [end, setEnd] = useState(""); const [why, setWhy] = useState("");
  const load = (open?: number) => api.get("/board-notes").then((r: any) => { setD(r); setEnd(e => e || r.today); setId(i => open ?? i ?? (r.notes[0]?.id ?? null)); }).catch(err);
  useEffect(() => { load(); }, []);
  if (!d) return <p role="status">…</p>;
  const make = async (replace = false) => {
    setBusy(true);
    try { const n: any = await api.post("/board-notes", { end, replace }); setWhy(n.why || ""); toast(L(`Το προσχέδιο είναι έτοιμο: ${n.count} θέματα.`, `The draft is ready: ${n.count} subjects.`)); await load(n.id); }
    catch (e: any) {
      const x = e?.detail;
      if (x?.code === "EXISTS") { if (await ask(x.edited ? L("Υπάρχει ήδη σημείωμα για αυτή την εβδομάδα, με δικές σας διορθώσεις. Να γραφτεί από την αρχή; Οι διορθώσεις θα χαθούν.", "A note for this week exists, with your corrections. Write it again from scratch? The corrections will be lost.")
        : L("Υπάρχει ήδη προσχέδιο για αυτή την εβδομάδα. Να γραφτεί ξανά;", "A draft for this week exists. Write it again?"))) { setBusy(false); return make(true); } else setId(x.id); }
      else if (x?.code === "BAD_DATE") toast(L("Η ημερομηνία δεν μπορεί να είναι μελλοντική.", "The date cannot be in the future.")); else err(e);
    }
    setBusy(false);
  };
  return <div className="stack">
    <div className="card stack">
      <p className="small muted" style={{ margin: 0 }}>{d.auto ? L(`Κάθε ${DAYS[d.day][0]} μετά τις ${String(d.hour).padStart(2, "0")}:00 το eSocial ετοιμάζει μόνο του το προσχέδιο της εβδομάδας από την Παρακολούθηση αναφορών${d.mail ? " και το στέλνει στον Εκπρόσωπο Τύπου με email" : ". Δεν έχει οριστεί email Εκπροσώπου Τύπου, οπότε το κατεβάζετε από εδώ"}.`,
        `Every ${DAYS[d.day][1]} after ${String(d.hour).padStart(2, "0")}:00 eSocial prepares the week's draft by itself from Listening${d.mail ? " and e-mails it to the spokesperson" : ". No spokesperson e-mail is set, so you download it here"}.`)
        : L("Η αυτόματη ετοιμασία είναι κλειστή στις Ρυθμίσεις. Ετοιμάζετε το προσχέδιο με το κουμπί.", "Automatic preparation is switched off in Settings. Prepare the draft with the button.")}{" "}
        {d.assistant ? L("Τα θέματα τα επιλέγει και τα συνοψίζει ο βοηθός. Είναι προσχέδιο: ελέγξτε το πριν το στείλετε.", "The assistant picks and summarises the subjects. It is a draft: check it before sending.")
          : L("Ο βοηθός δεν έχει συνδεθεί, οπότε το προσχέδιο έχει μόνο τους τίτλους των δημοσιευμάτων, ταξινομημένους με απλούς κανόνες.", "The assistant is not connected, so the draft holds only the headlines, sorted by simple rules.")}</p>
      {d.can_edit && <div className="row"><label className="small">{L("Εβδομάδα που λήγει στις", "Week ending on")} <input type="date" value={end} max={d.today} onChange={e => setEnd(e.target.value)} /></label>
        <button className="btn p" disabled={busy || !end} onClick={() => make()}>{busy ? L("Ετοιμάζεται…", "Preparing…") : L("Ετοιμασία προσχεδίου", "Prepare the draft")}</button>
        {busy && d.assistant && <span className="small muted" role="status">{L("Μπορεί να πάρει έως δύο λεπτά.", "It can take up to two minutes.")}</span>}</div>}
      {d.notes.length > 0 && <div className="row"><label className="small bnsel">{L("Σημείωμα", "Note")} <select value={id ?? ""} onChange={e => setId(+e.target.value)}>
        {d.notes.map((n: any) => <option key={n.id} value={n.id}>{fmtDay(n.week_start)} – {fmtDay(n.week_end)} · {n.count} {L("θέματα", "subjects")} · {n.status === "final" ? L("οριστικό", "final") : L("προσχέδιο", "draft")}</option>)}</select></label></div>}
    </div>
    {why && <div className="box err" role="alert"><b>{L("Το προσχέδιο δεν το έγραψε ο βοηθός.", "The assistant did not write this draft.")}</b>{" "}
      {why === "timeout" ? L("Ο βοηθός δεν απάντησε μέσα σε 3 λεπτά. Δοκιμάστε ξανά.", "The assistant did not answer within 3 minutes. Try again.")
        : why === "none" ? L("Η Παρακολούθηση αναφορών δεν έχει άρθρα για αυτή την εβδομάδα.", "Listening holds no articles for this week.")
        : why === "unreadable" || why === "empty" ? L("Η απάντησή του δεν είχε τη μορφή που χρειάζεται. Δοκιμάστε ξανά.", "Its answer was not in the form needed. Try again.")
        : why.startsWith("http") ? L(`Η υπηρεσία του βοηθού αρνήθηκε την κλήση (${why}). Ελέγξτε το κλειδί και το μοντέλο στις Ρυθμίσεις.`, `The assistant's service refused the call (${why}). Check the key and the model in Settings.`)
        : L(`Ο διακομιστής δεν έφτασε στον βοηθό (${why}). Ελέγξτε τον proxy στις Ρυθμίσεις.`, `The server did not reach the assistant (${why}). Check the proxy in Settings.`)}{" "}
      {L("Το προσχέδιο πιο κάτω έχει μόνο τους τίτλους.", "The draft below holds the headlines only.")}</div>}
    {!d.notes.length ? <Empty>{L("Δεν έχει ετοιμαστεί ακόμη σημείωμα.", "No note has been prepared yet.")}</Empty> : id && <Editor key={id} id={id} canEdit={d.can_edit} onChange={() => load()} onGone={() => { setId(null); load(); }} />}
  </div>;
}

function Editor({ id, canEdit, onChange, onGone }: { id: number; canEdit: boolean; onChange: () => void; onGone: () => void }) {
  const { L, err, toast } = useApp();
  const [n, setN] = useState<any>(null); const [items, setItems] = useState<any[]>([]); const [dirty, setDirty] = useState(false); const [pick, setPick] = useState(false); const [ed, setEd] = useState<Record<number, boolean>>({});
  const take = (r: any) => { setN(r); setItems(r.items.map((i: any, k: number) => ({ ...i, k: k + 1 }))); setDirty(false); };
  useEffect(() => { api.get(`/board-notes/${id}`).then(take).catch(err); }, [id]);
  if (!n) return <p role="status">…</p>;
  const next = () => Math.max(0, ...items.map(i => i.k)) + 1;
  const set = (k: number, f: string, v: any) => { setItems(items.map(i => i.k === k ? { ...i, [f]: v } : i)); setDirty(true); };
  const add = (cat: number, from?: any) => { setItems([...items, { cat, title: "", text: "", url: "", outlet: "", at: "", next: NA, when: NA, src: [], ...from, k: next() }]); setDirty(true); };
  const drop = (k: number) => { setItems(items.filter(i => i.k !== k)); setDirty(true); };
  const move = (k: number, by: number) => {
    const same = items.filter(i => i.cat === items.find(x => x.k === k).cat); const at = same.findIndex(i => i.k === k), to = at + by;
    if (to < 0 || to >= same.length) return;
    const a = items.indexOf(same[at]), b = items.indexOf(same[to]); const copy = [...items]; [copy[a], copy[b]] = [copy[b], copy[a]]; setItems(copy); setDirty(true);
  };
  const save = (status = n.status) => api.put(`/board-notes/${id}`, { status, items: items.map(({ k, ...i }) => i) }).then((r: any) => { take(r); onChange(); toast(L("Αποθηκεύτηκε.", "Saved.")); }).catch(err);
  const del = async () => { if (await ask(L("Διαγραφή του σημειώματος αυτής της εβδομάδας;", "Delete this week's note?"))) api.del(`/board-notes/${id}`).then(onGone).catch(err); };
  const dl = (what: string, label: string, primary = false) => dirty ? <button className={"btn" + (primary ? " p" : "")} disabled title={L("Αποθηκεύστε πρώτα", "Save first")}>{label}</button>
    : <a className={"btn" + (primary ? " p" : "")} href={`/api/board-notes/${id}/${what}`} download>{label}</a>;
  let num = 0;
  return <div className="card stack bn">
    <div className="row"><b style={{ flex: 1, minWidth: 220 }}>{n.title}</b>
      <span className={"pill " + (n.status === "final" ? "approved" : "draft")}>{n.status === "final" ? L("Οριστικό", "Final") : L("Προσχέδιο", "Draft")}</span>{dirty && <span className="pill review">{L("Δεν έχει αποθηκευτεί", "Not saved")}</span>}</div>
    <p className="small muted" style={{ margin: 0 }}>{n.made_by === "ai" ? L("Πρώτη γραφή από τον βοηθό.", "First written by the assistant.") : L("Πρώτη γραφή με απλούς κανόνες, χωρίς τον βοηθό.", "First written by simple rules, without the assistant.")}{" "}
      {n.edited && L(`Τελευταία αλλαγή: ${n.updated_by}, ${fmtDT(n.updated_at)}.`, `Last change: ${n.updated_by}, ${fmtDT(n.updated_at)}.`)}{" "}{n.mailed_at && L(`Στάλθηκε στον Εκπρόσωπο Τύπου στις ${fmtDT(n.mailed_at)}.`, `E-mailed to the spokesperson on ${fmtDT(n.mailed_at)}.`)}</p>
    <div className="row">{dl("file.docx", L("Λήψη σε Word", "Download as Word"), true)}{dl("file.pdf", L("Λήψη σε PDF", "Download as PDF"))}{dl("draft.eml", L("Πρόχειρο email για το Outlook", "Draft e-mail for Outlook"))}
      <span className="sp" />{canEdit && <button className="btn d" onClick={del}>{L("Διαγραφή", "Delete")}</button>}</div>
    {n.cats.map((name: string, c: number) => { const mine = items.filter(i => i.cat === c + 1); return <section key={c} className="bnsec">
      <div className="row bnhead"><b>{name}</b><span className="small muted">{mine.length}</span><span className="sp" />
        {canEdit && <button className="btn sm" onClick={() => add(c + 1)}>+ {L("Θέμα", "Subject")}</button>}</div>
      {!mine.length && <p className="small muted" style={{ margin: "6px 0" }}>{L("Κανένα θέμα αυτή την εβδομάδα. Στο έγγραφο η ενότητα μένει κενή.", "No subject this week. The section stays empty in the document.")}</p>}
      {mine.map((i, at) => { num += 1; return <div key={i.k} className="bnitem">
        <div className="row"><span className="bnnum">{num}</span><input className="w" style={{ flex: 1, fontWeight: "bold" }} value={i.title} disabled={!canEdit} onChange={e => set(i.k, "title", e.target.value)} maxLength={300} placeholder={L("Θέμα", "Subject")} aria-label={L("Θέμα", "Subject")} />
          {canEdit && <><select value={i.cat} onChange={e => set(i.k, "cat", +e.target.value)} aria-label={L("Ενότητα", "Section")} style={{ maxWidth: 220 }}>{n.cats.map((x: string, j: number) => <option key={j} value={j + 1}>{x}</option>)}</select>
            <button className="btn sm" disabled={at === 0} onClick={() => move(i.k, -1)} aria-label={L("Πιο πάνω", "Move up")}>↑</button><button className="btn sm" disabled={at === mine.length - 1} onClick={() => move(i.k, 1)} aria-label={L("Πιο κάτω", "Move down")}>↓</button>
            <button className="btn sm d" onClick={() => drop(i.k)}>{L("Αφαίρεση", "Remove")}</button></>}</div>
        <Field label={L("Υφιστάμενη κατάσταση", "Current status")}><textarea className="w" rows={4} value={i.text} disabled={!canEdit} onChange={e => set(i.k, "text", e.target.value)} maxLength={3000} /></Field>

        {(i.outlet || i.at) && !ed[i.k] ? <p className="small muted bnsrc">{L("Πηγή", "Source")}: <b>{[i.outlet, i.at].filter(Boolean).join(", ")}</b>
          {canEdit && <> <button className="btn sm" onClick={() => setEd({ ...ed, [i.k]: true })}>{L("Διόρθωση", "Correct")}</button></>}</p>
          : canEdit && (ed[i.k] || !i.src?.length) ? <div className="bngrid">
            <Field label={L("Μέσο ενημέρωσης", "News outlet")}><input className="w" value={i.outlet || ""} onChange={e => set(i.k, "outlet", e.target.value)} maxLength={200} /></Field>
            <Field label={L("Ημερομηνία και ώρα δημοσίευσης", "Date and time published")}><input className="w" value={i.at || ""} onChange={e => set(i.k, "at", e.target.value)} maxLength={40} placeholder={L("ΗΗ/ΜΜ/ΕΕΕΕ ΩΩ:ΛΛ", "DD/MM/YYYY HH:MM")} /></Field>
          </div> : null}
        <div className="bngrid">
          <Field label={L("Σύνδεσμος δημοσιεύματος", "Link to the article")}><div className="row" style={{ flexWrap: "nowrap" }}><input className="w" type="url" value={i.url} disabled={!canEdit} onChange={e => set(i.k, "url", e.target.value)} maxLength={800} placeholder="https://" />
            {i.url && <a className="btn sm" href={i.url} target="_blank" rel="noreferrer">{L("Άνοιγμα", "Open")}</a>}</div></Field>
          <Field label={L("Επόμενες ενέργειες", "Next actions")}><input className="w" value={i.next} disabled={!canEdit} onChange={e => set(i.k, "next", e.target.value)} maxLength={600} /></Field>
          <Field label={L("Χρονοδιάγραμμα", "Timeline")}><input className="w" value={i.when} disabled={!canEdit} onChange={e => set(i.k, "when", e.target.value)} maxLength={300} /></Field>
        </div></div>; })}
    </section>; })}
    {canEdit && <div className="row bnbar"><button className="btn" onClick={() => setPick(true)}>{L("Προσθήκη από την Παρακολούθηση αναφορών", "Add from Listening")}</button><span className="sp" />
      {dirty && <button className="btn" onClick={() => take(n)}>{L("Αναίρεση αλλαγών", "Undo changes")}</button>}
      <button className="btn" disabled={!dirty && n.status === "draft"} onClick={() => save("draft")}>{L("Αποθήκευση ως προσχέδιο", "Save as draft")}</button>
      <button className="btn p" disabled={!dirty && n.status === "final"} onClick={() => save("final")}>{L("Αποθήκευση ως οριστικό", "Save as final")}</button></div>}
    {pick && <Picker id={id} used={new Set(items.flatMap(i => i.src || []))} onClose={() => setPick(false)} onPick={(x: any) => add(x.draft.cat, x.draft)} />}
  </div>;
}

function Picker({ id, used, onClose, onPick }: { id: number; used: Set<number>; onClose: () => void; onPick: (x: any) => void }) {
  const { L, err } = useApp();
  const [rows, setRows] = useState<any[] | null>(null); const [done, setDone] = useState<number[]>([]);
  useEffect(() => { api.get(`/board-notes/${id}/candidates`).then(setRows).catch(err); }, [id]);
  const left = (rows || []).filter(r => !used.has(r.id) && !done.includes(r.id));
  return <Modal title={L("Δημοσιεύματα της εβδομάδας", "The week's press items")} onClose={onClose} wide>
    {!rows ? <p role="status">…</p> : !left.length ? <Empty>{L("Όλα τα δημοσιεύματα της εβδομάδας είναι ήδη στο σημείωμα.", "All of the week's items are already in the note.")}</Empty>
      : <ul className="plain bnpick">{left.map(r => <li key={r.id}><div style={{ flex: 1, minWidth: 0 }}><b>{r.title}</b><div className="small muted">{r.outlet}{r.at && " · " + fmtDT(r.at)}{r.tone === "neg" && " · " + L("αρνητικό", "negative")}{r.closed && " · " + L("κλειστό στην Παρακολούθηση", "closed in Listening")}</div></div>
        <button className="btn sm" onClick={() => { onPick(r); setDone([...done, r.id]); }}>+ {L("Προσθήκη", "Add")}</button></li>)}</ul>}
    <div className="row"><span className="sp" /><button className="btn p" onClick={onClose}>{L("Τέλος", "Done")}</button></div>
  </Modal>;
}
