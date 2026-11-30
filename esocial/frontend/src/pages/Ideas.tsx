import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { go } from "../app";
import { useApp } from "../ctx";
import { Empty, Field } from "../ui";

export function Ideas() {
  const { L, meta, err, can, toast } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  const [f, setF] = useState({ title: "", notes: "", link: "", networks: [] as string[] });
  const load = () => api.get("/ideas").then(setRows).catch(err);
  useEffect(() => { load(); }, []);
  const add = async (e: FormEvent) => { e.preventDefault(); try { await api.post("/ideas", f); setF({ title: "", notes: "", link: "", networks: [] }); toast(L("Η ιδέα προστέθηκε.", "Idea added.")); load(); } catch (x) { err(x); } };
  const vote = (id: number) => api.post(`/ideas/${id}/vote`).then(load).catch(err);
  const convert = (id: number) => api.post(`/ideas/${id}/convert`).then((r: any) => go(`compose/${r.post_id}`)).catch(err);
  return <div className="grid g2" style={{ alignItems: "start" }}>
    <section className="card"><h2>{L("Ιδέες της ομάδας", "Team ideas")}</h2><div className="list">
      {rows && rows.length === 0 && <Empty>{L("Δεν υπάρχουν ιδέες ακόμη.", "No ideas yet.")}</Empty>}
      {(rows || []).map(i => <div key={i.id} className="item">
        <button className={"btn sm" + (i.voted ? " p" : "")} disabled={!can("idea.add")} aria-pressed={i.voted} onClick={() => vote(i.id)} aria-label={L(`Ψήφος, ${i.votes} μέχρι τώρα`, `Vote, ${i.votes} so far`)}>▲ {i.votes}</button>
        <div className="body"><b>{i.title}</b><div className="small">{i.notes}</div>
          <div className="row small" style={{ marginTop: 6, gap: 4 }}>{i.networks.map((n: string) => <span key={n} className="net" title={meta.nets[n].n}>{meta.nets[n].s}</span>)}<span className="muted">{i.author}</span>
            {i.link && <a href={i.link} target="_blank" rel="noreferrer noopener">{L("Παράδειγμα", "Example")}</a>}</div></div>
        {i.converted_post_id ? <a className="btn sm" href={`#/compose/${i.converted_post_id}`}>{L("Ανάρτηση #", "Post #")}{i.converted_post_id}</a>
          : can("post.edit") && <button className="btn sm" onClick={() => convert(i.id)}>{L("Μετατροπή σε πρόχειρο", "Turn into a draft")}</button>}
      </div>)}</div></section>
    {can("idea.add") && <form className="card" onSubmit={add}><h2>{L("Νέα ιδέα", "New idea")}</h2>
      <Field label={L("Τίτλος", "Title")}><input className="w" type="text" value={f.title} onChange={e => setF({ ...f, title: e.target.value })} required minLength={3} /></Field>
      <Field label={L("Σημειώσεις", "Notes")} opt={L("προαιρετικό", "optional")}><textarea value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} style={{ minHeight: 70 }} /></Field>
      <Field label={L("Σύνδεσμος σε παράδειγμα", "Link to an example")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" inputMode="url" placeholder="https://" value={f.link} onChange={e => setF({ ...f, link: e.target.value })} pattern="https?://\S+" /></Field>
      <div className="f" style={{ fontWeight: "bold", margin: "12px 0 6px" }}>{L("Δίκτυα", "Networks")}</div>
      <div className="chips">{Object.entries(meta.nets).map(([k, n]: any) => <label key={k} className="chip"><input type="checkbox" checked={f.networks.includes(k)} onChange={e => setF({ ...f, networks: e.target.checked ? [...f.networks, k] : f.networks.filter(x => x !== k) })} />{n.n}</label>)}</div>
      <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button className="btn p">{L("Προσθήκη", "Add")}</button></div></form>}
  </div>;
}
