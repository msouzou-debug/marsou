import { useEffect, useState } from "react";
import { api } from "../api";
import { lastWholeMonth, pick, preset, qs, useApp, useT } from "../ctx";
import { Missing, Panel, Seg, Table, useFmt } from "../ui";

const SEC: [string, string, string][] = [["findings", "Κύρια ευρήματα", "Major findings"], ["opportunities", "Ευκαιρίες", "Opportunities"], ["risks", "Κίνδυνοι", "Risks"], ["utilisation", "Αξιοποίηση υπηρεσιών", "Service utilisation"],
  ["revenue", "Έσοδα", "Revenue"], ["marketing", "Προτεραιότητες μάρκετινγκ", "Marketing priorities"], ["website", "Βελτιώσεις ιστοσελίδας", "Website improvements"], ["content", "Περιεχόμενο", "Content"]];
const WORD: Record<string, [string, string]> = { high: ["Υψηλή", "High"], medium: ["Μεσαία", "Medium"], low: ["Χαμηλή", "Low"] };

export function Item({ it }: { it: any }) {
  const { lang } = useApp(); const T = useT(); const f = useFmt();
  const val = (e: any) => (typeof e.value === "number" ? f.n(e.value, Number.isInteger(e.value) ? 0 : e.unit === "€" ? 2 : 1) + (e.unit === "%" ? "%" : e.unit ? " " + e.unit : "") : String(e.value ?? "–"));
  return (
    <article className={"item " + it.priority}>
      <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <h2>{pick(it.title, lang)}</h2>
        <span className={"chip " + (it.basis === "data" ? "green" : "blue")}>{it.basis === "data" ? T("Από δεδομένα", "From data") : T("Υπόθεση προς έλεγχο", "Hypothesis to check")}</span>
      </div>
      <div className="ev">{it.evidence.map((e: any, i: number) => <span key={i}>{pick(e.label, lang)}: <b>{val(e)}</b></span>)}</div>
      <details className="why" open={!window.matchMedia("(max-width: 960px)").matches}>
        <summary>{T("Γιατί μετρά και τι να παρακολουθείτε", "Why it matters and what to watch")}</summary>
        <dl>
          <dt>{T("Γιατί μετρά", "Why it matters")}</dt><dd>{pick(it.why, lang)}</dd>
          <dt>{T("Αναμενόμενο όφελος", "Expected impact")}</dt><dd>{pick(it.impact, lang)}</dd>
          <dt>{T("Δείκτης παρακολούθησης", "KPI to watch")}</dt><dd>{pick(it.kpi, lang)}</dd>
        </dl>
      </details>
      <div className="row small">
        <span className={"chip " + it.priority}>{T("Προτεραιότητα", "Priority")}: {T(...WORD[it.priority])}</span>
        <span className="chip">{T("Δυσκολία", "Difficulty")}: {T(...WORD[it.difficulty])}</span>
        <span className="chip">{pick(it.timeframe, lang)}</span>
      </div>
    </article>
  );
}

export function Insights() {
  const { filters, lang, user } = useApp(); const T = useT();
  const [d, setD] = useState<any>(null); const [tab, setTab] = useState("findings"); const [err, setErr] = useState("");
  const q = qs(filters, lang);
  useEffect(() => { setD(null); api.get(`/insights?${q}`).then(setD).catch((e) => setErr(e.message)); }, [q]);
  if (err) return <div className="panel err">{err}</div>;
  if (!d) return <div className="loading">{T("Φόρτωση…", "Loading…")}</div>;
  const list = tab === "plan" ? d.plan : d.sections[tab];
  return (<>
    <Panel title={T("Σύνοψη", "Summary")} actions={user.perms.report && <a className="btn pri" href="#/reports">{T("Δημιουργία αναφοράς", "Create a report")}</a>}>
      <p style={{ maxWidth: 900 }}>{d.summary[lang]}</p>
      <p className="note">{T("Οι αριθμοί υπολογίζονται από το σύστημα, όχι από τον ψηφιακό βοηθό. Κάθε πρόταση δείχνει τα στοιχεία στα οποία στηρίζεται. Όπου τα δεδομένα δεν φτάνουν για πέντε, εμφανίζονται λιγότερες.", "Numbers are computed by the system, not by the assistant. Each item shows the figures it rests on. Where the data does not support five, fewer are shown.")}</p>
    </Panel>
    <div className="tabs">{SEC.map(([k, el, en]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{T(el, en)} <span className="muted">{d.sections[k].length}</span></button>)}
      <button className={tab === "plan" ? "on" : ""} onClick={() => setTab("plan")}>{T("Πλάνο 90 ημερών", "90-day plan")} <span className="muted">{d.plan.length}</span></button></div>
    <div className="grid">{list.map((it: any, i: number) => <Item key={tab + i} it={it} />)}{!list.length && <div className="muted">{T("Τα στοιχεία της περιόδου δεν στηρίζουν κάποια πρόταση εδώ.", "The period's figures do not support any item here.")}</div>}</div>
    <Missing keys={d.missing} />
  </>);
}

export function Reports() {
  const { user, lang, meta } = useApp(); const T = useT(); const f = useFmt();
  const [rows, setRows] = useState<any[]>([]); const [open, setOpen] = useState<any>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const [kind, setKind] = useState("monthly"); const [rl, setRl] = useState<string>(lang); const [useAi, setUseAi] = useState(meta.ai);
  const [range, setRange] = useState<[string, string]>(lastWholeMonth());
  const load = () => api.get("/reports").then(setRows);
  useEffect(() => { load(); }, []);
  useEffect(() => { setRange(kind === "quarterly" ? preset("quarter") : lastWholeMonth()); }, [kind]);
  const create = () => { setBusy(true); setErr(""); api.post("/reports", { kind, start: range[0], end: range[1], lang: rl, use_ai: useAi }).then((r) => { setOpen(r); load(); }).catch((e) => setErr(e.message)).finally(() => setBusy(false)); };
  const [people, setPeople] = useState<any[] | null>(null); const [pick2, setPick2] = useState<number[]>([]); const [sent, setSent] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => { setPeople(null); setPick2([]); setSent(null); }, [open?.id]);
  const mailIt = () => api.post(`/reports/${open.id}/email`, { user_ids: pick2 }).then((r) => { setSent({ ok: true, text: T(`Στάλθηκε. Παραλήπτες: ${r.sent}.`, `Sent. Recipients: ${r.sent}.`) }); setPeople(null); }).catch((e) => setSent({ ok: false, text: e.message }));
  const kinds: Record<string, [string, string]> = { weekly: ["Εβδομαδιαία", "Weekly"], monthly: ["Μηνιαία", "Monthly"], quarterly: ["Τριμηνιαία", "Quarterly"], insights: ["Άλλη περίοδος", "Other period"] };
  return (<>
    {user.perms.report && (
      <Panel title={T("Νέα αναφορά", "New report")} sub={T("Η μηνιαία αναφορά της ιστοσελίδας για τη Διοίκηση.", "SHSO Monthly Digital Business Intelligence Report")}>
        <div className="row">
          <Seg value={kind} onChange={setKind} options={Object.entries(kinds).filter(([k]) => k !== "weekly").map(([k, v]) => [k, T(...v)])} />
          <input type="date" className="in" style={{ width: 160 }} value={range[0]} onChange={(e) => setRange([e.target.value, range[1]])} aria-label={T("Από", "From")} />
          <input type="date" className="in" style={{ width: 160 }} value={range[1]} onChange={(e) => setRange([range[0], e.target.value])} aria-label={T("Έως", "To")} />
          <Seg value={rl} onChange={setRl} options={[["el", "Ελληνικά"], ["en", "English"]]} />
          <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={useAi} disabled={!meta.ai} onChange={(e) => setUseAi(e.target.checked)} />{T("Κείμενο από τον ψηφιακό βοηθό", "Text by the assistant")}</label>
          <button className="btn pri" disabled={busy} onClick={create}>{busy ? T("Ετοιμάζεται…", "Preparing…") : T("Δημιουργία", "Create")}</button>
        </div>
        {!meta.ai && <p className="note">{T("Ο ψηφιακός βοηθός δεν έχει ρυθμιστεί. Η αναφορά βγαίνει με το κείμενο του συστήματος, που γράφεται από τα ίδια στοιχεία.", "The assistant is not set up. The report uses the system's own text, written from the same figures.")}</p>}
        {err && <p className="err small">{err}</p>}
      </Panel>
    )}
    {open && (
      <Panel title={`${T(...kinds[open.kind])} · ${f.date(open.start)} – ${f.date(open.end)}`} sub={open.demo ? T("ΔΟΚΙΜΑΣΤΙΚΑ ΔΕΔΟΜΕΝΑ", "DEMO DATA") : undefined}
        actions={<div className="row">{user.perms.export && <a className="btn pri" href={`/api/reports/${open.id}/pdf`}>{T("Κατεβάστε το PDF", "Download the PDF")}</a>}{user.perms.export && meta.mail && <button className="btn" onClick={() => api.get("/reports-recipients").then(setPeople)}>{T("Αποστολή με email", "Send by e-mail")}</button>}<button className="btn" onClick={() => setOpen(null)}>{T("Κλείσιμο", "Close")}</button></div>}>
        {sent && <p className={sent.ok ? "ok" : "err"}>{sent.text}</p>}
        {people && <div className="panel" style={{ marginBottom: 12 }}>
          <b>{T("Παραλήπτες (χρήστες του ePulse)", "Recipients (ePulse users)")}</b>
          <div className="row" style={{ margin: "8px 0", gap: "6px 16px" }}>{people.map((u) => <label key={u.id} className="row small" style={{ gap: 6 }}><input type="checkbox" checked={pick2.includes(u.id)} onChange={(e) => setPick2(e.target.checked ? [...pick2, u.id] : pick2.filter((x) => x !== u.id))} />{u.name}</label>)}</div>
          {open.demo && <p className="note">{T("Η αναφορά έχει δοκιμαστικά δεδομένα. Το email θα το γράφει καθαρά.", "This report holds demo data. The e-mail will say so plainly.")}</p>}
          <div className="row"><button className="btn pri" disabled={!pick2.length} onClick={mailIt}>{T("Αποστολή", "Send")}</button><button className="btn" onClick={() => setPeople(null)}>{T("Άκυρο", "Cancel")}</button></div>
        </div>}
        <p style={{ maxWidth: 900 }}>{open.narrative.summary}</p>
        <p className="note">{open.engine === "claude" ? T("Το κείμενο το έγραψε ο ψηφιακός βοηθός. Κάθε αριθμός του ελέγχθηκε με τα στοιχεία της αναφοράς.", "The text was written by the assistant. Every number in it was checked against the report's figures.") : T("Κείμενο του συστήματος, χωρίς ψηφιακό βοηθό.", "System text, without the assistant.")}
          {open.narrative.rejected?.length > 0 && <> {T("Απορρίφθηκαν από τον έλεγχο αριθμών", "Rejected by the number check")}: {open.narrative.rejected.join("; ")}</>}</p>
        <div className="grid" style={{ marginTop: 14 }}>{SEC.map(([k, el, en]) => open.sections[k].length > 0 && <div key={k} className="grid" style={{ gap: 10 }}><h3>{T(el, en)}</h3>{open.sections[k].map((it: any, i: number) => <Item key={i} it={it} />)}</div>)}</div>
      </Panel>
    )}
    <Schedules onSent={load} />
    <Panel title={T("Αναφορές που έχουν δημιουργηθεί", "Reports created")}>
      <Table limit={20} rows={rows} empty={T("Δεν έχει δημιουργηθεί αναφορά ακόμη.", "No report has been created yet.")} cols={[
        { k: "start", label: T("Περίοδος", "Period"), fmt: (_v, r) => <button className="btn link" onClick={() => api.get(`/reports/${r.id}`).then(setOpen)}>{f.date(r.start)} – {f.date(r.end)}</button> },
        { k: "kind", label: T("Είδος", "Kind"), fmt: (v) => T(...kinds[v]) }, { k: "lang", label: T("Γλώσσα", "Language"), fmt: (v) => (v === "el" ? "Ελληνικά" : "English") },
        { k: "engine", label: T("Κείμενο", "Text"), fmt: (v) => (v === "claude" ? T("Ψηφιακός βοηθός", "Assistant") : T("Σύστημα", "System")) }, { k: "demo", label: T("Δεδομένα", "Data"), fmt: (v) => (v ? <span className="chip medium">DEMO</span> : T("Πραγματικά", "Real")) },
        { k: "created_at", label: T("Δημιουργήθηκε", "Created"), fmt: (v, r) => <>{f.stamp(v)}<span className="p">{r.created_by}</span></> },
        { k: "id", label: "", sort: false, fmt: (v, r) => <div className="row">{user.perms.export && <a className="btn" href={`/api/reports/${v}/pdf`}>PDF</a>}{user.perms.report && <button className="btn" onClick={() => confirm(T("Να διαγραφεί η αναφορά;", "Delete this report?")) && api.del(`/reports/${r.id}`).then(load)}>{T("Διαγραφή", "Delete")}</button>}</div> }]} />
    </Panel>
  </>);
}


const DAYS: [string, string][] = [["Δευτέρα", "Monday"], ["Τρίτη", "Tuesday"], ["Τετάρτη", "Wednesday"], ["Πέμπτη", "Thursday"], ["Παρασκευή", "Friday"], ["Σάββατο", "Saturday"], ["Κυριακή", "Sunday"]];
const BLANK = { id: 0, name: "", freq: "monthly", day: 3, lang: "el", use_ai: true, user_ids: [] as number[], active: true };

/** Reports that ePulse sends by itself, weekly or monthly, to ePulse users. */
function Schedules({ onSent }: { onSent: () => void }) {
  const T = useT(); const f = useFmt(); const { user, meta } = useApp();
  const [rows, setRows] = useState<any[]>([]); const [ed, setEd] = useState<any | null>(null); const [people, setPeople] = useState<any[]>([]);
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(0);
  const load = () => api.get("/report-schedules").then(setRows);
  useEffect(() => { load(); }, []);
  const can = user.perms.report;
  const edit = (s: any) => { setErr(""); setEd({ ...s }); if (!people.length) api.get("/reports-recipients").then(setPeople); };
  const save = () => { const b = { ...ed, name: ed.name.trim() }; (ed.id ? api.put(`/report-schedules/${ed.id}`, b) : api.post("/report-schedules", b)).then(() => { setEd(null); load(); }).catch((e) => setErr(e.message)); };
  const now = (s: any) => { setBusy(s.id); api.post(`/report-schedules/${s.id}/run`).then(() => { load(); onSent(); }).catch((e) => alert(e.message)).finally(() => setBusy(0)); };
  const when = (s: any) => s.freq === "weekly" ? T(`Κάθε ${DAYS[s.day][0]}, για την προηγούμενη εβδομάδα`, `Every ${DAYS[s.day][1]}, for the week before`) : T(`Από τις ${s.day} του μήνα, για τον προηγούμενο μήνα`, `From day ${s.day} of the month, for the month before`);
  const state = (s: any) => {
    if (!s.active) return <span className="chip">{T("Σε παύση", "Paused")}</span>;
    const m: Record<string, [string, string, string]> = {
      new: ["", "Δεν έχει τρέξει ακόμη", "Not run yet"], sent: ["green", "Στάλθηκε", "Sent"],
      wait_data: ["medium", "Περιμένει τα στοιχεία της περιόδου", "Waiting for the period's figures"],
      wait_daily: ["medium", "Περιμένει ημερήσια στοιχεία: χρειάζεται σύνδεση με το Google Analytics", "Waiting for daily figures: Google Analytics must be connected"],
      wait_mail: ["medium", "Περιμένει τη ρύθμιση της αλληλογραφίας", "Waiting for e-mail to be set up"],
      no_people: ["high", "Κανένας παραλήπτης με ενεργό λογαριασμό και email", "No recipient with an active account and e-mail"], error: ["high", "Η αποστολή απέτυχε", "Sending failed"] };
    const [c, el, en] = m[s.status] || m.new;
    return <><span className={"chip " + c}>{T(el, en)}</span>{s.message && <span className="p">{s.message}{s.status === "sent" ? " " + T("παραλήπτες", "recipients") : ""}</span>}{s.checked_at && <span className="p">{f.stamp(s.checked_at)}</span>}</>;
  };
  return (
    <Panel title={T("Αυτόματη αποστολή αναφορών", "Reports sent automatically")} sub={T("Το ePulse ετοιμάζει την αναφορά και τη στέλνει με email, κάθε εβδομάδα ή κάθε μήνα.", "ePulse prepares the report and e-mails it, every week or every month.")}
      actions={can && !ed ? <button className="btn pri" onClick={() => edit(BLANK)}>{T("Νέα αυτόματη αποστολή", "New automatic report")}</button> : undefined}>
      {!meta.mail && <p className="note">{T("Η αλληλογραφία δεν έχει ρυθμιστεί ακόμη. Μπορείτε να ορίσετε αποστολές τώρα. Θα ξεκινήσουν μόλις ρυθμιστεί, στις «Πηγές δεδομένων».", "E-mail is not set up yet. You can define reports now. They start once it is set up, under Data sources.")}</p>}
      {ed && <div className="panel" style={{ marginBottom: 12 }}>
        <div className="row" style={{ alignItems: "flex-end", gap: "10px 16px" }}>
          <label className="small">{T("Όνομα", "Name")}<input className="in" style={{ width: 240, display: "block" }} value={ed.name} maxLength={120} onChange={(e) => setEd({ ...ed, name: e.target.value })} placeholder={T("π.χ. Μηνιαία για το Μάρκετινγκ", "e.g. Monthly for Marketing")} /></label>
          <Seg value={ed.freq} onChange={(v) => setEd({ ...ed, freq: v, day: v === "weekly" ? 0 : 3 })} options={[["monthly", T("Κάθε μήνα", "Monthly")], ["weekly", T("Κάθε εβδομάδα", "Weekly")]]} />
          <label className="small">{ed.freq === "weekly" ? T("Ημέρα αποστολής", "Day to send") : T("Από ποια ημέρα του μήνα", "From which day of the month")}
            <select className="in" style={{ display: "block" }} value={ed.day} onChange={(e) => setEd({ ...ed, day: +e.target.value })}>
              {ed.freq === "weekly" ? DAYS.map((d, i) => <option key={i} value={i}>{T(...d)}</option>) : Array.from({ length: 28 }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1}</option>)}
            </select></label>
          <Seg value={ed.lang} onChange={(v) => setEd({ ...ed, lang: v })} options={[["el", "Ελληνικά"], ["en", "English"]]} />
          <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={ed.use_ai} onChange={(e) => setEd({ ...ed, use_ai: e.target.checked })} />{T("Κείμενο από τον ψηφιακό βοηθό, όταν είναι ρυθμισμένος", "Text by the assistant, when it is set up")}</label>
          <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={ed.active} onChange={(e) => setEd({ ...ed, active: e.target.checked })} />{T("Ενεργή", "Active")}</label>
        </div>
        <p className="small" style={{ margin: "12px 0 4px" }}><b>{T("Παραλήπτες (χρήστες του ePulse)", "Recipients (ePulse users)")}</b></p>
        <div className="row" style={{ gap: "6px 16px" }}>{people.map((u) => <label key={u.id} className="row small" style={{ gap: 6 }}><input type="checkbox" checked={ed.user_ids.includes(u.id)} onChange={(e) => setEd({ ...ed, user_ids: e.target.checked ? [...ed.user_ids, u.id] : ed.user_ids.filter((x: number) => x !== u.id) })} />{u.name}</label>)}</div>
        <p className="note">{ed.freq === "weekly"
          ? T("Η εβδομαδιαία αναφορά καλύπτει Δευτέρα έως Κυριακή και χρειάζεται ημερήσια στοιχεία. Όσο τα στοιχεία έρχονται μόνο από μηνιαία αρχεία, μένει σε αναμονή και δεν στέλνει τίποτα.", "The weekly report covers Monday to Sunday and needs daily figures. While the figures come from monthly files only, it stays on hold and sends nothing.")
          : T("Η αναφορά φεύγει το πρώτο βράδυ, από την ημέρα που ορίσατε, που τα στοιχεία του προηγούμενου μήνα έχουν φορτωθεί. Δεν στέλνεται ποτέ κενή.", "The report leaves on the first night, from the day you set, on which the previous month's figures are loaded. It is never sent empty.")}</p>
        {err && <p className="err small">{err}</p>}
        <div className="row"><button className="btn pri" disabled={!ed.name.trim() || !ed.user_ids.length} onClick={save}>{T("Αποθήκευση", "Save")}</button><button className="btn" onClick={() => setEd(null)}>{T("Άκυρο", "Cancel")}</button></div>
      </div>}
      <Table limit={20} rows={rows} empty={T("Δεν έχει οριστεί αυτόματη αποστολή.", "No automatic report has been set up.")} cols={[
        { k: "name", label: T("Όνομα", "Name"), fmt: (v, r) => <>{v}<span className="p">{r.lang === "el" ? "Ελληνικά" : "English"}</span></> },
        { k: "freq", label: T("Πότε", "When"), fmt: (_v, r) => when(r) },
        { k: "recipients", label: T("Παραλήπτες", "Recipients"), sort: false, fmt: (v) => v.join(", ") || "–" },
        { k: "status", label: T("Κατάσταση", "Status"), fmt: (_v, r) => state(r) },
        { k: "id", label: "", sort: false, fmt: (_v, r) => can ? <div className="row"><button className="btn" disabled={busy === r.id} onClick={() => now(r)}>{busy === r.id ? T("Στέλνεται…", "Sending…") : T("Αποστολή τώρα", "Send now")}</button><button className="btn" onClick={() => edit(r)}>{T("Αλλαγή", "Change")}</button><button className="btn" onClick={() => confirm(T("Να διαγραφεί η αυτόματη αποστολή;", "Delete this automatic report?")) && api.del(`/report-schedules/${r.id}`).then(load)}>{T("Διαγραφή", "Delete")}</button></div> : null }]} />
    </Panel>
  );
}
