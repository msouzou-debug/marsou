import { useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, useApp } from "../ctx";
import { Empty, Modal, ask } from "../ui";

export type Folder = { id: number; parent_id: number | null; name: string; name_en?: string; count: number; shared?: boolean; shelf?: string; can_edit?: boolean };
/** The user's folders as a flat list in tree order, each with its depth. */
export function tree(list: Folder[]): (Folder & { depth: number })[] {
  const out: (Folder & { depth: number })[] = [];
  const walk = (parent: number | null, depth: number) => list.filter(f => f.parent_id === parent).sort((a, b) => a.name.localeCompare(b.name, "el", { numeric: true }))
    .forEach(f => { out.push({ ...f, depth }); walk(f.id, depth + 1); });
  walk(null, 0);
  return out;
}
/** A folder's name in the language of the screen. A folder without an English name shows the name as typed. */
export const fname = (f: { name: string; name_en?: string }, lang: string) => (lang === "en" && f.name_en) || f.name;
const pad = (n: number) => "\u00A0\u00A0\u00A0".repeat(n);

/** The row above the library: pick one of your own folders, add, rename or delete. */
export function FolderBar({ folders, cur, setCur, reload }: { folders: Folder[]; cur: number; setCur: (id: number) => void; reload: () => void }) {
  const { L, err, toast } = useApp();
  const sel = folders.find(f => f.id === cur);
  const add = async (parent: number | null) => {
    const name = prompt(parent ? L(`Όνομα υποφακέλου μέσα στο «${sel?.name}»`, `Name of the subfolder inside “${sel?.name}”`) : L("Όνομα νέου φακέλου", "Name of the new folder"));
    if (!name?.trim()) return;
    try { const f = await api.post("/folders", { name, parent_id: parent }); reload(); setCur(f.id); } catch (e) { err(e); }
  };
  const rename = async () => {
    const name = prompt(L("Νέο όνομα φακέλου", "New folder name"), sel!.name);
    if (!name?.trim() || name === sel!.name) return;
    try { await api.put(`/folders/${cur}`, { name }); reload(); } catch (e) { err(e); }
  };
  const del = async () => {
    if (!await ask(L(`Διαγραφή του φακέλου «${sel!.name}» και των υποφακέλων του; Τα αρχεία μένουν στη βιβλιοθήκη.`, `Delete the folder “${sel!.name}” and its subfolders? The files stay in the library.`))) return;
    try { await api.del(`/folders/${cur}`); setCur(0); reload(); toast(L("Ο φάκελος διαγράφηκε. Τα αρχεία έμειναν στη βιβλιοθήκη.", "Folder deleted. The files stayed in the library.")); } catch (e) { err(e); }
  };
  return <div className="row folderbar">
    <label className="small"><b>{L("Οι φάκελοί μου", "My folders")}</b>{" "}
      <select value={cur} onChange={e => setCur(Number(e.target.value))}>
        <option value={0}>{L("Όλη η βιβλιοθήκη", "The whole library")}</option>
        {tree(folders).map(f => <option key={f.id} value={f.id}>{pad(f.depth)}{f.name} ({f.count})</option>)}</select></label>
    <button className="btn sm" onClick={() => add(null)}>+ {L("Νέος φάκελος", "New folder")}</button>
    {sel && <><button className="btn sm" onClick={() => add(cur)}>+ {L("Υποφάκελος", "Subfolder")}</button>
      <button className="btn sm" onClick={rename}>{L("Μετονομασία", "Rename")}</button>
      <button className="btn sm d" onClick={del}>{L("Διαγραφή φακέλου", "Delete folder")}</button></>}
    <span className="small muted">{folders.length === 0 ? L("Οι φάκελοι είναι προσωπικοί: τους βλέπετε μόνο εσείς. Τα αρχεία μένουν κοινά.", "Folders are personal: only you see them. The files stay shared.")
      : sel ? L("Ό,τι ανεβάσετε τώρα μπαίνει και σε αυτόν τον φάκελο.", "What you upload now also goes into this folder.") : ""}</span>
  </div>;
}

/** The team folders: the groups inside Logos, or what sits inside the open team folder. Everyone sees them. */
export function TeamBar({ team, cur, setCur, logo, loose, setLoose, reload, listed }: { team: Folder[]; cur: number; setCur: (id: number) => void; logo: boolean; loose: boolean; setLoose: (b: boolean) => void; reload: () => void; listed?: boolean }) {
  const { L, lang, can, err, toast } = useApp();
  const en = (el: string, cur = "") => prompt(L(`Το ίδιο όνομα στα αγγλικά, για όσους βλέπουν το eSocial στα αγγλικά. Αφήστε το κενό για να φαίνεται «${el.trim()}».`, `The same name in English, for those who use eSocial in English. Leave it empty to show “${el.trim()}”.`), cur) ?? "";
  const sel = team.find(f => f.id === cur);
  if (!sel && !logo) return null;
  const path: Folder[] = []; for (let f = sel; f; f = team.find(x => x.id === f!.parent_id)) path.unshift(f);
  const kids = team.filter(f => sel ? f.parent_id === sel.id : f.parent_id === null && f.shelf === "logo").sort((a, b) => a.name.localeCompare(b.name, "el", { numeric: true }));
  const mayAdd = sel ? can("lib.upload") : can("admin.settings");
  const add = async () => {
    const name = prompt(sel ? L(`Όνομα υποφακέλου μέσα στο «${fname(sel, lang)}»`, `Name of the subfolder inside “${fname(sel, lang)}”`) : L("Όνομα νέας ομάδας λογοτύπων", "Name of the new logo group"));
    if (!name?.trim()) return;
    const name_en = en(name);
    try { await api.post("/folders", sel ? { name, name_en, parent_id: sel.id } : { name, name_en, shared: true, shelf: "logo" }); reload(); } catch (e) { err(e); }
  };
  const rename = async () => {
    const name = prompt(L("Όνομα φακέλου στα ελληνικά", "Folder name in Greek"), sel!.name);
    if (!name?.trim()) return;
    try { await api.put(`/folders/${cur}`, { name, name_en: en(name, sel!.name_en || "") }); reload(); } catch (e) { err(e); }
  };
  const del = async () => {
    if (!await ask(L(`Διαγραφή του φακέλου «${fname(sel!, lang)}» και των υποφακέλων του για όλη την ομάδα; Τα αρχεία μένουν στη βιβλιοθήκη.`, `Delete the folder “${fname(sel!, lang)}” and its subfolders for the whole team? The files stay in the library.`))) return;
    try { await api.del(`/folders/${cur}`); setCur(sel!.parent_id || 0); reload(); toast(L("Ο φάκελος διαγράφηκε. Τα αρχεία έμειναν στη βιβλιοθήκη.", "Folder deleted. The files stayed in the library.")); } catch (e) { err(e); }
  };
  return <div className="row teambar" role="group" aria-label={L("Φάκελοι της ομάδας", "Team folders")}>
    {logo && <button type="button" className="chip" aria-pressed={!sel && !loose} onClick={() => { setCur(0); setLoose(false); }}>{L("Όλα τα λογότυπα", "All logos")}</button>}
    {path.map((f, i) => <button key={f.id} type="button" className="chip" aria-pressed={i === path.length - 1} onClick={() => setCur(f.id)}>{i > 0 || logo ? "› " : ""}{fname(f, lang)}</button>)}
    {!listed && kids.map(f => <button key={f.id} type="button" className="chip" aria-pressed={false} onClick={() => { setLoose(false); setCur(f.id); }}>{sel ? "▸ " : ""}{fname(f, lang)} <span className="n">{f.count}</span></button>)}
    {logo && !sel && <button type="button" className="chip" aria-pressed={loose} onClick={() => setLoose(!loose)}>{L("Χωρίς ομάδα", "Not in a group")}</button>}
    {mayAdd && <button className="btn sm" onClick={add}>+ {sel ? L("Υποφάκελος", "Subfolder") : L("Ομάδα", "Group")}</button>}
    {sel?.can_edit && <><button className="btn sm" onClick={rename}>{L("Μετονομασία", "Rename")}</button>
      <button className="btn sm d" onClick={del}>{L("Διαγραφή φακέλου", "Delete folder")}</button></>}
    {sel && <span className="small muted">{can("lib.upload") ? L("Φάκελος της ομάδας: τον βλέπουν όλοι. Ό,τι ανεβάσετε τώρα μπαίνει και εδώ.", "Team folder: everyone sees it. What you upload now also goes here.") : L("Φάκελος της ομάδας: τον βλέπουν όλοι.", "Team folder: everyone sees it.")}</span>}
  </div>;
}

/** Tick the folders a file sits in. Each tick is saved at once. */
export function FolderPick({ asset, folders, onClose, onChange }: { asset: any; folders: Folder[]; onClose: () => void; onChange: () => void }) {
  const { L, B, lang, can, err } = useApp();
  const [on, setOn] = useState<number[]>(asset.folders || []);
  const flip = async (id: number) => {
    const has = on.includes(id);
    try { await (has ? api.del(`/folders/${id}/assets/${asset.id}`) : api.put(`/folders/${id}/assets/${asset.id}`)); setOn(has ? on.filter(x => x !== id) : [...on, id]); onChange(); } catch (e) { err(e); }
  };
  const mine = folders.filter(f => !f.shared), top = folders.filter(f => f.shared && !f.shelf), groups = folders.filter(f => f.shared && f.shelf === "logo");
  const ticks = (list: Folder[]) => tree(list).map(f => <label key={f.id} className="check" style={{ padding: 0, marginLeft: f.depth * 22 }}>
    <input type="checkbox" checked={on.includes(f.id)} onChange={() => flip(f.id)} /><span>{fname(f, lang)}</span></label>);
  const teamOk = can("lib.upload");
  return <Modal title={L("Φάκελοι: ", "Folders: ") + B(asset)} onClose={onClose}>
    {teamOk && asset.brand && groups.length > 0 && <div className="stack" role="group" aria-label={L("Ομάδα λογοτύπων", "Logo group")}><b className="small">{L("Ομάδα λογοτύπων", "Logo group")}</b>{ticks(groups)}</div>}
    {teamOk && top.length > 0 && <div className="stack" role="group" aria-label={L("Φάκελοι της ομάδας", "Team folders")}><b className="small">{L("Φάκελοι της ομάδας (τους βλέπουν όλοι)", "Team folders (everyone sees them)")}</b>{ticks(top)}</div>}
    <div className="stack" role="group" aria-label={L("Οι φάκελοί μου", "My folders")}><b className="small">{L("Οι φάκελοί μου (τους βλέπω μόνο εγώ)", "My folders (only I see them)")}</b>
      {mine.length === 0 ? <span className="small muted">{L("Δεν έχετε δικούς σας φακέλους. Φτιάξτε έναν με το «Νέος φάκελος» πάνω από τα αρχεία.", "You have no folders of your own. Make one with “New folder” above the files.")}</span> : ticks(mine)}</div>
    <p className="small muted">{L("Το αρχείο μένει στη βιβλιοθήκη και μπορεί να βρίσκεται σε περισσότερους από έναν φακέλους.", "The file stays in the library and can sit in more than one folder.")}</p>
    <div className="row"><span className="sp" /><button className="btn p" onClick={onClose}>{L("Κλείσιμο", "Close")}</button></div>
  </Modal>;
}

/** The brand guidelines: the documents, and the short rules that the writing assistant follows. */
export function BrandGuide({ onClose }: { onClose: () => void }) {
  const { L, B, err, toast } = useApp();
  const [d, setD] = useState<any>(null);
  const [text, setText] = useState("");
  const load = () => api.get("/brand").then((x: any) => { setD(x); setText(x.rules); }).catch(err);
  useEffect(() => { load(); }, []);
  const save = async () => { try { await api.put("/brand", { rules: text }); toast(L("Οι κανόνες αποθηκεύτηκαν.", "The rules are saved.")); load(); } catch (e) { err(e); } };
  return <Modal wide title={L("Οδηγός ταυτότητας ΟΚΥπΥ", "SHSO brand guidelines")} onClose={onClose}>
    {!d ? <Empty>…</Empty> : <div className="stack">
      <div><b>{L("Έγγραφα", "Documents")}</b>
        {d.docs.length === 0 ? <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Δεν έχει ανέβει έγγραφο. Ανεβάστε τον οδηγό στη Βιβλιοθήκη με το σημάδι «Οδηγός ταυτότητας του ΟΚΥπΥ».", "No document yet. Upload the guide to the Library with the “SHSO brand guidelines” tick.")}</p>
          : <ul style={{ margin: "4px 0 0", paddingLeft: 20 }}>{d.docs.map((a: any) => <li key={a.id}><a href={`/api/assets/${a.id}/file`} target="_blank" rel="noreferrer">{B(a)}</a> <span className="small muted">({a.filename})</span></li>)}</ul>}</div>
      <div><b>{L("Κανόνες που ακολουθεί ο βοηθός σύνταξης", "Rules the writing assistant follows")}</b>
        <p className="small muted" style={{ margin: "4px 0" }}>{L("Ο βοηθός δεν διαβάζει τα έγγραφα. Γράψτε εδώ, σύντομα, τους κανόνες του οδηγού για το κείμενο: ύφος, λέξεις που χρησιμοποιούμε ή αποφεύγουμε, ετικέτες, υπογραφή. Ο βοηθός τους ακολουθεί όταν γράφει, μεταφράζει ή ελέγχει μια ανάρτηση και όταν προτείνει απάντηση σε σχόλιο.", "The assistant does not read the documents. Write here, briefly, the guide's rules for text: tone, words we use or avoid, hashtags, sign-off. The assistant follows them when it writes, translates or checks a post and when it drafts a reply to a comment.")}</p>
        {d.can_edit ? <textarea className="w" value={text} onChange={e => setText(e.target.value)} maxLength={d.max} style={{ minHeight: 180 }} aria-label={L("Κανόνες ταυτότητας", "Brand rules")} />
          : d.rules ? <pre className="small" style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0 }}>{d.rules}</pre> : <p className="small muted">{L("Δεν έχουν γραφτεί κανόνες. Τους γράφει ο υπεύθυνος έγκρισης ή ο διαχειριστής.", "No rules have been written. An approver or the administrator writes them.")}</p>}
        {d.updated_by && <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Τελευταία αλλαγή", "Last change")}: {fmtDay(d.updated_at)}, {d.updated_by}</p>}</div>
      <div className="row"><span className="small muted">{d.can_edit ? `${text.length} / ${d.max}` : ""}</span><span className="sp" /><button className="btn" onClick={onClose}>{L("Κλείσιμο", "Close")}</button>
        {d.can_edit && <button className="btn p" onClick={save} disabled={text === d.rules}>{L("Αποθήκευση κανόνων", "Save the rules")}</button>}</div>
    </div>}
  </Modal>;
}
