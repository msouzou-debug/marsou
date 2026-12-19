import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { eur, fmtDay, fmtDT, num, useApp } from "../ctx";
import { Empty, Field, ask } from "../ui";

// Spend from the ad accounts: upload the export file, pair each ad campaign once with an eSocial campaign.
function Pick({ value, camps, onChange, label }: { value: string; camps: any[]; onChange: (v: string) => void; label: string }) {
  const { L, B } = useApp();
  return <select value={value} aria-label={label} onChange={e => onChange(e.target.value)} style={{ maxWidth: "min(100%, 230px)", minWidth: 0 }}>
    <option value="">{L("Χωρίς αντιστοίχιση ακόμη", "Not paired yet")}</option>
    {camps.map(c => <option key={c.id} value={c.id}>{B(c)}</option>)}
    <option value="0">{L("Δεν ανήκει σε εκστρατεία του eSocial", "Not an eSocial campaign")}</option></select>;
}
const period = (a: any, L: any) => a.start ? `${fmtDay(a.start)} – ${fmtDay(a.end)}` : L("όλη η διάρκεια", "whole life");

function Upload({ data, onDone }: { data: any; onDone: () => void }) {
  const { L, meta, toast } = useApp();
  const [file, setFile] = useState<File | null>(null);
  const [platform, setPlatform] = useState("meta");
  const [pre, setPre] = useState<any>(null);
  const [links, setLinks] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  const send = async (commit: boolean) => {
    if (!file) return;
    const fd = new FormData(); fd.set("file", file); fd.set("platform", platform); fd.set("commit", String(commit));
    if (commit) fd.set("links", JSON.stringify(Object.fromEntries(Object.entries(links).filter(([, v]) => v !== "").map(([k, v]) => [k, Number(v)]))));
    setBusy(true); setMsg("");
    try {
      const r = await api.post("/adspend/import", fd);
      if (commit) { toast(L(`Αποθηκεύτηκαν ${r.stored} διαφημιστικές καμπάνιες, ${eur(r.spent, 2)}.`, `${r.stored} ad campaigns stored, ${eur(r.spent, 2)}.`)); setPre(null); setFile(null); onDone(); }
      else { setPre(r); setLinks(Object.fromEntries(r.items.map((i: any) => [i.ref, i.skip ? "0" : String(i.campaign_id || i.suggest || "")]))); }
    } catch (e: any) { setPre(null); setMsg(typeof e.detail === "string" ? e.detail : L("Το αρχείο δεν διαβάστηκε.", "The file could not be read.")); } finally { setBusy(false); }
  };
  const open = pre ? pre.items.filter((i: any) => links[i.ref] === "").length : 0;
  return <form className="card" onSubmit={(e: FormEvent) => { e.preventDefault(); send(false); }}>
    <h2>{L("Νέο αρχείο δαπάνης", "New spend file")}</h2>
    <p className="muted" style={{ marginTop: 6 }}>{L("Ανεβάστε την αναφορά καμπανιών όπως τη δίνει η διαφημιστική πλατφόρμα (CSV ή Excel), με ποσά σε ευρώ. Πρώτα βλέπετε τι διαβάστηκε και αντιστοιχίζετε κάθε διαφημιστική καμπάνια με μια εκστρατεία. Η αντιστοίχιση γίνεται μία φορά και μετά τη θυμάται το eSocial.",
      "Upload the campaign report as the ad platform gives it (CSV or Excel), with amounts in euro. You first see what was read and pair each ad campaign with a campaign. You pair once; eSocial remembers it afterwards.")}</p>
    <div className="row" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: "0 16px" }}>
      <Field label={L("Πλατφόρμα", "Platform")}><select value={platform} onChange={e => { setPlatform(e.target.value); setPre(null); }}>
        {Object.entries(data.platforms).map(([k, p]: any) => <option key={k} value={k}>{p.name}</option>)}</select></Field>
      <Field label={L("Αρχείο", "File")}><input type="file" accept=".csv,.xlsx,.xls,.zip,text/csv,text/plain" required onChange={e => { setFile(e.target.files?.[0] || null); setPre(null); }} /></Field>
      <button className="btn" disabled={busy || !file} style={{ marginBottom: 12 }}>{L("Ανάγνωση αρχείου", "Read the file")}</button></div>
    <p className="small muted" style={{ margin: 0 }}>{platform === "meta" ? L("Η δαπάνη της Meta γράφεται στο Facebook. Αν η αναφορά έχει ανάλυση ανά πλατφόρμα (στήλη «Platform»), μοιράζεται σε Facebook και Instagram.", "Meta spend is recorded under Facebook. If the report is broken down by platform (a “Platform” column), it is split between Facebook and Instagram.")
      : L(`Η δαπάνη γράφεται στο δίκτυο ${meta.nets[data.platforms[platform].network].n}.`, `The spend is recorded under ${meta.nets[data.platforms[platform].network].n}.`)}</p>
    {msg && <div className="box err" role="alert" style={{ marginTop: 10 }}>{msg}</div>}
    {pre && <div style={{ marginTop: 14 }}>
      <table className="t resp"><thead><tr><th>{L("Διαφημιστική καμπάνια", "Ad campaign")}</th><th>{L("Δίκτυο", "Network")}</th><th>{L("Περίοδος", "Period")}</th><th className="num">{L("Δαπάνη", "Spent")}</th><th className="num">{L("Κλικ", "Clicks")}</th><th>{L("Εκστρατεία στο eSocial", "eSocial campaign")}</th></tr></thead>
        <tbody>{pre.items.map((i: any) => <tr key={i.ref}><td data-l={L("Διαφημιστική καμπάνια", "Ad campaign")}><div style={{ minWidth: 0 }}><b>{i.name}</b>{i.held != null && <div className="small muted">{L("ήδη στο eSocial: ", "already held: ")}{eur(i.held, 2)}</div>}</div></td>
          <td data-l={L("Δίκτυο", "Network")}>{meta.nets[i.network].n}</td><td data-l={L("Περίοδος", "Period")}>{period(i, L)}</td>
          <td className="num" data-l={L("Δαπάνη", "Spent")}>{eur(i.spent, 2)}</td><td className="num" data-l={L("Κλικ", "Clicks")}>{num(i.clicks)}</td>
          <td data-l={L("Εκστρατεία στο eSocial", "eSocial campaign")}><div style={{ minWidth: 0 }}><Pick value={links[i.ref] ?? ""} camps={data.campaigns} label={i.name} onChange={v => setLinks({ ...links, [i.ref]: v })} />
            {i.known ? <div className="small muted">{L("από προηγούμενο αρχείο", "remembered")}</div> : i.suggest ? <div className="small muted">{L("πρόταση: ίδιο όνομα", "suggested: same name")}</div> : null}</div></td></tr>)}</tbody></table>
      <div className="box info" role="status" style={{ marginTop: 10 }}>
        {L("Στήλες που χρησιμοποιήθηκαν: ", "Columns used: ")}{pre.used.join(", ")}.{pre.ignored.length > 0 && <> {L("Δεν χρησιμοποιήθηκαν: ", "Not used: ")}{pre.ignored.join(", ")}.</>}
        {pre.skipped > 0 && <> {L(`${pre.skipped} γραμμές χωρίς όνομα ή ποσό (π.χ. γραμμή συνόλου) παραλείφθηκαν.`, `${pre.skipped} lines without a name or an amount (e.g. a total line) were skipped.`)}</>}
        <div style={{ marginTop: 6 }}>{L("Για τις ίδιες ημέρες, τα νέα ποσά αντικαθιστούν τα παλιά· δεν προστίθενται δεύτερη φορά. Αρχείο χωρίς ημερομηνίες αντικαθιστά όλα όσα υπάρχουν για την καμπάνια.", "For the same days the new amounts replace the old ones; they are never added twice. A file without dates replaces everything held for the ad campaign.")}</div>
        {open > 0 && <div style={{ marginTop: 6 }}><b>{L(`${open} χωρίς αντιστοίχιση.`, `${open} not paired.`)}</b> {L("Θα αποθηκευτούν, αλλά δεν θα μετρήσουν σε καμία εκστρατεία μέχρι να τις αντιστοιχίσετε.", "They will be stored but count towards no campaign until you pair them.")}</div>}</div>
      <div className="row" style={{ marginTop: 12 }}><span className="sp" /><button type="button" className="btn" onClick={() => setPre(null)}>{L("Ακύρωση", "Cancel")}</button>
        <button type="button" className="btn p" disabled={busy} onClick={() => send(true)}>{L("Αποθήκευση", "Save")}</button></div></div>}
  </form>;
}

export function AdSpend() {
  const { L, meta, err, toast } = useApp();
  const [data, setData] = useState<any>(null);
  const load = () => api.get("/adspend").then(setData).catch(err);
  useEffect(() => { load(); }, []);
  if (!data) return <p role="status">…</p>;
  const pair = async (a: any, v: string) => { try { await api.put(`/adspend/${a.id}`, v === "0" ? { skip: true } : { campaign_id: v ? Number(v) : null }); load(); } catch (x) { err(x); } };
  const del = async (a: any) => { if (!await ask(L(`Να αφαιρεθεί η «${a.name}» με τα ποσά της;`, `Remove “${a.name}” and its amounts?`))) return; try { await api.del(`/adspend/${a.id}`); load(); } catch (x) { err(x); } };
  const collect = async () => { try { const r = await api.post("/adspend/collect"); toast(r.ok ? L(`Διαβάστηκαν ${r.campaigns} καμπάνιες από τη Meta.`, `${r.campaigns} campaigns read from Meta.`) : r.error); load(); } catch (x) { err(x); } };
  const open = data.items.filter((a: any) => !a.campaign_id && !a.skip);
  const run = data.meta.run;
  return <div className="stack">
    <div className="row"><a className="btn sm" href="#/campaigns">‹ {L("Όλες οι εκστρατείες", "All campaigns")}</a><h2>{L("Δαπάνη από τους διαφημιστικούς λογαριασμούς", "Spend from the ad accounts")}</h2></div>
    <Upload data={data} onDone={load} />
    {data.meta.on && <section className="card"><div className="row"><div><b>{L("Απευθείας ανάγνωση από τη Meta", "Direct read from Meta")}</b>
      <div className="small muted">{run ? <>{L("Τελευταία ανάγνωση: ", "Last read: ")}{fmtDT(run.at)}. {run.ok ? L(`${run.campaigns} καμπάνιες.`, `${run.campaigns} campaigns.`) : run.error}</> : L("Δεν έχει γίνει ανάγνωση ακόμη. Γίνεται μία φορά την ημέρα.", "No read yet. It runs once a day.")}</div></div>
      <span className="sp" /><button className="btn" onClick={collect}>{L("Ανάγνωση τώρα", "Read now")}</button></div></section>}
    <section className="card"><h2>{L("Διαφημιστικές καμπάνιες", "Ad campaigns")} ({data.items.length})</h2>
      {open.length > 0 && <div className="box warn" role="status" style={{ marginTop: 10 }}>{L(`${open.length} χωρίς αντιστοίχιση: ${eur(open.reduce((s: number, a: any) => s + a.spent, 0), 2)} δεν μετρούν σε καμία εκστρατεία.`, `${open.length} not paired: ${eur(open.reduce((s: number, a: any) => s + a.spent, 0), 2)} count towards no campaign.`)}</div>}
      {data.items.length === 0 ? <Empty>{L("Δεν έχει φορτωθεί δαπάνη ακόμη.", "No spend has been loaded yet.")}</Empty> :
        <table className="t resp" style={{ marginTop: 10 }}><thead><tr><th>{L("Διαφημιστική καμπάνια", "Ad campaign")}</th><th>{L("Δίκτυο", "Network")}</th><th>{L("Περίοδος", "Period")}</th><th className="num">{L("Δαπάνη", "Spent")}</th><th className="num">{L("Κλικ", "Clicks")}</th><th>{L("Εκστρατεία στο eSocial", "eSocial campaign")}</th><th /></tr></thead>
          <tbody>{data.items.map((a: any) => <tr key={a.id}><td data-l={L("Διαφημιστική καμπάνια", "Ad campaign")}><div style={{ minWidth: 0 }}><b>{a.name}</b><div className="small muted" style={{ overflowWrap: "anywhere" }}>{a.source === "meta" ? L("από τη Meta", "from Meta") : a.filename}, {fmtDT(a.at)}{a.by && a.source !== "meta" ? `, ${a.by}` : ""}</div></div></td>
            <td data-l={L("Δίκτυο", "Network")}>{meta.nets[a.network].n}</td><td data-l={L("Περίοδος", "Period")}>{period(a, L)}</td>
            <td className="num" data-l={L("Δαπάνη", "Spent")}>{eur(a.spent, 2)}</td><td className="num" data-l={L("Κλικ", "Clicks")}>{num(a.clicks)}</td>
            <td data-l={L("Εκστρατεία στο eSocial", "eSocial campaign")}><Pick value={a.skip ? "0" : String(a.campaign_id || "")} camps={data.campaigns} label={a.name} onChange={v => pair(a, v)} /></td>
            <td><button className="btn sm" onClick={() => del(a)}>{L("Αφαίρεση", "Remove")}</button></td></tr>)}</tbody></table>}
    </section>
  </div>;
}
