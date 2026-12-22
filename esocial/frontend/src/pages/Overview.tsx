import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDate, fmtDay, fmtTime, useApp } from "../ctx";
import { Empty, Nets, Pill } from "../ui";

export function Overview() {
  const { L, err, can } = useApp();
  const [o, setO] = useState<any>(null);
  const [acts, setActs] = useState<any[]>([]);   // the user's open actions for events
  useEffect(() => { api.get("/overview").then(setO).catch(err); if (can("events.view")) api.get("/events/my-actions").then(setActs).catch(() => { }); }, []);
  if (!o) return <p role="status">…</p>;
  return <div className="stack">
    <div className="grid g4">
      <div className="card kpi"><div className="l">{L("Αναρτήσεις στις επόμενες 7 ημέρες", "Posts in the next 7 days")}</div><div className="v">{o.week_count}</div>
        <div className="small muted">{L(`σε ${o.week_accounts} λογαριασμούς`, `across ${o.week_accounts} accounts`)}</div></div>
      <a className="card kpi" href="#/approvals" style={{ textDecoration: "none", color: "inherit" }}><div className="l">{L("Περιμένουν έγκριση", "Waiting for approval")}</div><div className="v">{o.review_count}</div>
        <div className="small muted">{o.review_oldest ? L("η παλαιότερη από ", "oldest since ") + fmtDate(o.review_oldest) : L("καμία σε αναμονή", "none waiting")}</div></a>
      <div className="card kpi"><div className="l">{L("Τα πρόχειρά μου", "My drafts")}</div><div className="v">{o.drafts_mine}</div>
        <div className="small muted">{L("πρόχειρα και όσα επιστράφηκαν", "drafts and returned posts")}</div></div>
      <div className="card kpi"><div className="l">{L("Ημέρες χωρίς ανάρτηση", "Days with nothing planned")}</div><div className="v">{o.gaps.length}</div>
        <div className="small muted">{L("στις επόμενες 7 ημέρες", "in the next 7 days")}</div></div>
    </div>
    {acts.length > 0 && <section className="card">
      <div className="row"><h2>{L("Οι ενέργειές μου στις εκδηλώσεις", "My actions for events")} ({acts.length})</h2><span className="sp" /><a className="btn sm" href="#/events">{L("Εκδηλώσεις", "Events")}</a></div>
      <ul className="myacts">{acts.slice(0, 8).map((a: any, n: number) => <li key={n}>
        <a href={`#/events/${a.event_id}`} style={{ textDecoration: "none", color: "inherit", minWidth: 0 }}><b>{L(a.el, a.en || a.el)}</b><span className="small muted" style={{ display: "block" }}>{a.title} · {fmtDate(a.starts_at)}</span></a>
        <span className="small" style={{ whiteSpace: "nowrap", ...(a.late ? { color: "var(--neg)", fontWeight: 600 } : {}) }}>{a.due ? L("έως ", "by ") + fmtDay(a.due) + (a.late ? L(" · εκπρόθεσμη", " · overdue") : "") : L("χωρίς προθεσμία", "no due date")}</span></li>)}</ul>
      {acts.length > 8 && <p className="small muted" style={{ margin: "6px 0 0" }}>{L(`και ${acts.length - 8} ακόμη, μέσα στις εκδηλώσεις.`, `and ${acts.length - 8} more, inside the events.`)}</p>}
    </section>}
    <div className="grid g2">
      <section className="card">
        <div className="row"><h2>{L("Τι ακολουθεί", "Coming up")}</h2><span className="sp" /><a className="btn sm" href="#/calendar">{L("Ημερολόγιο", "Open calendar")}</a></div>
        <div className="list">
          {o.coming.length === 0 && <Empty>{L("Δεν υπάρχουν προγραμματισμένες αναρτήσεις.", "Nothing is planned yet.")}{can("post.edit") && <> <a href="#/compose">{L("Γράψτε την πρώτη.", "Write the first one.")}</a></>}</Empty>}
          {o.coming.map((p: any) => <a key={p.id} className="item" href={`#/compose/${p.id}`}>
            <div className="when">{fmtDate(p.scheduled_at)}<br />{fmtTime(p.scheduled_at)}</div>
            <div className="body"><div className="clamp">{p.text_el}</div>
              <div className="row" style={{ marginTop: 6 }}><Nets ids={p.accounts} /><Pill s={p.status} /></div></div>
          </a>)}
        </div>
      </section>
      <section className="card stack">
        <h2>{L("Χρειάζονται προσοχή", "Needs attention")}</h2>
        {o.attention.length === 0 && o.gaps.length === 0 && <div className="box ok">{L("Όλα εντάξει.", "All clear.")}</div>}
        {o.attention.map((a: any, i: number) => <div key={i} className={"box " + a.level}>
          {a.kind === "consent" ? <><b>{L(a.name_el, a.name_en)}</b>: {L(a.el, a.en)}. <a href="#/library">{L("Βιβλιοθήκη", "Library")}</a></>
            : a.kind === "keyday" ? <>{L(a.el, a.en)}. {can("post.edit") && <button type="button" className="btn sm" onClick={() => { try { sessionStorage.setItem("esocial_keyday", JSON.stringify({ id: a.day.id, date: a.day.date })); } catch { /* the post opens empty */ } location.hash = "#/compose/new"; }}>{L("Προτεινόμενη ανάρτηση", "Proposed post")}</button>}</>
            : <>{L(a.el, a.en)}. <a href={`#/compose/${a.post_id}`}>{L("Προβολή", "View")}</a></>}
        </div>)}
        {o.gaps.length > 0 && <div className="box info">{L("Ημέρες χωρίς καμία ανάρτηση: ", "Days with no post: ")}{o.gaps.map((d: string) => fmtDay(d).slice(0, 5)).join(", ")}</div>}
      </section>
    </div>
  </div>;
}
