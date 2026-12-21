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
  const kinds: Record<string, [string, string]> = { monthly: ["Μηνιαία", "Monthly"], quarterly: ["Τριμηνιαία", "Quarterly"], insights: ["Άλλη περίοδος", "Other period"] };
  return (<>
    {user.perms.report && (
      <Panel title={T("Νέα αναφορά", "New report")} sub={T("Η μηνιαία αναφορά της ιστοσελίδας για τη Διοίκηση.", "SHSO Monthly Digital Business Intelligence Report")}>
        <div className="row">
          <Seg value={kind} onChange={setKind} options={Object.entries(kinds).map(([k, v]) => [k, T(...v)])} />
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
