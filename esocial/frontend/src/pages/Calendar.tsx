import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { go } from "../app";
import { fmtTime, STATUS, useApp, ymd } from "../ctx";
import { Empty, Nets, Pill, ask } from "../ui";

const MONTHS: [string, string][] = [["Ιανουάριος", "January"], ["Φεβρουάριος", "February"], ["Μάρτιος", "March"], ["Απρίλιος", "April"], ["Μάιος", "May"], ["Ιούνιος", "June"], ["Ιούλιος", "July"], ["Αύγουστος", "August"], ["Σεπτέμβριος", "September"], ["Οκτώβριος", "October"], ["Νοέμβριος", "November"], ["Δεκέμβριος", "December"]];
const DOW: [string, string][] = [["Δευ", "Mon"], ["Τρί", "Tue"], ["Τετ", "Wed"], ["Πέμ", "Thu"], ["Παρ", "Fri"], ["Σάβ", "Sat"], ["Κυρ", "Sun"]];

export function Calendar() {
  const { L, B, meta, err, can, toast } = useApp();
  const [month, setMonth] = useState(() => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; });   // any day inside the period shown
  const [posts, setPosts] = useState<any[]>([]);
  const [net, setNet] = useState(""); const [status, setStatus] = useState("");
  const [unit, setUnit] = useState(""); const [camp, setCamp] = useState(""); const [accId, setAccId] = useState(""); const [mine, setMine] = useState(false);
  const [view, setViewState] = useState<"month" | "week" | "list">(() => (localStorage.getItem("esocial.calview") as any) || "month");
  const setView = (v: "month" | "week" | "list") => { setViewState(v); localStorage.setItem("esocial.calview", v); };
  const [camps, setCamps] = useState<any[]>([]);
  const [over, setOver] = useState("");
  const [filt, setFilt] = useState(() => { try { return localStorage.getItem("esocial.calfilt") === "1"; } catch { return false; } });   // the filter row stays out of the way until asked for
  const nf = [net, accId, unit, camp, status].filter(Boolean).length + (mine ? 1 : 0);
  useEffect(() => { if (can("camp.view")) api.get("/campaigns").then(setCamps).catch(() => { }); }, []);

  const days = useMemo(() => {
    const first = view === "week" ? new Date(month) : new Date(month.getFullYear(), month.getMonth(), 1);
    first.setDate(first.getDate() - ((first.getDay() + 6) % 7));
    return Array.from({ length: view === "week" ? 7 : 42 }, (_, i) => { const d = new Date(first); d.setDate(first.getDate() + i); return d; });
  }, [month, view]);
  const load = () => {
    const end = new Date(days[days.length - 1]); end.setDate(end.getDate() + 1);
    const q = new URLSearchParams({ start: days[0].toISOString(), end: end.toISOString() });
    if (net) q.set("network", net); if (status) q.set("status", status);
    if (unit) q.set("unit", unit); if (accId) q.set("account_id", accId); if (camp) q.set("campaign_id", camp); if (mine) q.set("mine", "true");
    api.get("/posts?" + q).then(setPosts).catch(err);
  };
  useEffect(load, [month, view, net, status, unit, camp, mine, accId]);

  const [events, setEvents] = useState<any[]>([]);
  useEffect(() => { if (can("events.view")) api.get(`/events?start=${ymd(days[0])}&end=${ymd(days[days.length - 1])}`).then(setEvents).catch(() => { }); }, [month, view]);
  const evDay = (d: Date) => events.filter(x => x.status !== "cancelled" && ymd(new Date(x.starts_at)) === ymd(d));
  const byDay = useMemo(() => { const m: Record<string, any[]> = {}; posts.forEach(p => { if (p.scheduled_at) (m[ymd(new Date(p.scheduled_at))] ||= []).push(p); }); return m; }, [posts]);
  const hday = (d: Date) => meta.health_days.filter((h: any) => h.month === d.getMonth() + 1 && h.day === d.getDate());
  const today = ymd(new Date());
  const shift = (n: number) => setMonth(view === "week" ? new Date(month.getFullYear(), month.getMonth(), month.getDate() + 7 * n) : new Date(month.getFullYear(), month.getMonth() + n, 1));
  const inPeriod = (d: Date) => view === "week" || d.getMonth() === month.getMonth();
  const dm = (d: Date) => `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
  const heading = view === "week" ? `${dm(days[0])} – ${dm(days[6])}/${days[6].getFullYear()}` : `${L(...MONTHS[month.getMonth()])} ${month.getFullYear()}`;
  const listed = posts.filter(p => p.scheduled_at && inPeriod(new Date(p.scheduled_at)));

  const drop = async (key: string, id: number) => {
    setOver("");
    const p = posts.find(x => x.id === id);
    if (!p || !p.can.edit || ymd(new Date(p.scheduled_at)) === key) return;
    if (["approved", "scheduled", "review"].includes(p.status) && !await ask(L("Η ανάρτηση θα επιστρέψει για έγκριση. Συνέχεια;", "The post will go back for approval. Continue?"))) return;
    const [y, m, d] = key.split("-").map(Number); const at = new Date(p.scheduled_at); at.setFullYear(y, m - 1, d);
    try { await api.put(`/posts/${id}`, { scheduled_at: at.toISOString() }); toast(L("Η ημερομηνία άλλαξε.", "Date changed.")); load(); } catch (e) { err(e); }
  };
  const label = (p: any) => `${fmtTime(p.scheduled_at)} ${p.text_el}`;

  return <div className="stack">
    <div className="row">
      <button className="btn icon" onClick={() => shift(-1)} aria-label={view === "week" ? L("Προηγούμενη εβδομάδα", "Previous week") : L("Προηγούμενος μήνας", "Previous month")}>‹</button>
      <h2 style={{ minWidth: 190, textAlign: "center" }} aria-live="polite">{heading}</h2>
      <button className="btn icon" onClick={() => shift(1)} aria-label={view === "week" ? L("Επόμενη εβδομάδα", "Next week") : L("Επόμενος μήνας", "Next month")}>›</button>
      <button className="btn" onClick={() => { const d = new Date(); d.setHours(0, 0, 0, 0); setMonth(d); }}>{L("Σήμερα", "Today")}</button>
      <div className="seg" role="group" aria-label={L("Προβολή", "View")}>
        {([["month", L("Μήνας", "Month")], ["week", L("Εβδομάδα", "Week")], ["list", L("Λίστα", "List")]] as const).map(([k, l]) => <button key={k} aria-pressed={view === k} onClick={() => setView(k)}>{l}</button>)}</div>
      <button className="btn" aria-expanded={filt} aria-controls="cal-filters" onClick={() => { setFilt(!filt); try { localStorage.setItem("esocial.calfilt", filt ? "" : "1"); } catch { /* private window */ } }}>{L("Φίλτρα", "Filters")}{nf > 0 && <span className="count">{nf}</span>}</button>
      <span className="sp" />
      {can("post.edit") && <a className="btn p" href="#/compose">+ {L("Νέα ανάρτηση", "New post")}</a>}
    </div>
    {filt && <div className="row" id="cal-filters">
      <select value={net} onChange={e => setNet(e.target.value)} aria-label={L("Δίκτυο", "Network")}>
        <option value="">{L("Όλα τα δίκτυα", "All networks")}</option>{Object.entries(meta.nets).map(([k, n]: any) => <option key={k} value={k}>{n.n}</option>)}</select>
      <select value={accId} onChange={e => setAccId(e.target.value)} aria-label={L("Λογαριασμός", "Account")}>
        <option value="">{L("Όλοι οι λογαριασμοί", "All accounts")}</option>{meta.accounts.filter((a: any) => a.active && (!net || a.network === net)).map((a: any) => <option key={a.id} value={a.id}>{meta.nets[a.network].s}: {B(a)}</option>)}</select>
      <select value={unit} onChange={e => setUnit(e.target.value)} aria-label={L("Νοσοκομείο", "Hospital")}>
        <option value="">{L("Όλα τα νοσοκομεία", "All hospitals")}</option>{meta.units.filter((u: any) => meta.accounts.some((a: any) => a.unit === u.key)).map((u: any) => <option key={u.key} value={u.key}>{B(u)}</option>)}</select>
      {camps.length > 0 && <select value={camp} onChange={e => setCamp(e.target.value)} aria-label={L("Εκστρατεία", "Campaign")}>
        <option value="">{L("Όλες οι εκστρατείες", "All campaigns")}</option>{camps.map(c => <option key={c.id} value={c.id}>{B(c)}</option>)}</select>}
      <select value={status} onChange={e => setStatus(e.target.value)} aria-label={L("Κατάσταση", "Status")}>
        <option value="">{L("Όλες οι καταστάσεις", "All statuses")}</option>{meta.statuses.filter((s: string) => s !== "scheduled" && s !== "failed").map((s: string) => <option key={s} value={s}>{L(...STATUS[s])}</option>)}</select>
      <label className="check" style={{ padding: 0, alignItems: "center" }}><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} /><span>{L("Μόνο οι δικές μου", "Only mine")}</span></label>
      {nf > 0 && <button className="btn sm q" onClick={() => { setNet(""); setAccId(""); setUnit(""); setCamp(""); setStatus(""); setMine(false); }}>{L("Καθαρισμός φίλτρων", "Clear filters")}</button>}
    </div>}

    {view === "list" && <div className="card"><div className="list">
      {listed.length === 0 && <Empty>{L("Καμία ανάρτηση αυτόν τον μήνα.", "No posts this month.")}</Empty>}
      {listed.map(p => <a key={p.id} className="item" href={`#/compose/${p.id}`}>
        <div className="when" style={{ width: 96 }}>{dm(new Date(p.scheduled_at))}<br />{fmtTime(p.scheduled_at)}</div>
        <div className="body"><div className="clamp">{p.text_el}</div><div className="row" style={{ marginTop: 6 }}><Nets ids={p.accounts} /><Pill s={p.status} /><span className="small muted">{p.owner.name}</span></div></div></a>)}
    </div></div>}

    {view !== "list" && <div className={"cal" + (view === "week" ? " week" : "")}>
      {DOW.map(d => <div key={d[1]} className="dow">{L(...d)}</div>)}
      {days.map(d => {
        const k = ymd(d), out = !inPeriod(d);
        return <div key={k} className={"day" + (out ? " out" : "") + (k === today ? " today" : "") + (over === k ? " over" : "")}
          onDragOver={e => { e.preventDefault(); setOver(k); }} onDragLeave={() => setOver("")}
          onDrop={e => { e.preventDefault(); drop(k, Number(e.dataTransfer.getData("text/plain"))); }}>
          <span className="n">{d.getDate()}</span>
          {hday(d).map((h: any) => <span key={h.id} className="hd">{B(h)}</span>)}
          {evDay(d).map(x => <a key={"e" + x.id} className="evt" href={`#/events/${x.id}`} title={`${L("Εκδήλωση", "Event")}: ${x.title}${x.place ? ", " + x.place : ""}`}>{fmtTime(x.starts_at)} {x.title}</a>)}
          {(byDay[k] || []).map(p => <button key={p.id} className={"ev " + p.status} draggable={p.can.edit} title={`${L(...STATUS[p.status])}: ${p.text_el}`}
            onDragStart={e => e.dataTransfer.setData("text/plain", String(p.id))} onClick={() => go(`compose/${p.id}`)}>{label(p)}</button>)}
        </div>;
      })}
    </div>}

    {view !== "list" && <div className="agenda card">
      {days.filter(d => inPeriod(d) && (byDay[ymd(d)] || hday(d).length || evDay(d).length)).map(d => <div key={ymd(d)} style={{ padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
        <b>{L(...DOW[(d.getDay() + 6) % 7])} {d.getDate()}/{d.getMonth() + 1}</b>
        {hday(d).map((h: any) => <div key={h.id} className="hd" style={{ color: "var(--green-ink)", fontWeight: "bold", fontSize: 14 }}>{B(h)}</div>)}
        {evDay(d).map(x => <a key={"e" + x.id} className="evt" href={`#/events/${x.id}`}>{L("Εκδήλωση", "Event")} {fmtTime(x.starts_at)}: {x.title}</a>)}
        {(byDay[ymd(d)] || []).map(p => <a key={p.id} className="item" href={`#/compose/${p.id}`}>
          <div className="when" style={{ width: 52 }}>{fmtTime(p.scheduled_at)}</div>
          <div className="body"><div className="clamp">{p.text_el}</div><div className="row" style={{ marginTop: 6 }}><Nets ids={p.accounts} /><Pill s={p.status} /></div></div></a>)}
      </div>)}
      {!days.some(d => inPeriod(d) && byDay[ymd(d)]) && <Empty>{L("Καμία ανάρτηση σε αυτή την περίοδο.", "No posts in this period.")}</Empty>}
    </div>}
    <p className="muted small" style={{ margin: 0 }}>{L("Σύρετε μια ανάρτηση σε άλλη ημέρα για να αλλάξετε ημερομηνία, ή ανοίξτε την και αλλάξτε την εκεί. Μια εγκεκριμένη ανάρτηση που μετακινείται επιστρέφει για έγκριση. Οι ημέρες υγείας φαίνονται με πράσινο.",
      "Drag a post to another day to change its date, or open it and change the date there. An approved post that moves goes back for approval. Health awareness days are in green.")}{can("events.view") ? " " + L("Οι εκδηλώσεις είναι σε μοβ πλαίσιο· πατήστε για να ανοίξουν.", "Events are in a purple box; click to open one.") : ""}</p>
  </div>;
}
