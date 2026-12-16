import { FormEvent, useEffect, useRef, useState } from "react";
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

function LineChart({ labels, values, values2, title, names }: { labels: string[]; values: number[]; values2?: number[]; title: string; names?: [string, string] }) {
  const max = Math.max(...values, ...(values2 || []), 1), n = values.length, W = 720, H = 200;
  const x = (i: number) => 56 + (n === 1 ? 320 : i * (640 / (n - 1))), y = (v: number) => 170 - (v / max) * 140;
  const step = Math.ceil(n / 9), dots = n <= 60;
  return <><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} style={{ width: "100%", maxHeight: 260 }}>
    {[0, 0.5, 1].map(f => <g key={f}><line x1={56} x2={700} y1={y(max * f)} y2={y(max * f)} stroke="var(--line)" />
      <text x={50} y={y(max * f) + 4} textAnchor="end" fontSize={12} fill="var(--muted)">{num(max * f)}</text></g>)}
    {values2 && <polyline fill="none" stroke="var(--muted)" strokeWidth={2} strokeDasharray="6 4" points={values2.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />}
    <polyline fill="none" stroke="var(--blue-deep)" strokeWidth={2.5} points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
    {values.map((v, i) => <g key={i}>{dots && <circle cx={x(i)} cy={y(v)} r={4} fill="var(--blue-deep)"><title>{labels[i]}: {num(v)}{values2 ? ` / ${num(values2[i])}` : ""}</title></circle>}
      {i % step === 0 && <text x={x(i)} y={190} textAnchor="middle" fontSize={12} fill="var(--muted)">{labels[i]}</text>}</g>)}
  </svg>
    {values2 && names && <div className="row small muted" style={{ gap: 16 }}>
      <span><svg width="28" height="8" aria-hidden="true"><line x1="0" x2="28" y1="4" y2="4" stroke="var(--blue-deep)" strokeWidth="2.5" /></svg> {names[0]}</span>
      <span><svg width="28" height="8" aria-hidden="true"><line x1="0" x2="28" y1="4" y2="4" stroke="var(--muted)" strokeWidth="2" strokeDasharray="6 4" /></svg> {names[1]}</span></div>}</>;
}

const MEAS: [string, string, string][] = [["posts", "Αναρτήσεις", "Posts"], ["reach", "Απήχηση", "Reach"], ["impressions", "Εμφανίσεις", "Impressions"], ["eng", "Αλληλεπιδράσεις", "Engagements"], ["clicks", "Κλικ", "Clicks"]];
const signed = (v: number) => (v > 0 ? "+" : v < 0 ? "-" : "") + num(Math.abs(v));
const tone = (v: number) => v > 0 ? " up" : v < 0 ? " down" : "";

/** Four cells side by side: current, previous, variance, variance %. No percentage when the earlier figure is zero or clearly incomplete. */
function Quad({ cur, prev, labels }: { cur: number; prev: number; labels: string[] }) {
  const ok = prev > 0 && cur <= 11 * prev, d = cur - prev;
  return <><td className="num" data-l={labels[0]}>{num(cur)}</td><td className="num" data-l={labels[1]}>{num(prev)}</td>
    <td className={"num" + tone(d)} data-l={labels[2]}>{signed(d)}</td>
    <td className={"num" + tone(ok ? d : 0)} data-l={labels[3]}>{ok ? (d > 0 ? "+" : d < 0 ? "-" : "") + pct(Math.abs(d / prev)) : "–"}</td></>;
}

/** The two periods as two bars on one scale, so the difference is seen before it is read. */
function Pair({ cur, prev, max }: { cur: number; prev: number; max?: number }) {
  const m = max || Math.max(cur, prev, 1);
  return <div className="pair" aria-hidden="true"><i style={{ width: `${cur / m * 100}%` }} /><i className="was" style={{ width: `${prev / m * 100}%` }} /></div>;
}

function Key({ cs, ps }: { cs: string; ps: string }) {
  return <span className="pair-key"><i />{cs}<i className="was" />{ps}</span>;
}

function BarChart({ labels, values, values2, title, names }: { labels: string[]; values: number[]; values2?: number[]; title: string; names: string[] }) {
  const max = Math.max(...values, ...(values2 || []), 1), n = values.length, W = 720, H = 210, slot = 640 / n, bw = Math.min(34, slot * (values2 ? 0.36 : 0.6));
  const y = (v: number) => 170 - (v / max) * 140, x = (i: number) => 56 + slot * (i + 0.5);
  return <><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} style={{ width: "100%", maxHeight: 280 }}>
    {[0, 0.5, 1].map(f => <g key={f}><line x1={56} x2={700} y1={y(max * f)} y2={y(max * f)} stroke="var(--line)" />
      <text x={50} y={y(max * f) + 4} textAnchor="end" fontSize={12} fill="var(--muted)">{num(max * f)}</text></g>)}
    {values.map((v, i) => <g key={i}>
      <rect x={x(i) - (values2 ? bw : bw / 2)} y={y(v)} width={bw} height={170 - y(v)} fill="var(--blue-deep)"><title>{labels[i]} {names[0]}: {num(v)}</title></rect>
      {values2 && <rect x={x(i)} y={y(values2[i])} width={bw} height={170 - y(values2[i])} fill="#B8C2CC"><title>{labels[i]} {names[1]}: {num(values2[i])}</title></rect>}
      <text x={x(i)} y={190} textAnchor="middle" fontSize={12} fill="var(--muted)">{n > 14 && i % 2 ? "" : labels[i]}</text></g>)}
  </svg>
    {values2 && <div className="small muted"><Key cs={names[0]} ps={names[1]} /></div>}</>;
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
      if (commit) { const n = r.parts.reduce((a: number, p: any) => a + p.rows, 0); toast(L(`Εισήχθησαν ${n} γραμμές.`, `${n} rows loaded.`)); onDone(); } else setPre(r);
    } catch (e: any) {
      setPre(null);
      if (e.detail === "AMBIGUOUS_DATES") { setFmt("mdy"); setMsg(L("Δεν φαίνεται από το αρχείο αν οι ημερομηνίες γράφονται ημέρα/μήνας ή μήνας/ημέρα. Επιλέξτε τη μορφή και δοκιμάστε ξανά. Τα αρχεία της Meta γράφουν πρώτα τον μήνα.", "The file doesn't show whether dates are day/month or month/day. Choose the format and try again. Meta files put the month first.")); }
      else setMsg(typeof e.detail === "string" ? e.detail : L("Το αρχείο δεν διαβάστηκε.", "The file could not be read."));
    } finally { setBusy(false); }
  };
  const M: Record<string, [string, string]> = { reach: ["Απήχηση", "Reach"], impressions: ["Εμφανίσεις", "Impressions"], eng: ["Αλληλεπιδράσεις", "Engagements"], clicks: ["Κλικ", "Clicks"], followers: ["Ακόλουθοι", "Followers"], date: ["Ημερομηνία", "Date"], ext_id: ["Κωδικός ανάρτησης", "Post ID"], label: ["Κείμενο", "Text"], permalink: ["Σύνδεσμος", "Link"] };
  return <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(false); }}>
    <p className="muted" style={{ marginTop: 0 }}>{L("Ανεβάστε το αρχείο όπως το δίνει το δίκτυο: CSV, Excel (.xlsx ή .xls) ή zip. Δεν χρειάζεται να το αλλάξετε. Πρώτα βλέπετε τι διαβάστηκε και μετά το αποθηκεύετε.",
      "Upload the file as the network gives it: CSV, Excel (.xlsx or .xls) or zip. There is no need to change it. You first see what was read, then you save it.")}</p>
    <Field label={L("Λογαριασμός", "Account")}><select className="w" value={account} onChange={e => { setAccount(e.target.value); setPre(null); }}>
      {meta.accounts.filter((a: any) => a.active).map((a: any) => <option key={a.id} value={a.id}>{meta.nets[a.network].n}: {B(a)}</option>)}</select></Field>
    <Field label={L("Αρχείο", "File")}><input type="file" accept=".csv,.xlsx,.xls,.zip,text/csv,text/plain" required onChange={e => { setFile(e.target.files?.[0] || null); setPre(null); }} /></Field>
    <Field label={L("Μορφή ημερομηνίας στο αρχείο", "Date format in the file")}><select value={fmt} onChange={e => { setFmt(e.target.value); setPre(null); }}>
      <option value="auto">{L("Αυτόματη αναγνώριση", "Detect automatically")}</option><option value="dmy">{L("Ημέρα/Μήνας/Έτος", "Day/Month/Year")}</option><option value="mdy">{L("Μήνας/Ημέρα/Έτος (Meta)", "Month/Day/Year (Meta)")}</option></select></Field>
    {msg && <div className="box err" role="alert" style={{ marginTop: 10 }}>{msg}</div>}
    {pre && <div className="box info" style={{ marginTop: 12 }} role="status">
      <b>{L("Τι διαβάστηκε", "What was read")}</b>
      {pre.parts.map((p: any) => <div key={p.level} style={{ marginTop: 6 }}>
        <div style={{ fontWeight: "bold" }}>{p.level === "post" ? L("Ανά ανάρτηση", "Per post") : L("Ανά ημέρα", "Per day")}{p.sheets.length > 1 && <span className="muted" style={{ fontWeight: "normal" }}> · {L("φύλλα: ", "sheets: ")}{p.sheets.join(", ")}</span>}</div>
        <ul style={{ margin: "2px 0 0" }}><li>{p.rows} {p.level === "post" ? L("αναρτήσεις", "posts") : L("ημέρες", "days")}, {fmtDay(p.date_from)} – {fmtDay(p.date_to)}</li>
          <li>{Object.entries(p.totals).map(([k, v]: any) => `${L(...M[k])}: ${num(v)}`).join(" · ")}</li>
          <li>{L("Στήλες που χρησιμοποιήθηκαν: ", "Columns used: ")}{Object.entries(p.used).filter(([k]) => k !== "date").map(([k, v]) => `${v} → ${L(...M[k])}`).join(", ")}</li>
          {p.ignored.length > 0 && <li>{L("Στήλες που δεν χρησιμοποιήθηκαν: ", "Columns not used: ")}{p.ignored.join(", ")}</li>}
          {p.skipped > 0 && <li>{L(`${p.skipped} γραμμές χωρίς ημερομηνία ή αριθμούς (π.χ. γραμμή συνόλου) παραλείφθηκαν.`, `${p.skipped} rows without a date or figures (e.g. a total line) were skipped.`)}</li>}</ul></div>)}
      {pre.notes.includes("meta_time") && <p style={{ margin: "6px 0 0" }}>{L("Το αρχείο της Meta γράφει την ώρα δημοσίευσης σε ώρα Ειρηνικού (ΗΠΑ). Οι ημερομηνίες μετατράπηκαν σε ώρα Κύπρου.", "Meta's file gives the publish time in US Pacific time. The dates were converted to Cyprus time.")}</p>}
      {pre.skipped_sheets.length > 0 && <p style={{ margin: "6px 0 0" }}>{L("Φύλλα χωρίς ημερομηνία ή χωρίς στοιχεία που χρησιμοποιεί το eSocial: ", "Sheets with no date or no figure eSocial uses: ")}{pre.skipped_sheets.join(", ")}</p>}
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
  const [meas, setMeas] = useState("reach"); const seq = useRef(0);
  const [cmp, setCmp] = useState("prev"); const [cStart, setCStart] = useState(""); const [cEnd, setCEnd] = useState("");
  const [s, setS] = useState<any>(null); const [imports, setImports] = useState<any[]>([]);
  const [modal, setModal] = useState(false);
  const cmpOk = cmp !== "custom" || (!!cStart && !!cEnd && cStart <= cEnd);
  const query = `start=${start}&end=${end}${account ? "&account_id=" + account : ""}&compare=${cmp}${cmp === "custom" ? `&compare_start=${cStart}&compare_end=${cEnd}` : ""}`;
  // every request is numbered: an answer that arrives after a newer one was asked for is dropped
  const load = () => { if (start && end && start <= end && cmpOk) { const n = ++seq.current; api.get("/stats?" + query).then(r => { if (n === seq.current) setS(r); }).catch(err); api.get("/stats/imports").then(setImports).catch(() => { }); } };
  useEffect(load, [query]);
  const preset = (a: Date, b: Date) => { setStart(ymd(a)); setEnd(ymd(b)); };
  const what = cmp === "year" ? L("την ίδια περίοδο πέρσι", "the same period last year") : cmp === "custom" ? L("την περίοδο σύγκρισης", "the comparison period") : L("την προηγούμενη περίοδο", "the previous period");
  const change = (cur: number, prev: number) => !prev ? L("χωρίς στοιχεία για ", "no figures for ") + what : cur / prev - 1 > 10 ? L(`τα στοιχεία για ${what} δεν είναι πλήρη`, `the figures for ${what} are incomplete`) : `${cur >= prev ? "+" : ""}${pct(cur / prev - 1)} ${L("από", "on")} ${years && cmp === "custom" ? L("το ", "") + ps : what} (${num(prev)})`;
  const yr = (x: string) => x.slice(0, 4);
  const years = !!s?.prev_start && yr(s.start) === yr(s.end) && yr(s.prev_start) === yr(s.prev_end) && yr(s.start) !== yr(s.prev_start);
  const [cs, ps] = years ? [yr(s.start), yr(s.prev_start)] : [L("Περίοδος", "Period"), L("Περίοδος σύγκρισης", "Comparison period")];
  const vL = L("Μεταβολή", "Variance"), vpL = L("Μεταβολή %", "Variance %");
  const byMonth = !!s && s.weeks.length > 16 && s.months.length >= 3;
  const acc = (id: number) => meta.accounts.find((a: any) => a.id === id);
  const t = s?.totals, p = s?.prev;
  const withData = (s?.accounts || []).filter((a: any) => a.posts || a.reach || a.impressions || a.eng || a.clicks || a.followers != null);
  const shown = withData.length ? withData : (s?.accounts || []);
  const cmpShown = p ? s.accounts.filter((a: any) => a.basis || a.prev.basis) : [];
  // A share of the variance only means something when the accounts do not cancel each other out.
  const gross = cmpShown.reduce((n: number, a: any) => n + Math.abs(a[meas] - a.prev[meas]), 0);
  const shareOk = gross > 0 && Math.abs(t[meas] - p[meas]) >= 0.1 * gross;
  const mixed = cmpShown.filter((a: any) => a.basis && a.prev.basis && a.basis !== a.prev.basis), empty = cmpShown.filter((a: any) => a.basis && !a.prev.basis), gone = cmpShown.filter((a: any) => !a.basis && a.prev.basis);
  return <div className="stack">
    <div className="row" style={{ alignItems: "flex-end" }}>
      <Field label={L("Από", "From")}><input type="date" value={start} max={end} onChange={e => setStart(e.target.value)} /></Field>
      <Field label={L("Έως", "To")}><input type="date" value={end} min={start} onChange={e => setEnd(e.target.value)} /></Field>
      <Field label={L("Λογαριασμός", "Account")}><select value={account} onChange={e => setAccount(e.target.value)}><option value="">{L("Όλοι οι λογαριασμοί", "All accounts")}</option>
        {(s?.accounts.length && !account ? s.accounts : meta.accounts).map((a: any) => <option key={a.id} value={a.id}>{meta.nets[a.network].n}: {B(a)}</option>)}</select></Field>
      <div className="row" style={{ gap: 6 }}>
        <button className="btn sm" onClick={() => preset(ago(27), today)}>{L("4 εβδομάδες", "4 weeks")}</button>
        <button className="btn sm" onClick={() => preset(new Date(today.getFullYear(), today.getMonth(), 1), today)}>{L("Αυτός ο μήνας", "This month")}</button>
        <button className="btn sm" onClick={() => preset(new Date(today.getFullYear(), today.getMonth() - 1, 1), new Date(today.getFullYear(), today.getMonth(), 0))}>{L("Προηγούμενος μήνας", "Last month")}</button>
        <button className="btn sm" onClick={() => preset(new Date(today.getFullYear(), 0, 1), today)}>{L("Φέτος", "This year")}</button></div>
      <Field label={L("Σύγκριση με", "Compare with")}><select value={cmp} onChange={e => setCmp(e.target.value)}>
        <option value="prev">{L("Προηγούμενη περίοδο", "Previous period")}</option><option value="year">{L("Ίδια περίοδο πέρσι", "Same period last year")}</option>
        <option value="custom">{L("Ημερομηνίες που επιλέγω", "Dates I choose")}</option><option value="none">{L("Χωρίς σύγκριση", "No comparison")}</option></select></Field>
      {cmp === "custom" && <><Field label={L("Σύγκριση από", "Compare from")}><input type="date" value={cStart} max={cEnd || undefined} onChange={e => setCStart(e.target.value)} /></Field>
        <Field label={L("Σύγκριση έως", "Compare to")}><input type="date" value={cEnd} min={cStart || undefined} onChange={e => setCEnd(e.target.value)} /></Field></>}
      <span className="sp" />
      {can("stats.import") && <button className="btn p" onClick={() => setModal(true)}>+ {L("Εισαγωγή στατιστικών", "Import statistics")}</button>}
    </div>
    {s && !s.has_data && <div className="box info">{L("Δεν υπάρχουν στατιστικά για αυτή την περίοδο.", "There are no statistics for this period.")} {can("stats.import") && L("Ανεβάστε ένα αρχείο από το δίκτυο για να ξεκινήσετε.", "Upload a file from the network to start.")}</div>}
    {!cmpOk && <div className="box info">{L("Επιλέξτε τις δύο ημερομηνίες της περιόδου σύγκρισης.", "Choose both dates of the comparison period.")}</div>}
    {s && <>
      {p && <p className="small muted" style={{ margin: 0 }}>{L("Σύγκριση με", "Compared with")} {fmtDay(s.prev_start)} – {fmtDay(s.prev_end)}</p>}
      <div className="grid g4">
        {[[L("Απήχηση", "Reach"), num(t.reach), p ? change(t.reach, p.reach) : ""], [L("Αλληλεπιδράσεις", "Engagements"), num(t.eng), p ? change(t.eng, p.eng) : ""],
          [L("Κλικ σε συνδέσμους", "Link clicks"), num(t.clicks), p ? change(t.clicks, p.clicks) : ""],
          [L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), t.reach ? (t.eng / t.reach * 100).toLocaleString("el-GR", { maximumFractionDigits: 1 }) + "%" : "–", `${num(t.posts)} ${L("αναρτήσεις", "posts")}`]]
          .map(([l, v, n]) => <div key={l} className="card kpi"><div className="l">{l}</div><div className="v">{v}</div><div className="small muted">{n}</div></div>)}
      </div>
      <ExportButtons query={query} />
      {p && <section className="card"><h2>{L("Σύγκριση ανά δείκτη", "Variance by measure")}</h2>
        <p className="small muted" style={{ marginTop: 4 }}>{fmtDay(s.start)} – {fmtDay(s.end)} {L("με", "against")} {fmtDay(s.prev_start)} – {fmtDay(s.prev_end)}</p>
        <table className="t resp var"><thead><tr><th>{L("Δείκτης", "Measure")}</th><th className="num">{cs}</th><th className="num">{ps}</th><th className="num">{vL}</th><th className="num">{vpL}</th><th className="pair-h"><Key cs={cs} ps={ps} /></th></tr></thead>
          <tbody>{MEAS.map(([k, el, en]) => <tr key={k}><td data-l={L("Δείκτης", "Measure")}>{L(el, en)}</td><Quad cur={t[k]} prev={p[k]} labels={[cs, ps, vL, vpL]} />
            <td className="pair-c"><Pair cur={t[k]} prev={p[k]} /></td></tr>)}</tbody></table>
        <div className="row" style={{ margin: "22px 0 8px" }}><h3>{L("Ανά λογαριασμό", "By account")}</h3><span className="sp" />
          <div className="seg" role="group" aria-label={L("Δείκτης", "Measure")}>{MEAS.map(([k, el, en]) => <button key={k} type="button" aria-pressed={meas === k} onClick={() => setMeas(k)}>{L(el, en)}</button>)}</div></div>
        <table className="t resp var"><thead><tr><th>{L("Λογαριασμός", "Account")}</th><th className="num">{cs}</th><th className="num">{ps}</th><th className="num">{vL}</th><th className="num">{vpL}</th><th className="num">{L("Μερίδιο στη μεταβολή", "Share of variance")}</th><th className="pair-h"><Key cs={cs} ps={ps} /></th></tr></thead>
          <tbody>{cmpShown.filter((a: any) => a[meas] || a.prev[meas]).map((a: any) => <tr key={a.id}><td data-l={L("Λογαριασμός", "Account")}>{meta.nets[a.network].n}: {B(a)}</td>
            <Quad cur={a[meas]} prev={a.prev[meas]} labels={[cs, ps, vL, vpL]} />
            <td className="num" data-l={L("Μερίδιο στη μεταβολή", "Share of variance")}>{shareOk ? pct((a[meas] - a.prev[meas]) / (t[meas] - p[meas])) : "–"}</td>
            <td className="pair-c"><Pair cur={a[meas]} prev={a.prev[meas]} max={Math.max(...cmpShown.map((x: any) => Math.max(x[meas], x.prev[meas])), 1)} /></td></tr>)}</tbody>
          <tfoot><tr><th scope="row">{L("Σύνολο", "Total")}</th><Quad cur={t[meas]} prev={p[meas]} labels={[cs, ps, vL, vpL]} /><td className="num">{shareOk ? pct(1) : "–"}</td><td /></tr></tfoot></table>
        {s.start && Math.round((+new Date(s.end) - +new Date(s.start)) / 864e5) !== Math.round((+new Date(s.prev_end) - +new Date(s.prev_start)) / 864e5) && <p className="small muted" style={{ marginBottom: 0 }}>{L("Οι δύο περίοδοι δεν έχουν την ίδια διάρκεια.", "The two periods are not the same length.")}</p>}
        {cmpShown.some((a: any) => MEAS.some(([k]) => a[k] && (!a.prev[k] || a[k] > 11 * a.prev[k]))) && <p className="small muted" style={{ marginBottom: 0 }}>{L("Όπου η μεταβολή % δείχνει «–», η περίοδος σύγκρισης δεν έχει συγκρίσιμα στοιχεία: είναι μηδέν ή έχει φορτωθεί μόνο μέρος των αρχείων.", "Where variance % shows “–”, the comparison period has no comparable figures: they are zero or only some of the files were loaded.")}</p>}
        {mixed.length > 0 && <p className="small muted" style={{ marginBottom: 0 }}>{L("Η σύγκριση δεν γίνεται με τα ίδια στοιχεία (σε μία περίοδο ανά ανάρτηση, στην άλλη ανά ημέρα) για: ", "The comparison is not like for like (per-post figures in one period, daily figures in the other) for: ")}{mixed.map((a: any) => `${meta.nets[a.network].n}: ${B(a)}`).join(", ")}.</p>}
        {empty.length > 0 && <p className="small muted" style={{ marginBottom: 0 }}>{L("Χωρίς στοιχεία στην περίοδο σύγκρισης: ", "No figures in the comparison period: ")}{empty.map((a: any) => `${meta.nets[a.network].n}: ${B(a)}`).join(", ")}.</p>}
        {gone.length > 0 && <p className="small muted" style={{ marginBottom: 0 }}>{L("Χωρίς στοιχεία απήχησης στην περίοδο, ενώ υπάρχουν στην περίοδο σύγκρισης: ", "No reach figures in the period, although the comparison period has them: ")}{gone.map((a: any) => `${meta.nets[a.network].n}: ${B(a)}`).join(", ")}.</p>}</section>}
      {s.has_data && byMonth && <section className="card"><h2>{L("Απήχηση ανά μήνα", "Reach by month")}</h2>
        <BarChart title={L("Απήχηση ανά μήνα", "Reach by month")} labels={s.months.map((x: any) => `${x.month.slice(5)}/${x.month.slice(2, 4)}`)} values={s.months.map((x: any) => x.reach)}
          values2={p ? s.months.map((x: any) => x.prev.reach) : undefined} names={[cs, ps]} />
        <details><summary className="small">{L("Τα ίδια στοιχεία σε πίνακα", "The same figures as a table")}</summary>
          <table className="t resp var" style={{ marginTop: 8 }}><thead><tr><th>{L("Μήνας", "Month")}</th>{p ? <><th className="num">{cs}</th><th className="num">{ps}</th><th className="num">{vL}</th><th className="num">{vpL}</th></> : <th className="num">{L("Απήχηση", "Reach")}</th>}</tr></thead>
            <tbody>{s.months.map((x: any) => <tr key={x.month}><td data-l={L("Μήνας", "Month")}>{x.month.slice(5)}/{x.month.slice(0, 4)}</td>
              {p ? <Quad cur={x.reach} prev={x.prev.reach} labels={[cs, ps, vL, vpL]} /> : <td className="num" data-l={L("Απήχηση", "Reach")}>{num(x.reach)}</td>}</tr>)}</tbody></table></details></section>}
      {s.has_data && !byMonth && <section className="card"><h2>{L("Απήχηση ανά εβδομάδα", "Reach by week")}</h2>
        <LineChart title={L("Απήχηση ανά εβδομάδα", "Reach by week")} labels={s.weeks.map((w: any) => fmtDay(w.week).slice(0, 5))} values={s.weeks.map((w: any) => w.reach)}
          values2={p ? s.weeks.map((w: any) => w.prev_reach) : undefined} names={[`${fmtDay(s.start)} – ${fmtDay(s.end)}`, p ? `${fmtDay(s.prev_start)} – ${fmtDay(s.prev_end)}` : ""]} />
        <details><summary className="small">{L("Τα ίδια στοιχεία σε πίνακα", "The same figures as a table")}</summary>
          <table className="t resp var" style={{ marginTop: 8 }}><thead><tr><th>{L("Εβδομάδα από", "Week starting")}</th>{p ? <><th className="num">{cs}</th><th className="num">{ps}</th><th className="num">{vL}</th><th className="num">{vpL}</th></> : <><th className="num">{L("Απήχηση", "Reach")}</th><th className="num">{L("Αλληλεπιδράσεις", "Engagements")}</th><th className="num">{L("Κλικ", "Clicks")}</th></>}</tr></thead>
            <tbody>{s.weeks.map((w: any) => <tr key={w.week}><td data-l={L("Εβδομάδα από", "Week starting")}>{fmtDay(w.week)}</td>
              {p ? <Quad cur={w.reach} prev={w.prev_reach} labels={[cs, ps, vL, vpL]} /> : <><td className="num" data-l={L("Απήχηση", "Reach")}>{num(w.reach)}</td><td className="num" data-l={L("Αλληλεπιδράσεις", "Engagements")}>{num(w.eng)}</td><td className="num" data-l={L("Κλικ", "Clicks")}>{num(w.clicks)}</td></>}</tr>)}</tbody></table></details></section>}
      <section className="card"><h2>{p ? L("Στοιχεία της περιόδου ανά λογαριασμό", "Period figures by account") : L("Ανά λογαριασμό", "By account")}</h2>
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
    {can("stats.share") && <section className="card stack"><h2>{L("Σύνδεσμος κοινοποίησης", "Share link")}</h2><ShareLinks start={start} end={end} account={account} compare={cmp} cStart={cStart} cEnd={cEnd} /></section>}
    {modal && <Modal title={L("Εισαγωγή στατιστικών", "Import statistics")} onClose={() => setModal(false)}><Import onCancel={() => setModal(false)} onDone={() => { setModal(false); load(); }} /></Modal>}
  </div>;
}
