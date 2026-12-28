import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, fmtDT, toLocalInput, useApp } from "../ctx";
import { Empty, Field, Modal, More, ask } from "../ui";
import { BoardNotes } from "./BoardNote";
import { StatementForm, Statements, today, ToneField, ToneFilter, TonePill, TONE_NOTE } from "./Inbox";

const TONE: [string, string, string, string][] = [["neg", "Αρνητικές", "Negative", "#B3261E"], ["neu", "Ουδέτερες", "Neutral", "#5B6B7A"], ["pos", "Θετικές", "Positive", "#3F6B0F"], ["", "Χωρίς εκτίμηση", "Not rated", "#5B6B7A"]];
/** How long until a deadline, or how long past it, in the largest unit that fits. */
export const left = (iso: string, L: (el: string, en: string) => string) => {
  const m = Math.round((new Date(iso).getTime() - Date.now()) / 60000), a = Math.abs(m);
  const [n, el, en] = a < 60 ? [a, a === 1 ? "λεπτό" : "λεπτά", a === 1 ? "minute" : "minutes"] : a < 48 * 60 ? [Math.round(a / 60), Math.round(a / 60) === 1 ? "ώρα" : "ώρες", Math.round(a / 60) === 1 ? "hour" : "hours"] : [Math.round(a / 1440), "ημέρες", "days"];
  return m < 0 ? L(`εκπρόθεσμο κατά ${n} ${el}`, `overdue by ${n} ${en}`) : L(`σε ${n} ${el}`, `in ${n} ${en}`);
};
function Left({ at }: { at: string }) {
  const { L } = useApp();
  const h = (new Date(at).getTime() - Date.now()) / 3600000;
  return <span className={"pill " + (h < 0 ? "changes" : h < 24 ? "review" : "draft")}>{left(at, L)}</span>;
}
/** Agreed answers and earlier statements on the subject of the open enquiry, each with a copy button. */
function Related({ id }: { id: number }) {
  const { L, toast } = useApp();
  const [r, setR] = useState<any>(null);
  useEffect(() => { api.get(`/enquiries/${id}/related`).then(setR).catch(() => setR({ qa: [], statements: [] })); }, [id]);
  if (!r) return null;
  const copy = (t: string) => navigator.clipboard?.writeText(t).then(() => toast(L("Αντιγράφηκε.", "Copied.")), () => toast(L("Η αντιγραφή δεν έγινε. Επιλέξτε το κείμενο με το χέρι.", "Copy failed. Select the text by hand.")));
  if (!r.qa.length && !r.statements.length) return <p className="small muted" style={{ margin: 0 }}>{L("Δεν βρέθηκε συμφωνημένη απάντηση ή παλαιότερη δήλωση για αυτό το θέμα.", "No agreed answer or earlier statement was found on this subject.")}</p>;
  return <div className="stack" style={{ gap: 8 }}><b className="small">{L("Τι έχουμε ήδη για το θέμα", "What we already hold on the subject")}</b>
    {r.qa.map((x: any) => <div key={"q" + x.id} className="rel"><div className="row" style={{ gap: 6, flexWrap: "nowrap", alignItems: "flex-start" }}><span style={{ flex: 1, minWidth: 0 }}><span className="small muted">{x.holding ? L("Προσωρινή θέση", "Holding line") : L("Συμφωνημένη απάντηση", "Agreed answer")} · {x.topic}{x.holding && x.approved_by && L(` · εγκρίθηκε από ${x.approved_by}`, ` · approved by ${x.approved_by}`)}{x.holding && x.valid_until && L(` · ισχύει έως ${fmtDay(x.valid_until)}`, ` · valid until ${fmtDay(x.valid_until)}`)}</span><br /><b>{x.question}</b></span><button type="button" className="btn sm" onClick={() => copy(x.answer)}>{L("Αντιγραφή", "Copy")}</button></div><div style={{ whiteSpace: "pre-wrap" }}>{x.answer}</div></div>)}
    {r.statements.map((x: any) => <div key={"s" + x.id} className="rel"><div className="row" style={{ gap: 6, flexWrap: "nowrap", alignItems: "flex-start" }}><span style={{ flex: 1, minWidth: 0 }}><span className="small muted">{L("Δήλωση", "Statement")} · {fmtDay(x.said_on)}{x.outlet && " · " + x.outlet}</span><br /><b>{x.topic}</b></span><button type="button" className="btn sm" onClick={() => copy(x.text)}>{L("Αντιγραφή", "Copy")}</button></div><div className="clamp" style={{ whiteSpace: "pre-wrap" }}>{x.text}</div></div>)}
  </div>;
}

const diff = (a: number, b: number) => a === b ? "=" : (a > b ? "+" : "−") + Math.abs(a - b);

/** The picture for the last day, week or month, next to the period before it. */
function Briefing({ onTab }: { onTab: (t: string) => void }) {
  const { L, can, err, toast } = useApp();
  const [days, setDays] = useState(1);
  const [d, setD] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [week, setWeek] = useState<any>(null);
  const [st, setSt] = useState<any>(null);
  const [tone, setTone] = useState("neg");   // which box is open: "all", or a tone ("" = not rated)
  const load = () => api.get(`/spokes/summary?days=${days}`).then(setD).catch(err);
  useEffect(() => { load(); }, [days]);
  if (!d) return <p role="status">…</p>;
  const sp = d.spokesperson, hh = String(sp.hour).padStart(2, "0") + ":00", per = days === 1 ? L("24 ώρες", "24 hours") : L(`${days} ημέρες`, `${days} days`);
  const list = d.items.filter((r: any) => tone === "all" || r.tone === tone);
  const send = async (path: string, q: string, ok: (r: any) => string) => { if (!await ask(q)) return; setBusy(true); api.post(path).then((r: any) => toast(ok(r))).catch(err).finally(() => setBusy(false)); };
  const T = d.today;
  const todayText = () => [L(`Σήμερα, ${fmtDT(new Date().toISOString())}`, `Today, ${fmtDT(new Date().toISOString())}`), "",
    L("Ερωτήματα δημοσιογράφων που λήγουν:", "Journalists' enquiries due:"), ...(T.due.length ? T.due.map((x: any) => `- ${x.topic}${x.outlet ? " (" + x.outlet + ")" : ""}: ${fmtDT(x.deadline)}, ${left(x.deadline, L)}`) : [L("- κανένα", "- none")]), "",
    L(`Αρνητικές αναφορές, τελευταίες 24 ώρες: ${T.negative_n}`, `Negative items, last 24 hours: ${T.negative_n}`), ...T.negative.map((r: any) => `- ${r.text}`), "",
    L("Δηλώσεις από χθες:", "Statements since yesterday:"), ...(T.statements.length ? T.statements.map((s: any) => `- ${fmtDay(s.said_on)}: ${s.topic}${s.outlet ? " (" + s.outlet + ")" : ""}`) : [L("- καμία", "- none")]),
    ...(T.events?.length ? ["", L("Εκδηλώσεις, επόμενες 7 ημέρες:", "Events, next 7 days:"), ...T.events.map((x: any) => `- ${fmtDT(x.starts_at)}: ${x.title}${x.place ? " (" + x.place + ")" : ""}`)] : [])].join("\n");
  return <div className="stack">
    <div className="card stack today">
      <div className="row"><h2>{L("Σήμερα", "Today")}</h2><span className="sp" />
        <button className="btn sm noprint" onClick={() => navigator.clipboard?.writeText(todayText()).then(() => toast(L("Αντιγράφηκε.", "Copied.")), () => toast(L("Η αντιγραφή δεν έγινε.", "Copy failed.")))}>{L("Αντιγραφή", "Copy")}</button>
        <button className="btn sm noprint" onClick={() => window.print()}>{L("Εκτύπωση", "Print")}</button></div>
      <div className="grid g3">
        <div><b className="small">{L("Ερωτήματα που λήγουν", "Enquiries due")}</b>
          {!d.can_edit ? <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Τα βλέπει όποιος χειρίζεται τα ερωτήματα.", "Shown to those who work the enquiries.")}</p>
            : T.due.length === 0 ? <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Κανένα μέσα σε 24 ώρες.", "None within 24 hours.")}</p>
            : <ul className="plain">{T.due.map((x: any) => <li key={x.id}><a href="#/spokes/enq">{x.topic}</a>{x.outlet && <span className="small muted"> · {x.outlet}</span>}<br /><Left at={x.deadline} /></li>)}</ul>}</div>
        <div><b className="small">{L("Αρνητικές αναφορές, 24 ώρες", "Negative items, 24 hours")} ({T.negative_n})</b>
          {T.negative.length === 0 ? <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Καμία.", "None.")}</p>
            : <ul className="plain">{T.negative.map((r: any) => <li key={r.id}><a href={`#/listen/${r.id}`} className="clamp">{r.text}</a></li>)}</ul>}</div>
        <div><b className="small">{L("Δηλώσεις από χθες", "Statements since yesterday")}</b>
          {T.statements.length === 0 ? <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Καμία.", "None.")}</p>
            : <ul className="plain">{T.statements.map((s: any) => <li key={s.id}>{s.topic}{s.outlet && <span className="small muted"> · {s.outlet}</span>}</li>)}</ul>}</div>
      </div>
      {T.events && T.events.length > 0 && <div><b className="small">{L("Εκδηλώσεις, επόμενες 7 ημέρες", "Events, next 7 days")}</b>
        <ul className="plain">{T.events.map((x: any) => <li key={x.id}><a href={`#/events/${x.id}`}>{x.title}</a><span className="small muted"> · {fmtDT(x.starts_at)}{x.place ? " · " + x.place : ""}</span></li>)}</ul></div>}
    </div>
    <div className="card stack">
      <div className="row"><b>{L(`Τι γράφεται για τον ΟΚΥπΥ: τελευταίες ${per}`, `What is being said about SHSO: last ${per}`)}</b><span className="sp" />
        <div className="seg" role="group" aria-label={L("Περίοδος", "Period")}>{[[1, L("24 ώρες", "24 hours")], [7, L("7 ημέρες", "7 days")], [30, L("30 ημέρες", "30 days")]].map(([n, lab]: any) => <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{lab}</button>)}</div></div>
      <div className="kpis">
        <button type="button" className="kpi pick" aria-pressed={tone === "all"} onClick={() => setTone("all")}><span className="small muted">{L("Αναφορές και ειδήσεις", "Mentions and news")}</span><b>{d.now.total}</b><span className="small muted">{L("προηγούμενη περίοδος", "period before")}: {d.before.total} ({diff(d.now.total, d.before.total)})</span></button>
        {TONE.map(([k, el, en, col]) => <button type="button" className="kpi pick" key={k} aria-pressed={tone === k} onClick={() => setTone(k)}><span className="small muted">{L(el, en)}</span><b style={{ color: col }}>{d.now.tone[k]}</b><span className="small muted">{L("πριν", "before")}: {d.before.tone[k]} ({diff(d.now.tone[k], d.before.tone[k])})</span></button>)}
        {d.enquiries && <button type="button" className="kpi" style={{ cursor: "pointer", textAlign: "left", font: "inherit" }} onClick={() => onTab("enq")}><span className="small muted">{L("Ανοιχτά ερωτήματα δημοσιογράφων", "Open journalist enquiries")}</span><b style={{ color: d.enquiries.overdue ? "#B3261E" : undefined }}>{d.enquiries.open}</b>
          <span className="small muted">{L(`εκπρόθεσμα ${d.enquiries.overdue}, λήγουν σε 24 ώρες ${d.enquiries.due_24h}`, `overdue ${d.enquiries.overdue}, due within 24 hours ${d.enquiries.due_24h}`)}</span></button>}
      </div>
      {d.now.topics.length > 0 && <p style={{ margin: 0 }}><b className="small">{L("Θέματα", "Subjects")}:</b> {d.now.topics.map((t: any) => `${t.topic} (${t.n})`).join(", ")}</p>}
      {d.now.sources.length > 0 && <p style={{ margin: 0 }}><b className="small">{L("Πηγές", "Sources")}:</b> {d.now.sources.map((t: any) => `${t.name} (${t.n})`).join(", ")}</p>}
      <p className="small muted" style={{ margin: 0 }}>{L("Ο τόνος είναι εκτίμηση του βοηθού και δείχνει τάση· δεν είναι μέτρηση.", "The tone is the assistant's estimate and shows a trend; it is not a measurement.")}</p>
    </div>
    <div className="card stack">
      <b>{tone === "all" ? L("Όλες οι αναφορές της περιόδου", "All items in this period") : tone === "" ? L("Αναφορές της περιόδου χωρίς εκτίμηση", "Items in this period that are not rated") : L(`${TONE.find(t => t[0] === tone)![1]} αναφορές της περιόδου`, `${TONE.find(t => t[0] === tone)![2]} items in this period`)} ({list.length})</b>
      <span className="small muted">{L("Πατήστε ένα πλαίσιο πιο πάνω για να δείτε τις αναφορές του.", "Click a box above to see its items.")}{d.items.length >= 300 && " " + L("Φαίνονται οι 300 πιο πρόσφατες.", "The 300 most recent are shown.")}</span>
      {list.length === 0 && <Empty>{L("Καμία αναφορά εδώ.", "No items here.")}</Empty>}
      {list.map((r: any) => <div key={r.id} className="prev"><div className="small muted">{fmtDT(r.received_at)}{r.author && " · " + r.author}</div><div className="txt" style={{ margin: "4px 0" }}>{r.text}</div>
        <div className="row" style={{ gap: 6 }}>{r.url && <a className="btn sm" href={r.url} target="_blank" rel="noopener noreferrer">{L("Άνοιγμα", "Open")}</a>}<a className="btn sm" href={`#/listen/${r.id}`}>{L("Στην Παρακολούθηση αναφορών", "In Listening")}</a>
          {d.can_edit && <button className="btn sm" onClick={() => setSt({ said_on: today(), channel: "press", topic: "", text: "", url: "", inbox_item_id: r.id })}>{L("Καταγραφή δήλωσης", "Record a statement")}</button>}</div></div>)}
    </div>
    <div className="card stack">
      <b>{L("Δηλώσεις της περιόδου", "Statements in this period")} ({d.statements.length})</b>
      {d.statements.length === 0 ? <Empty>{L("Καμία δήλωση.", "No statements.")}</Empty> : <ul style={{ margin: 0, paddingLeft: 18 }}>{d.statements.map((s: any) => <li key={s.id}>{fmtDay(s.said_on)}: {s.topic}{s.outlet && ` (${s.outlet})`}</li>)}</ul>}
    </div>
    <div className="card stack">
      <b>{L("Αποστολές με email", "E-mails")}</b>
      <p className="small" style={{ margin: 0 }}>{!sp.email ? L("Δεν έχει οριστεί email Εκπροσώπου Τύπου. Η ημερήσια ενημέρωση και οι ειδοποιήσεις δεν στέλνονται.", "No spokesperson e-mail is set. The daily brief and the alerts are not sent.")
        : L(`Ημερήσια ενημέρωση${sp.name ? " στον/στην " + sp.name : ""}: ${sp.brief ? "κάθε μέρα μετά τις " + hh : "ανενεργή"}. Ειδοποίηση για αρνητικές αναφορές: ${sp.alert ? "ενεργή" : "ανενεργή"}.`, `Daily brief${sp.name ? " to " + sp.name : ""}: ${sp.brief ? "every day after " + hh : "off"}. Alert on negative mentions: ${sp.alert ? "on" : "off"}.`)}{" "}
        {L(`Εβδομαδιαία σύνοψη για τη Διοίκηση: ${sp.weekly ? "κάθε Δευτέρα μετά τις " + hh : "ανενεργή"}, ${sp.weekly_to} παραλήπτες.`, `Weekly summary for management: ${sp.weekly ? "every Monday after " + hh : "off"}, ${sp.weekly_to} recipients.`)}{" "}
        {L("Ορίζονται στη Διαχείριση, «Ρυθμίσεις συνδέσεων».", "Set in Administration, “Connection settings”.")}</p>
      <div className="row" style={{ gap: 6 }}>
        <button className="btn sm" onClick={() => api.get("/spokes/weekly").then(setWeek).catch(err)}>{L("Προβολή εβδομαδιαίας σύνοψης", "Show the weekly summary")}</button>
        {d.can_edit && sp.email && <button className="btn sm" disabled={busy} onClick={() => send("/inbox/brief", L("Να σταλεί τώρα στον Εκπρόσωπο Τύπου η ενημέρωση των τελευταίων 24 ωρών;", "Send the spokesperson the brief for the last 24 hours now?"), r => L(`Η ενημέρωση στάλθηκε: ${r.items} αναφορές.`, `The brief was sent: ${r.items} items.`))}>{L("Αποστολή ημερήσιας ενημέρωσης τώρα", "Send the daily brief now")}</button>}
        {d.can_edit && sp.weekly_to > 0 && <button className="btn sm" disabled={busy} onClick={() => send("/spokes/weekly", L(`Να σταλεί τώρα η εβδομαδιαία σύνοψη σε ${sp.weekly_to} παραλήπτες;`, `Send the weekly summary to ${sp.weekly_to} recipients now?`), r => L(`Η σύνοψη στάλθηκε σε ${r.sent_to} παραλήπτες.`, `The summary went to ${r.sent_to} recipients.`))}>{L("Αποστολή εβδομαδιαίας σύνοψης τώρα", "Send the weekly summary now")}</button>}
      </div>
    </div>
    {week && <Modal wide title={week.subject} onClose={() => setWeek(null)}><pre style={{ whiteSpace: "pre-wrap", font: "inherit", margin: 0 }}>{week.body}</pre>
      <div className="row" style={{ marginTop: 12 }}><span className="sp" /><button className="btn" onClick={() => navigator.clipboard?.writeText(week.body).then(() => toast(L("Αντιγράφηκε.", "Copied.")), () => toast(L("Η αντιγραφή δεν έγινε. Επιλέξτε το κείμενο με το χέρι.", "Copy failed. Select the text by hand.")))}>{L("Αντιγραφή", "Copy")}</button></div></Modal>}
    {st && <StatementForm st={st} onClose={() => setSt(null)} onDone={() => { setSt(null); load(); }} />}
  </div>;
}

/** Prepared lines: the questions the media ask on a subject, with the agreed answer. */
function Qa() {
  const { L, err, toast } = useApp();
  const [d, setD] = useState<any>(null);
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<any>(null);
  const load = () => api.get(`/qa?q=${encodeURIComponent(q)}`).then(setD).catch(err);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [q]);
  if (!d) return <p role="status">…</p>;
  const topics: string[] = Array.from(new Set(d.items.map((x: any) => x.topic)));
  const save = (e: any) => { e.preventDefault(); const body = { topic: edit.topic, question: edit.question, answer: edit.answer, holding: !!edit.holding, approved_by: edit.holding ? edit.approved_by || "" : "", valid_until: edit.holding && edit.valid_until ? edit.valid_until : null };
    (edit.id ? api.put(`/qa/${edit.id}`, body) : api.post("/qa", body)).then(() => { setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); load(); }).catch(err); };
  const del = async (x: any) => { if (await ask(L(`Διαγραφή της ερώτησης «${x.question}»;`, `Delete the question “${x.question}”?`))) api.del(`/qa/${x.id}`).then(load).catch(err); };
  const qaFile = (f: File) => setEdit((x: any) => x ? { ...x, file: f } : { topic: "", question: "", answer: "", file: f });
  const sheet = (t: string) => `${t}\n\n` + d.items.filter((x: any) => x.topic === t).map((x: any) => `${L("Ε", "Q")}: ${x.question}\n${L("Α", "A")}: ${x.answer}`).join("\n\n");
  return <div className="stack" {...(d.can_edit ? dropOn(qaFile) : {})}>
    <div className="card stack">
      <div className="row"><input className="w" style={{ maxWidth: 280 }} value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση σε θέμα, ερώτηση, απάντηση", "Search subject, question, answer")} aria-label={L("Αναζήτηση στις ερωτήσεις", "Search the questions")} />
        <span className="sp" />{d.can_edit && <button className="btn p" onClick={() => setEdit({ topic: "", question: "", answer: "" })}>+ {L("Νέα ερώτηση", "New question")}</button>}</div>
    </div>
    {d.templates > 0 && <div className="box warn">{L(`${d.templates} ερωτήσεις είναι πρότυπα του eSocial και όχι θέσεις του Οργανισμού. Δεν χρησιμοποιούνται στις πρόχειρες απαντήσεις. Πατήστε «Αλλαγή», γράψτε την απάντηση που έχει συμφωνηθεί στη θέση κάθε [να συμπληρωθεί: …] και αποθηκεύστε· τότε η ένδειξη φεύγει. Όσες δεν σας χρειάζονται, διαγράψτε τις.`, `${d.templates} questions are eSocial starter texts, not the Organisation's positions. They are not used in draft replies. Click “Edit”, write the agreed answer in place of each [να συμπληρωθεί: …] and save; the mark then goes. Delete those you do not need.`)}</div>}
    {d.expired > 0 && <div className="box warn">{d.expired === 1 ? L("Μία προσωρινή θέση έχει λήξει και δεν προτείνεται πια στα ερωτήματα. Ανανεώστε την ημερομηνία της ή αντικαταστήστε τη με την οριστική απάντηση.", "One holding line has expired and is no longer offered on enquiries. Renew its date or replace it with the final answer.") : L(`${d.expired} προσωρινές θέσεις έχουν λήξει και δεν προτείνονται πια στα ερωτήματα. Ανανεώστε την ημερομηνία τους ή αντικαταστήστε τες με την οριστική απάντηση.`, `${d.expired} holding lines have expired and are no longer offered on enquiries. Renew their date or replace them with the final answer.`)}</div>}
    {d.can_edit && <MailDrop onFile={qaFile} />}
    {d.items.length === 0 && <div className="card"><Empty>{q ? L("Τίποτα με αυτή την αναζήτηση.", "Nothing matches this search.") : L("Δεν έχουν γραφτεί ακόμη ερωτήσεις και απαντήσεις.", "No questions and answers have been written yet.")}</Empty></div>}
    {topics.map(t => { const rows = d.items.filter((x: any) => x.topic === t); const tp = rows.filter((x: any) => x.template).length;
      return <details key={t} className="card fold" open={!!q || undefined}>
        <summary><b>{t}</b><span className="small muted">{rows.length === 1 ? L("1 ερώτηση", "1 question") : L(`${rows.length} ερωτήσεις`, `${rows.length} questions`)}{tp > 0 && (tp === 1 ? L(" · 1 πρότυπο", " · 1 starter text") : L(` · ${tp} πρότυπα`, ` · ${tp} starter texts`))}</span></summary>
        <div className="stack" style={{ marginTop: 10 }}>
          <div className="row"><span className="sp" />
            <button className="btn sm" onClick={() => navigator.clipboard?.writeText(sheet(t)).then(() => toast(L("Το φύλλο αντιγράφηκε.", "The sheet was copied.")), () => toast(L("Η αντιγραφή δεν έγινε.", "Copy failed.")))}>{L("Αντιγραφή φύλλου", "Copy the sheet")}</button>
            {d.can_edit && <button className="btn sm" onClick={() => setEdit({ topic: t, question: "", answer: "" })}>+ {L("Ερώτηση στο θέμα", "Question on this subject")}</button>}</div>
          {rows.map((x: any) => <details key={x.id} className="prev fold" open={!!q || undefined}>
            <summary><b>{x.question}</b>{x.template && <span className="pill review">{L("Πρότυπο, θέλει έλεγχο", "Starter text, to be checked")}</span>}{x.holding && <span className={"pill " + (x.expired ? "changes" : "review")}>{x.expired ? L("Προσωρινή θέση, έληξε", "Holding line, expired") : L("Προσωρινή θέση", "Holding line")}</span>}</summary>
            {x.holding && <div className="small muted" style={{ marginTop: 6 }}>{L(`Εγκρίθηκε από: ${x.approved_by}`, `Approved by: ${x.approved_by}`)}{x.valid_until ? L(` · ισχύει έως ${fmtDay(x.valid_until)}`, ` · valid until ${fmtDay(x.valid_until)}`) : L(" · χωρίς ημερομηνία λήξης", " · no end date")}</div>}
            <div lang="el" style={{ whiteSpace: "pre-wrap", margin: "8px 0" }}>{x.answer}</div>
            <div className="row"><span className="small muted">{L("Τελευταία αλλαγή", "Last changed")} {fmtDT(x.updated_at)}, {x.updated_by}</span><span className="sp" />
              {d.can_edit && <button className="btn sm" onClick={() => setEdit({ ...x })}>{L("Αλλαγή", "Edit")}</button>}
              <More label={L("Περισσότερες ενέργειες", "More actions")} items={[[L("Αντιγραφή απάντησης", "Copy the answer"), () => navigator.clipboard?.writeText(x.answer).then(() => toast(L("Αντιγράφηκε.", "Copied.")), () => toast(L("Η αντιγραφή δεν έγινε.", "Copy failed.")))], d.can_edit && [L("Διαγραφή", "Delete"), () => del(x), true]]} /></div>
          </details>)}
        </div>
      </details>; })}
    {edit && <Modal wide title={edit.id ? L("Αλλαγή ερώτησης", "Edit question") : L("Νέα ερώτηση", "New question")} onClose={() => setEdit(null)}><form className="stack" onSubmit={save}>
      <MailTools topic={edit.topic} question={edit.question} file={edit.file} onMail={m => setEdit((x: any) => ({ ...x, topic: m.topic, question: (m.ask || m.topic).slice(0, 1000) }))}
        written={!!edit.answer?.trim()}
        onDraft={t => setEdit((x: any) => x && { ...x, answer: t.slice(0, 6000) })} />
      <Field label={L("Θέμα", "Subject")}><input className="w" type="text" list="qa-topics" value={edit.topic} onChange={e => setEdit({ ...edit, topic: e.target.value })} required minLength={2} maxLength={200} />
        <datalist id="qa-topics">{d.topics.map((t: string) => <option key={t} value={t} />)}</datalist></Field>
      <Field label={L("Ερώτηση", "Question")}><input className="w" type="text" value={edit.question} onChange={e => setEdit({ ...edit, question: e.target.value })} required minLength={3} maxLength={1000} /></Field>
      <Field label={L("Απάντηση", "Answer")} opt={L("η θέση του Οργανισμού, όπως έχει συμφωνηθεί. Πρόχειρο του βοηθού αποθηκεύεται μόνο αφού ελεγχθεί.", "the Organisation's position, as agreed. An assistant's draft is saved only after it has been checked.") + (edit.answer?.includes("[να συμπληρωθεί") ? L(" Όσο μένει κενό [να συμπληρωθεί: …], η απάντηση μετρά ως πρότυπο.", " While a [να συμπληρωθεί: …] gap remains, the answer counts as a starter text.") : "")}><textarea lang="el" value={edit.answer} onChange={e => setEdit({ ...edit, answer: e.target.value })} required minLength={3} maxLength={6000} style={{ minHeight: 140 }} /></Field>
      <label className="check"><input type="checkbox" checked={!!edit.holding} onChange={e => setEdit({ ...edit, holding: e.target.checked })} /><span>{L("Προσωρινή θέση: ό,τι μπορεί να ειπωθεί μέχρι να υπάρχει η πλήρης απάντηση", "Holding line: what may be said until the full answer is ready")}</span></label>
      {edit.holding && <div className="row"><Field label={L("Εγκρίθηκε από", "Approved by")}><input type="text" value={edit.approved_by || ""} onChange={e => setEdit({ ...edit, approved_by: e.target.value })} required minLength={2} maxLength={200} /></Field>
        <Field label={L("Ισχύει έως", "Valid until")} opt={L("προαιρετικό· μετά δεν προτείνεται πια", "optional; after it the line is no longer offered")}><input type="date" value={edit.valid_until || ""} onChange={e => setEdit({ ...edit, valid_until: e.target.value })} /></Field></div>}
      <p className="small muted" style={{ margin: 0 }}>{L("Μην γράφετε στοιχεία ασθενών.", "Do not write patient details.")}</p>
      <div className="row"><span className="sp" /><button type="button" className="btn" onClick={() => setEdit(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
    </form></Modal>}
  </div>;
}

/** Fills the form from a saved Outlook e-mail and asks the assistant for a draft reply. Nothing is sent anywhere by eSocial:
 *  a person checks the draft and answers from Outlook. */
/** On the tab itself: drag the message straight from the Outlook message list, or choose a saved file. The form opens filled in. */
function MailDrop({ onFile }: { onFile: (f: File) => void }) {
  const { L } = useApp();
  const [over, setOver] = useState(false);
  return <label className="maildrop" data-over={over || undefined}
    onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); e.stopPropagation(); setOver(false); const f = e.dataTransfer.files?.[0]; if (f) onFile(f); }}>
    <b>{L("Σύρετε εδώ το email από τα Εισερχόμενα του Outlook, ή αρχείο Word ή PDF", "Drag the e-mail here from your Outlook inbox, or a Word or PDF file")}</b>
    <span className="small muted">{L("Κρατήστε το μήνυμα από τη λίστα του Outlook και αφήστε το σε αυτό το πλαίσιο. Η φόρμα ανοίγει συμπληρωμένη. Αλλιώς πατήστε εδώ για να επιλέξετε αρχείο .msg, .eml, .docx ή .pdf.", "Pick the message up in the Outlook list and let go over this box. The form opens filled in. Or click here to choose a .msg, .eml, .docx or .pdf file.")}</span>
    <input type="file" accept=".msg,.eml,.docx,.pdf" style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} onChange={e => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} /></label>;
}
/** A file let go anywhere on the tab is taken too, so that the browser does not open it instead. */
const dropOn = (take: (f: File) => void) => ({ onDragOver: (e: any) => e.preventDefault(), onDrop: (e: any) => { e.preventDefault(); const f = e.dataTransfer.files?.[0]; if (f) take(f); } });

function MailTools({ topic, question, written, file, onMail, onDraft }: { topic: string; question: string; written: boolean; file?: File | null; onMail: (m: any) => void; onDraft: (text: string) => void }) {
  const { L, err, toast } = useApp();
  const [busy, setBusy] = useState("");
  const [over, setOver] = useState(false);
  const [note, setNote] = useState("");
  const draft = async (t: string, q: string) => {
    if (written && !await ask(L("Να αντικατασταθεί το κείμενο που έχει ήδη γραφτεί με νέο πρόχειρο;", "Replace the text already written with a new draft?"))) { setBusy(""); return; }
    setBusy("draft");
    api.post("/spokes/draft", { topic: t, question: q.slice(0, 6000) }).then((r: any) => { if (!r.stub) onDraft(r.text);
      setNote(r.stub ? L("Ο βοηθός γραφής δεν έχει συνδεθεί ακόμη, γι' αυτό δεν γράφτηκε πρόχειρο. Η φόρμα συμπληρώθηκε κανονικά.", "The writing assistant is not connected yet, so no draft was written. The form was filled in as usual.")
        : r.qa + r.statements === 0 ? L("Δεν βρέθηκε συμφωνημένη απάντηση ή δήλωση για το θέμα. Το πρόχειρο έχει κενά που πρέπει να συμπληρώσετε.", "No agreed answer or statement was found on this subject. The draft has gaps for you to fill in.")
        : L(`Το πρόχειρο στηρίχτηκε σε ${r.qa} συμφωνημένες απαντήσεις και ${r.statements} δηλώσεις.`, `The draft was built on ${r.qa} agreed answers and ${r.statements} statements.`)); }).catch(err).finally(() => setBusy("")); };
  const read = (f?: File | null) => { if (!f) return;
    const fd = new FormData(); fd.append("file", f); setBusy("mail"); setNote("");
    api.post("/spokes/mail", fd).then((m: any) => { onMail(m); if (m.cut) toast(L("Το email ήταν μακρύ· κρατήθηκαν οι πρώτοι 4.000 χαρακτήρες.", "The e-mail was long; the first 4,000 characters were kept."));
      if (m.topic.trim().length >= 2 && m.question.trim().length >= 3) draft(m.topic, m.question); else setBusy(""); })
      .catch((e: any) => { setBusy(""); const why: Record<string, [string, string]> = {
        NOT_MAIL: ["Το αρχείο δεν διαβάζεται. Δεκτά: email από το Outlook (.msg, .eml), Word (.docx) και PDF.", "The file cannot be read. Accepted: an Outlook e-mail (.msg, .eml), Word (.docx) and PDF."],
        NO_TEXT: ["Το αρχείο δεν έχει κείμενο που διαβάζεται. Αν είναι σαρωμένο PDF, πληκτρολογήστε την ερώτηση.", "The file has no readable text. If it is a scanned PDF, type the question in."],
        OLD_DOC: ["Το παλιό αρχείο Word (.doc) δεν διαβάζεται. Αποθηκεύστε το ως .docx ή PDF και ξαναδοκιμάστε.", "The old Word format (.doc) cannot be read. Save it as .docx or PDF and try again."],
        LOCKED: ["Το PDF είναι κλειδωμένο με κωδικό.", "The PDF is locked with a password."],
        NO_PDF_READER: ["Η ανάγνωση PDF δεν έχει εγκατασταθεί στον διακομιστή. Ενημερώστε τον διαχειριστή.", "PDF reading is not installed on the server. Tell the administrator."] };
        const w = why[e?.message]; w ? toast(L(w[0], w[1])) : err(e); }); };
  useEffect(() => { if (file) read(file); }, [file]);   // the e-mail was chosen on the tab, before the form opened
  const ready = topic.trim().length >= 2 && question.trim().length >= 3;
  return <div className={"box info stack" + (over ? " over" : "")} style={{ gap: 8, outline: over ? "2px dashed #0A5AA0" : undefined }}
    onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); e.stopPropagation(); setOver(false); read(e.dataTransfer.files?.[0]); }}>
    <div className="row" style={{ gap: 8 }}>
      <label className="btn sm" style={{ cursor: "pointer" }}>{busy === "mail" ? "…" : L("Επιλογή αρχείου (email, Word, PDF)", "Choose a file (e-mail, Word, PDF)")}
        <input type="file" accept=".msg,.eml,.docx,.pdf" style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} disabled={!!busy} onChange={e => { read(e.target.files?.[0]); e.target.value = ""; }} /></label>
      <button type="button" className="btn sm" disabled={!ready || !!busy} onClick={() => draft(topic, question)}>{busy === "draft" ? L("Γράφεται…", "Writing…") : L("Πρόχειρη απάντηση από τον βοηθό", "Draft reply from the assistant")}</button>
    </div>
    <span className="small muted">{L("Σύρετε εδώ το μήνυμα από τα Εισερχόμενα του Outlook, ή αρχείο Word ή PDF με τις ερωτήσεις. Η φόρμα συμπληρώνεται μόνη της και ο βοηθός γράφει πρόχειρη απάντηση από τις συμφωνημένες απαντήσεις και τις δηλώσεις του Οργανισμού. Στον βοηθό πηγαίνουν μόνο το θέμα και το κείμενο της ερώτησης, όχι το όνομα ή η διεύθυνση του αποστολέα. Τα συνημμένα δεν διαβάζονται. Το eSocial δεν στέλνει τίποτα: ελέγχετε το πρόχειρο και απαντάτε από το Outlook.", "Drag the message here from your Outlook inbox, or a Word or PDF file with the questions. The form fills itself in and the assistant writes a draft reply from the Organisation's agreed answers and statements. Only the subject and the text of the question go to the assistant, not the sender's name or address. Attachments are not read. eSocial sends nothing: you check the draft and reply from Outlook.")}</span>
    {note && <span className="small" role="status"><b>{note}</b></span>}
  </div>;
}

const EST: Record<string, [string, string, string]> = { open: ["Ανοιχτό", "Open", "review"], answered: ["Απαντήθηκε", "Answered", "approved"], declined: ["Δεν απαντήθηκε", "Declined", "draft"] };

/** Journalists' questions and the time an answer is due. Contact details stay with the people who work the desk. */
function Enquiries() {
  const { L, err, toast } = useApp();
  const [d, setD] = useState<any>(null);
  const [status, setStatus] = useState("open");
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<any>(null);
  const [tone, setTone] = useState("");
  const [shown, setShown] = useState<number | null>(null);
  const [mine, setMine] = useState(false);
  const [people, setPeople] = useState<any[] | null>(null);   // the journalists list, when it is open
  const [note, setNote] = useState("");
  const load = () => api.get(`/enquiries?status=${status}&tone=${tone}&mine=${mine}&q=${encodeURIComponent(q)}`).then(setD).catch(err);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [status, q, tone, mine]);
  useEffect(() => { setNote(""); }, [shown]);
  /** One change to a saved enquiry, without opening the form. */
  const put = (x: any, extra: any) => api.put(`/enquiries/${x.id}`, { journalist: x.journalist, outlet: x.outlet, contact: x.contact, topic: x.topic, question: x.question, deadline: x.deadline, status: x.status, answer: x.answer, draft: x.draft, tone: null, ...extra }).then(load).catch(err);
  const addNote = (x: any) => { if (note.trim().length < 2) return; api.post(`/enquiries/${x.id}/notes`, { text: note.trim() }).then(() => { setNote(""); load(); }).catch(err); };
  if (!d) return <p role="status">…</p>;
  const save = (e: any) => { e.preventDefault();
    const body = { journalist: edit.journalist || "", outlet: edit.outlet || "", contact: edit.contact || "", topic: edit.topic, question: edit.question, deadline: edit.deadline ? new Date(edit.deadline).toISOString() : null, status: edit.status || "open", answer: edit.answer || "", draft: edit.draft || "", received_at: edit.id ? null : edit.received_at || null, tone: edit.tone || "" };
    (edit.id ? api.put(`/enquiries/${edit.id}`, body) : api.post("/enquiries", body)).then(() => { setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); load(); }).catch(err); };
  const del = async (x: any) => { if (await ask(L(`Διαγραφή του ερωτήματος για «${x.topic}»;`, `Delete the enquiry on “${x.topic}”?`))) api.del(`/enquiries/${x.id}`).then(load).catch(err); };
  const open = (x: any) => setEdit({ ...x, deadline: toLocalInput(x.deadline) });
  const GRP: Record<string, [string, string]> = { a: ["Εκπρόθεσμα", "Overdue"], b: ["Λήγουν μέσα σε 24 ώρες", "Due within 24 hours"], c: ["Αργότερα", "Later"], d: ["Χωρίς προθεσμία", "No deadline"] };
  const grp = (x: any) => { if (!x.deadline) return "d"; const h = (new Date(x.deadline).getTime() - Date.now()) / 3600000; return h < 0 ? "a" : h < 24 ? "b" : "c"; };
  const enqFile = (f: File) => setEdit((x: any) => x ? { ...x, file: f } : { topic: "", question: "", status: "open", deadline: "", file: f });
  return <div className="stack" {...dropOn(enqFile)}>
    <div className="card stack">
      <p className="muted" style={{ margin: 0 }}>{L(`Ανοιχτά ${d.open} · εκπρόθεσμα ${d.overdue} · λήγουν μέσα σε 24 ώρες ${d.due_24h}`, `Open ${d.open} · overdue ${d.overdue} · due within 24 hours ${d.due_24h}`)}</p>
      <div className="row"><div className="seg" role="group" aria-label={L("Κατάσταση", "Status")}>{[["open", L("Ανοιχτά", "Open")], ["answered", L("Απαντημένα", "Answered")], ["declined", L("Χωρίς απάντηση", "Declined")], ["all", L("Όλα", "All")]].map(([k, lab]) => <button key={k} aria-pressed={status === k} onClick={() => setStatus(k)}>{lab}</button>)}</div>
        <input className="w" style={{ maxWidth: 220 }} value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση", "Search")} aria-label={L("Αναζήτηση στα ερωτήματα", "Search the enquiries")} />
        <ToneFilter value={tone} onChange={setTone} />
        <label className="check" style={{ padding: 0, alignItems: "center" }}><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} /><span>{L("Μόνο όσα χειρίζομαι", "Only mine")}</span></label>
        <button className="btn" aria-pressed={!!people} onClick={() => people ? setPeople(null) : api.get("/enquiries/journalists").then((r: any) => setPeople(r.items)).catch(err)}>{L("Δημοσιογράφοι", "Journalists")}</button>
        <span className="sp" /><button className="btn p" onClick={() => setEdit({ topic: "", question: "", status: "open", deadline: "" })}>+ {L("Νέο ερώτημα", "New enquiry")}</button></div>
    </div>
    {people && <div className="card stack"><div className="row"><b>{L("Δημοσιογράφοι και μέσα που έχουν ρωτήσει", "Journalists and outlets that have asked")} ({people.length})</b><span className="sp" /><button className="btn sm" onClick={() => setPeople(null)}>{L("Κλείσιμο", "Close")}</button></div>
      <span className="small muted">{L("Η λίστα βγαίνει από τα ερωτήματα που έχουν καταγραφεί· δεν κρατιέται χωριστό αρχείο. Όταν το όνομα και τα στοιχεία σβηστούν από ένα παλιό ερώτημα, φεύγουν και από εδώ. Πατήστε μια γραμμή για να δείτε τα ερωτήματά του.", "The list is built from the logged enquiries; no separate record is kept. When the name and contact details are erased from an old enquiry, they go from here too. Click a row to see that person's enquiries.")}</span>
      {people.length === 0 ? <Empty>{L("Κανένα ερώτημα με όνομα ή μέσο ακόμη.", "No enquiry with a name or outlet yet.")}</Empty> : <table className="t resp rows">
        <thead><tr><th>{L("Δημοσιογράφος", "Journalist")}</th><th>{L("Μέσο", "Outlet")}</th><th>{L("Επικοινωνία", "Contact")}</th><th>{L("Ερωτήματα", "Enquiries")}</th><th>{L("Τελευταίο", "Latest")}</th><th>{L("Θέματα", "Subjects")}</th></tr></thead>
        <tbody>{people.map((j: any, i: number) => <tr key={i} className="pick" onClick={() => { setQ(j.journalist || j.outlet); setStatus("all"); setPeople(null); }}>
          <td data-l={L("Δημοσιογράφος", "Journalist")}>{j.journalist || "–"}</td><td data-l={L("Μέσο", "Outlet")}>{j.outlet || "–"}</td><td data-l={L("Επικοινωνία", "Contact")}>{j.contact || "–"}</td>
          <td data-l={L("Ερωτήματα", "Enquiries")}><span>{j.n}{j.open > 0 && <span className="pill review" style={{ marginLeft: 6 }}>{L(`${j.open} ανοιχτά`, `${j.open} open`)}</span>}</span></td>
          <td data-l={L("Τελευταίο", "Latest")} style={{ whiteSpace: "nowrap" }}>{fmtDT(j.last)}</td><td data-l={L("Θέματα", "Subjects")}>{j.topics.join(", ")}</td></tr>)}</tbody></table>}</div>}
    <MailDrop onFile={enqFile} />
    {d.items.length === 0 && <div className="card"><Empty>{L("Κανένα ερώτημα εδώ.", "No enquiries here.")}</Empty></div>}
    {d.items.length > 0 && <div className="card stack"><table className="t resp rows">
      <thead><tr><th>{L("Από", "From")}</th><th>{L("Ήρθε", "Received")}</th><th>{L("Θέμα", "Subject")}</th><th>{L("Τόνος", "Tone")}</th><th>{L("Προθεσμία", "Due")}</th><th>{L("Κατάσταση", "Status")}</th></tr></thead>
      <tbody>{d.items.map((x: any, i: number) => { const on = shown === x.id || !!q; const g = grp(x), head = status === "open" && (i === 0 || grp(d.items[i - 1]) !== g); return [
        head && <tr key={"g" + g} className="grp"><td colSpan={6}>{L(GRP[g][0], GRP[g][1])}</td></tr>,
        <tr key={x.id} className="pick" data-open={on || undefined} onClick={() => setShown(shown === x.id ? null : x.id)}>
          <td data-l={L("Από", "From")}><span>{x.journalist || x.outlet || "–"}{x.journalist && x.outlet && <><br /><span className="small muted">{x.outlet}</span></>}</span></td>
          <td data-l={L("Ήρθε", "Received")} style={{ whiteSpace: "nowrap" }}>{fmtDT(x.received_at)}</td>
          <td data-l={L("Θέμα", "Subject")}><span><button type="button" className="rowbtn" aria-expanded={on} onClick={e => { e.stopPropagation(); setShown(shown === x.id ? null : x.id); }}>{x.topic}</button>{x.status === "open" && x.draft && <span className="small muted"> · {L("υπάρχει πρόχειρη απάντηση", "a draft reply is waiting")}</span>}</span></td>
          <td data-l={L("Τόνος", "Tone")}><TonePill r={x} /></td>
          <td data-l={L("Προθεσμία", "Due")}><span>{x.deadline ? fmtDT(x.deadline) : "–"}{x.status === "open" && x.deadline && <><br /><Left at={x.deadline} /></>}</span></td>
          <td data-l={L("Κατάσταση", "Status")}><span><span className={"pill " + EST[x.status][2]}>{L(EST[x.status][0], EST[x.status][1])}</span>{x.owner && <><br /><span className="small muted">{x.owner.name}</span></>}</span></td></tr>,
        on && <tr key={x.id + "d"} className="detail"><td colSpan={6}><div className="stack">
          <div className="small muted">{[x.journalist, x.outlet, x.contact].filter(Boolean).join(" · ") || L("Χωρίς στοιχεία δημοσιογράφου", "No journalist details")}</div>
          <div style={{ whiteSpace: "pre-wrap" }}>{x.question}</div>
          {x.status === "open" && <Related id={x.id} />}
          <div className="row" style={{ gap: 6 }}><label className="small" htmlFor={"own" + x.id}><b>{L("Το χειρίζεται", "Handled by")}</b></label>
            <select id={"own" + x.id} value={x.owner?.id || 0} onChange={e => put(x, { owner_id: Number(e.target.value) })}><option value={0}>{L("Κανείς ακόμη", "Nobody yet")}</option>{d.desk.map((u: any) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>
            {x.owner?.id !== d.me && <button className="btn sm" onClick={() => put(x, { owner_id: d.me })}>{L("Το αναλαμβάνω", "I'll take it")}</button>}</div>
          <div className="stack" style={{ gap: 6 }}><b className="small">{L("Εσωτερικές σημειώσεις", "Internal notes")} ({x.notes.length})</b>
            {x.notes.length > 0 && <ul className="notes">{x.notes.map((n: any, i: number) => <li key={i}><span className="small muted">{fmtDT(n.at)} · {n.by}</span><br />{n.text}</li>)}</ul>}
            <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}><input className="w" type="text" value={note} onChange={e => setNote(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); addNote(x); } }} maxLength={2000} placeholder={L("Πού βρίσκεται η απάντηση; π.χ. ζητήθηκαν στοιχεία από…", "Where does the answer stand? e.g. figures requested from…")} aria-label={L("Νέα εσωτερική σημείωση", "New internal note")} />
              <button className="btn sm" disabled={note.trim().length < 2} onClick={() => addNote(x)}>{L("Προσθήκη", "Add")}</button></div>
            <span className="small muted">{L("Οι σημειώσεις μένουν στο eSocial και δεν στέλνονται πουθενά. Μην γράφετε στοιχεία ασθενών.", "Notes stay in eSocial and are sent nowhere. Do not write patient details.")}</span></div>
          {x.answer && <div className="box info" style={{ whiteSpace: "pre-wrap" }}><span className="small muted">{L("Απάντηση", "Answer")}{x.closed_at && `, ${fmtDT(x.closed_at)}, ${x.closed_by}`}</span><br />{x.answer}</div>}
          <div className="row" style={{ gap: 6 }}><span className="sp" />{x.status === "open" && <button className="btn sm g" onClick={() => setEdit({ ...x, deadline: toLocalInput(x.deadline), status: "answered" })}>{L("Απαντήθηκε", "Answered")}</button>}
            <button className="btn sm" onClick={() => open(x)}>{L("Αλλαγή", "Edit")}</button>
            <More label={L("Περισσότερες ενέργειες", "More actions")} items={[x.status === "open" && [L("Κλείσιμο χωρίς απάντηση", "Close without an answer"), async () => { if (await ask(L(`Να κλείσει χωρίς απάντηση το ερώτημα για «${x.topic}»;`, `Close the enquiry on “${x.topic}” without an answer?`))) put(x, { status: "declined" }); }],
              x.status !== "open" && [L("Άνοιγμα ξανά", "Open again"), () => put(x, { status: "open" })], [L("Διαγραφή", "Delete"), () => del(x), true]]} /></div>
        </div></td></tr>]; })}</tbody></table>
      <p className="small muted" style={{ margin: 0 }}>{L(...TONE_NOTE)}</p></div>}
    {edit && <Modal wide title={edit.id ? L("Ερώτημα δημοσιογράφου", "Journalist's enquiry") : L("Νέο ερώτημα δημοσιογράφου", "New journalist's enquiry")} onClose={() => setEdit(null)}><form className="stack" onSubmit={save}>
      <MailTools topic={edit.topic} question={edit.question} file={edit.file} onMail={m => setEdit((x: any) => ({ ...x, journalist: m.journalist, outlet: m.outlet, contact: m.contact, topic: m.topic, question: m.question, received_at: m.received_at }))}
        written={!!edit.draft?.trim()}
        onDraft={t => setEdit((x: any) => x && { ...x, draft: t.slice(0, 8000) })} />
      {!edit.id && edit.received_at && <span className="small muted">{L("Ημερομηνία του email", "Date of the e-mail")}: {fmtDT(edit.received_at)}</span>}
      <div className="row"><Field label={L("Δημοσιογράφος", "Journalist")} opt={L("προαιρετικό", "optional")}><input type="text" value={edit.journalist || ""} onChange={e => setEdit({ ...edit, journalist: e.target.value })} maxLength={200} /></Field>
        <Field label={L("Μέσο", "Outlet")} opt={L("προαιρετικό", "optional")}><input type="text" value={edit.outlet || ""} onChange={e => setEdit({ ...edit, outlet: e.target.value })} maxLength={200} /></Field>
        <Field label={L("Τηλέφωνο ή email", "Phone or e-mail")} opt={L("προαιρετικό", "optional")}><input type="text" value={edit.contact || ""} onChange={e => setEdit({ ...edit, contact: e.target.value })} maxLength={200} /></Field></div>
      <div className="row"><Field label={L("Θέμα", "Subject")}><input type="text" value={edit.topic} onChange={e => setEdit({ ...edit, topic: e.target.value })} required minLength={2} maxLength={200} /></Field>
        <Field label={L("Προθεσμία απάντησης", "Answer due by")} opt={L("προαιρετικό", "optional")}><input type="datetime-local" value={edit.deadline || ""} onChange={e => setEdit({ ...edit, deadline: e.target.value })} /></Field>
        <Field label={L("Κατάσταση", "Status")}><select value={edit.status || "open"} onChange={e => setEdit({ ...edit, status: e.target.value })}>{Object.keys(EST).map(k => <option key={k} value={k}>{L(EST[k][0], EST[k][1])}</option>)}</select></Field>
        <ToneField value={edit.tone} onChange={v => setEdit({ ...edit, tone: v })} /></div>
      <Field label={L("Τι ρωτά", "What is asked")}><textarea value={edit.question} onChange={e => setEdit({ ...edit, question: e.target.value })} required minLength={3} maxLength={4000} style={{ minHeight: 90 }} /></Field>
      <Field label={L("Πρόχειρη απάντηση", "Draft reply")} opt={L("για έλεγχο· δεν έχει σταλεί", "to be checked; not sent")}><textarea lang="el" value={edit.draft || ""} onChange={e => setEdit({ ...edit, draft: e.target.value })} maxLength={8000} style={{ minHeight: 200 }} /></Field>
      {edit.draft?.trim() && <div className="row" style={{ gap: 6 }}>
        <button type="button" className="btn sm" onClick={() => navigator.clipboard?.writeText(edit.draft).then(() => toast(L("Το πρόχειρο αντιγράφηκε. Επικολλήστε το στην απάντησή σας στο Outlook.", "The draft was copied. Paste it into your reply in Outlook.")), () => toast(L("Η αντιγραφή δεν έγινε.", "Copy failed.")))}>{L("Αντιγραφή πρόχειρου", "Copy the draft")}</button>
        <button type="button" className="btn sm" onClick={() => setEdit({ ...edit, answer: edit.draft.split("ΣΗΜΕΙΩΣΗ ΓΙΑ ΤΟ ΓΡΑΦΕΙΟ ΤΥΠΟΥ")[0].trim().slice(0, 6000), status: "answered" })}>{L("Στάλθηκε έτσι: καταχώριση ως απάντηση", "Sent as is: record as the answer")}</button></div>}
      <Field label={L("Τι απαντήθηκε", "What was answered")} opt={edit.status === "answered" ? undefined : L("συμπληρώνεται όταν απαντηθεί", "filled in once answered")}><textarea lang="el" value={edit.answer || ""} onChange={e => setEdit({ ...edit, answer: e.target.value })} required={edit.status === "answered"} maxLength={6000} style={{ minHeight: 90 }} /></Field>
      <p className="small muted" style={{ margin: 0 }}>{L("Μην γράφετε στοιχεία ασθενών. Το όνομα και τα στοιχεία επικοινωνίας του δημοσιογράφου σβήνονται μόνα τους όταν περάσει ο χρόνος διατήρησης από το κλείσιμο.", "Do not write patient details. The journalist's name and contact details are erased by themselves once the retention period has passed since closing.")}</p>
      <div className="row"><span className="sp" /><button type="button" className="btn" onClick={() => setEdit(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
    </form></Modal>}
  </div>;
}

/** One subject on one screen, for the day it runs hot: what is being said, what was asked, what was said and what is agreed. */
function Topic() {
  const { L, err, toast } = useApp();
  const [q, setQ] = useState(() => { try { return sessionStorage.getItem("esocial.topic") || ""; } catch { return ""; } });
  const [days, setDays] = useState(30);
  const [d, setD] = useState<any>(null);
  const [topics, setTopics] = useState<string[]>([]);
  useEffect(() => { api.get("/qa").then((r: any) => setTopics(r.topics)).catch(() => {}); }, []);
  useEffect(() => { if (q.trim().length < 2) { setD(null); return; }
    const t = setTimeout(() => { try { sessionStorage.setItem("esocial.topic", q); } catch { /* private window */ } api.get(`/spokes/topic?days=${days}&q=${encodeURIComponent(q.trim())}`).then(setD).catch(err); }, 350); return () => clearTimeout(t); }, [q, days]);
  const copy = (t: string) => navigator.clipboard?.writeText(t).then(() => toast(L("Αντιγράφηκε.", "Copied.")), () => toast(L("Η αντιγραφή δεν έγινε.", "Copy failed.")));
  return <div className="stack">
    <div className="card stack">
      <div className="row"><input className="w" style={{ maxWidth: 320 }} type="text" list="topic-list" value={q} onChange={e => setQ(e.target.value)} placeholder={L("Θέμα, π.χ. ΤΑΕΠ, απεργία, λίστες αναμονής", "Subject, e.g. A&E, strike, waiting lists")} aria-label={L("Θέμα", "Subject")} autoFocus />
        <datalist id="topic-list">{topics.map(t => <option key={t} value={t} />)}</datalist>
        <div className="seg" role="group" aria-label={L("Περίοδος αναφορών", "Period for mentions")}>{[7, 30, 90].map(n => <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{L(`${n} ημέρες`, `${n} days`)}</button>)}</div></div>
      {!d && <span className="small muted">{L("Γράψτε μια λέξη του θέματος. Βλέπετε μαζί τι γράφεται, τι ρώτησαν οι δημοσιογράφοι, τι έχει δηλωθεί και τι έχει συμφωνηθεί.", "Type a word of the subject. You see together what is being said, what journalists asked, what was stated and what is agreed.")}</span>}
    </div>
    {d && <>
      <div className="card"><div className="kpis">
        <div className="kpi"><span className="small muted">{L("Αναφορές και ειδήσεις", "Mentions and news")}</span><b>{d.total}</b><span className="small muted">{L(`τελευταίες ${d.days} ημέρες`, `last ${d.days} days`)}</span></div>
        {TONE.map(([k, el, en, col]) => <div className="kpi" key={k}><span className="small muted">{L(el, en)}</span><b style={{ color: col }}>{d.tone[k]}</b></div>)}
        {d.can_edit && <div className="kpi"><span className="small muted">{L("Ερωτήματα δημοσιογράφων", "Journalists' enquiries")}</span><b>{d.enquiries.length}</b><span className="small muted">{L(`ανοιχτά ${d.enquiries.filter((e: any) => e.status === "open").length}`, `open ${d.enquiries.filter((e: any) => e.status === "open").length}`)}</span></div>}
      </div></div>
      <div className="card stack"><b>{L("Τι έχει συμφωνηθεί", "What is agreed")} ({d.qa.length})</b>
        {d.qa.length === 0 ? <Empty>{L("Καμία συμφωνημένη απάντηση ή προσωρινή θέση για το θέμα.", "No agreed answer or holding line on this subject.")}</Empty>
          : d.qa.map((x: any) => <div key={x.id} className="rel"><div className="row" style={{ gap: 6, flexWrap: "nowrap", alignItems: "flex-start" }}><span style={{ flex: 1, minWidth: 0 }}><b>{x.question}</b>{x.holding && <span className="pill review" style={{ marginLeft: 6 }}>{L("Προσωρινή θέση", "Holding line")}</span>}</span><button type="button" className="btn sm" onClick={() => copy(x.answer)}>{L("Αντιγραφή", "Copy")}</button></div><div style={{ whiteSpace: "pre-wrap" }}>{x.answer}</div></div>)}</div>
      <div className="card stack"><b>{L("Τι έχει δηλωθεί", "What was stated")} ({d.statements.length})</b>
        {d.statements.length === 0 ? <Empty>{L("Καμία δήλωση για το θέμα.", "No statement on this subject.")}</Empty>
          : d.statements.map((x: any) => <div key={x.id} className="rel"><div className="row" style={{ gap: 6, flexWrap: "nowrap", alignItems: "flex-start" }}><span style={{ flex: 1, minWidth: 0 }}><span className="small muted">{fmtDay(x.said_on)}{x.outlet && " · " + x.outlet}{x.speaker && " · " + x.speaker}</span><br /><b>{x.topic}</b></span><button type="button" className="btn sm" onClick={() => copy(x.text)}>{L("Αντιγραφή", "Copy")}</button></div><div className="clamp" style={{ whiteSpace: "pre-wrap" }}>{x.text}</div></div>)}</div>
      {d.can_edit && <div className="card stack"><div className="row"><b>{L("Τι ρώτησαν οι δημοσιογράφοι", "What journalists asked")} ({d.enquiries.length})</b><span className="sp" /><a className="btn sm" href="#/spokes/enq">{L("Στα ερωτήματα", "To the enquiries")}</a></div>
        {d.enquiries.length === 0 ? <Empty>{L("Κανένα ερώτημα για το θέμα.", "No enquiry on this subject.")}</Empty>
          : <ul className="plain">{d.enquiries.map((e: any) => <li key={e.id}><b>{e.topic}</b>{e.outlet && <span className="small muted"> · {e.outlet}</span>}{e.owner && <span className="small muted"> · {e.owner}</span>} <span className={"pill " + EST[e.status][2]}>{L(EST[e.status][0], EST[e.status][1])}</span>{e.status === "open" && e.deadline && <> <Left at={e.deadline} /></>}</li>)}</ul>}</div>}
      <div className="card stack"><b>{L("Τι γράφεται", "What is being said")} ({d.total})</b>
        {d.total > d.items.length && <span className="small muted">{L(`Φαίνονται οι ${d.items.length} πιο πρόσφατες.`, `The ${d.items.length} most recent are shown.`)}</span>}
        {d.items.length === 0 ? <Empty>{L("Καμία αναφορά με αυτή τη λέξη στην περίοδο.", "No mention with this word in the period.")}</Empty>
          : d.items.map((r: any) => <div key={r.id} className="prev"><div className="small muted">{fmtDT(r.received_at)}{r.author && " · " + r.author} <TonePill r={r} /></div><div className="txt" style={{ margin: "4px 0" }}>{r.text}</div>
            <div className="row" style={{ gap: 6 }}>{r.url && <a className="btn sm" href={r.url} target="_blank" rel="noopener noreferrer">{L("Άνοιγμα", "Open")}</a>}<a className="btn sm" href={`#/listen/${r.id}`}>{L("Στην Παρακολούθηση αναφορών", "In Listening")}</a></div></div>)}</div>
    </>}
  </div>;
}

export function Spokes({ arg }: { arg?: string }) {
  const { L, can } = useApp();
  const tabs: [string, string][] = [["brief", L("Ενημέρωση", "Briefing")], ["topic", L("Εικόνα θέματος", "Subject view")], ["st", L("Δηλώσεις", "Statements")], ["qa", L("Ερωτήσεις και απαντήσεις", "Questions and answers")]];
  if (can("spokes.edit")) tabs.push(["enq", L("Ερωτήματα δημοσιογράφων", "Journalists' enquiries")]);
  tabs.push(["bn", L("Σημείωμα ΔΣ", "Board note")]);
  const tab = tabs.some(t => t[0] === arg) ? arg! : "brief";
  const setTab = (k: string) => { location.hash = "#/spokes" + (k === "brief" ? "" : "/" + k); };
  useEffect(() => { document.querySelector(".ptabs button[aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "center" }); }, [tab]);
  return <div className="stack">
    <div className="ptabs" role="group" aria-label={L("Προβολή", "View")}>{tabs.map(([k, lab]) => <button key={k} aria-pressed={tab === k} onClick={() => setTab(k)}>{lab}</button>)}</div>
    {tab === "brief" && <Briefing onTab={setTab} />}{tab === "st" && <Statements />}{tab === "qa" && <Qa />}{tab === "enq" && <Enquiries />}{tab === "topic" && <Topic />}{tab === "bn" && <BoardNotes />}
  </div>;
}
