import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { go } from "../app";
import { fmtTime, STATUS, useApp, ymd } from "../ctx";
import { Empty, Nets, Pill } from "../ui";

const MONTHS: [string, string][] = [["Ιανουάριος", "January"], ["Φεβρουάριος", "February"], ["Μάρτιος", "March"], ["Απρίλιος", "April"], ["Μάιος", "May"], ["Ιούνιος", "June"], ["Ιούλιος", "July"], ["Αύγουστος", "August"], ["Σεπτέμβριος", "September"], ["Οκτώβριος", "October"], ["Νοέμβριος", "November"], ["Δεκέμβριος", "December"]];
const DOW: [string, string][] = [["Δευ", "Mon"], ["Τρί", "Tue"], ["Τετ", "Wed"], ["Πέμ", "Thu"], ["Παρ", "Fri"], ["Σάβ", "Sat"], ["Κυρ", "Sun"]];

export function Calendar() {
  const { L, B, meta, err, can, toast } = useApp();
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [posts, setPosts] = useState<any[]>([]);
  const [net, setNet] = useState(""); const [status, setStatus] = useState("");
  const [over, setOver] = useState("");

  const days = useMemo(() => {
    const first = new Date(month); first.setDate(1 - ((month.getDay() + 6) % 7));
    return Array.from({ length: 42 }, (_, i) => { const d = new Date(first); d.setDate(first.getDate() + i); return d; });
  }, [month]);
  const load = () => {
    const end = new Date(days[41]); end.setDate(end.getDate() + 1);
    const q = new URLSearchParams({ start: days[0].toISOString(), end: end.toISOString() });
    if (net) q.set("network", net); if (status) q.set("status", status);
    api.get("/posts?" + q).then(setPosts).catch(err);
  };
  useEffect(load, [month, net, status]);

  const byDay = useMemo(() => { const m: Record<string, any[]> = {}; posts.forEach(p => { if (p.scheduled_at) (m[ymd(new Date(p.scheduled_at))] ||= []).push(p); }); return m; }, [posts]);
  const hday = (d: Date) => meta.health_days.filter((h: any) => h.month === d.getMonth() + 1 && h.day === d.getDate());
  const today = ymd(new Date());
  const shift = (n: number) => setMonth(new Date(month.getFullYear(), month.getMonth() + n, 1));

  const drop = async (key: string, id: number) => {
    setOver("");
    const p = posts.find(x => x.id === id);
    if (!p || !p.can.edit || ymd(new Date(p.scheduled_at)) === key) return;
    if (["approved", "scheduled", "review"].includes(p.status) && !confirm(L("Η ανάρτηση θα επιστρέψει για έγκριση. Συνέχεια;", "The post will go back for approval. Continue?"))) return;
    const [y, m, d] = key.split("-").map(Number); const at = new Date(p.scheduled_at); at.setFullYear(y, m - 1, d);
    try { await api.put(`/posts/${id}`, { scheduled_at: at.toISOString() }); toast(L("Η ημερομηνία άλλαξε.", "Date changed.")); load(); } catch (e) { err(e); }
  };
  const label = (p: any) => `${fmtTime(p.scheduled_at)} ${p.text_el}`;

  return <div className="stack">
    <div className="row">
      <button className="btn" onClick={() => shift(-1)} aria-label={L("Προηγούμενος μήνας", "Previous month")}>‹</button>
      <h2 style={{ minWidth: 170, textAlign: "center" }} aria-live="polite">{L(...MONTHS[month.getMonth()])} {month.getFullYear()}</h2>
      <button className="btn" onClick={() => shift(1)} aria-label={L("Επόμενος μήνας", "Next month")}>›</button>
      <span className="sp" />
      <select value={net} onChange={e => setNet(e.target.value)} aria-label={L("Δίκτυο", "Network")}>
        <option value="">{L("Όλα τα δίκτυα", "All networks")}</option>{Object.entries(meta.nets).map(([k, n]: any) => <option key={k} value={k}>{n.n}</option>)}</select>
      <select value={status} onChange={e => setStatus(e.target.value)} aria-label={L("Κατάσταση", "Status")}>
        <option value="">{L("Όλες οι καταστάσεις", "All statuses")}</option>{meta.statuses.filter((s: string) => s !== "scheduled" && s !== "failed").map((s: string) => <option key={s} value={s}>{L(...STATUS[s])}</option>)}</select>
      {can("post.edit") && <a className="btn p" href="#/compose">+ {L("Νέα ανάρτηση", "New post")}</a>}
    </div>

    <div className="cal">
      {DOW.map(d => <div key={d[1]} className="dow">{L(...d)}</div>)}
      {days.map(d => {
        const k = ymd(d), out = d.getMonth() !== month.getMonth();
        return <div key={k} className={"day" + (out ? " out" : "") + (k === today ? " today" : "") + (over === k ? " over" : "")}
          onDragOver={e => { e.preventDefault(); setOver(k); }} onDragLeave={() => setOver("")}
          onDrop={e => { e.preventDefault(); drop(k, Number(e.dataTransfer.getData("text/plain"))); }}>
          <span className="n">{d.getDate()}</span>
          {hday(d).map((h: any) => <span key={h.id} className="hd">{B(h)}</span>)}
          {(byDay[k] || []).map(p => <button key={p.id} className={"ev " + p.status} draggable={p.can.edit} title={`${L(...STATUS[p.status])}: ${p.text_el}`}
            onDragStart={e => e.dataTransfer.setData("text/plain", String(p.id))} onClick={() => go(`compose/${p.id}`)}>{label(p)}</button>)}
        </div>;
      })}
    </div>

    <div className="agenda card">
      {days.filter(d => d.getMonth() === month.getMonth() && (byDay[ymd(d)] || hday(d).length)).map(d => <div key={ymd(d)} style={{ padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
        <b>{L(...DOW[(d.getDay() + 6) % 7])} {d.getDate()}/{d.getMonth() + 1}</b>
        {hday(d).map((h: any) => <div key={h.id} className="hd" style={{ color: "var(--green-ink)", fontWeight: "bold", fontSize: 14 }}>{B(h)}</div>)}
        {(byDay[ymd(d)] || []).map(p => <a key={p.id} className="item" href={`#/compose/${p.id}`}>
          <div className="when" style={{ width: 52 }}>{fmtTime(p.scheduled_at)}</div>
          <div className="body"><div className="clamp">{p.text_el}</div><div className="row" style={{ marginTop: 6 }}><Nets ids={p.accounts} /><Pill s={p.status} /></div></div></a>)}
      </div>)}
      {!days.some(d => d.getMonth() === month.getMonth() && byDay[ymd(d)]) && <Empty>{L("Καμία ανάρτηση αυτόν τον μήνα.", "No posts this month.")}</Empty>}
    </div>
    <p className="muted small" style={{ margin: 0 }}>{L("Σύρετε μια ανάρτηση σε άλλη ημέρα για να αλλάξετε ημερομηνία, ή ανοίξτε την και αλλάξτε την εκεί. Μια εγκεκριμένη ανάρτηση που μετακινείται επιστρέφει για έγκριση. Οι ημέρες υγείας φαίνονται με πράσινο.",
      "Drag a post to another day to change its date, or open it and change the date there. An approved post that moves goes back for approval. Health awareness days are in green.")}</p>
  </div>;
}
