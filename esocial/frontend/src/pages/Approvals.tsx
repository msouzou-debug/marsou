import { useEffect, useState } from "react";
import { api } from "../api";
import { ACT, fmtDT, useApp } from "../ctx";
import { Empty, Field, Modal, Nets, Pill, Thumb } from "../ui";
import { ConsentLine } from "./Library";

/** Approve / request changes / reject / send for external approval. Used here and in the editor. */
export function DecisionBar({ post, onDone }: { post: any; onDone: () => void }) {
  const { L, err, toast } = useApp();
  const [ask, setAsk] = useState<"" | "changes" | "reject" | "external">("");
  const [comment, setComment] = useState("");
  const [ext, setExt] = useState({ email: "", role: "", hours: 72 });
  const decide = async (decision: string) => {
    try {
      const r = await api.post(`/posts/${post.id}/decision`, { decision, comment });
      toast(decision !== "approve" ? L("Ο συντάκτης ενημερώθηκε.", "The editor has been notified.")
        : r.status === "approved" ? L("Εγκρίθηκε.", "Approved.") : L("Η έγκρισή σας καταγράφηκε. Χρειάζεται και δεύτερη έγκριση.", "Your approval is recorded. A second approval is still needed."));
      setAsk(""); onDone();
    } catch (e) { err(e); }
  };
  const sendExt = async () => {
    try { await api.post(`/posts/${post.id}/external`, ext); toast(L("Ο σύνδεσμος στάλθηκε.", "Link sent.")); setAsk(""); onDone(); } catch (e) { err(e); }
  };
  const ROLES: [string, string][] = [["Ιατρικός Διευθυντής", "Medical Director"], ["Διευθυντής Νοσοκομείου", "Hospital Director"], ["Νομική Υπηρεσία", "Legal"], ["Υπουργείο Υγείας", "Ministry of Health"]];
  if (!post.can.approve && !post.can.external) return null;
  return <>
    <div className="row">
      {post.can.approve && <><button className="btn g" onClick={() => decide("approve")}>{L("Έγκριση", "Approve")}</button>
        <button className="btn" onClick={() => { setComment(""); setAsk("changes"); }}>{L("Ζητήστε αλλαγές", "Request changes")}</button>
        <button className="btn d" onClick={() => { setComment(""); setAsk("reject"); }}>{L("Απόρριψη", "Reject")}</button></>}
      {post.can.external && <button className="btn" onClick={() => { setExt({ email: "", role: L(...ROLES[0]), hours: 72 }); setAsk("external"); }}>{L("Εξωτερική έγκριση", "External approval")}</button>}
    </div>
    {(ask === "changes" || ask === "reject") && <Modal title={(ask === "reject" ? L("Απόρριψη, ανάρτηση #", "Reject, post #") : L("Ζητήστε αλλαγές, ανάρτηση #", "Request changes, post #")) + post.id} onClose={() => setAsk("")}>
      <Field label={ask === "reject" ? L("Γιατί απορρίπτεται;", "Why is it rejected?") : L("Τι πρέπει να αλλάξει;", "What needs to change?")}><textarea autoFocus value={comment} onChange={e => setComment(e.target.value)} /></Field>
      <div className="row" style={{ marginTop: 12 }}><span className="sp" /><button className="btn" onClick={() => setAsk("")}>{L("Ακύρωση", "Cancel")}</button>
        <button className="btn p" disabled={!comment.trim()} onClick={() => decide(ask)}>{L("Αποστολή στον συντάκτη", "Send to editor")}</button></div>
    </Modal>}
    {ask === "external" && <Modal title={L("Εξωτερική έγκριση, ανάρτηση #", "External approval, post #") + post.id} onClose={() => setAsk("")}>
      <p className="muted" style={{ marginTop: 0 }}>{L("Ο παραλήπτης ανοίγει την ανάρτηση από ασφαλή σύνδεσμο, χωρίς λογαριασμό στο eSocial, με κωδικό μίας χρήσης που λαμβάνει με email. Βλέπει μόνο αυτή την ανάρτηση.",
        "The recipient opens the post from a secure link, without an eSocial account, with a one-time code sent by email. They see only this post.")}</p>
      <Field label={L("Email παραλήπτη", "Recipient email")}><input className="w" type="email" value={ext.email} onChange={e => setExt({ ...ext, email: e.target.value })} /></Field>
      <Field label={L("Ιδιότητα", "Role")}><select className="w" value={ext.role} onChange={e => setExt({ ...ext, role: e.target.value })}>{ROLES.map(r => <option key={r[1]}>{L(...r)}</option>)}</select></Field>
      <Field label={L("Ο σύνδεσμος λήγει σε", "Link expires in")}><select value={ext.hours} onChange={e => setExt({ ...ext, hours: Number(e.target.value) })}>
        <option value={24}>24 {L("ώρες", "hours")}</option><option value={72}>72 {L("ώρες", "hours")}</option><option value={168}>7 {L("ημέρες", "days")}</option></select></Field>
      <div className="row" style={{ marginTop: 12 }}><span className="sp" /><button className="btn" onClick={() => setAsk("")}>{L("Ακύρωση", "Cancel")}</button>
        <button className="btn p" disabled={!/^\S+@\S+\.\S+$/.test(ext.email)} onClick={sendExt}>{L("Αποστολή συνδέσμου", "Send link")}</button></div>
    </Modal>}
  </>;
}

export function History({ post }: { post: any }) {
  const { L } = useApp();
  if (!post.history?.length) return null;
  return <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>{post.history.map((h: any, i: number) =>
    <li key={i}><b>{L(...(ACT[h.action] || [h.action, h.action]))}</b>, {h.actor}, {fmtDT(h.at)} (v{h.version}){h.comment && <>: {h.comment}</>}</li>)}</ul>;
}

export function Approvals() {
  const { L, B, err } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  const load = () => api.get("/posts?status=review").then(async (list: any[]) => setRows(await Promise.all(list.map(p => api.get(`/posts/${p.id}`))))).catch(err);
  useEffect(() => { load(); }, []);
  if (!rows) return <p role="status">…</p>;
  return <div className="stack">
    {rows.length === 0 && <div className="card"><Empty>{L("Καμία ανάρτηση δεν περιμένει έγκριση.", "No posts are waiting for approval.")}</Empty></div>}
    {rows.map(p => <article key={p.id} className="card stack">
      <div className="row"><h2>{L("Ανάρτηση #", "Post #")}{p.id}</h2><Pill s={p.status} />{p.sensitive && <span className="pill changes">{L("Ευαίσθητο θέμα: δύο εγκρίσεις", "Sensitive: two approvals")}</span>}
        <span className="sp" /><span className="muted small">{p.owner.name}, {fmtDT(p.scheduled_at)}</span></div>
      <div className="row"><Nets ids={p.accounts} /></div>
      <div className="prev"><div className="txt" lang="el">{p.text_el}</div>{p.text_en && <div className="txt muted" lang="en">{p.text_en}</div>}</div>
      {p.previous && p.previous.text_el !== p.text_el && <details><summary>{L("Τι άλλαξε από την προηγούμενη έκδοση", "What changed since the last version")}</summary>
        <div className="prev muted" style={{ marginTop: 6 }}><div className="txt">{p.previous.text_el}</div></div></details>}
      {p.assets.map((a: any) => <div key={a.id} className="row"><Thumb a={a} /><div><b>{B(a)}</b><br /><ConsentLine a={a} /><br /><span className="small muted">{B(a, "alt")}</span></div></div>)}
      {p.blockers.length > 0 && <div className="box err"><b>{L("Δεν μπορεί να εγκριθεί:", "Can't be approved:")}</b><ul>{p.blockers.map((b: any, i: number) => <li key={i}>{L(b.el, b.en)}</li>)}</ul></div>}
      {p.external && <div className="box info">{L("Εξωτερική έγκριση: ", "External approval: ")}{p.external.role} ({p.external.email}), {p.external.decision ? p.external.decision : L("αναμένεται απάντηση έως ", "waiting, link valid until ") + fmtDT(p.external.expires_at)}</div>}
      <History post={p} />
      {!p.can.approve && p.owner.id && <p className="muted small" style={{ margin: 0 }}>{L("Δεν μπορείτε να εγκρίνετε δική σας ανάρτηση ή δεν έχετε δικαίωμα έγκρισης.", "You can't approve your own post, or you don't have the approval right.")}</p>}
      <div className="row"><DecisionBar post={p} onDone={load} /><span className="sp" /><a className="btn" href={`#/compose/${p.id}`}>{L("Άνοιγμα", "Open")}</a></div>
    </article>)}
  </div>;
}
