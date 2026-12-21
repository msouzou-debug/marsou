import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { fmtDay, fsz, KIND, useApp } from "../ctx";
import { Empty, Field, ICON, Modal, ask } from "../ui";
import { CardMaker } from "./Cards";
import { BrandGuide, Folder, FolderBar, FolderPick, TeamBar, fname } from "./LibraryExtras";

export function ConsentLine({ a }: { a: any }) {
  const { L } = useApp();
  const c = a.consent_state, cls = c.k === "expired" || c.k === "none" ? "neg" : c.k === "soon" ? "" : "muted";
  return <span className={cls + " small"} style={c.k === "soon" ? { color: "var(--warn)", fontWeight: "bold" } : undefined}>{L(c.el, c.en)}</span>;
}

export type Picked = { file: File; tag: string };
const JUNK = /^(\.|~\$)|^(thumbs\.db|desktop\.ini)$/i;
const MAX_DROP = 200;

/** Files from a drop. A dropped folder is walked to the bottom; each file carries the name of the folder it sat in, which becomes a tag. */
export async function droppedFiles(dt: DataTransfer): Promise<Picked[]> {
  // the entries must be taken before the first await: the browser empties the list once the handler returns
  const entries = Array.from(dt.items || []).filter(i => i.kind === "file").map(i => (i as any).webkitGetAsEntry?.() || null);
  const plain = Array.from(dt.files || []);
  if (!entries.some(Boolean)) return plain.filter(f => !JUNK.test(f.name)).map(file => ({ file, tag: "" }));
  const out: Picked[] = [];
  const walk = async (e: any, folder: string): Promise<void> => {
    if (!e || out.length >= MAX_DROP) return;
    if (e.isFile) { const file: File = await new Promise((ok, no) => e.file(ok, no)); if (!JUNK.test(file.name)) out.push({ file, tag: folder }); return; }
    const reader = e.createReader();
    for (;;) {   // a folder is read in batches; an empty batch means the end
      const batch: any[] = await new Promise((ok, no) => reader.readEntries(ok, no));
      if (!batch.length) break;
      for (const child of batch.sort((a, b) => a.name.localeCompare(b.name, "el", { numeric: true }))) await walk(child, e.name.replace(/[,#]/g, " ").trim().slice(0, 60));
    }
  };
  for (const e of entries) await walk(e, "").catch(() => { });
  return out;
}
const sameFile = (a: Picked, b: Picked) => a.file.name === b.file.name && a.file.size === b.file.size && a.tag === b.tag;
const baseName = (n: string) => n.replace(/\.[^.]+$/, "").replace(/[_]+/g, " ").trim().slice(0, 300) || n;

/** Every new file goes to the library first, with a description and, when people appear, consent. */
export function UploadForm({ onDone, onCancel, initial, shelf }: { onDone: (list: any[]) => void; onCancel: () => void; initial?: Picked[]; shelf?: string }) {
  const { L, B, meta, err, toast } = useApp();
  const up = meta.me.perms["lib.upload"];
  const units = meta.units.filter((u: any) => up.full || up.units.includes(u.key));
  const [picked, setPicked] = useState<Picked[]>(initial || []);   // several images for one post can be picked together
  const files = picked.map(p => p.file);
  const addPicked = (add: Picked[]) => { setMsg(""); setPicked(x => [...x, ...add.filter(a => !x.some(y => sameFile(a, y)))]); };
  const [over, setOver] = useState(false);
  const [staff, setStaff] = useState(false);
  const [byName, setByName] = useState((initial || []).length > 1);   // many files from a folder: each keeps its own name as title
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
    if (!people || staff) { fd.delete("consent_form"); fd.delete("consent_valid_to"); fd.delete("person_ref"); fd.delete("consent_scope"); }
    fd.set("staff", String(people && staff));
    const baseTags = String(fd.get("tags") || "");
    const tagsFor = (p: Picked) => [baseTags, p.tag].map(t => t.trim()).filter(Boolean).join(", ");
    if ((fd.get("captions_file") as File)?.size === 0) fd.delete("captions_file");
    fd.set("captions", String(fd.get("captions") === "on"));
    const into = String(fd.get("into") || ""); fd.delete("into");
    fd.set("brand", String(into === "logo")); fd.set("design", String(into === "design")); fd.set("guide", String(into === "guide"));
    setBusy(true);
    // Several files: one upload each, in the order chosen, with the same details and a numbered title.
    const many = from === "device" && files.length > 1, name = String(fd.get("name_el") || ""), done: any[] = [];
    try {
      if (!many) { if (from === "device") { fd.set("file", files[0]); fd.set("tags", tagsFor(picked[0])); if (!name.trim()) fd.set("name_el", baseName(files[0].name)); } done.push(await api.post("/assets", fd)); }
      else for (let i = 0; i < files.length; i++) {
        const one = new FormData(); fd.forEach((v, k) => { if (k !== "file") one.append(k, v); });
        one.set("file", files[i]); one.set("tags", tagsFor(picked[i]));
        one.set("name_el", byName || !name.trim() ? baseName(files[i].name) : `${name} (${i + 1}/${files.length})`);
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
  const drop = (e: any) => { e.preventDefault(); e.stopPropagation(); setOver(false); if (from !== "device") return; droppedFiles(e.dataTransfer).then(addPicked); };
  return <form onSubmit={submit} onDragOver={e => { if (from === "device") { e.preventDefault(); setOver(true); } }} onDragLeave={() => setOver(false)} onDrop={drop}>
    {meta.cloud_files && <div className="seg" role="group" aria-label={L("Από πού είναι το αρχείο", "Where the file comes from")} style={{ marginBottom: 6 }}>
      <button type="button" aria-pressed={from === "device"} onClick={() => { setFrom("device"); setCloud(null); setMsg(""); }}>{L("Από τη συσκευή", "From this device")}</button>
      <button type="button" aria-pressed={from === "cloud"} onClick={() => { setFrom("cloud"); setPicked([]); setMsg(""); }}>OneDrive / SharePoint</button></div>}
    {from === "device" && <Field label={L("Αρχείο", "File")} opt={L("έως 4 GB το καθένα· μπορείτε να επιλέξετε πολλά μαζί", "up to 4 GB each; you can choose several at once")}>{/* each choice is added to the list: on its own the browser would replace the earlier choice */}
      <input type="file" multiple hidden ref={pick} onChange={e => { const add = Array.from(e.target.files || []); e.target.value = ""; addPicked(add.map(file => ({ file, tag: "" }))); }} />
      <div className={"dropzone" + (over ? " over" : "")}><button type="button" className="btn" onClick={() => pick.current?.click()}>{files.length ? L("Προσθήκη κι άλλων αρχείων", "Add more files") : L("Επιλογή αρχείων", "Choose files")}</button>
        <span className="small muted">{L("ή σύρετε εδώ αρχεία ή φακέλους. Το όνομα του φακέλου γίνεται ετικέτα.", "or drag files or folders here. The folder's name becomes a tag.")}</span></div></Field>}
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
    {from === "device" && files.length > 0 && <div className="list" style={{ marginTop: 6, maxHeight: 200, overflow: "auto" }}>{picked.map((p, i) => <div key={p.tag + p.file.name + p.file.size} className="row small" style={{ gap: 8 }}>
      <span style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{i + 1}. {p.file.name}, {fsz(p.file.size)}{p.tag && <span className="muted"> · #{p.tag}</span>}</span>
      <button type="button" className="btn sm" onClick={() => setPicked(x => x.filter(y => y !== p))} aria-label={L("Αφαίρεση του ", "Remove ") + p.file.name}>{L("Αφαίρεση", "Remove")}</button></div>)}
</div>}
    {files.length > 1 && <div className="box info" style={{ marginTop: 6 }}>{L(`${files.length} αρχεία. Η περιγραφή και τα υπόλοιπα στοιχεία ισχύουν για όλα.`, `${files.length} files. The description and the other details apply to all of them.`)}
      <label className="check"><input type="checkbox" checked={byName} onChange={e => setByName(e.target.checked)} /><span>{L("Τίτλος κάθε αρχείου το όνομά του. Χωρίς το σημάδι, όλα παίρνουν τον ίδιο τίτλο με αρίθμηση (1/3, 2/3…).", "Each file's title is its file name. Without the tick they all get the same title, numbered (1/3, 2/3…).")}</span></label></div>}
    {files.length >= MAX_DROP && <div className="box warn" role="alert">{L(`Μπήκαν τα πρώτα ${MAX_DROP} αρχεία. Ανεβάστε τα υπόλοιπα σε δεύτερη δόση.`, `The first ${MAX_DROP} files were taken. Upload the rest in a second batch.`)}</div>}
    {tooBig && <div className="box err" role="alert">{L("Ένα αρχείο ξεπερνά τα 4 GB.", "A file is over the 4 GB limit.")}</div>}
    {!(byName && files.length > 1) && <Field label={L("Τίτλος", "Title")}><input className="w" type="text" name="name_el" required maxLength={300} /></Field>}
    <Field label={L("Περιγραφή για όσους δεν βλέπουν την εικόνα (ελληνικά)", "Description for people who can't see it (Greek)")}><textarea name="alt_el" required style={{ minHeight: 70 }} /></Field>
    <Field label={L("Περιγραφή στα αγγλικά", "Description in English")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" name="alt_en" /></Field>
    <div className="row">
      <Field label={L("Αφορά", "Belongs to")}><select name="unit" aria-describedby="unit-help">{units.map((u: any) => <option key={u.key} value={u.key}>{B(u)}</option>)}</select></Field>
      <Field label={L("Ετικέτες", "Tags")} opt={L("με κόμμα", "comma separated")}><input type="text" name="tags" /></Field>
    </div>
    <p id="unit-help" className="small muted" style={{ margin: "0 0 6px" }}>{L("«ΟΚΥπΥ (γενικά)» για ό,τι αφορά όλο τον Οργανισμό και όχι ένα νοσοκομείο.", "“SHSO (general)” for anything about the whole organisation and not one hospital.")}</p>
    <Field label={L("Φάκελος", "Folder")}><select name="into" defaultValue={["logo", "design", "guide"].includes(shelf || "") ? shelf : ""}>{INTO.map(([k, el, en]) => <option key={k} value={k}>{L(el, en)}</option>)}</select></Field>
    <label className="check"><input type="checkbox" checked={people} onChange={e => setPeople(e.target.checked)} />
      <span>{L("Εικονίζονται πρόσωπα που αναγνωρίζονται (ασθενείς, προσωπικό, επισκέπτες)", "Identifiable people appear (patients, staff, visitors)")}</span></label>
    {people && <label className="check" style={{ marginLeft: 26 }}><input type="checkbox" checked={staff} onChange={e => setStaff(e.target.checked)} />
      <span>{L("Είναι προσωπικό του ΟΚΥπΥ (π.χ. προφίλ γιατρού). Η συγκατάθεσή τους τηρείται στο Μάρκετινγκ και δεν χρειάζεται έντυπο εδώ.", "They are SHSO staff (e.g. a doctor's profile). Their consent is held by Marketing and no form is needed here.")}</span></label>}
    {people && staff && <div className="box info">{L("Το σημάδι καταγράφεται με το όνομά σας. Αν στη φωτογραφία φαίνεται και ασθενής ή επισκέπτης, χρειάζεται το έντυπό του: αφήστε το σημάδι κενό.", "The tick is recorded under your name. If a patient or a visitor is also in the picture, their form is needed: leave the tick off.")}</div>}
    {people && !staff && <div className="box info">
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
  const [f, setF] = useState({ name_el: a.name_el, name_en: a.name_en, alt_el: a.alt_el, alt_en: a.alt_en, tags: a.tags.join(", "), captions: a.captions, brand: a.brand, design: !!a.design, guide: !!a.guide, consent_valid_to: a.consent?.valid_to || "", staff: !!a.staff });
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const save = async (e: FormEvent) => {
    e.preventDefault();
    try { await api.put(`/assets/${a.id}`, { ...f, staff: f.staff === !!a.staff ? undefined : f.staff, tags: f.tags.split(",").map((t: string) => t.trim()).filter(Boolean), consent_valid_to: f.consent_valid_to || null }); onDone(); } catch (x) { err(x); }
  };
  return <form onSubmit={save}>
    <Field label={L("Τίτλος", "Title")}><input className="w" type="text" value={f.name_el} onChange={set("name_el")} required /></Field>
    <Field label={L("Τίτλος στα αγγλικά", "Title in English")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" value={f.name_en} onChange={set("name_en")} /></Field>
    <Field label={L("Περιγραφή (ελληνικά)", "Description (Greek)")}><textarea value={f.alt_el} onChange={set("alt_el")} required style={{ minHeight: 70 }} /></Field>
    <Field label={L("Περιγραφή (αγγλικά)", "Description (English)")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" value={f.alt_en} onChange={set("alt_en")} /></Field>
    <Field label={L("Ετικέτες", "Tags")}><input className="w" type="text" value={f.tags} onChange={set("tags")} /></Field>
    <Field label={L("Φάκελος", "Folder")}><select value={f.guide ? "guide" : f.brand ? "logo" : f.design ? "design" : ""} onChange={e => setF({ ...f, brand: e.target.value === "logo", design: e.target.value === "design", guide: e.target.value === "guide" })}>{INTO.map(([k, el, en]) => <option key={k} value={k}>{L(el, en)}</option>)}</select></Field>
    {a.kind === "video" && <label className="check"><input type="checkbox" checked={f.captions} onChange={set("captions")} /><span>{L("Το βίντεο έχει υπότιτλους", "The video has captions")}</span></label>}
    {["image", "video"].includes(a.kind) && <label className="check"><input type="checkbox" checked={f.staff} onChange={set("staff")} disabled={!!a.staff && !a.consent} />
      <span>{L("Εικονίζεται προσωπικό του ΟΚΥπΥ. Η συγκατάθεση τηρείται στο Μάρκετινγκ, χωρίς έντυπο εδώ.", "SHSO staff appear. Consent is held by Marketing, with no form here.")}{a.staff && a.staff_by && <span className="muted"> ({a.staff_by})</span>}
        {!!a.staff && !a.consent && <span className="muted"> {L("Για να αφαιρεθεί το σημάδι, ανεβάστε ξανά το αρχείο με έντυπο.", "To take the tick off, upload the file again with a form.")}</span>}</span></label>}
    {a.consent && <Field label={L("Η συγκατάθεση ισχύει έως", "Consent valid until")}><input type="date" value={f.consent_valid_to} onChange={set("consent_valid_to")} /></Field>}
    {a.consent?.form_filename && <p className="small"><a href={`/api/assets/${a.id}/consent-form`}>{L("Έντυπο συγκατάθεσης", "Consent form")}: {a.consent.form_filename}</a></p>}
    <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={onCancel}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
  </form>;
}

/** Where a file goes when it is not filed by its type. */
const INTO: [string, string, string][] = [["", "Κατά είδος αρχείου (Φωτογραφίες, Βίντεο, Έγγραφα)", "By file type (Photos, Videos, Documents)"], ["design", "Υλικό γραφίστα: έτοιμες εικόνες και γραφιστικά από τον γραφίστα", "Graphic designer content: finished images and artwork from the designer"],
  ["logo", "Λογότυπα: εγκεκριμένο λογότυπο του ΟΚΥπΥ ή συνεργάτη", "Logos: an approved logo of SHSO or a partner"], ["guide", "Οδηγός ταυτότητας ΟΚΥπΥ: έγγραφο με τους κανόνες της ταυτότητας", "SHSO brand guidelines: a document with the brand rules"]];

/** The shared folders everyone sees. A file sits in one of them: by what it is for (logos, guidelines, cards), else by its type. */
const SHELF: [string, string, string, string?, string?][] = [
  ["", "Όλα", "All"],
  ["photo", "Φωτογραφίες", "Photos"],
  ["video", "Βίντεο", "Videos"],
  ["doc", "Έγγραφα", "Documents"],
  ["card", "Κάρτες", "Cards", "Οι κάρτες που φτιάχτηκαν με τη «Δημιουργία κάρτας».", "The cards made with “Make a card”."],
  ["design", "Υλικό γραφίστα", "Graphic designer content", "Έτοιμες εικόνες και γραφιστικά που έφτιαξε ο γραφίστας. Ό,τι ανεβάσετε με ανοιχτό αυτόν τον φάκελο μπαίνει εδώ.", "Finished images and artwork made by the graphic designer. Anything you upload while this folder is open goes here."],
  ["logo", "Λογότυπα", "Logos", "Εγκεκριμένα λογότυπα του ΟΚΥπΥ και των συνεργατών. Από εδώ παίρνει λογότυπα η «Δημιουργία κάρτας». Ό,τι ανεβάσετε με ανοιχτό αυτόν τον φάκελο μπαίνει εδώ.", "Approved logos of SHSO and its partners. “Make a card” takes its logos from here. Anything you upload while this folder is open goes here."],
  ["guide", "Οδηγός ταυτότητας ΟΚΥπΥ", "SHSO brand guidelines", "Τα έγγραφα του οδηγού ταυτότητας (brand guidelines). Οι κανόνες που ακολουθεί ο βοηθός γράφονται στο κουμπί «Κανόνες για τον βοηθό». Ό,τι ανεβάσετε τώρα μπαίνει σε αυτόν τον φάκελο.", "The brand guideline documents. The rules the assistant follows are typed under “Rules for the assistant”. Whatever you upload now goes into this folder."],
];

export function Library({ arg }: { arg?: string }) {
  const { L, B, lang, meta, can, err, toast } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  const [q, setQ] = useState(""); const [shelf, setShelf] = useState(""); const [counts, setCounts] = useState<any>({});
  const [folders, setFolders] = useState<Folder[]>([]); const [folder, setFolder] = useState(() => /^f\d+$/.test(arg || "") ? Number(arg!.slice(1)) : 0); /* #/library/f12 opens folder 12, e.g. from an event */ const [loose, setLoose] = useState(false);
  const mine = folders.filter(f => !f.shared), team = folders.filter(f => f.shared), tops = team.filter(f => !f.parent_id && !f.shelf);
  const groupIds = team.filter(f => f.shelf === "logo").map(f => f.id);
  const topOf = (id: number) => { let f = team.find(x => x.id === id); while (f?.parent_id) f = team.find(x => x.id === f!.parent_id); return f?.id || 0; };
  const addTop = async () => {
    const name = prompt(L("Όνομα νέου φακέλου της ομάδας, στα ελληνικά. Θα τον βλέπουν όλοι.", "Name of the new team folder, in Greek. Everyone will see it."));
    if (!name?.trim()) return;
    const name_en = prompt(L("Το ίδιο όνομα στα αγγλικά. Αφήστε το κενό για να φαίνεται το ελληνικό.", "The same name in English. Leave it empty to show the Greek name.")) ?? "";
    try { const f = await api.post("/folders", { name, name_en, shared: true }); loadFolders(); setShelf(""); setFolder(f.id); } catch (e) { err(e); }
  };
  const loadFolders = () => api.get("/folders").then(setFolders).catch(err);
  const [ev, setEv] = useState<{ top: number | null; events: any[] }>({ top: null, events: [] });   // the folders inside the team folder Events, by date
  useEffect(() => { loadFolders(); api.get("/events/folders").then(setEv).catch(() => { }); }, []);
  const inEvents = !!ev.top && folder === ev.top;
  const [modal, setModal] = useState<any>(null);
  const [over, setOver] = useState(false);
  const up = can("lib.upload");
  const hasFiles = (e: any) => Array.from(e.dataTransfer?.types || []).includes("Files");
  const drop = (e: any) => { if (!up || modal || !hasFiles(e)) return; e.preventDefault(); setOver(false);
    droppedFiles(e.dataTransfer).then(list => list.length ? setModal({ upload: true, initial: list }) : toast(L("Δεν βρέθηκαν αρχεία σε ό,τι σύρατε.", "No files were found in what you dropped."))); };
  const load = () => { api.get("/assets/shelves").then(setCounts).catch(() => { }); return api.get(`/assets?q=${encodeURIComponent(q)}&shelf=${shelf}${folder ? "&folder=" + folder : ""}`).then(setRows).catch(err); };
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, shelf, folder]);
  // what is uploaded while a folder is open goes into that folder as well
  const file = async (list: any[]) => { if (folder) { for (const a of list) await api.put(`/folders/${folder}/assets/${a.id}`).catch(err); loadFolders(); } };
  const del = async (a: any) => {
    if (!await ask(L(`Διαγραφή του «${a.name_el}»; Το αρχείο αφαιρείται οριστικά και οι αναρτήσεις που το περιέχουν επιστρέφουν στον συντάκτη.`, `Delete “${B(a)}”? The file is removed for good and posts that use it go back to the editor.`))) return;
    try { await api.del(`/assets/${a.id}`); toast(L("Το αρχείο διαγράφηκε.", "File deleted.")); load(); } catch (e) { err(e); }
  };
  return <div className={"stack" + (over ? " dropping" : "")} onDragOver={e => { if (up && !modal && hasFiles(e)) { e.preventDefault(); setOver(true); } }} onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false); }} onDrop={drop}>
    {up && <div className={"dropzone small" + (over ? " over" : "")} aria-hidden="true">{over ? L("Αφήστε τα αρχεία εδώ", "Drop the files here") : L("Σύρετε εδώ αρχεία ή φακέλους για να τα ανεβάσετε. Το όνομα του φακέλου γίνεται ετικέτα.", "Drag files or folders here to upload them. The folder's name becomes a tag.")}</div>}
    <div className="row">
      <input type="search" placeholder={L("Αναζήτηση σε τίτλο, περιγραφή, ετικέτες", "Search title, description, tags")} aria-label={L("Αναζήτηση", "Search")} value={q} onChange={e => setQ(e.target.value)} style={{ flex: "1 1 220px" }} />
      <button className="btn" onClick={() => setModal({ guide: true })}>{L("Κανόνες για τον βοηθό", "Rules for the assistant")}</button>
      {can("lib.upload") && <button className="btn" onClick={() => setModal({ card: true })}>{L("Δημιουργία κάρτας", "Make a card")}</button>}
      {can("lib.upload") && <button className="btn p" onClick={() => setModal({ upload: true })}>+ {L("Ανέβασμα αρχείου", "Upload file")}</button>}
    </div>
    <div className="shelves" role="group" aria-label={L("Φάκελοι της βιβλιοθήκης", "Library folders")}>
      {SHELF.map(([k, el, en]) => <button key={k} type="button" aria-pressed={shelf === k && !topOf(folder)} onClick={() => { setShelf(k); setLoose(false); if (team.some(f => f.id === folder)) setFolder(0); }}>{k ? ICON.folder : ICON.stack}{L(el, en)} <span className="n">{counts[k || "all"] ?? ""}</span></button>)}
      {tops.map(f => <button key={f.id} type="button" aria-pressed={topOf(folder) === f.id} onClick={() => { setShelf(""); setLoose(false); setFolder(f.id); }}>{ICON.folder}{fname(f, lang)} <span className="n">{f.count}</span></button>)}
      {can("admin.settings") && <button type="button" className="addshelf" aria-pressed={false} onClick={addTop} title={L("Νέος φάκελος της ομάδας", "New team folder")}>+ {L("Φάκελος", "Folder")}</button>}
    </div>
    {SHELF.find(x => x[0] === shelf)?.[3] && <p className="small muted" style={{ margin: 0 }}>{L(SHELF.find(x => x[0] === shelf)![3]!, SHELF.find(x => x[0] === shelf)![4]!)}</p>}
    <TeamBar team={team} cur={folder} setCur={setFolder} logo={shelf === "logo"} loose={loose} setLoose={setLoose} reload={loadFolders} listed={!!ev.top && folder === ev.top} />
    {!!ev.top && folder === ev.top && <div className="card evfolders">
      <b>{L("Εκδηλώσεις κατά ημερομηνία", "Events by date")}</b>
      {ev.events.length === 0 && <Empty>{L("Καμία εκδήλωση με υλικό ακόμη.", "No event with material yet.")}</Empty>}
      {ev.events.map(x => <button key={x.folder_id} type="button" onClick={() => setFolder(x.folder_id)}>
        {x.thumb ? <img className="thumb" src={`/api/assets/${x.thumb}/thumb`} alt="" loading="lazy" /> : <span className="thumb" aria-hidden="true">{ICON.folder}</span>}
        <span className="d">{x.day ? fmtDay(x.day) : ""}</span><span className="t">{x.title}</span>
        <span className="small muted">{x.files === 1 ? L("1 αρχείο", "1 file") : L(`${x.files} αρχεία`, `${x.files} files`)}</span></button>)}
      <span className="small muted">{L("Πατήστε μια εκδήλωση για να δείτε την πρόσκληση και το υπόλοιπο υλικό της.", "Click an event to see its invitation and the rest of its material.")}</span>
    </div>}
    <FolderBar folders={mine} cur={folder} setCur={id => { setLoose(false); setFolder(id); }} reload={loadFolders} />
    {rows && rows.length === 0 && !inEvents && <div className="card"><Empty>{folder ? L("Ο φάκελος είναι άδειος. Πατήστε «Φάκελοι» σε ένα αρχείο της βιβλιοθήκης για να το βάλετε εδώ, ή ανεβάστε αρχεία τώρα.", "The folder is empty. Click “Folders” on a library file to put it here, or upload files now.") : L("Δεν βρέθηκαν αρχεία.", "No files found.")}</Empty></div>}
    <div className="lib">{(rows || []).filter(a => !inEvents || (a.folders || []).includes(ev.top)) /* the Events folder lists its events above: their files show once you open one */.filter(a => !(loose && shelf === "logo") || !(a.folders || []).some((i: number) => groupIds.includes(i))).map(a => <article key={a.id} className="asset">
      <a className="pic" href={`/api/assets/${a.id}/file`} target="_blank" rel="noreferrer" aria-label={L("Προβολή αρχείου ", "View file ") + B(a)}>
        {a.has_thumb ? <img src={`/api/assets/${a.id}/thumb`} alt={B(a, "alt")} loading="lazy" /> : <span>{L(...KIND[a.kind])}</span>}</a>
      <div className="in">
        <b>{B(a)}</b>
        <span className="small muted">{L(...KIND[a.kind])}, {fsz(a.size)}, {B(meta.units.find((u: any) => u.key === a.unit))}</span>
        {a.source === "card" && <span className="pill draft" style={{ alignSelf: "flex-start" }}>{L("Κάρτα του eSocial", "eSocial card")}</span>}
        {a.brand && <span className="pill scheduled" style={{ alignSelf: "flex-start" }}>{L("Λογότυπα", "Logos")}</span>}
        {a.design && !a.brand && <span className="pill scheduled" style={{ alignSelf: "flex-start" }}>{L("Υλικό γραφίστα", "Graphic designer content")}</span>}
        {a.guide && <span className="pill scheduled" style={{ alignSelf: "flex-start" }}>{L("Οδηγός ταυτότητας", "Brand guidelines")}</span>}
        <ConsentLine a={a} />
        {a.convert_status === "pending" && <span className="small" style={{ color: "var(--warn)", fontWeight: "bold" }}>{L("Γίνεται μετατροπή για τα δίκτυα…", "Being converted for the networks…")}</span>}
        {a.convert_status === "failed" && <span className="neg small">{L("Η μετατροπή απέτυχε. Ανεβάστε το αρχείο ως MP4 ή JPG.", "Conversion failed. Upload the file as MP4 or JPG.")}</span>}
        {a.has_rendition && <span className="small muted">{L("Μετατράπηκε σε ", "Converted to ")}{a.kind === "video" ? "MP4" : "JPG"} · <a href={`/api/assets/${a.id}/file?original=1`} download>{L("αρχικό αρχείο", "original file")}</a></span>}
        {!a.alt_el && <span className="neg small">{L("Λείπει η περιγραφή", "Description missing")}</span>}
        {a.kind === "video" && !a.captions && <span className="neg small">{L("Χωρίς υπότιτλους", "No captions")}</span>}
        {a.tags.length > 0 && <span className="small muted">{a.tags.map((t: string) => "#" + t).join(" ")}</span>}
        <span className="sp" />
        <div className="row"><button className="btn sm" onClick={() => setModal({ pick: a })}>{L("Φάκελοι", "Folders")}{a.folders?.length ? ` (${a.folders.length})` : ""}</button>
          {a.can_edit && <button className="btn sm" onClick={() => setModal({ edit: a })}>{L("Αλλαγή", "Edit")}</button>}
          {can("lib.delete") && <button className="btn sm d" onClick={() => del(a)}>{L("Διαγραφή", "Delete")}</button>}</div>
      </div></article>)}</div>
    {modal?.upload && <Modal title={L("Ανέβασμα αρχείου", "Upload a file")} onClose={() => setModal(null)}>
      <UploadForm initial={modal.initial} shelf={shelf} onCancel={() => setModal(null)} onDone={async (list) => { setModal(null); await file(list); toast(list.length > 1 ? L(`${list.length} αρχεία αποθηκεύτηκαν στη βιβλιοθήκη.`, `${list.length} files saved to the library.`) : L("Το αρχείο αποθηκεύτηκε στη βιβλιοθήκη.", "File saved to the library.")); load(); }} /></Modal>}
    {modal?.guide && <BrandGuide onClose={() => setModal(null)} />}
    {modal?.pick && <FolderPick asset={modal.pick} folders={folders} onClose={() => { setModal(null); load(); }} onChange={loadFolders} />}
    {modal?.card && <CardMaker onClose={() => setModal(null)} onDone={async (a: any) => { setModal(null); if (a) await file([a]); toast(L("Η κάρτα αποθηκεύτηκε στη βιβλιοθήκη.", "The card is saved to the library.")); load(); }} />}
    {modal?.edit && <Modal title={B(modal.edit)} onClose={() => setModal(null)}>
      <EditForm a={modal.edit} onCancel={() => setModal(null)} onDone={() => { setModal(null); load(); }} /></Modal>}
  </div>;
}
