import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, fmtDT, num, pct, useApp, ymd } from "../ctx";
import { Empty, Field, Modal } from "../ui";
import { Schedules, ShareLinks } from "./Schedules";

/** Report downloads. Plain links, so they also work in Safari on iPhone and in the installed app. */
export function ExportButtons({ query }: { query: string }) {
  const { L, lang, can } = useApp();
  if (!can("stats.export")) return null;
  return <div className="row" role="group" aria-label={L("Κατεβάστε την αναφορά", "Download the report")}>
    <span className="small muted">{L("Κατεβάστε την αναφορά:", "Download the report:")}</span>
    {[["xlsx", "Excel"], ["pdf", "PDF"], ["pptx", "PowerPoint"], ["html", "HTML"]].map(([f, label]) =>
      <a key={f} className="btn sm" href={`/api/stats/export?format=${f}&lang=${lang}&${query}`} download>{label}</a>)}
  </div>;
}

function LineChart({ labels, values, title }: { labels: string[]; values: number[]; title: string }) {
  const max = Math.max(...values, 1), n = values.length, W = 720, H = 200;
  const x = (i: number) => 56 + (n === 1 ? 320 : i * (640 / (n - 1))), y = (v: number) => 170 - (v / max) * 140;
  const step = Math.ceil(n / 9);
  return <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} style={{ width: "100%", maxHeight: 260 }}>
    {[0, 0.5, 1].map(f => <g key={f}><line x1={56} x2={700} y1={y(max * f)} y2={y(max * f)} stroke="var(--line)" />
      <text x={50} y={y(max * f) + 4} textAnchor="end" fontSize={12} fill="var(--muted)">{num(max * f)}</text></g>)}
    <polyline fill="none" stroke="var(--blue-deep)" strokeWidth={2.5} points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
    {values.map((v, i) => <g key={i}><circle cx={x(i)} cy={y(v)} r={4} fill="var(--blue-deep)"><title>{labels[i]}: {num(v)}</title></circle>
      {i % step === 0 && <text x={x(i)} y={190} textAnchor="middle" fontSize={12} fill="var(--muted)">{labels[i]}</text>}</g>)}
  </svg>;
}

function Import({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const { L, B, meta, toast } = useApp();
  const [file, setFile] = useState<File | null>(null);
  const [account, setAccount] = useState(String(meta.accounts.find((a: any) => a.active)?.id || ""));
  const [fmt, setFmt] = useState("auto");
  const [pre, setPre] = useState<any>(null);
  const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  const send = async (commit: boolean) => {
    if (!file) return;
    const fd = new FormData(); fd.set("file", file); fd.set("account_id", account); fd.set("date_format", fmt); fd.set("commit", String(commit));
    setBusy(true); setMsg("");
    try {
      const r = await api.post("/stats/import", fd);
      if (commit) { toast(L(`Εισήχθησαν ${r.rows} γραμμές.`, `${r.rows} rows loaded.`)); onDone(); } else setPre(r);
    } catch (e: any) {
      setPre(null);
      if (e.detail === "AMBIGUOUS_DATES") { setFmt("mdy"); setMsg(L("Δεν φαίνεται από το αρχείο αν οι ημερομηνίες γράφονται ημέρα/μήνας ή μήνας/ημέρα. Επιλέξτε τη μορφή και δοκιμάστε ξανά. Τα αρχεία της Meta γράφουν πρώτα τον μήνα.", "The file doesn't show whether dates are day/month or month/day. Choose the format and try again. Meta files put the month first.")); }
      else setMsg(typeof e.detail === "string" ? e.detail : L("Το αρχείο δεν διαβάστηκε.", "The file could not be read."));
    } finally { setBusy(false); }
  };
  const M: Record<string, [string, string]> = { reach: ["Απήχηση", "Reach"], impressions: ["Εμφανίσεις", "Impressions"], eng: ["Αλληλεπιδράσεις", "Engagements"], clicks: ["Κλικ", "Clicks"], followers: ["Ακόλουθοι", "Followers"], date: ["Ημερομηνία", "Date"], ext_id: ["Κωδικός ανάρτησης", "Post ID"], label: ["Κείμενο", "Text"], permalink: ["Σύνδεσμος", "Link"] };
  return <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(false); }}>
    <p className="muted" style={{ marginTop: 0 }}>{L("Εξαγάγετε τα στατιστικά από το δίκτυο σε CSV (π.χ. Meta Business Suite, Insights, Εξαγωγή δεδομένων) και ανεβάστε το αρχείο εδώ. Πρώτα βλέπετε τι διαβάστηκε και μετά το αποθηκεύετε.",
      "Export the statistics from the network as CSV (e.g. Meta Business Suite, Insights, Export data) and upload the file here. You first see what was read, then you save it.")}</p>
    <Field label={L("Λογαριασμός", "Account")}><select className="w" value={account} onChange={e => { setAccount(e.target.value); setPre(null); }}>
      {meta.accounts.filter((a: any) => a.active).map((a: any) => <option key={a.id} value={a.id}>{meta.nets[a.network].n}: {B(a)}</option>)}</select></Field>
    <Field label={L("Αρχείο CSV", "CSV file")}><input type="file" accept=".csv,text/csv,text/plain" required onChange={e => { setFile(e.target.files?.[0] || null); setPre(null); }} /></Field>
    <Field label={L("Μορφή ημερομηνίας στο αρχείο", "Date format in the file")}><select value={fmt} onChange={e => { setFmt(e.target.value); setPre(null); }}>
      <option value="auto">{L("Αυτόματη αναγνώριση", "Detect automatically")}</option><option value="dmy">{L("Ημέρα/Μήνας/Έτος", "Day/Month/Year")}</option><option value="mdy">{L("Μήνας/Ημέρα/Έτος (Meta)", "Month/Day/Year (Meta)")}</option></select></Field>
    {msg && <div className="box err" role="alert" style={{ marginTop: 10 }}>{msg}</div>}
    {pre && <div className="box info" style={{ marginTop: 12 }} role="status">
      <b>{L("Τι διαβάστηκε", "What was read")}</b>
      <ul><li>{pre.rows} {pre.level === "post" ? L("αναρτήσεις", "posts") : L("ημέρες", "days")}, {fmtDay(pre.date_from)} – {fmtDay(pre.date_to)}</li>
        <li>{Object.entries(pre.totals).map(([k, v]: any) => `${L(...M[k])}: ${num(v)}`).join(" · ")}</li>
        <li>{L("Στήλες που χρησιμοποιήθηκαν: ", "Columns used: ")}{Object.entries(pre.used).map(([k, v]) => `${v} → ${L(...M[k])}`).join(", ")}</li>
        {pre.ignored.length > 0 && <li>{L("Στήλες που δεν χρησιμοποιήθηκαν: ", "Columns not used: ")}{pre.ignored.join(", ")}</li>}
        {pre.skipped > 0 && <li>{L(`${pre.skipped} γραμμές χωρίς ημερομηνία ή αριθμούς (π.χ. γραμμή συνόλου) παραλείφθηκαν.`, `${pre.skipped} rows without a date or figures (e.g. a total line) were skipped.`)}</li>}</ul>
      <p style={{ margin: "6px 0 0" }}>{L("Αν υπάρχουν ήδη στοιχεία για τον ίδιο λογαριασμό και τις ίδιες ημερομηνίες, αντικαθίστανται.", "Figures already stored for the same account and dates are replaced.")}</p></div>}
    <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={onCancel}>{L("Ακύρωση", "Cancel")}</button>
      {!pre ? <button className="btn p" disabled={busy || !file}>{L("Έλεγχος αρχείου", "Check the file")}</button>
        : <button type="button" className="btn p" disabled={busy} onClick={() => send(true)}>{L("Αποθήκευση στοιχείων", "Save the figures")}</button>}</div>
  </form>;
}

export function Stats() {
  const { L, B, meta, err, can } = useApp();
  const today = new Date(), ago = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return d; };
  const [start, setStart] = useState(ymd(ago(27))); const [end, setEnd] = useState(ymd(today));
  const [account, setAccount] = useState("");
  const [s, setS] = useState<any>(null); const [imports, setImports] = useState<any[]>([]);
  const [modal, setModal] = useState(false);
  const query = `start=${start}&end=${end}${account ? "&account_id=" + account : ""}`;
  const load = () => { if (start && end && start <= end) { api.get("/stats?" + query).then(setS).catch(err); api.get("/stats/imports").then(setImports).catch(() => { }); } };
  useEffect(load, [query]);
  const preset = (a: Date, b: Date) => { setStart(ymd(a)); setEnd(ymd(b)); };
  const change = (cur: number, prev: number) => !prev ? L("χωρίς στοιχεία προηγούμενης περιόδου", "no figures for the previous period") : `${cur >= prev ? "+" : ""}${pct(cur / prev - 1)} ${L("από την προηγούμενη περίοδο", "on the previous period")}`;
  const acc = (id: number) => meta.accounts.find((a: any) => a.id === id);
  const t = s?.totals, p = s?.prev;
  const withData = (s?.accounts || []).filter((a: any) => a.posts || a.reach || a.impressions || a.eng || a.clicks || a.followers != null);
  const shown = withData.length ? withData : (s?.accounts || []);
  return <div className="stack">
    <div className="row" style={{ alignItems: "flex-end" }}>
      <Field label={L("Από", "From")}><input type="date" value={start} max={end} onChange={e => setStart(e.target.value)} /></Field>
      <Field label={L("Έως", "To")}><input type="date" value={end} min={start} onChange={e => setEnd(e.target.value)} /></Field>
      <Field label={L("Λογαριασμός", "Account")}><select value={account} onChange={e => setAccount(e.target.value)}><option value="">{L("Όλοι οι λογαριασμοί", "All accounts")}</option>
        {(s?.accounts.length && !account ? s.accounts : meta.accounts).map((a: any) => <option key={a.id} value={a.id}>{meta.nets[a.network].n}: {B(a)}</option>)}</select></Field>
      <div className="row" style={{ gap: 6 }}>
        <button className="btn sm" onClick={() => preset(ago(27), today)}>{L("4 εβδομάδες", "4 weeks")}</button>
        <button className="btn sm" onClick={() => preset(new Date(today.getFullYear(), today.getMonth(), 1), today)}>{L("Αυτός ο μήνας", "This month")}</button>
        <button className="btn sm" onClick={() => preset(new Date(today.getFullYear(), today.getMonth() - 1, 1), new Date(today.getFullYear(), today.getMonth(), 0))}>{L("Προηγούμενος μήνας", "Last month")}</button></div>
      <span className="sp" />
      {can("stats.import") && <button className="btn p" onClick={() => setModal(true)}>+ {L("Εισαγωγή CSV", "Import CSV")}</button>}
    </div>
    {s && !s.has_data && <div className="box info">{L("Δεν υπάρχουν στατιστικά για αυτή την περίοδο.", "There are no statistics for this period.")} {can("stats.import") && L("Ανεβάστε ένα αρχείο CSV από το δίκτυο για να ξεκινήσετε.", "Upload a CSV file from the network to start.")}</div>}
    {s && <>
      <div className="grid g4">
        {[[L("Απήχηση", "Reach"), num(t.reach), change(t.reach, p.reach)], [L("Αλληλεπιδράσεις", "Engagements"), num(t.eng), change(t.eng, p.eng)],
          [L("Κλικ σε συνδέσμους", "Link clicks"), num(t.clicks), change(t.clicks, p.clicks)],
          [L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), t.reach ? (t.eng / t.reach * 100).toLocaleString("el-GR", { maximumFractionDigits: 1 }) + "%" : "–", `${num(t.posts)} ${L("αναρτήσεις", "posts")}`]]
          .map(([l, v, n]) => <div key={l} className="card kpi"><div className="l">{l}</div><div className="v">{v}</div><div className="small muted">{n}</div></div>)}
      </div>
      <ExportButtons query={query} />
      {s.has_data && <section className="card"><h2>{L("Απήχηση ανά εβδομάδα", "Reach by week")}</h2>
        <LineChart title={L("Απήχηση ανά εβδομάδα", "Reach by week")} labels={s.weeks.map((w: any) => fmtDay(w.week).slice(0, 5))} values={s.weeks.map((w: any) => w.reach)} />
        <details><summary className="small">{L("Τα ίδια στοιχεία σε πίνακα", "The same figures as a table")}</summary>
          <table className="t resp" style={{ marginTop: 8 }}><thead><tr><th>{L("Εβδομάδα από", "Week starting")}</th><th className="num">{L("Απήχηση", "Reach")}</th><th className="num">{L("Αλληλεπιδράσεις", "Engagements")}</th><th className="num">{L("Κλικ", "Clicks")}</th></tr></thead>
            <tbody>{s.weeks.map((w: any) => <tr key={w.week}><td data-l={L("Εβδομάδα από", "Week starting")}>{fmtDay(w.week)}</td><td className="num" data-l={L("Απήχηση", "Reach")}>{num(w.reach)}</td><td className="num" data-l={L("Αλληλεπιδράσεις", "Engagements")}>{num(w.eng)}</td><td className="num" data-l={L("Κλικ", "Clicks")}>{num(w.clicks)}</td></tr>)}</tbody></table></details></section>}
      <section className="card"><h2>{L("Ανά λογαριασμό", "By account")}</h2>
        <table className="t resp" style={{ marginTop: 10 }}><thead><tr><th>{L("Λογαριασμός", "Account")}</th><th className="num">{L("Αναρτήσεις", "Posts")}</th><th className="num">{L("Απήχηση", "Reach")}</th><th className="num">{L("Εμφανίσεις", "Impressions")}</th><th className="num">{L("Αλληλεπιδράσεις", "Engagements")}</th><th className="num">{L("Κλικ", "Clicks")}</th><th className="num">{L("Ακόλουθοι", "Followers")}</th></tr></thead>
          <tbody>{shown.map((a: any) => <tr key={a.id}><td data-l={L("Λογαριασμός", "Account")}><span className="net" aria-hidden="true">{meta.nets[a.network].s}</span> {meta.nets[a.network].n}: {B(a)}</td>
            <td className="num" data-l={L("Αναρτήσεις", "Posts")}>{num(a.posts)}</td><td className="num" data-l={L("Απήχηση", "Reach")}>{num(a.reach)}</td><td className="num" data-l={L("Εμφανίσεις", "Impressions")}>{num(a.impressions)}</td>
            <td className="num" data-l={L("Αλληλεπιδράσεις", "Engagements")}>{num(a.eng)}</td><td className="num" data-l={L("Κλικ", "Clicks")}>{num(a.clicks)}</td><td className="num" data-l={L("Ακόλουθοι", "Followers")}>{a.followers == null ? "–" : num(a.followers)}</td></tr>)}</tbody></table>
        {shown.length < s.accounts.length && <p className="small muted">{L(`${s.accounts.length - shown.length} λογαριασμοί δεν έχουν στοιχεία σε αυτή την περίοδο και δεν εμφανίζονται.`, `${s.accounts.length - shown.length} accounts have no figures in this period and are not shown.`)}</p>}
        <p className="small muted" style={{ marginBottom: 0 }}>{L("Η απήχηση είναι το άθροισμα της απήχησης κάθε ανάρτησης. Το ίδιο άτομο μπορεί να μετρηθεί σε περισσότερες από μία αναρτήσεις.", "Reach is the sum of each post's reach. The same person can be counted in more than one post.")}</p></section>
      {s.top.length > 0 && <section className="card"><h2>{L("Αναρτήσεις με τις περισσότερες αλληλεπιδράσεις", "Posts with the most engagements")}</h2><div className="list">
        {s.top.map((x: any, i: number) => <div key={i} className="item"><div className="when">{fmtDay(x.date)}</div>
          <div className="body"><div className="clamp">{x.label || "—"}</div><div className="small muted">{meta.nets[acc(x.account_id).network].n}: {B(acc(x.account_id))} · {L("απήχηση", "reach")} {num(x.reach)} · {L("αλληλεπιδράσεις", "engagements")} {num(x.eng)} · {L("κλικ", "clicks")} {num(x.clicks)}</div></div>
          {x.post_id && <a className="btn sm" href={`#/compose/${x.post_id}`}>#{x.post_id}</a>}</div>)}</div></section>}
    </>}
    <section className="card"><h2>{L("Αρχεία που έχουν εισαχθεί", "Files loaded")}</h2>
      {imports.length === 0 ? <Empty>{L("Δεν έχει εισαχθεί κανένα αρχείο.", "No files have been loaded.")}</Empty> :
        <table className="t resp" style={{ marginTop: 10 }}><thead><tr><th>{L("Πότε", "When")}</th><th>{L("Λογαριασμός", "Account")}</th><th>{L("Αρχείο", "File")}</th><th>{L("Περίοδος", "Period")}</th><th className="num">{L("Γραμμές", "Rows")}</th></tr></thead>
          <tbody>{imports.map(i => <tr key={i.id}><td data-l={L("Πότε", "When")}>{fmtDT(i.at)}</td><td data-l={L("Λογαριασμός", "Account")}>{meta.nets[acc(i.account_id).network].n}: {B(acc(i.account_id))}</td>
            <td data-l={L("Αρχείο", "File")} style={{ wordBreak: "break-all" }}>{i.filename}</td><td data-l={L("Περίοδος", "Period")}>{fmtDay(i.date_from)} – {fmtDay(i.date_to)}</td><td className="num" data-l={L("Γραμμές", "Rows")}>{i.rows}</td></tr>)}</tbody></table>}</section>
    {can("stats.share") && <section className="card stack"><h2>{L("Αποστολή αναφορών με email", "Reports by e-mail")}</h2><Schedules /></section>}
    {can("stats.share") && <section className="card stack"><h2>{L("Σύνδεσμος κοινοποίησης", "Share link")}</h2><ShareLinks start={start} end={end} account={account} /></section>}
    {modal && <Modal title={L("Εισαγωγή στατιστικών από CSV", "Import statistics from CSV")} onClose={() => setModal(false)}><Import onCancel={() => setModal(false)} onDone={() => { setModal(false); load(); }} /></Modal>}
  </div>;
}
