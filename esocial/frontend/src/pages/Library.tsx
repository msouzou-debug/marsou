import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { fmtDay, fsz, KIND, useApp } from "../ctx";
import { Empty, Field, Modal } from "../ui";

export function ConsentLine({ a }: { a: any }) {
  const { L } = useApp();
  const c = a.consent_state, cls = c.k === "expired" || c.k === "none" ? "neg" : c.k === "soon" ? "" : "muted";
  return <span className={cls + " small"} style={c.k === "soon" ? { color: "var(--warn)", fontWeight: "bold" } : undefined}>{L(c.el, c.en)}</span>;
}

/** Every new file goes to the library first, with a description and, when people appear, consent. */
export function UploadForm({ onDone, onCancel }: { onDone: (list: any[]) => void; onCancel: () => void }) {
  const { L, B, meta, err, toast } = useApp();
  const up = meta.me.perms["lib.upload"];
  const units = meta.units.filter((u: any) => up.full || up.units.includes(u.key));
  const [files, setFiles] = useState<File[]>([]);   // several images for one post can be picked together
  const pick = useRef<HTMLInputElement>(null);
  const [people, setPeople] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const isVideo = files.some(f => f.type.startsWith("video/") || /\.(mp4|mov|m4v|avi|mkv|webm|wmv|mpe?g|3gp)$/i.test(f.name));
  const tooBig = files.some(f => f.size > meta.max_file_bytes);

  // OneDrive / SharePoint: the file is picked from the user's own Microsoft account and fetched by the server
  const [from, setFrom] = useState<"device" | "cloud">("device");
  const [cloud, setCloud] = useState<any>(null);
  const [rows, setRows] = useState<any[] | null>(null);
  const [where, setWhere] = useState<{ tab: string; folder: string; drive: string; q: string }>({ tab: "mine", folder: "", drive: "", q: "" });
  useEffect(() => {
    if (from !== "cloud" || cloud) return;
    setRows(null);
    const t = setTimeout(() => api.get(`/assets/cloud/list?where=${where.tab}&folder=${where.folder}&drive=${where.drive}&q=${encodeURIComponent(where.q)}`).then(setRows)
      .catch((x: any) => { setRows([]); setMsg(x.status === 409 ? L("Συνδεθείτε ξανά στο eSocial για να δείτε τα αρχεία σας στο OneDrive.", "Sign in to eSocial again to see your OneDrive files.") : L("Το OneDrive δεν απάντησε. Δοκιμάστε ξανά.", "OneDrive did not answer. Try again.")); }), 300);
    return () => clearTimeout(t);
  }, [from, where, cloud]);
  const cloudIsVideo = !!cloud && /\.(mp4|mov|m4v|avi|mkv|webm|wmv|mpe?g|3gp)$/i.test(cloud.name);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); setMsg("");
    const fd = new FormData(e.currentTarget);
    if (from === "device" && !files.length) { setMsg(L("Επιλέξτε τουλάχιστον ένα αρχείο.", "Choose at least one file.")); return; }
    if (from === "cloud") { if (!cloud) { setMsg(L("Επιλέξτε αρχείο από το OneDrive.", "Choose a file from OneDrive.")); return; } fd.delete("file"); fd.set("cloud_item", cloud.id); fd.set("cloud_drive", cloud.drive); }
    fd.set("has_people", String(people));
    if (!people) { fd.delete("consent_form"); fd.delete("consent_valid_to"); }
    if ((fd.get("captions_file") as File)?.size === 0) fd.delete("captions_file");
    fd.set("captions", String(fd.get("captions") === "on"));
    fd.set("brand", String(fd.get("brand") === "on"));
    setBusy(true);
    // Several files: one upload each, in the order chosen, with the same details and a numbered title.
    const many = from === "device" && files.length > 1, name = String(fd.get("name_el") || ""), done: any[] = [];
    try {
      if (!many) { if (from === "device") fd.set("file", files[0]); done.push(await api.post("/assets", fd)); }
      else for (let i = 0; i < files.length; i++) {
        const one = new FormData(); fd.forEach((v, k) => { if (k !== "file") one.append(k, v); });
        one.set("file", files[i]); one.set("name_el", `${name} (${i + 1}/${files.length})`);
        setMsg(L(`Ανεβαίνει το αρχείο ${i + 1} από ${files.length}…`, `Uploading file ${i + 1} of ${files.length}…`));
        done.push(await api.post("/assets", one));
      }
      onDone(done);
    } catch (x: any) {
      const why = typeof x.detail === "string" ? x.detail : "";
      if (done.length) { onDone(done); toast(L(`Ανέβηκαν ${done.length} από ${files.length} αρχεία. Το «${files[done.length].name}» δεν ανέβηκε. ${why}`, `${done.length} of ${files.length} files were uploaded. “${files[done.length].name}” was not. ${why}`)); }
      else why ? setMsg(why) : err(x);
    } finally { setBusy(false); }
  };
  return <form onSubmit={submit}>
    {meta.cloud_files && <div className="seg" role="group" aria-label={L("Από πού είναι το αρχείο", "Where the file comes from")} style={{ marginBottom: 6 }}>
      <button type="button" aria-pressed={from === "device"} onClick={() => { setFrom("device"); setCloud(null); setMsg(""); }}>{L("Από τη συσκευή", "From this device")}</button>
      <button type="button" aria-pressed={from === "cloud"} onClick={() => { setFrom("cloud"); setFiles([]); setMsg(""); }}>OneDrive / SharePoint</button></div>}
    {from === "device" && <Field label={L("Αρχείο", "File")} opt={L("έως 4 GB το καθένα· μπορείτε να επιλέξετε πολλά μαζί", "up to 4 GB each; you can choose several at once")}>{/* each choice is added to the list: on its own the browser would replace the earlier choice */}
      <input type="file" multiple hidden ref={pick} onChange={e => { const add = Array.from(e.target.files || []); e.target.value = ""; setMsg(""); setFiles(x => [...x, ...add.filter(f => !x.some(y => y.name === f.name && y.size === f.size))]); }} />
      <button type="button" className="btn" onClick={() => pick.current?.click()}>{files.length ? L("Προσθήκη κι άλλων αρχείων", "Add more files") : L("Επιλογή αρχείων", "Choose files")}</button></Field>}
    {from === "cloud" && (cloud ? <div className="box info"><b>{cloud.name}</b>, {fsz(cloud.size)} <button type="button" className="btn sm" onClick={() => setCloud(null)}>{L("Άλλο αρχείο", "Another file")}</button></div> : <div className="card" style={{ padding: 10 }}>
      <div className="row" style={{ marginBottom: 6 }}>
        <div className="seg" role="group" aria-label={L("Φάκελος", "Location")}><button type="button" aria-pressed={where.tab === "mine"} onClick={() => setWhere({ tab: "mine", folder: "", drive: "", q: "" })}>{L("Τα αρχεία μου", "My files")}</button>
          <button type="button" aria-pressed={where.tab === "shared"} onClick={() => setWhere({ tab: "shared", folder: "", drive: "", q: "" })}>{L("Κοινόχρηστα μαζί μου", "Shared with me")}</button></div>
        <input type="search" value={where.q} onChange={e => setWhere({ tab: "mine", folder: "", drive: "", q: e.target.value })} placeholder={L("Αναζήτηση στο OneDrive", "Search OneDrive")} aria-label={L("Αναζήτηση στο OneDrive", "Search OneDrive")} style={{ flex: "1 1 140px" }} />
        {where.folder && <button type="button" className="btn sm" onClick={() => setWhere({ ...where, folder: "", drive: "" })}>‹ {L("Αρχή", "Top")}</button>}</div>
      <div className="list" style={{ maxHeight: 220, overflow: "auto" }} role="status">
        {rows === null && <Empty>…</Empty>}{rows && rows.length === 0 && <Empty>{L("Δεν βρέθηκαν αρχεία.", "No files found.")}</Empty>}
        {(rows || []).map(r => <button type="button" key={r.drive + r.id} className="item" style={{ border: 0, background: "none", textAlign: "left", cursor: "pointer", width: "100%", font: "inherit" }}
          onClick={() => r.folder ? setWhere({ ...where, folder: r.id, drive: r.drive, q: "" }) : setCloud(r)}>
          <span className="body">{r.folder ? "▸ " : ""}{r.name}</span>{!r.folder && <span className="small muted">{fsz(r.size)}</span>}</button>)}</div></div>)}
    {from === "device" && files.length > 0 && <div className="list" style={{ marginTop: 6 }}>{files.map((f, i) => <div key={f.name + f.size} className="row small" style={{ gap: 8 }}>
      <span style={{ flex: 1 }}>{i + 1}. {f.name}, {fsz(f.size)}</span>
      <button type="button" className="btn sm" onClick={() => setFiles(x => x.filter(y => y !== f))} aria-label={L("Αφαίρεση του ", "Remove ") + f.name}>{L("Αφαίρεση", "Remove")}</button></div>)}
</div>}
    {files.length > 1 && <div className="box info" style={{ marginTop: 6 }}>{L("Ο τίτλος, η περιγραφή και τα υπόλοιπα στοιχεία ισχύουν για όλα. Ο τίτλος παίρνει αρίθμηση (1/3, 2/3…).", "The title, the description and the other details apply to all of them. The title is numbered (1/3, 2/3…).")}</div>}
    {tooBig && <div className="box err" role="alert">{L("Ένα αρχείο ξεπερνά τα 4 GB.", "A file is over the 4 GB limit.")}</div>}
    <Field label={L("Τίτλος", "Title")}><input className="w" type="text" name="name_el" required maxLength={300} /></Field>
    <Field label={L("Περιγραφή για όσους δεν βλέπουν την εικόνα (ελληνικά)", "Description for people who can't see it (Greek)")}><textarea name="alt_el" required style={{ minHeight: 70 }} /></Field>
    <Field label={L("Περιγραφή στα αγγλικά", "Description in English")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" name="alt_en" /></Field>
    <div className="row">
      <Field label={L("Νοσοκομείο", "Hospital")}><select name="unit">{units.map((u: any) => <option key={u.key} value={u.key}>{B(u)}</option>)}</select></Field>
      <Field label={L("Ετικέτες", "Tags")} opt={L("με κόμμα", "comma separated")}><input type="text" name="tags" /></Field>
    </div>
    <label className="check"><input type="checkbox" name="brand" /><span>{L("Γραφιστικό υλικό του ΟΚΥπΥ: εγκεκριμένο λογότυπο, πλαίσιο ή πρότυπο", "SHSO brand kit: an approved logo, frame or template")}</span></label>
    <label className="check"><input type="checkbox" checked={people} onChange={e => setPeople(e.target.checked)} />
      <span>{L("Εικονίζονται πρόσωπα που αναγνωρίζονται (ασθενείς, προσωπικό, επισκέπτες)", "Identifiable people appear (patients, staff, visitors)")}</span></label>
    {people && <div className="box info">
      <Field label={L("Υπογεγραμμένο έντυπο συγκατάθεσης", "Signed consent form")}><input type="file" name="consent_form" required /></Field>
      <div className="row">
        <Field label={L("Ισχύει έως", "Valid until")}><input type="date" name="consent_valid_to" required /></Field>
        <Field label={L("Αριθμός εντύπου", "Form reference")} opt={L("όχι ιατρικά στοιχεία", "no health data")}><input type="text" name="person_ref" /></Field>
      </div>
      <Field label={L("Τι καλύπτει", "What it covers")} opt={L("π.χ. όλα τα δίκτυα", "e.g. all networks")}><input className="w" type="text" name="consent_scope" /></Field>
    </div>}
    {(isVideo || cloudIsVideo) && <div className="box info" style={{ marginTop: 10 }}>
      <b>{L("Το βίντεο χρειάζεται υπότιτλους.", "A video needs captions.")}</b>
      <label className="check"><input type="checkbox" name="captions" /><span>{L("Οι υπότιτλοι είναι ενσωματωμένοι στο βίντεο", "Captions are built into the video")}</span></label>
      <Field label={L("ή αρχείο υποτίτλων", "or a captions file")} opt=".srt / .vtt"><input type="file" name="captions_file" accept=".srt,.vtt" /></Field>
    </div>}
    {msg && <div className="box err" role="alert" style={{ marginTop: 10 }}>{msg}</div>}
    <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={onCancel}>{L("Ακύρωση", "Cancel")}</button>
      <button className="btn p" disabled={busy || tooBig}>{busy ? L("Ανεβαίνει…", "Uploading…") : L("Αποθήκευση στη βιβλιοθήκη", "Save to library")}</button></div>
  </form>;
}

function EditForm({ a, onDone, onCancel }: { a: any; onDone: () => void; onCancel: () => void }) {
  const { L, err } = useApp();
  const [f, setF] = useState({ name_el: a.name_el, name_en: a.name_en, alt_el: a.alt_el, alt_en: a.alt_en, tags: a.tags.join(", "), captions: a.captions, brand: a.brand, consent_valid_to: a.consent?.valid_to || "" });
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const save = async (e: FormEvent) => {
    e.preventDefault();
    try { await api.put(`/assets/${a.id}`, { ...f, tags: f.tags.split(",").map((t: string) => t.trim()).filter(Boolean), consent_valid_to: f.consent_valid_to || null }); onDone(); } catch (x) { err(x); }
  };
  return <form onSubmit={save}>
    <Field label={L("Τίτλος", "Title")}><input className="w" type="text" value={f.name_el} onChange={set("name_el")} required /></Field>
    <Field label={L("Τίτλος στα αγγλικά", "Title in English")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" value={f.name_en} onChange={set("name_en")} /></Field>
    <Field label={L("Περιγραφή (ελληνικά)", "Description (Greek)")}><textarea value={f.alt_el} onChange={set("alt_el")} required style={{ minHeight: 70 }} /></Field>
    <Field label={L("Περιγραφή (αγγλικά)", "Description (English)")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" value={f.alt_en} onChange={set("alt_en")} /></Field>
    <Field label={L("Ετικέτες", "Tags")}><input className="w" type="text" value={f.tags} onChange={set("tags")} /></Field>
    <label className="check"><input type="checkbox" checked={f.brand} onChange={set("brand")} /><span>{L("Γραφιστικό υλικό του ΟΚΥπΥ", "SHSO brand kit")}</span></label>
    {a.kind === "video" && <label className="check"><input type="checkbox" checked={f.captions} onChange={set("captions")} /><span>{L("Το βίντεο έχει υπότιτλους", "The video has captions")}</span></label>}
    {a.consent && <Field label={L("Η συγκατάθεση ισχύει έως", "Consent valid until")}><input type="date" value={f.consent_valid_to} onChange={set("consent_valid_to")} /></Field>}
    {a.consent?.form_filename && <p className="small"><a href={`/api/assets/${a.id}/consent-form`}>{L("Έντυπο συγκατάθεσης", "Consent form")}: {a.consent.form_filename}</a></p>}
    <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={onCancel}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
  </form>;
}

export function Library() {
  const { L, B, meta, can, err, toast } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  const [q, setQ] = useState(""); const [kind, setKind] = useState(""); const [brand, setBrand] = useState(false);
  const [modal, setModal] = useState<any>(null);
  const load = () => api.get(`/assets?q=${encodeURIComponent(q)}&kind=${kind}${brand ? "&brand=true" : ""}`).then(setRows).catch(err);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, kind, brand]);
  const del = async (a: any) => {
    if (!confirm(L(`Διαγραφή του «${a.name_el}»; Το αρχείο αφαιρείται οριστικά και οι αναρτήσεις που το περιέχουν επιστρέφουν στον συντάκτη.`, `Delete “${a.name_el}”? The file is removed for good and posts that use it go back to the editor.`))) return;
    try { await api.del(`/assets/${a.id}`); toast(L("Το αρχείο διαγράφηκε.", "File deleted.")); load(); } catch (e) { err(e); }
  };
  return <div className="stack">
    <div className="row">
      <input type="search" placeholder={L("Αναζήτηση σε τίτλο, περιγραφή, ετικέτες", "Search title, description, tags")} aria-label={L("Αναζήτηση", "Search")} value={q} onChange={e => setQ(e.target.value)} style={{ flex: "1 1 220px" }} />
      <select value={kind} onChange={e => setKind(e.target.value)} aria-label={L("Είδος", "Type")}><option value="">{L("Όλα τα είδη", "All types")}</option>{Object.entries(KIND).map(([k, v]) => <option key={k} value={k}>{L(...v)}</option>)}</select>
      <label className="check" style={{ padding: 0, alignItems: "center" }}><input type="checkbox" checked={brand} onChange={e => setBrand(e.target.checked)} /><span>{L("Γραφιστικό υλικό", "Brand kit")}</span></label>
      {can("lib.upload") && <button className="btn p" onClick={() => setModal({ upload: true })}>+ {L("Ανέβασμα αρχείου", "Upload file")}</button>}
    </div>
    {rows && rows.length === 0 && <div className="card"><Empty>{L("Δεν βρέθηκαν αρχεία.", "No files found.")}</Empty></div>}
    <div className="lib">{(rows || []).map(a => <article key={a.id} className="asset">
      <a className="pic" href={`/api/assets/${a.id}/file`} target="_blank" rel="noreferrer" aria-label={L("Προβολή αρχείου ", "View file ") + B(a)}>
        {a.has_thumb ? <img src={`/api/assets/${a.id}/thumb`} alt={B(a, "alt")} loading="lazy" /> : <span>{L(...KIND[a.kind])}</span>}</a>
      <div className="in">
        <b>{B(a)}</b>
        <span className="small muted">{L(...KIND[a.kind])}, {fsz(a.size)}, {B(meta.units.find((u: any) => u.key === a.unit))}</span>
        {a.brand && <span className="pill scheduled" style={{ alignSelf: "flex-start" }}>{L("Γραφιστικό υλικό", "Brand kit")}</span>}
        <ConsentLine a={a} />
        {a.convert_status === "pending" && <span className="small" style={{ color: "var(--warn)", fontWeight: "bold" }}>{L("Γίνεται μετατροπή για τα δίκτυα…", "Being converted for the networks…")}</span>}
        {a.convert_status === "failed" && <span className="neg small">{L("Η μετατροπή απέτυχε. Ανεβάστε το αρχείο ως MP4 ή JPG.", "Conversion failed. Upload the file as MP4 or JPG.")}</span>}
        {a.has_rendition && <span className="small muted">{L("Μετατράπηκε σε ", "Converted to ")}{a.kind === "video" ? "MP4" : "JPG"} · <a href={`/api/assets/${a.id}/file?original=1`} download>{L("αρχικό αρχείο", "original file")}</a></span>}
        {!a.alt_el && <span className="neg small">{L("Λείπει η περιγραφή", "Description missing")}</span>}
        {a.kind === "video" && !a.captions && <span className="neg small">{L("Χωρίς υπότιτλους", "No captions")}</span>}
        {a.tags.length > 0 && <span className="small muted">{a.tags.map((t: string) => "#" + t).join(" ")}</span>}
        <span className="sp" />
        <div className="row">{a.can_edit && <button className="btn sm" onClick={() => setModal({ edit: a })}>{L("Αλλαγή", "Edit")}</button>}
          {can("lib.delete") && <button className="btn sm d" onClick={() => del(a)}>{L("Διαγραφή", "Delete")}</button>}</div>
      </div></article>)}</div>
    {modal?.upload && <Modal title={L("Ανέβασμα αρχείου", "Upload a file")} onClose={() => setModal(null)}>
      <UploadForm onCancel={() => setModal(null)} onDone={() => { setModal(null); toast(L("Το αρχείο αποθηκεύτηκε στη βιβλιοθήκη.", "File saved to the library.")); load(); }} /></Modal>}
    {modal?.edit && <Modal title={B(modal.edit)} onClose={() => setModal(null)}>
      <EditForm a={modal.edit} onCancel={() => setModal(null)} onDone={() => { setModal(null); load(); }} /></Modal>}
  </div>;
}
