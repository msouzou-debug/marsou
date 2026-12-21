import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { go } from "../app";
import { eur, fmtDay, fmtDT, num, pct, useApp } from "../ctx";
import { Empty, Field, Nets, Pill } from "../ui";
import { AdSpend } from "./AdSpend";
import { ExportButtons } from "./Stats";

const CST: Record<string, [string, string]> = { planned: ["Σχεδιάζεται", "Planned"], active: ["Σε εξέλιξη", "Active"], done: ["Ολοκληρώθηκε", "Completed"] };
const KPI: Record<string, [string, string]> = { reach: ["Χρήστες που είδαν", "People reached"], eng: ["Αλληλεπιδράσεις", "Engagements"], clicks: ["Κλικ σε συνδέσμους", "Link clicks"] };
const Bar = ({ v, cls, label }: { v: number; cls?: string; label: string }) => <div className="pbar" role="progressbar" aria-valuenow={Math.round(v * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={label}><i className={cls} style={{ width: Math.min(100, Math.round(v * 100)) + "%" }} /></div>;

function Edit({ c, onDone }: { c: any; onDone: (id: number) => void }) {
  const { L, B, meta, err } = useApp();
  const [f, setF] = useState<any>(c ? { ...c, budgets: Object.entries(c.paid).map(([network, v]: any) => ({ network, budget: v[0], spent: v[1], paid_clicks: v[2], imported: c.imported?.[network] })) }
    : { name_el: "", name_en: "", goal_el: "", goal_en: "", start: meta.today, end: meta.today, status: "planned", kpi: "reach", target: 0, hashtags: "", utm: "", audience: "", messages: "", accounts: [], budgets: [] });
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "number" ? Number(e.target.value) : e.target.value });
  const setB = (i: number, k: string, v: any) => setF({ ...f, budgets: f.budgets.map((b: any, j: number) => j === i ? { ...b, [k]: v } : b) });
  const free = Object.keys(meta.nets).filter(n => !f.budgets.some((b: any) => b.network === n));
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body = { name_el: f.name_el, name_en: f.name_en, goal_el: f.goal_el, goal_en: f.goal_en, start: f.start, end: f.end, status: f.status, kpi: f.kpi, target: f.target, hashtags: f.hashtags, utm: f.utm, audience: f.audience || "", messages: f.messages || "", accounts: f.accounts, budgets: f.budgets.map((b: any) => ({ network: b.network, budget: b.budget, spent: b.spent, paid_clicks: b.paid_clicks })) };
    try { const r = c ? await api.put(`/campaigns/${c.id}`, body) : await api.post("/campaigns", body); onDone(r.id); } catch (x) { err(x); }
  };
  return <form className="card" onSubmit={save}>
    <h2>{c ? L("Αλλαγή εκστρατείας", "Edit campaign") : L("Νέα εκστρατεία", "New campaign")}</h2>
    <div className="grid g3" style={{ gap: "0 16px" }}>
      <Field label={L("Όνομα", "Name")}><input className="w" type="text" value={f.name_el} onChange={set("name_el")} required minLength={2} /></Field>
      <Field label={L("Όνομα στα αγγλικά", "Name in English")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" value={f.name_en} onChange={set("name_en")} /></Field>
      <Field label={L("Κατάσταση", "Status")}><select className="w" value={f.status} onChange={set("status")}>{Object.entries(CST).map(([k, v]) => <option key={k} value={k}>{L(...v)}</option>)}</select></Field>
      <Field label={L("Έναρξη", "Start")}><input className="w" type="date" value={f.start} onChange={set("start")} required /></Field>
      <Field label={L("Λήξη", "End")}><input className="w" type="date" value={f.end} onChange={set("end")} required min={f.start} /></Field>
      <span />
      <Field label={L("Στόχος: τι μετράμε", "Target: what we measure")}><select className="w" value={f.kpi} onChange={set("kpi")}>{Object.entries(KPI).map(([k, v]) => <option key={k} value={k}>{L(...v)}</option>)}</select></Field>
      <Field label={L("Στόχος: αριθμός", "Target: number")}><input className="w" type="number" min={0} value={f.target} onChange={set("target")} /></Field>
      <Field label="utm_campaign" opt={L("λατινικά, χωρίς κενά", "no spaces")}><input className="w" type="text" value={f.utm} onChange={set("utm")} pattern="[A-Za-z0-9_\-]*" /></Field>
    </div>
    <Field label={L("Σκοπός", "Goal")}><textarea value={f.goal_el} onChange={set("goal_el")} style={{ minHeight: 60 }} /></Field>
    <Field label={L("Σε ποιους απευθύνεται", "Audience")} opt={L("προαιρετικό, π.χ. άτομα άνω των 65 και οι οικογένειές τους", "optional, e.g. people over 65 and their families")}><input className="w" type="text" value={f.audience || ""} onChange={set("audience")} maxLength={1000} /></Field>
    <Field label={L("Βασικά μηνύματα", "Key messages")} opt={L("προαιρετικό· ένα σε κάθε γραμμή, δύο ή τρία. Ο βοηθός τα χρησιμοποιεί όταν γράφει πρόχειρο για ανάρτηση της εκστρατείας.", "optional; one per line, two or three. The assistant uses them when it drafts a post for this campaign.")}><textarea value={f.messages || ""} onChange={set("messages")} maxLength={2000} style={{ minHeight: 70 }} /></Field>
    <Field label="Hashtags"><input className="w" type="text" value={f.hashtags} onChange={set("hashtags")} /></Field>
    <div className="f" style={{ fontWeight: "bold", margin: "12px 0 6px" }}>{L("Λογαριασμοί", "Accounts")}</div>
    <div className="chips">{meta.accounts.filter((a: any) => a.active || f.accounts.includes(a.id)).map((a: any) => <label key={a.id} className="chip"><input type="checkbox" checked={f.accounts.includes(a.id)}
      onChange={e => setF({ ...f, accounts: e.target.checked ? [...f.accounts, a.id] : f.accounts.filter((x: number) => x !== a.id) })} /><span className="net" aria-hidden="true">{meta.nets[a.network].s}</span>{meta.nets[a.network].n}: {B(a)}</label>)}</div>
    <div className="f" style={{ fontWeight: "bold", margin: "16px 0 6px" }}>{L("Προϋπολογισμός προώθησης ανά δίκτυο", "Paid promotion budget per network")}</div>
    {f.budgets.map((b: any, i: number) => <div key={b.network} className="row" style={{ marginBottom: 8, alignItems: "flex-end" }}>
      <b style={{ width: 110 }}>{meta.nets[b.network].n}</b>
      <label className="small">{L("Προϋπολογισμός €", "Budget €")}<br /><input type="number" min={0} step="0.01" value={b.budget} onChange={e => setB(i, "budget", Number(e.target.value))} style={{ width: 120 }} /></label>
      <label className="small">{L("Δαπάνη €", "Spent €")}<br /><input type="number" min={0} step="0.01" value={b.spent} disabled={!!b.imported} onChange={e => setB(i, "spent", Number(e.target.value))} style={{ width: 120 }} /></label>
      <label className="small">{L("Κλικ από διαφήμιση", "Paid clicks")}<br /><input type="number" min={0} value={b.paid_clicks} disabled={!!b.imported} onChange={e => setB(i, "paid_clicks", Number(e.target.value))} style={{ width: 120 }} /></label>
      {b.imported ? <span className="small muted" style={{ flex: "1 1 180px" }}>{L("Από τον διαφημιστικό λογαριασμό, ", "From the ad account, ")}{fmtDT(b.imported)}</span>
        : <button type="button" className="btn sm" onClick={() => setF({ ...f, budgets: f.budgets.filter((_: any, j: number) => j !== i) })}>{L("Αφαίρεση", "Remove")}</button>}</div>)}
    <p className="small muted" style={{ margin: "0 0 8px" }}>{L("Η δαπάνη και τα κλικ γράφονται με το χέρι, εκτός αν έρχονται από αρχείο του διαφημιστικού λογαριασμού («Δαπάνη διαφημίσεων» στις εκστρατείες). Τότε κλειδώνουν.", "Spend and clicks are typed by hand, unless they come from an ad account file (“Ad spend” on the campaigns screen). Then they are locked.")}</p>
    {free.length > 0 && <select value="" aria-label={L("Προσθήκη δικτύου", "Add a network")} onChange={e => e.target.value && setF({ ...f, budgets: [...f.budgets, { network: e.target.value, budget: 0, spent: 0, paid_clicks: 0 }] })}>
      <option value="">+ {L("Προσθήκη δικτύου", "Add a network")}</option>{free.map(n => <option key={n} value={n}>{meta.nets[n].n}</option>)}</select>}
    <div className="row" style={{ marginTop: 16 }}><span className="sp" /><a className="btn" href={c ? `#/campaigns/${c.id}` : "#/campaigns"}>{L("Ακύρωση", "Cancel")}</a><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
  </form>;
}

function Detail({ id, edit }: { id: string; edit: boolean }) {
  const { L, B, meta, err, can } = useApp();
  const [c, setC] = useState<any>(null);
  useEffect(() => { api.get(`/campaigns/${id}`).then(setC).catch(e => { err(e); go("campaigns"); }); }, [id]);
  if (!c) return <p role="status">…</p>;
  if (edit) return <Edit c={c} onDone={i => go(`campaigns/${i}`)} />;
  const r = c.calc;
  return <div className="stack">
    <div className="row"><a className="btn sm" href="#/campaigns">‹ {L("Όλες οι εκστρατείες", "All campaigns")}</a><h2>{B(c)}</h2><span className="pill draft">{L(...CST[c.status])}</span><span className="sp" />
      {can("post.edit") && <a className="btn p" href={`#/compose/new/${c.id}`}>+ {L("Νέα ανάρτηση", "New post")}</a>}{can("camp.edit") && <a className="btn" href={`#/campaigns/${c.id}/edit`}>{L("Αλλαγή", "Edit")}</a>}</div>
    <ExportButtons query={`scope=campaign&campaign_id=${c.id}`} />
    <p style={{ margin: 0 }}>{B(c, "goal")} <span className="muted">{fmtDay(c.start)} – {fmtDay(c.end)}, {c.owner.name}</span></p>
    {(c.audience || c.messages) && <div className="box info">{c.audience && <div><b className="small">{L("Σε ποιους απευθύνεται", "Audience")}:</b> {c.audience}</div>}
      {c.messages && <div><b className="small">{L("Βασικά μηνύματα", "Key messages")}:</b><ul style={{ margin: "2px 0 0", paddingLeft: 18 }}>{c.messages.split("\n").filter((m: string) => m.trim()).map((m: string, i: number) => <li key={i}>{m}</li>)}</ul></div>}</div>}
    <div className="grid g4">
      <div className="card kpi"><div className="l">{L(...KPI[c.kpi])}</div><div className="v">{num(r.kpiVal)}</div><div className="small muted">{L("στόχος ", "target ")}{num(c.target)} ({pct(r.kpiPct)})</div><Bar v={r.kpiPct} cls="gn" label={L("Πρόοδος προς τον στόχο", "Progress to target")} /></div>
      <div className="card kpi"><div className="l">{L("Χρόνος που πέρασε", "Time elapsed")}</div><div className="v">{pct(r.timePct)}</div><div className="small muted">{r.kpiPct >= r.timePct ? L("πιο γρήγορα από το χρονοδιάγραμμα", "ahead of schedule") : L("πιο αργά από το χρονοδιάγραμμα", "behind schedule")}</div><Bar v={r.timePct} cls="t" label={L("Χρόνος", "Time")} /></div>
      <div className="card kpi"><div className="l">{L("Δαπάνη / προϋπολογισμός", "Spent / budget")}</div><div className="v">{eur(r.spent)}</div><div className="small muted">{L("από ", "of ")}{eur(r.budget)}, {L("απομένουν ", "left ")}{eur(r.budget - r.spent)}</div><Bar v={r.budget ? r.spent / r.budget : 0} label={L("Δαπάνη", "Spend")} /></div>
      <div className="card kpi"><div className="l">{L("Κόστος ανά κλικ", "Cost per click")}</div><div className="v">{eur(r.cpc, 2)}</div><div className="small muted">{num(r.paidClicks)} {L("κλικ από διαφήμιση", "paid clicks")}</div></div>
    </div>
    <section className="card"><h2>{L("Ανά δίκτυο", "By network")}</h2>
      <table className="t resp" style={{ marginTop: 10 }}><thead><tr><th>{L("Δίκτυο", "Network")}</th><th className="num">{L("Αναρτήσεις", "Posts")}</th><th className="num">{L("Απήχηση", "Reach")}</th><th className="num">{L("Αλληλεπιδράσεις", "Engagements")}</th><th className="num">{L("Κλικ", "Clicks")}</th><th className="num">{L("Προϋπολογισμός", "Budget")}</th><th className="num">{L("Δαπάνη", "Spent")}</th></tr></thead>
        <tbody>{r.nets.map((n: string) => { const s = c.stats[n] || [0, 0, 0, 0], p = c.paid[n] || [0, 0, 0]; return <tr key={n}><td data-l={L("Δίκτυο", "Network")}>{meta.nets[n].n}</td><td className="num" data-l={L("Αναρτήσεις", "Posts")}>{num(s[0])}</td><td className="num" data-l={L("Απήχηση", "Reach")}>{num(s[1])}</td>
          <td className="num" data-l={L("Αλληλεπιδράσεις", "Engagements")}>{num(s[2])}</td><td className="num" data-l={L("Κλικ", "Clicks")}>{num(s[3])}</td><td className="num" data-l={L("Προϋπολογισμός", "Budget")}>{eur(p[0])}</td><td className="num" data-l={L("Δαπάνη", "Spent")}>{eur(p[1])}{c.imported[n] ? " *" : ""}</td></tr>; })}</tbody></table>
      {Object.keys(c.imported).length > 0 && <p className="small muted" style={{ marginBottom: 0 }}>* {L("Δαπάνη από τον διαφημιστικό λογαριασμό, τελευταία ενημέρωση ", "Spend from the ad account, last updated ")}{fmtDT(Object.values<string>(c.imported).sort().slice(-1)[0])}.</p>}
      <p className="small muted" style={{ marginBottom: 0 }}>{L("Τα αποτελέσματα ανά ανάρτηση έρχονται από τα αρχεία CSV των δικτύων, στην οθόνη «Στατιστικά και αναφορές».", "Results per post come from the networks' CSV files, loaded on the Statistics and reports screen.")}</p></section>
    <section className="card"><h2>{L("Αναρτήσεις", "Posts")} ({r.planned})</h2><div className="list">
      {c.posts.length === 0 && <Empty>{L("Η εκστρατεία δεν έχει αναρτήσεις ακόμη.", "This campaign has no posts yet.")}</Empty>}
      {c.posts.map((p: any) => <a key={p.id} className="item" href={`#/compose/${p.id}`}><div className="when" style={{ width: 130 }}>{fmtDT(p.scheduled_at)}</div>
        <div className="body"><div className="clamp">{p.text_el}</div><div className="row" style={{ marginTop: 6 }}><Nets ids={p.accounts} /><Pill s={p.status} /></div></div></a>)}</div></section>
  </div>;
}

export function Campaigns({ arg, arg2 }: { arg?: string; arg2?: string }) {
  const { L, B, meta, err, can } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  useEffect(() => { if (!arg) api.get("/campaigns").then(setRows).catch(err); }, [arg]);
  if (arg === "ads") return <AdSpend />;
  if (arg === "new") return <Edit c={null} onDone={i => go(`campaigns/${i}`)} />;
  if (arg) return <Detail id={arg} edit={arg2 === "edit"} />;
  if (!rows) return <p role="status">…</p>;
  const t0 = Math.min(...rows.map(c => +new Date(c.start))), t1 = Math.max(...rows.map(c => +new Date(c.end))), span = Math.max(1, t1 - t0);
  const pos = (d: string | number) => ((+new Date(d) - t0) / span) * 100;
  return <div className="stack">
    <div className="row"><span className="sp" />{can("camp.edit") && <a className="btn" href="#/campaigns/ads">{L("Δαπάνη διαφημίσεων", "Ad spend")}</a>}{can("camp.edit") && <a className="btn p" href="#/campaigns/new">+ {L("Νέα εκστρατεία", "New campaign")}</a>}</div>
    {rows.length === 0 && <div className="card"><Empty>{L("Δεν υπάρχουν εκστρατείες.", "No campaigns yet.")}</Empty></div>}
    {rows.length > 0 && <section className="card"><h2>{L("Χρονοδιάγραμμα", "Timeline")}</h2>
      <div style={{ position: "relative", marginTop: 12, paddingBottom: 4 }}>
        {rows.map(c => <div key={c.id} style={{ position: "relative", height: 34 }}><a href={`#/campaigns/${c.id}`} title={`${fmtDay(c.start)} – ${fmtDay(c.end)}`}
          style={{ position: "absolute", left: pos(c.start) + "%", width: Math.max(6, pos(c.end) - pos(c.start)) + "%", top: 4, height: 26, borderRadius: 6, padding: "3px 8px", overflow: "hidden", whiteSpace: "nowrap", textOverflow: "ellipsis", textDecoration: "none", fontSize: 13, fontWeight: "bold",
            background: c.status === "done" ? "#E3E8EE" : c.status === "planned" ? "var(--blue-soft)" : "var(--blue-deep)", color: c.status === "active" ? "#fff" : "var(--text)", border: "1px solid " + (c.status === "active" ? "var(--blue-deep)" : "#B9C4CF") }}>{B(c)}</a></div>)}
        {Date.now() > t0 && Date.now() < t1 && <div aria-hidden="true" style={{ position: "absolute", left: pos(Date.now()) + "%", top: 0, bottom: 0, width: 2, background: "var(--neg)" }} />}
      </div><p className="small muted" style={{ margin: "6px 0 0" }}>{fmtDay(new Date(t0).toISOString().slice(0, 10))} – {fmtDay(new Date(t1).toISOString().slice(0, 10))}. {L("Η κόκκινη γραμμή είναι η σημερινή ημέρα.", "The red line is today.")}</p></section>}
    <div className="grid g3">{rows.map(c => <a key={c.id} className="card stack" href={`#/campaigns/${c.id}`} style={{ textDecoration: "none", color: "inherit", gap: 8 }}>
      <div className="row"><h3>{B(c)}</h3><span className="sp" /><span className="pill draft">{L(...CST[c.status])}</span></div>
      <span className="small muted">{fmtDay(c.start)} – {fmtDay(c.end)}</span>
      <span className="row" style={{ gap: 4 }}>{c.calc.nets.map((n: string) => <span key={n} className="net" title={meta.nets[n].n}>{meta.nets[n].s}</span>)}</span>
      <div className="small">{L(...KPI[c.kpi])}: <b>{num(c.calc.kpiVal)}</b> / {num(c.target)} ({pct(c.calc.kpiPct)})</div><Bar v={c.calc.kpiPct} cls="gn" label={L("Πρόοδος προς τον στόχο", "Progress to target")} />
      <div className="small">{L("Χρόνος", "Time")}: {pct(c.calc.timePct)}</div><Bar v={c.calc.timePct} cls="t" label={L("Χρόνος", "Time")} />
      <div className="small">{L("Δαπάνη", "Spent")}: <b>{eur(c.calc.spent)}</b> / {eur(c.calc.budget)}</div>
    </a>)}</div>
  </div>;
}
