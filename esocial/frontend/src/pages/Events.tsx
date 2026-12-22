import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDate, fmtDay, fmtDT, fmtTime, fsz, toLocalInput, useApp } from "../ctx";
import { ask, Empty, Field, Modal, Thumb } from "../ui";

/** Events of the Organisation: the register, what has to be done, who is invited and what came of it. Spokesperson and Marketing only. */
export const EV_KIND: Record<string, [string, string]> = {
  inaug: ["Εγκαίνια", "Inauguration"], donation: ["Τελετή δωρεάς", "Donation ceremony"], press: ["Δημοσιογραφική διάσκεψη", "Press conference"],
  seminar: ["Ημερίδα, σεμινάριο ή συνέδριο", "Seminar or conference"], awareness: ["Ημέρα ευαισθητοποίησης", "Awareness day"], visit: ["Επίσκεψη", "Visit"], other: ["Άλλη εκδήλωση", "Other event"] };
const EV_STATUS: Record<string, [string, string, string]> = { planned: ["Προγραμματισμένη", "Planned", "scheduled"], done: ["Έγινε", "Held", "approved"], cancelled: ["Ακυρώθηκε", "Cancelled", "failed"] };
const GUEST: Record<string, [string, string]> = { invited: ["Προσκλήθηκε", "Invited"], yes: ["Θα έρθει", "Coming"], no: ["Δεν θα έρθει", "Not coming"], came: ["Παρευρέθηκε", "Attended"] };
const TONE: Record<string, [string, string]> = { pos: ["Θετικές", "Positive"], neu: ["Ουδέτερες", "Neutral"], neg: ["Αρνητικές", "Negative"], none: ["Χωρίς εκτίμηση", "Not rated"] };
const BLANK = { title: "", kind: "other", starts_at: "", ends_at: "", place: "", unit_key: "shso", organiser: "", speaker: "", notes: "", keywords: "", status: "planned", attendees: null as any[] | null };
const toIso = (v: string) => v ? new Date(v).toISOString() : null;

export function StatusPill({ s }: { s: string }) {
  const { L } = useApp(); const x = EV_STATUS[s] || EV_STATUS.planned;
  return <span className={"pill " + x[2]}>{L(x[0], x[1])}</span>;
}

function EventForm({ start, onClose, onSaved }: { start: any; onClose: () => void; onSaved: (e: any) => void }) {
  const { L, B, meta, err } = useApp();
  const [d, setD] = useState({ ...BLANK, ...start, starts_at: toLocalInput(start.starts_at), ends_at: toLocalInput(start.ends_at) });
  const set = (p: any) => setD((x: any) => ({ ...x, ...p }));
  const ready = d.title.trim().length >= 3 && d.starts_at && (!d.ends_at || d.ends_at >= d.starts_at);
  const save = () => {
    const body: any = { title: d.title, kind: d.kind, starts_at: toIso(d.starts_at), ends_at: toIso(d.ends_at), place: d.place, unit_key: d.unit_key, organiser: d.organiser, speaker: d.speaker, notes: d.notes, keywords: d.keywords, status: d.status };
    if (!d.id && d.attendees?.length) body.attendees = d.attendees;
    (d.id ? api.put(`/events/${d.id}`, body) : api.post("/events", body)).then(onSaved).catch(err);
  };
  return <Modal wide title={d.id ? L("Στοιχεία εκδήλωσης", "Event details") : L("Νέα εκδήλωση", "New event")} onClose={onClose}>
    <div className="stack" style={{ gap: 10 }}>
      {!d.id && start.title && <div className="box info">{L("Τα πεδία συμπληρώθηκαν από την πρόσκληση του Outlook. Ελέγξτε τα πριν αποθηκεύσετε.", "The fields were filled in from the Outlook invitation. Check them before you save.")}
        {d.attendees?.length ? " " + L(`Θα προστεθούν ${d.attendees.length} προσκεκλημένοι από την πρόσκληση.`, `${d.attendees.length} guests from the invitation will be added.`) : ""}</div>}
      <Field label={L("Τίτλος", "Title")}><input autoFocus value={d.title} maxLength={300} onChange={e => set({ title: e.target.value })} /></Field>
      <div className="grid evform">
        <Field label={L("Είδος", "Kind")}><select value={d.kind} onChange={e => set({ kind: e.target.value })}>{Object.entries(EV_KIND).map(([k, v]) => <option key={k} value={k}>{L(...v)}</option>)}</select></Field>
        <Field label={L("Αφορά", "For")}><select value={d.unit_key} onChange={e => set({ unit_key: e.target.value })}>{meta.units.map((u: any) => <option key={u.key} value={u.key}>{B(u)}</option>)}</select></Field>
        <Field label={L("Έναρξη", "Starts")}><input type="datetime-local" value={d.starts_at} onChange={e => set({ starts_at: e.target.value })} /></Field>
        <Field label={L("Λήξη", "Ends")} opt={L("προαιρετικό", "optional")}><input type="datetime-local" value={d.ends_at} min={d.starts_at} onChange={e => set({ ends_at: e.target.value })} /></Field>
        <Field label={L("Χώρος", "Venue")}><input value={d.place} maxLength={300} onChange={e => set({ place: e.target.value })} /></Field>
        <Field label={L("Διοργανωτής", "Organiser")} opt={L("προαιρετικό", "optional")}><input value={d.organiser} maxLength={200} onChange={e => set({ organiser: e.target.value })} /></Field>
        <Field label={L("Ποιος μιλά για τον Οργανισμό", "Who speaks for the Organisation")} opt={L("προαιρετικό", "optional")}><input value={d.speaker} maxLength={200} onChange={e => set({ speaker: e.target.value })} /></Field>
        {d.id && <Field label={L("Κατάσταση", "Status")}><select value={d.status} onChange={e => set({ status: e.target.value })}>{Object.entries(EV_STATUS).map(([k, v]) => <option key={k} value={k}>{L(v[0], v[1])}</option>)}</select></Field>}
      </div>
      <Field label={L("Σημειώσεις", "Notes")} opt={L("προαιρετικό", "optional")}><textarea rows={3} value={d.notes} maxLength={6000} onChange={e => set({ notes: e.target.value })} /></Field>
      <Field label={L("Λέξεις για την παρακολούθηση αναφορών", "Words for listening")} opt={L("χωρισμένες με κόμμα· με αυτές βρίσκεται τι γράφτηκε για την εκδήλωση", "comma separated; they find what was written about the event")}>
        <input value={d.keywords} maxLength={300} placeholder={L("π.χ. νευρολογική κλινική, stroke unit", "e.g. neurology clinic, stroke unit")} onChange={e => set({ keywords: e.target.value })} /></Field>
      {d.ends_at && d.ends_at < d.starts_at && <div className="box err">{L("Η λήξη είναι πριν από την έναρξη.", "The end is before the start.")}</div>}
      <div className="row"><span className="sp" /><button className="btn" onClick={onClose}>{L("Ακύρωση", "Cancel")}</button><button className="btn p" disabled={!ready} onClick={save}>{L("Αποθήκευση", "Save")}</button></div>
    </div>
  </Modal>;
}

export function Events({ arg }: { arg?: string }) {
  return arg ? <EventPage id={Number(arg)} /> : <EventList />;
}

function EventList() {
  const { L, B, lang, meta, can, err, toast } = useApp();
  const [when, setWhen] = useState<"upcoming" | "past">("upcoming");
  const [rows, setRows] = useState<any[] | null>(null);
  const [form, setForm] = useState<any>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const edit = can("events.edit");
  const load = () => api.get("/events?when=" + when).then(setRows).catch(err);
  useEffect(() => { load(); }, [when]);
  const read = (f?: File | null) => {
    if (!f || busy) return;
    const fd = new FormData(); fd.append("file", f); setBusy(true);
    api.post("/events/mail", fd).then((m: any) => { setBusy(false); setForm({ ...m, _file: f });
      if (!m.is_meeting) toast(L("Το αρχείο δεν είναι πρόσκληση σε συνάντηση: συμπληρώστε ημερομηνία και χώρο.", "The file is not a meeting invitation: fill in the date and venue.")); })
      .catch((e: any) => { setBusy(false); e?.message === "NOT_MAIL" ? toast(L("Το αρχείο δεν διαβάζεται. Δεκτά: πρόσκληση ή email από το Outlook (.msg, .eml).", "The file cannot be read. Accepted: an invitation or e-mail from Outlook (.msg, .eml).")) : err(e); });
  };
  const attach = (id: number, f: File): Promise<number> => { const fd = new FormData(); fd.append("file", f); return api.post(`/events/${id}/files`, fd).then((r: any) => r.added as number).catch(() => 0); };
  // Several invitations at once: each is saved as an event straight away. Past ones are saved as held; one already in the register is skipped.
  const many = async (files: File[]) => {
    if (busy) return; setBusy(true);
    let added = 0, skipped = 0, bad = 0, nfiles = 0;
    try {
      const have = new Map<string, number>([...(await api.get("/events?when=upcoming")), ...(await api.get("/events?when=past"))].map((x: any) => [x.title + "|" + x.starts_at, x.id]));
      for (const f of files) {
        try {
          const fd = new FormData(); fd.append("file", f);
          const m: any = await api.post("/events/mail", fd);
          if (!m.starts_at || (m.title || "").trim().length < 3) { bad++; continue; }
          const key = m.title + "|" + m.starts_at;
          let id = have.get(key);
          if (id) skipped++;
          else { id = (await api.post("/events", { title: m.title, kind: m.kind, starts_at: m.starts_at, ends_at: m.ends_at, place: m.place, organiser: m.organiser, notes: m.notes, attendees: m.attendees,
            status: new Date(m.starts_at) < new Date() ? "done" : "planned" })).id as number;
            have.set(key, id); added++; }
          nfiles += await attach(id!, f);   // the invitation's attachments go to the event's folder in the library, also for an event already there
        } catch { bad++; }
      }
    } catch (e) { err(e); }
    setBusy(false); load();
    toast(L(`Καταχωρίστηκαν ${added} εκδηλώσεις.`, `${added} events saved.`) + (skipped ? " " + L(`${skipped} υπήρχαν ήδη.`, `${skipped} were already there.`) : "") + (nfiles ? " " + L(`${nfiles} συνημμένα μπήκαν στη βιβλιοθήκη.`, `${nfiles} attachments went to the library.`) : "") + (bad ? " " + L(`${bad} αρχεία δεν ήταν πρόσκληση με ημερομηνία.`, `${bad} files were not an invitation with a date.`) : ""));
  };
  const take = (list?: FileList | null) => { const fs = Array.from(list || []); if (fs.length > 1) many(fs); else read(fs[0]); };
  const unit = (k: string) => { const u = meta.units.find((x: any) => x.key === k); return u ? B(u) : k; };
  const day = (iso: string) => new Date(iso).toLocaleDateString(lang === "el" ? "el-GR" : "en-GB", { weekday: "long" });
  return <div className="stack" onDragOver={e => { if (edit) e.preventDefault(); }} onDrop={e => { if (edit) { e.preventDefault(); take(e.dataTransfer.files); } }}>
    <div className="row">
      <div className="seg" role="group" aria-label={L("Περίοδος", "Period")}>
        <button aria-pressed={when === "upcoming"} onClick={() => setWhen("upcoming")}>{L("Επόμενες", "Upcoming")}</button>
        <button aria-pressed={when === "past"} onClick={() => setWhen("past")}>{L("Προηγούμενες", "Past")}</button></div>
      <span className="sp" />
      {edit && <button className="btn p" onClick={() => setForm({})}>{L("+ Νέα εκδήλωση", "+ New event")}</button>}
    </div>
    {edit && <label className="maildrop" data-over={over || undefined}
      onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); e.stopPropagation(); setOver(false); take(e.dataTransfer.files); }}>
      <b>{busy ? L("Διαβάζεται…", "Reading…") : L("Σύρετε εδώ την πρόσκληση από το Outlook", "Drag the invitation here from Outlook")}</b>
      <span className="small muted">{L("Κρατήστε την πρόσκληση από τη λίστα του Outlook και αφήστε τη σε αυτό το πλαίσιο. Τίτλος, ημερομηνία, ώρα, χώρος και προσκεκλημένοι συμπληρώνονται μόνα τους. Αλλιώς πατήστε εδώ για να επιλέξετε αρχείο .msg ή .eml.", "Pick the invitation up in the Outlook list and let go over this box. Title, date, time, venue and guests fill themselves in. Or click here to choose a .msg or .eml file.")} {L("Με πολλές προσκλήσεις μαζί, οι εκδηλώσεις καταχωρίζονται αμέσως· όσες έχουν περάσει μπαίνουν ως «Έγινε».", "With several invitations at once, the events are saved straight away; those already past are saved as Held.")}</span>
      <input type="file" multiple accept=".msg,.eml" style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} onChange={e => { const fs = Array.from(e.target.files || []); e.target.value = ""; if (fs.length > 1) many(fs); else read(fs[0]); }} /></label>}
    <div className="card">
      {rows && !rows.length && <Empty>{when === "upcoming" ? L("Καμία προγραμματισμένη εκδήλωση.", "No events planned.") : L("Καμία προηγούμενη εκδήλωση.", "No past events.")}</Empty>}
      {(rows || []).map(e => <div key={e.id} className="aprow"><a className="aphead evhead" href={`#/events/${e.id}`}>
        <span className="apc"><small>{L("Πότε", "When")}</small><b>{fmtDate(e.starts_at)} {fmtTime(e.starts_at)}</b><span className="small muted">{day(e.starts_at)}</span></span>
        <span className="apc wide"><small>{L("Εκδήλωση", "Event")}</small><b>{e.title}</b><span className="small muted">{L(...(EV_KIND[e.kind] || EV_KIND.other))} · {unit(e.unit_key)}</span></span>
        <span className="apc"><small>{L("Πού", "Where")}</small><span>{e.place || "—"}</span></span>
        <span className="apc"><small>{L("Προετοιμασία", "Preparation")}</small><span>{L(`${e.done} από ${e.todo} ενέργειες`, `${e.done} of ${e.todo} actions`)}{e.late > 0 && <b style={{ color: "var(--neg)" }}>{L(` · ${e.late} εκπρόθεσμες`, ` · ${e.late} overdue`)}</b>}</span>
          <span className="small muted">{L(`${e.guests} προσκεκλημένοι · ${e.posts} αναρτήσεις`, `${e.guests} guests · ${e.posts} posts`)}</span></span>
        <span className="apc flags"><StatusPill s={e.status} /></span>
      </a></div>)}
    </div>
    {form && <EventForm start={form} onClose={() => setForm(null)} onSaved={async (e: any) => { const f = form._file; setForm(null); if (f) { const n = await attach(e.id, f); if (n) toast(L(`${n} συνημμένα της πρόσκλησης μπήκαν στη βιβλιοθήκη.`, `${n} attachments of the invitation went to the library.`)); } location.hash = `#/events/${e.id}`; }} />}
  </div>;
}

/** The list to pick a responsible person from: users of eSocial, others named before, or someone new. */
function WhoSelect({ L, people, value, first, label, onPick }: { L: (el: string, en: string) => string; people: { team: any[]; others: any[] }; value: string; first: string; label: string; onPick: (p: any) => void }) {
  const k = (p: any) => ((p.email || p.name || "") as string).trim().toLowerCase();
  const all = [...people.team, ...people.others];
  return <select className={"evwhosel" + (value ? " set" : "")} value={value} aria-label={label} onChange={x => { const v = x.target.value; x.target.blur(); onPick(v === "+" ? "other" : v === "" ? null : all.find(p => k(p) === v)); }}>
    <option value="">{value ? L("— Κανένας —", "— Nobody —") : first}</option>
    <optgroup label={L("Χρήστες του eSocial", "Users of eSocial")}>{people.team.map(p => <option key={k(p)} value={k(p)}>{p.name}</option>)}</optgroup>
    {people.others.length > 0 && <optgroup label={L("Άλλα άτομα", "Other people")}>{people.others.map(p => <option key={k(p)} value={k(p)}>{p.name}{p.org ? " · " + p.org : ""}</option>)}</optgroup>}
    <option value="+">{L("+ Άλλο άτομο…", "+ Someone else…")}</option>
  </select>;
}

const SECTIONS: Record<string, [string, string]> = { inv: ["Προσκλήσεις", "Invitations"], promo: ["Προωθητικές ενέργειες", "Publicity"], design: ["Σχεδιαστικά", "Design"], equip: ["Εξοπλισμός και χώρος", "Equipment and venue"], after: ["Μετά την εκδήλωση", "After the event"] };

function EventPage({ id }: { id: number }) {
  const { L, B, lang, meta, can, err, toast } = useApp();
  const [e, setE] = useState<any>(null);
  const [cov, setCov] = useState<any>(null);
  const [tab, setTab] = useState<"prep" | "guests" | "files" | "after">("prep");
  const [form, setForm] = useState(false);
  const [item, setItem] = useState("");
  const [g, setG] = useState({ name: "", org: "", email: "" });
  const [paste, setPaste] = useState<string | null>(null);
  const [up, setUp] = useState(false);
  const [show, setShow] = useState<"all" | "mine" | "open" | "none" | "late">("all");
  const [who, setWho] = useState<{ idx: number[]; name: string; email: string; org: string } | null>(null);   // the action whose responsible person is being edited
  const [lib, setLib] = useState(false);   // the "from the library" chooser is open
  const addFiles = async (fs: File[]) => {
    if (!fs.length) return; setUp(true); let n = 0, no = 0;
    for (const f of fs) { const fd = new FormData(); fd.append("file", f); try { const r: any = await api.post(`/events/${id}/files`, fd); n += r.added; no += r.skipped; } catch { no++; } }
    setUp(false); load();
    toast(L(`Μπήκαν ${n} αρχεία στον φάκελο της εκδήλωσης.`, `${n} files went to the event's folder.`) + (no ? " " + L(`${no} δεν μπήκαν (υπήρχαν ήδη, ή βίντεο: τα βίντεο ανεβαίνουν από τη Βιβλιοθήκη).`, `${no} were not added (already there, or video: upload video from the Library).`) : ""));
  };
  const [people, setPeople] = useState<any[]>([]);   // guests of the events already in the register
  const [sel, setSel] = useState<Set<string>>(new Set());   // ticked in the list of earlier guests
  const [pq, setPq] = useState("");
  const [summary, setSummary] = useState("");
  const [withFiles, setWithFiles] = useState(true);   // the event's material goes with the invitation draft
  const [invLang, setInvLang] = useState<string>("el");   // invitations go out in Greek unless the user picks English, whatever the screen language
  const load = () => api.get(`/events/${id}`).then((x: any) => { setE(x); setSummary(x.summary || ""); }).catch(err);
  const loadCov = () => api.get(`/events/${id}/coverage`).then(setCov).catch(err);
  useEffect(() => { load(); }, [id]);
  useEffect(() => { if (tab === "guests" && e?.can_edit) api.get("/events/people").then(setPeople).catch(() => { }); }, [tab, e?.id]);
  useEffect(() => { if (tab === "after") loadCov(); }, [tab]);
  if (!e) return null;
  const ed = e.can_edit;
  const put = (body: any, done?: string) => api.put(`/events/${id}`, body).then((x: any) => { setE((old: any) => ({ ...old, ...x, posts: old.posts })); /* the answer to a save lacks what only the full read gives (material, mail, rights): keep those */ if (done) toast(done); }).catch(err);
  const label = (i: any) => i.text || L(i.el, i.en || i.el);
  const tick = (n: number) => put({ checklist: e.checklist.map((i: any, k: number) => k === n ? { ...i, done: !i.done } : i) });
  const section = (i: any) => i.g && SECTIONS[i.g] ? L(...SECTIONS[i.g]) : (i.group || "");
  const wkey = (p: any) => ((p.email || p.name || "") as string).trim().toLowerCase();
  const whoMail = (m: string) => !m.trim() || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(m.trim());
  // who can be picked: the users of eSocial, the others named before, and anyone on this list who is in neither
  const wknown = new Set([...(e.team || []), ...(e.others || [])].map(wkey));
  const wextra = e.checklist.filter((i: any) => i.owner).map((i: any) => ({ name: i.owner, email: i.owner_email || "", org: i.org || "" })).filter((p: any, k: number, a: any[]) => !wknown.has(wkey(p)) && a.findIndex(q => wkey(q) === wkey(p)) === k);
  const whoList = { team: e.team || [], others: [...(e.others || []), ...wextra] };
  const assign = (idx: number[], p: any) => put({ checklist: e.checklist.map((i: any, k: number) => idx.includes(k) ? { ...i, owner: p?.name || "", owner_email: p?.email || "", org: p?.org || i.org || "" } : i) });
  const saveWho = () => { if (!who || !who.name.trim() || !whoMail(who.email)) return; assign(who.idx, { name: who.name.trim(), email: who.email.trim(), org: who.org.trim() }); setWho(null); };
  const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Nicosia" });   // YYYY-MM-DD, as the dates due are kept
  const late = (i: any) => !!i.due && !i.done && i.due < today;
  const setDue = (n: number, due: string) => put({ checklist: e.checklist.map((i: any, k: number) => k === n ? { ...i, due } : i) });
  const mine = (i: any) => !!i.owner && ((i.owner_email || "").toLowerCase() === (e.me?.email || "").toLowerCase() || i.owner === e.me?.name);
  const rows = e.checklist.map((i: any, n: number) => ({ i, n })).filter(({ i }: any) => show === "mine" ? mine(i) : show === "open" ? !i.done : show === "none" ? !i.owner : show === "late" ? late(i) : true);
  // the people with open actions, for the reminder drafts
  const chase = Object.values(e.checklist.filter((i: any) => !i.done && i.owner).reduce((m: any, i: any) => { const k = wkey({ name: i.owner, email: i.owner_email }); (m[k] = m[k] || { name: i.owner, email: i.owner_email || "", n: 0, late: 0 }).n++; if (late(i)) m[k].late++; return m; }, {})) as any[];
  const importList = async (f: File) => {
    if (e.checklist.length && !await ask(L("Η λίστα του αρχείου θα αντικαταστήσει τη λίστα της εκδήλωσης. Τα τικ σε ενέργειες με την ίδια διατύπωση μένουν. Συνέχεια;", "The list in the file will replace the event's list. Ticks on actions with the same wording stay. Continue?"))) return;
    const fd = new FormData(); fd.append("file", f);
    try { const r: any = await api.post(`/events/${id}/checklist/file`, fd); await load(); toast(L(`Διαβάστηκαν ${r.rows} ενέργειες με τους υπευθύνους τους.`, `${r.rows} actions read, with who is responsible.`)); }
    catch (x: any) { x?.message === "NOT_WORD" ? toast(L("Το αρχείο δεν είναι έγγραφο Word (.docx).", "The file is not a Word document (.docx).")) : x?.message === "NO_ROWS" ? toast(L("Δεν βρέθηκε πίνακας με ενέργειες και υπευθύνους στο έγγραφο.", "No table with actions and people responsible was found in the document.")) : err(x); }
  };
  const addItem = () => { if (item.trim()) { put({ checklist: [...e.checklist, { text: item.trim(), done: false }] }); setItem(""); } };
  const guests = (list: any[], done?: string) => put({ attendees: list }, done);
  const okMail = (m: string) => !m || /^\S+@\S+\.\S+$/.test(m);
  const addGuest = () => { if (g.name.trim() && okMail(g.email.trim())) { guests([...e.attendees, { name: g.name.trim(), org: g.org.trim(), email: g.email.trim(), status: "invited" }]); setG({ name: "", org: "", email: "" }); } };
  const pasted = () => {
    const have = new Set(e.attendees.map((a: any) => (a.email || a.name).toLowerCase()));
    const add = (paste || "").split(/\r?\n/).map(line => {
      const m = line.match(/[^\s<>;,()"]+@[^\s<>;,()"]+\.[^\s<>;,()"]+/); const email = m ? m[0] : "";
      const parts = line.replace(email, "").replace(/[<>()"]/g, "").split(/[;\t,]/).map(s => s.trim()).filter(Boolean);
      return { name: (parts[0] || email).slice(0, 200), org: (parts[1] || "").slice(0, 200), email, status: "invited" };
    }).filter(a => a.name && !have.has((a.email || a.name).toLowerCase()) && have.add((a.email || a.name).toLowerCase()));
    setPaste(null);
    if (add.length) guests([...e.attendees, ...add], L(`Προστέθηκαν ${add.length}.`, `${add.length} added.`)); else toast(L("Δεν βρέθηκαν νέα ονόματα.", "No new names found."));
  };
  const pkey = (p: any) => (p.email || p.name).toLowerCase();
  const known = people.filter(p => !e.attendees.some((a: any) => pkey(a) === pkey(p)));   // those not on this guest list yet
  const mails = [...new Set<string>(e.attendees.filter((a: any) => a.email && a.status !== "no").map((a: any) => a.email))];
  const fresh = [...new Set<string>(e.attendees.filter((a: any) => a.email && a.status !== "no" && !a.mailed).map((a: any) => a.email))];   // no invitation draft made for them yet
  const staff = mails.filter(m => (e.staff_domains || []).includes(m.split("@").pop()!.toLowerCase()));   // guests with an address of the Organisation: they also get a calendar invitation
  const someMailed = e.attendees.some((a: any) => a.mailed);
  const copy = () => navigator.clipboard.writeText(mails.join("; ")).then(() => toast(L(`Αντιγράφηκαν ${mails.length} διευθύνσεις.`, `${mails.length} addresses copied.`))).catch(() => toast(mails.join("; ")));
  const remove = async () => { if (await ask(L("Να διαγραφεί η εκδήλωση με τη λίστα ενεργειών και τους προσκεκλημένους; Οι αναρτήσεις και οι δηλώσεις μένουν.", "Delete the event with its checklist and guests? Posts and statements stay."))) api.del(`/events/${id}`).then(() => { location.hash = "#/events"; }).catch(err); };
  const newPost = () => { try { sessionStorage.setItem("esocial_event", JSON.stringify({ id, title: e.title })); } catch { /* the post opens without the link */ } location.hash = "#/compose/new"; };
  const link = (sid: number, on: boolean) => api.put(`/events/${id}/statements/${sid}?on=${on}`, {}).then(loadCov).catch(err);
  const unit = meta.units.find((x: any) => x.key === e.unit_key);
  const count = (s: string) => e.attendees.filter((a: any) => a.status === s).length;
  return <div className="stack">
    <div className="row"><a className="btn sm" href="#/events">{L("‹ Όλες οι εκδηλώσεις", "‹ All events")}</a><span className="sp" />
      {ed && <><button className="btn sm" onClick={() => setForm(true)}>{L("Αλλαγή στοιχείων", "Edit details")}</button>
        <button className="btn sm d" onClick={remove}>{L("Διαγραφή εκδήλωσης", "Delete event")}</button></>}</div>
    <div className="card stack" style={{ gap: 8 }}>
      <div className="row"><h2 style={{ margin: 0 }}>{e.title}</h2><StatusPill s={e.status} /></div>
      <div className="evfacts">
        <span><small>{L("Πότε", "When")}</small>{fmtDate(e.starts_at)} {fmtTime(e.starts_at)}{e.ends_at ? " - " + fmtTime(e.ends_at) : ""}</span>
        <span><small>{L("Πού", "Where")}</small>{e.place || "—"}</span>
        <span><small>{L("Είδος", "Kind")}</small>{L(...(EV_KIND[e.kind] || EV_KIND.other))}</span>
        <span><small>{L("Αφορά", "For")}</small>{unit ? B(unit) : e.unit_key}</span>
        {e.organiser && <span><small>{L("Διοργανωτής", "Organiser")}</small>{e.organiser}</span>}
        {e.speaker && <span><small>{L("Μιλά για τον Οργανισμό", "Speaks for the Organisation")}</small>{e.speaker}</span>}
      </div>
      {e.notes && <p className="small" style={{ margin: 0, whiteSpace: "pre-wrap" }}>{e.notes}</p>}
    </div>
    <div className="card">
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "prep"} onClick={() => setTab("prep")}>{L("Προετοιμασία", "Preparation")} ({e.done}/{e.todo})</button>
        <button role="tab" aria-selected={tab === "guests"} onClick={() => setTab("guests")}>{L("Προσκεκλημένοι", "Guests")} ({e.attendees.length})</button>
        <button role="tab" aria-selected={tab === "files"} onClick={() => setTab("files")}>{L("Υλικό", "Material")} ({e.files})</button>
        <button role="tab" aria-selected={tab === "after"} onClick={() => setTab("after")}>{L("Μετά την εκδήλωση", "After the event")}</button>
      </div>

      {tab === "prep" && <div className="stack" style={{ gap: 4 }}>
        {e.checklist.length > 0 && <div className="row" style={{ justifyContent: "space-between" }}>
          <div className="seg evfilter" role="group" aria-label={L("Ποιες ενέργειες φαίνονται", "Which actions show")}>
            <button type="button" aria-pressed={show === "all"} onClick={() => setShow("all")}>{L("Όλες", "All")} ({e.checklist.length})</button>
            <button type="button" aria-pressed={show === "mine"} onClick={() => setShow("mine")}>{L("Οι δικές μου", "Mine")} ({e.checklist.filter(mine).length})</button>
            <button type="button" aria-pressed={show === "open"} onClick={() => setShow("open")}>{L("Εκκρεμείς", "Open")} ({e.checklist.filter((i: any) => !i.done).length})</button>
            <button type="button" aria-pressed={show === "none"} onClick={() => setShow("none")}>{L("Χωρίς υπεύθυνο", "Nobody responsible")} ({e.checklist.filter((i: any) => !i.owner).length})</button>
            <button type="button" aria-pressed={show === "late"} onClick={() => setShow("late")} style={e.checklist.some(late) ? { color: "var(--neg)" } : undefined}>{L("Εκπρόθεσμες", "Overdue")} ({e.checklist.filter(late).length})</button>
          </div>
          <a className="btn sm" href={`/api/events/${id}/checklist.xlsx?lang=${lang}`} download>{L("Λήψη λίστας σε Excel", "Download the list in Excel")}</a></div>}
        {rows.map(({ i, n }: any, v: number) => { const sec = section(i), head = v === 0 ? !!sec : sec !== section(rows[v - 1].i); const inSec = e.checklist.map((x: any, k: number) => section(x) === sec ? k : -1).filter((k: number) => k >= 0); return <div key={n}>
          {head && <div className="evsec"><h3>{sec || L("Άλλες ενέργειες", "Other actions")} <span className="muted">{inSec.filter((k: number) => e.checklist[k].done).length}/{inSec.length}</span></h3>
            {ed && <WhoSelect L={L} people={whoList} value="" first={L("Ένας υπεύθυνος για όλη την ενότητα…", "One person for the whole section…")} label={L("Υπεύθυνος για όλη την ενότητα: ", "Responsible for the whole section: ") + sec} onPick={p => p === "other" ? setWho({ idx: inSec, name: "", email: "", org: "" }) : assign(inSec, p)} />}</div>}
          <div className="evitem">
            <label className="check"><input type="checkbox" checked={!!i.done} disabled={!ed} onChange={() => tick(n)} /><span><span style={{ textDecoration: i.done ? "line-through" : undefined }}>{label(i)}</span>
              {(i.org || (!ed && i.owner) || (i.done && i.by)) && <span className="small muted" style={{ display: "block" }}>{[!ed && i.owner ? L("Υπεύθυνος: ", "Responsible: ") + i.owner : "", i.org, i.done && i.by ? L("Έγινε: ", "Done: ") + i.by + " · " + fmtDT(i.at) : ""].filter(Boolean).join(" · ")}</span>}</span></label>
            {ed && <WhoSelect L={L} people={whoList} value={wkey({ name: i.owner, email: i.owner_email })} first={L("Υπεύθυνος…", "Responsible…")} label={L("Υπεύθυνος: ", "Responsible: ") + label(i)} onPick={p => p === "other" ? setWho({ idx: [n], name: "", email: "", org: i.org || "" }) : assign([n], p)} />}
            {ed ? <input type="date" className={"evdue" + (late(i) ? " late" : "")} value={i.due || ""} title={L("Προθεσμία", "Due date")} aria-label={L("Προθεσμία: ", "Due date: ") + label(i)} onChange={x => setDue(n, x.target.value)} />
              : i.due && <span className={"small" + (late(i) ? "" : " muted")} style={late(i) ? { color: "var(--neg)", fontWeight: 600 } : undefined}>{L("έως ", "by ")}{fmtDay(i.due)}</span>}
            {ed && <button className="btn sm d" aria-label={L("Αφαίρεση: ", "Remove: ") + label(i)} title={L("Αφαίρεση", "Remove")} onClick={() => put({ checklist: e.checklist.filter((_: any, k: number) => k !== n) })}>×</button>}
          </div>
          {who && who.idx[0] === n && <div className="evwho stack" style={{ gap: 6 }}>
            <b className="small">{who.idx.length > 1 ? L(`Άλλο άτομο για τις ${who.idx.length} ενέργειες της ενότητας`, `Someone else for the ${who.idx.length} actions of the section`) : L("Άλλο άτομο, εκτός eSocial", "Someone else, outside eSocial")}</b>
            <div className="row">
              <input style={{ flex: 2, minWidth: 160 }} autoFocus value={who.name} maxLength={120} placeholder={L("Ονοματεπώνυμο", "Full name")} aria-label={L("Ονοματεπώνυμο", "Full name")} onChange={x => setWho({ ...who, name: x.target.value })} onKeyDown={x => { if (x.key === "Enter") saveWho(); }} />
              <input style={{ flex: 2, minWidth: 180 }} type="email" value={who.email} maxLength={200} placeholder="e-mail" aria-label="e-mail" onChange={x => setWho({ ...who, email: x.target.value })} onKeyDown={x => { if (x.key === "Enter") saveWho(); }} />
              <input style={{ flex: 1, minWidth: 130 }} value={who.org} maxLength={120} placeholder={L("Υπηρεσία (προαιρετικά)", "Service (optional)")} aria-label={L("Υπηρεσία", "Service")} onChange={x => setWho({ ...who, org: x.target.value })} onKeyDown={x => { if (x.key === "Enter") saveWho(); }} />
              <button className="btn p sm" disabled={!who.name.trim() || !whoMail(who.email)} onClick={saveWho}>{L("Αποθήκευση", "Save")}</button><button className="btn sm" onClick={() => setWho(null)}>{L("Άκυρο", "Cancel")}</button></div>
            {who.email.trim() !== "" && !whoMail(who.email) && <span className="small" style={{ color: "var(--neg)" }}>{L("Το e-mail δεν είναι σωστό.", "The e-mail is not valid.")}</span>}
          </div>}
        </div>; })}
        {!e.checklist.length && <Empty>{L("Η λίστα είναι άδεια.", "The list is empty.")}</Empty>}
        {e.checklist.length > 0 && !rows.length && <Empty>{L("Καμία ενέργεια σε αυτή την προβολή.", "No actions in this view.")}</Empty>}
        {ed && <div className="row" style={{ marginTop: 8 }}><input style={{ flex: 1, minWidth: 180 }} value={item} maxLength={200} placeholder={L("Νέα ενέργεια", "New action")} aria-label={L("Νέα ενέργεια", "New action")}
          onChange={x => setItem(x.target.value)} onKeyDown={x => { if (x.key === "Enter") addItem(); }} /><button className="btn" disabled={!item.trim()} onClick={addItem}>{L("Προσθήκη", "Add")}</button>
          <label className="btn" style={{ cursor: "pointer" }}>{L("Εισαγωγή λίστας από Word", "Import a list from Word")}
            <input type="file" accept=".docx" style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} onChange={x => { const f = x.target.files?.[0]; x.target.value = ""; if (f) importList(f); }} /></label></div>}
        {ed && chase.length > 0 && <div className="box info stack" style={{ gap: 6, marginTop: 10 }}>
          <span><b>{L("Υπενθύμιση στους υπευθύνους", "Reminder to the people responsible")}</b> <span className="small">{L("Πατήστε ένα όνομα: ανοίγει πρόχειρο στο Outlook με τις ενέργειες που του εκκρεμούν. Το στέλνετε εσείς.", "Click a name: a draft opens in Outlook with the actions still open in their name. You send it.")}</span></span>
          <div className="row">{chase.filter(p => p.email).map(p => <a key={p.email} className="btn sm" href={`/api/events/${id}/reminder?who=${encodeURIComponent(p.email)}&lang=${invLang}`} download>{p.name} ({p.n}{p.late ? L(`, ${p.late} εκπρόθεσμες`, `, ${p.late} overdue`) : ""})</a>)}</div>
          {chase.some(p => !p.email) && <span className="small muted">{L("Χωρίς e-mail, άρα χωρίς πρόχειρο: ", "No e-mail, so no draft: ")}{chase.filter(p => !p.email).map(p => `${p.name} (${p.n})`).join(", ")}</span>}
        </div>}
        <p className="small muted" style={{ margin: "8px 0 0" }}>{L("Διαλέξτε υπεύθυνο από τη λίστα δίπλα σε κάθε ενέργεια: πρώτα οι χρήστες του eSocial, μετά όσοι άλλοι έχουν οριστεί ξανά. Με το «Άλλο άτομο…» γράφετε όνομα και e-mail. Στον τίτλο κάθε ενότητας ορίζετε έναν υπεύθυνο για όλες τις ενέργειές της. Σε νέα εκδήλωση προτείνεται ο υπεύθυνος της προηγούμενης: ελέγξτε τον. Η εισαγωγή από Word αντικαθιστά τη λίστα.", "Pick who is responsible from the list next to each action: first the users of eSocial, then others named before. “Someone else…” takes a name and an e-mail. The heading of each section sets one person for all its actions. A new event suggests the person from the previous one: check it. The Word import replaces the list.")}</p>
      </div>}

      {tab === "guests" && <div className="stack" style={{ gap: 10 }}>
        <div className="row small muted">{Object.keys(GUEST).map(s => <span key={s}>{L(...GUEST[s])}: <b>{count(s)}</b></span>)}</div>
        {e.attendees.length > 0 && <div style={{ overflowX: "auto" }}><table className="t resp"><thead><tr><th>{L("Ονοματεπώνυμο", "Name")}</th><th>{L("Φορέας", "Organisation")}</th><th>E-mail</th><th>{L("Πρόχειρο πρόσκλησης", "Invitation draft")}</th><th>{L("Κατάσταση", "Status")}</th>{ed && <th />}</tr></thead>
          <tbody>{e.attendees.map((a: any, n: number) => <tr key={n}><td>{a.name}</td><td>{a.org}</td><td>{a.email}</td><td>{a.mailed ? fmtDate(a.mailed) : a.email && someMailed ? <span className="pill draft">{L("Νέος", "New")}</span> : "—"}</td>
            <td>{ed ? <select value={a.status} aria-label={L("Κατάσταση: ", "Status: ") + a.name} onChange={x => guests(e.attendees.map((b: any, k: number) => k === n ? { ...b, status: x.target.value } : b))}>{Object.entries(GUEST).map(([k, v]) => <option key={k} value={k}>{L(...v)}</option>)}</select> : L(...GUEST[a.status])}</td>
            {ed && <td><button className="btn sm d" aria-label={L("Αφαίρεση: ", "Remove: ") + a.name} title={L("Αφαίρεση", "Remove")} onClick={() => guests(e.attendees.filter((_: any, k: number) => k !== n))}>×</button></td>}</tr>)}</tbody></table></div>}
        {!e.attendees.length && <Empty>{L("Κανένας προσκεκλημένος ακόμη.", "No guests yet.")}</Empty>}
        {ed && <div className="row">
          <input style={{ flex: 2, minWidth: 150 }} value={g.name} maxLength={200} placeholder={L("Ονοματεπώνυμο", "Name")} aria-label={L("Ονοματεπώνυμο", "Name")} onChange={x => setG({ ...g, name: x.target.value })} />
          <input style={{ flex: 2, minWidth: 130 }} value={g.org} maxLength={200} placeholder={L("Φορέας", "Organisation")} aria-label={L("Φορέας", "Organisation")} onChange={x => setG({ ...g, org: x.target.value })} />
          <input style={{ flex: 2, minWidth: 150 }} type="email" value={g.email} maxLength={200} placeholder="E-mail" aria-label="E-mail" onChange={x => setG({ ...g, email: x.target.value })} onKeyDown={x => { if (x.key === "Enter") addGuest(); }} />
          <button className="btn" disabled={!g.name.trim() || !okMail(g.email.trim())} onClick={addGuest}>{L("Προσθήκη", "Add")}</button>
          <button className="btn" onClick={() => setPaste("")}>{L("Επικόλληση λίστας", "Paste a list")}</button></div>}
        {ed && known.length > 0 && (() => {
          // A tick list like the filter of a spreadsheet: search, "select all", one box per person.
          const q = pq.trim().toLowerCase();
          const shown = q ? known.filter((p: any) => `${p.name} ${p.org || ""} ${p.email || ""}`.toLowerCase().includes(q)) : known;
          const picked = known.filter((p: any) => sel.has(pkey(p)));
          const allOn = shown.length > 0 && shown.every((p: any) => sel.has(pkey(p)));
          const flip = (keys: string[], on: boolean) => { const n = new Set(sel); keys.forEach(k => on ? n.add(k) : n.delete(k)); setSel(n); };
          return <details className="evpick">
            <summary>{L(`Από προηγούμενες εκδηλώσεις (${known.length})`, `From earlier events (${known.length})`)}{picked.length > 0 && <b> · {L(`${picked.length} επιλεγμένοι`, `${picked.length} ticked`)}</b>}</summary>
            <input type="search" value={pq} placeholder={L("Αναζήτηση ονόματος, φορέα ή e-mail", "Search name, organisation or e-mail")} aria-label={L("Αναζήτηση", "Search")} onChange={x => setPq(x.target.value)} />
            <label className="check evall"><input type="checkbox" checked={allOn} disabled={!shown.length} onChange={x => flip(shown.map(pkey), x.target.checked)} />
              <b>{q ? L(`Επιλογή όλων όσων φαίνονται (${shown.length})`, `Select all shown (${shown.length})`) : L("Επιλογή όλων", "Select all")}</b></label>
            <div className="evpicklist">
              {shown.map((p: any) => <label className="check" key={pkey(p)}><input type="checkbox" checked={sel.has(pkey(p))} onChange={x => flip([pkey(p)], x.target.checked)} />
                <span>{p.name}{p.org ? " · " + p.org : ""}{p.email ? <span className="muted"> · {p.email}</span> : null}</span></label>)}
              {!shown.length && <p className="muted">{L("Κανένα αποτέλεσμα.", "No match.")}</p>}</div>
            <div className="row">
              <button className="btn p" disabled={!picked.length} onClick={() => { guests([...e.attendees, ...picked.map((p: any) => ({ name: p.name, org: p.org, email: p.email, status: "invited" }))], L(`Προστέθηκαν ${picked.length}.`, `${picked.length} added.`)); setSel(new Set()); setPq(""); }}>{L(`Προσθήκη επιλεγμένων (${picked.length})`, `Add ticked (${picked.length})`)}</button>
              {picked.length > 0 && <button className="btn" onClick={() => setSel(new Set())}>{L("Καθαρισμός", "Clear")}</button>}</div>
          </details>;
        })()}
        <div className="row" style={{ borderTop: "1px solid var(--line)", paddingTop: 10 }}>
          {ed && <><select value={invLang} aria-label={L("Γλώσσα πρόσκλησης", "Invitation language")} onChange={x => setInvLang(x.target.value)}><option value="el">{L("Πρόσκληση στα ελληνικά", "Invitation in Greek")}</option><option value="en">{L("Πρόσκληση στα αγγλικά", "Invitation in English")}</option></select>
            {mails.length ? <a className={"btn" + (someMailed && fresh.length ? "" : " p")} href={`/api/events/${id}/invitation?lang=${invLang}${withFiles ? "" : "&attach=false"}`} download onClick={() => setTimeout(load, 1500)}>{someMailed ? L(`Πρόχειρο για όλους (${mails.length})`, `Draft for everyone (${mails.length})`) : L("Πρόχειρο πρόσκλησης για το Outlook", "Invitation draft for Outlook")}</a>
              : <button className="btn p" disabled>{L("Πρόχειρο πρόσκλησης για το Outlook", "Invitation draft for Outlook")}</button>}
            {someMailed && fresh.length > 0 && <a className="btn p" href={`/api/events/${id}/invitation?lang=${invLang}&only=new${withFiles ? "" : "&attach=false"}`} download onClick={() => setTimeout(load, 1500)}>{L(`Πρόχειρο μόνο για τους νέους (${fresh.length})`, `Draft for the new guests only (${fresh.length})`)}</a>}
            <button className="btn" disabled={!mails.length} onClick={copy}>{L("Αντιγραφή διευθύνσεων", "Copy addresses")}</button></>}
          <a className="btn" href={`/api/events/${id}/guests.csv?lang=${lang}`} download>{L("Λίστα για την υποδοχή (Excel)", "List for the welcome desk (Excel)")}</a>
        </div>
        {ed && staff.length > 0 && <div className="box info stack" style={{ gap: 6 }}>
          <span><b>{L(`Προσωπικό του Οργανισμού: ${staff.length} προσκεκλημένοι`, `Staff of the Organisation: ${staff.length} guests`)}</b> <span className="small">{L("Εκτός από το μήνυμα, στείλτε τους και πρόσκληση ημερολογίου: ανοίξτε το αρχείο στο Outlook, πατήστε «Πρόσκληση συμμετεχόντων», επικολλήστε τις διευθύνσεις και στείλτε.", "As well as the message, send them a calendar invitation: open the file in Outlook, click “Invite Attendees”, paste the addresses and send.")}</span></span>
          <div className="row"><a className="btn sm" href={`/api/events/${id}/calendar.ics?lang=${invLang}`} download>{L("1. Αρχείο ημερολογίου για το Outlook", "1. Calendar file for Outlook")}</a>
            <button className="btn sm" onClick={() => navigator.clipboard.writeText(staff.join("; ")).then(() => toast(L(`Αντιγράφηκαν ${staff.length} διευθύνσεις του Οργανισμού.`, `${staff.length} addresses of the Organisation copied.`))).catch(() => toast(staff.join("; ")))}>{L(`2. Αντιγραφή των ${staff.length} διευθύνσεων`, `2. Copy the ${staff.length} addresses`)}</button></div></div>}
        {ed && <label className="check small"><input type="checkbox" checked={withFiles && e.mail.files > 0} disabled={!e.mail.files} onChange={x => setWithFiles(x.target.checked)} />
          <span>{e.mail.files ? L(`Συνημμένο στο πρόχειρο το υλικό της εκδήλωσης: ${e.mail.files} αρχεία, ${fsz(e.mail.size)} Το αρχείο ημερολογίου της εκδήλωσης μπαίνει πάντα.`, `Attach the event's material to the draft: ${e.mail.files} files, ${fsz(e.mail.size)} The event's calendar file always goes.`) : L("Η εκδήλωση δεν έχει υλικό για επισύναψη. Προσθέστε το στην καρτέλα «Υλικό».", "The event has no material to attach. Add it on the “Material” tab.")}
            {e.mail.left_out > 0 && <b className="neg"> {L(`${e.mail.left_out} αρχεία μένουν εκτός (βίντεο, ή το μήνυμα θα ξεπερνούσε τα 20 MB): επισυνάψτε τα μόνοι σας ή στείλτε σύνδεσμο.`, `${e.mail.left_out} files are left out (video, or the message would pass 20 MB): attach them yourself or send a link.`)}</b>}</span></label>}
        <p className="small muted" style={{ margin: 0 }}>{L("Το eSocial δεν στέλνει προσκλήσεις. Το πρόχειρο κατεβαίνει ως αρχείο: ανοίξτε το, το Outlook το δείχνει ως νέο μήνυμα με τους προσκεκλημένους στην κρυφή κοινοποίηση, το ελέγχετε και το στέλνετε εσείς. Όσοι δεν θα έρθουν μένουν εκτός. Αν προσθέσετε προσκεκλημένους αργότερα, το «Πρόχειρο μόνο για τους νέους» φτιάχνει μήνυμα μόνο για αυτούς. Η λίστα έχει προσωπικά δεδομένα: κρατήστε μόνο όσα χρειάζονται για την εκδήλωση.", "eSocial sends no invitations. The draft downloads as a file: open it, Outlook shows it as a new message with the guests in Bcc, you check it and send it yourself. Those not coming are left out. If you add guests later, “Draft for the new guests only” makes a message for them alone. The list holds personal data: keep only what the event needs.")}</p>
      </div>}

      {tab === "files" && <div className="stack" style={{ gap: 10 }}>
        <div className="row">
          {ed && e.can_library && <button className="btn" onClick={() => setLib(true)}>{L("+ Από τη βιβλιοθήκη", "+ From the library")}</button>}
          {ed && <label className="btn" style={{ cursor: "pointer" }}>{up ? "…" : L("+ Από τον υπολογιστή", "+ From the computer")}
            <input type="file" multiple style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} disabled={up} onChange={x => { const fs = Array.from(x.target.files || []); x.target.value = ""; addFiles(fs); }} /></label>}
          <span className="sp" />
          {e.folder_id && e.can_library && <a className="btn" href={`#/library/f${e.folder_id}`}>{L("Άνοιγμα φακέλου στη Βιβλιοθήκη", "Open the folder in the Library")}</a>}
        </div>
        {!e.material.length && <Empty>{L("Κανένα αρχείο ακόμη. Η πρόσκληση, η αφίσα, το πρόγραμμα και οι φωτογραφίες της εκδήλωσης μπαίνουν εδώ.", "No files yet. The invitation, the poster, the programme and the photos of the event go here.")}</Empty>}
        <div className="lib">{e.material.map((a: any) => <article key={a.id} className="asset">
          <a className="pic" href={`/api/assets/${a.id}/file`} target="_blank" rel="noreferrer" aria-label={L("Προβολή αρχείου ", "View file ") + B(a)}>
            {a.has_thumb ? <img src={`/api/assets/${a.id}/thumb`} alt={B(a, "alt")} loading="lazy" /> : <span>{(a.filename || "").split(".").pop()?.toUpperCase()}</span>}</a>
          <div className="in"><b style={{ overflowWrap: "anywhere" }}>{B(a)}</b>
            <span className="sp" />
            <div className="row"><a className="btn sm" href={`/api/assets/${a.id}/file`} target="_blank" rel="noreferrer">{L("Άνοιγμα", "Open")}</a>
              {ed && <button className="btn sm" onClick={async () => { if (!await ask(L(`Να βγει το «${a.name_el}» από την εκδήλωση; Το αρχείο μένει στη Βιβλιοθήκη.`, `Take “${B(a)}” out of the event? The file stays in the Library.`))) return; try { await api.del(`/events/${id}/library/${a.id}`); load(); } catch (x) { err(x); } }}>{L("Αφαίρεση", "Remove")}</button>}</div>
          </div></article>)}</div>
        <p className="small muted" style={{ margin: 0 }}>{L("Τα αρχεία βρίσκονται στη Βιβλιοθήκη πολυμέσων, στον φάκελο της εκδήλωσης. Αν μια φωτογραφία δείχνει πρόσωπα, καταγράψτε τη συγκατάθεση στη Βιβλιοθήκη πριν τη χρησιμοποιήσετε σε ανάρτηση.", "The files live in the Media library, in the event's folder. If a photo shows people, record the consent in the Library before you use it in a post.")}</p>
      </div>}
      {tab === "after" && <div className="stack" style={{ gap: 14 }}>
        {e.status === "planned" && ed && <div className="box info row"><span>{L("Όταν γίνει η εκδήλωση, σημειώστε το εδώ.", "When the event has taken place, mark it here.")}</span><span className="sp" /><button className="btn sm" onClick={() => put({ status: "done" })}>{L("Η εκδήλωση έγινε", "The event was held")}</button></div>}
        <div><h3 style={{ margin: "0 0 6px" }}>{L("Τι έγινε", "What happened")}</h3>
          <textarea rows={3} value={summary} maxLength={6000} disabled={!ed} placeholder={L("Λίγες γραμμές: ποιοι μίλησαν, πόσοι ήρθαν, τι πήγε καλά, τι να αλλάξει την επόμενη φορά.", "A few lines: who spoke, how many came, what went well, what to change next time.")} onChange={x => setSummary(x.target.value)} />
          {ed && summary !== (e.summary || "") && <div className="row" style={{ marginTop: 6 }}><span className="sp" /><button className="btn p sm" onClick={() => put({ summary }, L("Αποθηκεύτηκε.", "Saved."))}>{L("Αποθήκευση", "Save")}</button></div>}</div>
        <div><div className="row"><h3 style={{ margin: 0 }}>{L("Αναρτήσεις", "Posts")}</h3><span className="sp" />{can("post.edit") && <button className="btn sm" onClick={newPost}>{L("+ Νέα ανάρτηση για την εκδήλωση", "+ New post for the event")}</button>}</div>
          {cov && !cov.posts.length && <Empty>{L("Καμία ανάρτηση για αυτή την εκδήλωση.", "No posts for this event.")}</Empty>}
          {(cov?.posts || []).map((p: any) => <a key={p.id} className="item" href={`#/compose/${p.id}`}><div className="when" style={{ width: 110 }}>{p.scheduled_at ? fmtDT(p.scheduled_at) : "—"}</div><div className="body"><div className="clamp">{p.text}</div></div></a>)}</div>
        <div><h3 style={{ margin: "0 0 6px" }}>{L("Δηλώσεις", "Statements")}</h3>
          {cov && !cov.statements.length && !cov.near.length && <Empty>{L("Καμία δήλωση κοντά στην ημερομηνία της εκδήλωσης. Οι δηλώσεις καταγράφονται στην οθόνη «Εκπρόσωπος Τύπου».", "No statement near the date of the event. Statements are recorded on the Spokesperson screen.")}</Empty>}
          {(cov?.statements || []).map((s: any) => <div key={s.id} className="evitem"><span><b>{s.topic}</b> <span className="small muted">{fmtDate(s.said_on)}{s.outlet ? " · " + s.outlet : ""}</span></span>{ed && <button className="btn sm" onClick={() => link(s.id, false)}>{L("Αποσύνδεση", "Unlink")}</button>}</div>)}
          {cov && cov.near.length > 0 && <><p className="small muted" style={{ margin: "8px 0 2px" }}>{L("Δηλώσεις εκείνων των ημερών που δεν έχουν συνδεθεί:", "Statements of those days, not linked:")}</p>
            {cov.near.map((s: any) => <div key={s.id} className="evitem"><span>{s.topic} <span className="small muted">{fmtDate(s.said_on)}{s.outlet ? " · " + s.outlet : ""}</span></span>{ed && <button className="btn sm" onClick={() => link(s.id, true)}>{L("Σύνδεση με την εκδήλωση", "Link to the event")}</button>}</div>)}</>}</div>
        <div><h3 style={{ margin: "0 0 6px" }}>{L("Τι γράφτηκε", "What was written")}</h3>
          {cov && !cov.has_keywords && <div className="box warn">{L("Δεν έχουν οριστεί λέξεις για την παρακολούθηση. Προσθέστε τες από το «Αλλαγή στοιχείων» για να φανούν εδώ οι αναφορές.", "No words are set for listening. Add them under Edit details and the mentions will show here.")}</div>}
          {cov && cov.has_keywords && <><div className="kpis">
            <div className="kpi"><b>{cov.mentions.n}</b><span className="small muted">{L("Αναφορές", "Mentions")}</span></div>
            {["pos", "neu", "neg", "none"].map(t => <div key={t} className="kpi"><b>{cov.mentions[t]}</b><span className="small muted">{L(...TONE[t])}</span></div>)}</div>
            <p className="small muted" style={{ margin: "6px 0" }}>{L(`Από ${fmtDate(cov.from)} έως ${fmtDate(cov.to)}: μία ημέρα πριν και δύο εβδομάδες μετά την εκδήλωση, όσες αναφορές έχουν τις λέξεις «${e.keywords}».`, `From ${fmtDate(cov.from)} to ${fmtDate(cov.to)}: a day before and two weeks after the event, the mentions that carry the words "${e.keywords}".`)}</p>
            {cov.mentions.rows.map((r: any) => <div key={r.id} className="evitem"><span><span className="clamp">{r.text}</span><span className="small muted">{r.author} · {fmtDT(r.received_at)}{r.tone ? " · " + L(...TONE[r.tone]) : ""}</span></span>{r.url && <a className="btn sm" href={r.url} target="_blank" rel="noreferrer">{L("Άνοιγμα", "Open")}</a>}</div>)}</>}</div>
      </div>}
    </div>
    {form && <EventForm start={e} onClose={() => setForm(false)} onSaved={() => { setForm(false); load(); if (tab === "after") loadCov(); }} />}
    {paste !== null && <Modal title={L("Επικόλληση λίστας προσκεκλημένων", "Paste a guest list")} onClose={() => setPaste(null)}>
      <Field label={L("Ένας ανά γραμμή: ονοματεπώνυμο; φορέας; e-mail", "One per line: name; organisation; e-mail")} opt={L("και από το πεδίο «Προς» του Outlook ή από στήλες του Excel", "also from Outlook's To field or from Excel columns")}>
        <textarea autoFocus rows={8} value={paste} onChange={x => setPaste(x.target.value)} /></Field>
      <div className="row" style={{ marginTop: 12 }}><span className="sp" /><button className="btn" onClick={() => setPaste(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p" disabled={!paste.trim()} onClick={pasted}>{L("Προσθήκη", "Add")}</button></div>
    </Modal>}
    {lib && <LibPick eventId={id} onClose={() => setLib(false)} onDone={(n: number, no: number) => { setLib(false); load(); toast(L(`Μπήκαν ${n} αρχεία στον φάκελο της εκδήλωσης.`, `${n} files went to the event's folder.`) + (no ? " " + L(`${no} ήταν ήδη εκεί.`, `${no} were already there.`) : "")); }} />}
  </div>;
}


/** Choose files that are already in the media library for the event's folder. */
function LibPick({ eventId, onClose, onDone }: { eventId: number | string; onClose: () => void; onDone: (added: number, skipped: number) => void }) {
  const { L, B, err } = useApp();
  const [q, setQ] = useState(""); const [rows, setRows] = useState<any[] | null>(null); const [on, setOn] = useState<number[]>([]); const [busy, setBusy] = useState(false);
  // It opens on the team folder Events (the material of all events); the whole library is one click away.
  const [top, setTop] = useState<number | null | undefined>(undefined); const [all, setAll] = useState(false);
  useEffect(() => { api.get("/events/folders").then((r: any) => setTop(r.top)).catch(() => setTop(null)); }, []);
  useEffect(() => { if (top === undefined) return; const t = setTimeout(() => api.get(`/assets?q=${encodeURIComponent(q)}${top && !all ? "&folder=" + top : ""}`).then(setRows).catch(err), 250); return () => clearTimeout(t); }, [q, top, all]);
  const shown = (rows || []).slice(0, 120);
  const save = async () => { setBusy(true); try { const r: any = await api.post(`/events/${eventId}/library`, { asset_ids: on }); onDone(r.added, r.skipped); } catch (e) { setBusy(false); err(e); } };
  return <Modal title={L("Υλικό από τη βιβλιοθήκη", "Material from the library")} onClose={onClose} wide>
    <div className="stack" style={{ gap: 10 }}>
      <input type="search" autoFocus value={q} placeholder={L("Αναζήτηση σε τίτλο, περιγραφή, ετικέτες", "Search title, description, tags")} aria-label={L("Αναζήτηση", "Search")} onChange={x => setQ(x.target.value)} />
      {!!top && <div className="seg" role="group" aria-label={L("Πού να ψάξω", "Where to look")}>
        <button type="button" aria-pressed={!all} onClick={() => setAll(false)}>{L("Φάκελος «Εκδηλώσεις»", "“Events” folder")}</button>
        <button type="button" aria-pressed={all} onClick={() => setAll(true)}>{L("Όλη η βιβλιοθήκη", "The whole library")}</button></div>}
      <div className="libpick">
        {shown.map(a => <label key={a.id} className={on.includes(a.id) ? "on" : ""}>
          <input type="checkbox" checked={on.includes(a.id)} disabled={!on.includes(a.id) && on.length >= 50} onChange={x => setOn(x.target.checked ? [...on, a.id] : on.filter(i => i !== a.id))} />
          <Thumb a={a} /><span>{B(a)}</span></label>)}
        {rows && !rows.length && <Empty>{top && !all ? L("Κανένα αρχείο στον φάκελο «Εκδηλώσεις». Δείτε και «Όλη η βιβλιοθήκη».", "No files in the “Events” folder. Try “The whole library”.") : L("Δεν βρέθηκαν αρχεία.", "No files found.")}</Empty>}
      </div>
      {rows && rows.length > shown.length && <p className="small muted" style={{ margin: 0 }}>{L(`Φαίνονται τα πρώτα ${shown.length} από ${rows.length}. Γράψτε στην αναζήτηση για να τα περιορίσετε.`, `The first ${shown.length} of ${rows.length} are shown. Type in the search to narrow them down.`)}</p>}
      <p className="small muted" style={{ margin: 0 }}>{L("Τα αρχεία δεν αντιγράφονται: μένουν στη βιβλιοθήκη και φαίνονται και στον φάκελο της εκδήλωσης.", "The files are not copied: they stay in the library and also show in the event's folder.")}</p>
      <div className="row"><span className="sp" /><button className="btn" onClick={onClose}>{L("Άκυρο", "Cancel")}</button>
        <button className="btn p" disabled={!on.length || busy} onClick={save}>{L(`Προσθήκη (${on.length})`, `Add (${on.length})`)}</button></div>
    </div></Modal>;
}
