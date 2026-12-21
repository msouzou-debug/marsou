import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { fmtDT, useApp } from "../ctx";
import { Empty, Field, Modal, ask } from "../ui";
import { Schedules } from "./Schedules";
import { Settings } from "./Settings";

function Users() {
  const { L, B, meta, err, toast } = useApp();
  const [rows, setRows] = useState<any[]>([]);
  const [edit, setEdit] = useState<any>(null);
  const load = () => api.get("/admin/users").then(setRows).catch(err);
  useEffect(() => { load(); }, []);
  const entra = meta.auth_mode === "entra";
  const [nu, setNu] = useState<any>(null);
  const ad = !!meta.ad_enabled;
  const min: number = meta.pw_min || 8;
  const [pw, setPw] = useState("");
  const resetPw = async () => { try { const u = await api.put(`/admin/users/${edit.id}/password`, { password: pw }); setPw(""); setEdit({ ...edit, local: u.local, must_change: u.must_change }); load();
    toast(L("Ο προσωρινός κωδικός ορίστηκε. Δώστε τον στον χρήστη· θα τον αλλάξει στην πρώτη σύνδεση.", "Temporary password set. Give it to the user; they will change it at first sign-in.")); } catch (x) { err(x); } };
  const addUser = async (e: FormEvent) => { e.preventDefault(); try { const u = await api.post("/admin/users", { ...nu, password: nu.password || undefined }); setNu(null); await load(); setEdit(JSON.parse(JSON.stringify(u))); } catch (x) { err(x); } };
  const roleName = (r: any) => L(meta.rnames[r.role].el, meta.rnames[r.role].en) + (r.unit ? ` (${B(meta.units.find((u: any) => u.key === r.unit))})` : "");
  const save = async () => {
    try { await api.put(`/admin/users/${edit.id}`, entra ? { active: edit.active } : { active: edit.active, roles: edit.roles.map((r: any) => ({ role: r.role, unit: r.unit })) }); setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); load(); } catch (e) { err(e); }
  };
  const toggle = (role: string, on: boolean) => setEdit({ ...edit, roles: on ? [...edit.roles, { role, unit: role === "contrib" ? meta.units.find((u: any) => u.key !== "central")?.key : null }] : edit.roles.filter((r: any) => r.role !== role) });
  return <>
    {!entra && <div className="row" style={{ marginBottom: 12 }}><p className="muted small" style={{ margin: 0, flex: "1 1 260px" }}>{ad ? L("Προσθέτετε ένα άτομο με το όνομα χρήστη που έχει στα Windows. Συνδέεται με τον κωδικό των Windows· το eSocial δεν τον αποθηκεύει.", "Add a person by their Windows user name. They sign in with their Windows password; eSocial does not store it.")
        : L("Προσθέτετε ένα άτομο με όνομα χρήστη και προσωρινό κωδικό. Στην πρώτη σύνδεση ορίζει τον δικό του κωδικό.", "Add a person with a user name and a temporary password. At first sign-in they set their own password.")}</p>
      <button className="btn p" onClick={() => setNu({ username: "", name: "", email: "", password: "" })}>+ {L("Νέος χρήστης", "New user")}</button></div>}
    {nu && <Modal title={L("Νέος χρήστης", "New user")} onClose={() => setNu(null)}><form onSubmit={addUser}>
      <Field label={ad ? L("Όνομα χρήστη στα Windows", "Windows user name") : L("Όνομα χρήστη", "User name")}><input className="w" type="text" value={nu.username} onChange={e => setNu({ ...nu, username: e.target.value })} required pattern="[A-Za-z0-9._\-]{2,100}" autoCapitalize="off" spellCheck={false} /></Field>
      <Field label={L("Ονοματεπώνυμο", "Full name")}><input className="w" type="text" value={nu.name} onChange={e => setNu({ ...nu, name: e.target.value })} required minLength={2} /></Field>
      <Field label="Email"><input className="w" type="email" value={nu.email} onChange={e => setNu({ ...nu, email: e.target.value })} required /></Field>
      <Field label={ad ? L("Προσωρινός κωδικός (αφήστε τον κενό για σύνδεση με τον κωδικό των Windows)", "Temporary password (leave empty to sign in with the Windows password)") : L(`Προσωρινός κωδικός (τουλάχιστον ${min} χαρακτήρες)`, `Temporary password (at least ${min} characters)`)}>
        <input className="w" type="text" value={nu.password} onChange={e => setNu({ ...nu, password: e.target.value })} required={!ad} minLength={min} autoComplete="off" autoCapitalize="off" spellCheck={false} /></Field>
      <p className="small muted">{L("Στο επόμενο βήμα ορίζετε τους ρόλους του.", "In the next step you set their roles.")}</p>
      <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={() => setNu(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Προσθήκη", "Add")}</button></div>
    </form></Modal>}
    {rows.some(u => u.inactive) && <div className="box warn" style={{ marginBottom: 12 }}>{L(`${rows.filter(u => u.inactive).length} χρήστες δεν έχουν συνδεθεί για 60 ημέρες ή περισσότερο. Ελέγξτε αν χρειάζονται ακόμη πρόσβαση.`, `${rows.filter(u => u.inactive).length} users have not signed in for 60 days or more. Check whether they still need access.`)}</div>}
    {entra && <div className="box info" style={{ marginBottom: 12 }}>{L("Οι ρόλοι έρχονται από τις ομάδες του Entra ID σε κάθε σύνδεση. Για αλλαγή ρόλου, αλλάξτε την ομάδα του χρήστη εκεί.", "Roles come from Entra ID groups at every sign-in. To change a role, change the user's group there.")}</div>}
    <table className="t resp"><thead><tr><th>{L("Όνομα", "Name")}</th><th>Email</th><th>{L("Ρόλοι", "Roles")}</th><th>{L("Τελευταία σύνδεση", "Last sign-in")}</th><th>{L("Κατάσταση", "Status")}</th><th /></tr></thead>
      <tbody>{rows.map(u => <tr key={u.id}><td data-l={L("Όνομα", "Name")}>{u.name}{u.username && <div className="small muted">{u.username}{u.local && ad && L(" · τοπικός λογαριασμός", " · local account")}{u.must_change && L(" · προσωρινός κωδικός", " · temporary password")}</div>}</td><td data-l="Email">{u.email}</td><td data-l={L("Ρόλοι", "Roles")}>{u.roles.map(roleName).join(", ") || "—"}</td>
        <td data-l={L("Τελευταία σύνδεση", "Last sign-in")}>{fmtDT(u.last_login) || "—"}</td>
        <td data-l={L("Κατάσταση", "Status")}><span className={"pill " + (u.active ? "approved" : "draft")}>{u.active ? L("Ενεργός", "Active") : L("Απενεργοποιημένος", "Disabled")}</span>
          {u.inactive && <> <span className="pill review">{u.idle_days == null ? L("Δεν έχει συνδεθεί ποτέ", "Never signed in") : L(`Χωρίς σύνδεση ${u.idle_days} ημέρες`, `No sign-in for ${u.idle_days} days`)}</span></>}</td>
        <td><button className="btn sm" onClick={() => setEdit(JSON.parse(JSON.stringify(u)))}>{L("Αλλαγή", "Edit")}</button></td></tr>)}</tbody></table>
    {edit && <Modal title={edit.name} onClose={() => setEdit(null)}>
      <label className="check"><input type="checkbox" checked={edit.active} onChange={e => setEdit({ ...edit, active: e.target.checked })} /><span>{L("Ενεργός χρήστης", "Active user")}</span></label>
      {!entra && <><div className="f" style={{ fontWeight: "bold", margin: "10px 0 4px" }}>{L("Ρόλοι (προστίθενται ο ένας στον άλλο)", "Roles (they add up)")}</div>
        {meta.rkeys.map((k: string) => { const r = edit.roles.find((x: any) => x.role === k); return <div key={k} className="row">
          <label className="check" style={{ flex: 1 }}><input type="checkbox" checked={!!r} onChange={e => toggle(k, e.target.checked)} /><span>{L(meta.rnames[k].el, meta.rnames[k].en)}</span></label>
          {k === "contrib" && r && <select value={r.unit || ""} aria-label={L("Νοσοκομείο", "Hospital")} onChange={e => setEdit({ ...edit, roles: edit.roles.map((x: any) => x.role === "contrib" ? { ...x, unit: e.target.value } : x) })}>
            {meta.units.map((u: any) => <option key={u.key} value={u.key}>{B(u)}</option>)}</select>}</div>; })}</>}
      {!entra && edit.username && edit.id !== meta.me.id && <><div className="f" style={{ fontWeight: "bold", margin: "14px 0 4px" }}>{L("Νέος προσωρινός κωδικός", "New temporary password")}</div>
        <p className="small muted" style={{ margin: "0 0 6px" }}>{L("Για ξεχασμένο κωδικό ή κλειδωμένο λογαριασμό. Ο χρήστης τον αλλάζει στην επόμενη σύνδεση.", "For a forgotten password or a locked account. The user changes it at the next sign-in.")}</p>
        <div className="row"><input type="text" value={pw} onChange={e => setPw(e.target.value)} minLength={min} autoComplete="off" autoCapitalize="off" spellCheck={false} aria-label={L("Νέος προσωρινός κωδικός", "New temporary password")} style={{ flex: 1, minWidth: 0 }} placeholder={L(`Τουλάχιστον ${min} χαρακτήρες`, `At least ${min} characters`)} />
          <button className="btn" disabled={pw.length < min} onClick={resetPw}>{L("Ορισμός", "Set")}</button></div></>}
      <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button className="btn" onClick={() => setEdit(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p" onClick={save}>{L("Αποθήκευση", "Save")}</button></div>
    </Modal>}
  </>;
}

function Rights() {
  const { L, meta } = useApp();
  const cell = (v: string) => v === "y" ? <span className="pm y">✓<span className="sr"> {L("Ναι", "Yes")}</span></span> : v === "u" ? <span className="pm">{L("Δικό του νοσοκομείο", "Own hospital")}</span> : v === "o" ? <span className="pm">{L("Μόνο δικά του", "Own items")}</span> : <span className="pm muted" aria-label={L("Όχι", "No")}>—</span>;
  return <div style={{ overflowX: "auto" }}><table className="t"><thead><tr><th>{L("Δικαίωμα", "Right")}</th>{meta.rkeys.map((k: string) => <th key={k}>{L(meta.rnames[k].el, meta.rnames[k].en)}</th>)}</tr></thead>
    <tbody>{meta.perms.map((p: any, i: number) => p[0] === "g" ? <tr key={i}><td colSpan={7} style={{ background: "var(--blue-soft)", fontWeight: "bold" }}>{L(p[1].el, p[1].en)}</td></tr>
      : <tr key={i}><td>{L(p[1].el, p[1].en)}</td>{p[2].split(" ").map((v: string, j: number) => <td key={j}>{cell(v)}</td>)}</tr>)}</tbody></table>
    <p className="small muted">{L("Πίνακας δικαιωμάτων όπως εγκρίθηκε στις 26/11/2026. Κανείς δεν εγκρίνει δική του ανάρτηση.", "Rights matrix as approved on 26/11/2026. Nobody approves their own post.")}</p></div>;
}

function Audit() {
  const { L, err } = useApp();
  const [rows, setRows] = useState<any[]>([]); const [q, setQ] = useState("");
  useEffect(() => { const t = setTimeout(() => api.get(`/admin/audit?q=${encodeURIComponent(q)}`).then(setRows).catch(err), 250); return () => clearTimeout(t); }, [q]);
  return <><div className="row" style={{ marginBottom: 12 }}>
    <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση σε χρήστη ή ενέργεια", "Search user or action")} aria-label={L("Αναζήτηση", "Search")} style={{ flex: "1 1 200px" }} />
    <a className="btn" href="/api/admin/audit.csv" download>{L("Κατεβάστε το αρχείο (CSV)", "Download the file (CSV)")}</a></div>
    <table className="t resp"><thead><tr><th>{L("Πότε", "When")}</th><th>{L("Ποιος", "Who")}</th><th>{L("Ενέργεια", "Action")}</th><th>{L("Αντικείμενο", "Item")}</th><th>{L("Λεπτομέρειες", "Details")}</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}><td data-l={L("Πότε", "When")} style={{ whiteSpace: "nowrap" }}>{fmtDT(r.at)}</td><td data-l={L("Ποιος", "Who")}>{r.actor}</td><td data-l={L("Ενέργεια", "Action")}>{r.action}</td>
        <td data-l={L("Αντικείμενο", "Item")}>{r.entity}{r.entity_id ? " #" + r.entity_id : ""}</td>
        <td data-l={L("Λεπτομέρειες", "Details")} className="small muted" style={{ wordBreak: "break-word", maxWidth: 380 }}>{r.after ? JSON.stringify(r.after).slice(0, 160) : ""}</td></tr>)}</tbody></table>
    {rows.length === 0 && <Empty>{L("Καμία εγγραφή.", "No entries.")}</Empty>}
    <p className="small muted">{L("Το ημερολόγιο ελέγχου δεν αλλάζει και δεν διαγράφεται. Φαίνονται οι 200 πιο πρόσφατες εγγραφές· το CSV τις έχει όλες.", "The activity log can't be changed or deleted. The latest 200 entries are shown; the CSV has them all.")}</p></>;
}

function HealthDays() {
  const { L, B, meta, err, reloadMeta } = useApp();
  const [f, setF] = useState({ date: "", name_el: "", name_en: "" });
  const add = async (e: FormEvent) => { e.preventDefault(); const [, m, d] = f.date.split("-").map(Number); try { await api.post("/admin/health-days", { month: m, day: d, name_el: f.name_el, name_en: f.name_en }); setF({ date: "", name_el: "", name_en: "" }); reloadMeta(); } catch (x) { err(x); } };
  return <><table className="t resp"><thead><tr><th>{L("Ημέρα", "Day")}</th><th>{L("Όνομα", "Name")}</th><th /></tr></thead>
    <tbody>{meta.health_days.map((h: any) => <tr key={h.id}><td data-l={L("Ημέρα", "Day")}>{String(h.day).padStart(2, "0")}/{String(h.month).padStart(2, "0")}</td><td data-l={L("Όνομα", "Name")}>{B(h)}</td>
      <td><button className="btn sm" onClick={() => api.del(`/admin/health-days/${h.id}`).then(reloadMeta).catch(err)}>{L("Αφαίρεση", "Remove")}</button></td></tr>)}</tbody></table>
    <form className="row" style={{ marginTop: 12, alignItems: "flex-end" }} onSubmit={add}>
      <Field label={L("Ημερομηνία (επαναλαμβάνεται κάθε χρόνο)", "Date (repeats every year)")}><input type="date" value={f.date} onChange={e => setF({ ...f, date: e.target.value })} required /></Field>
      <Field label={L("Όνομα", "Name")}><input type="text" value={f.name_el} onChange={e => setF({ ...f, name_el: e.target.value })} required /></Field>
      <Field label={L("Όνομα στα αγγλικά", "Name in English")}><input type="text" value={f.name_en} onChange={e => setF({ ...f, name_en: e.target.value })} required /></Field>
      <button className="btn p">{L("Προσθήκη", "Add")}</button></form></>;
}

function Accounts() {
  const { L, B, meta, err, toast, reloadMeta, can } = useApp();
  const [edit, setEdit] = useState<any>(null);
  const [unit, setUnit] = useState({ key: "", name_el: "", name_en: "" });
  const blank = { id: null, network: "fb", name_el: "", name_en: "", unit: "central", url: "", active: true, status: "manual" };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body = { network: edit.network, name_el: edit.name_el, name_en: edit.name_en === edit.name_el ? "" : edit.name_en || "", unit: edit.unit, url: edit.url || "", active: edit.active, status: edit.status === "unconfirmed" ? "unconfirmed" : "manual" };
    try { edit.id ? await api.put(`/admin/accounts/${edit.id}`, body) : await api.post("/admin/accounts", body); setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); reloadMeta(); } catch (x) { err(x); }
  };
  const addUnit = async (e: FormEvent) => { e.preventDefault(); try { await api.post("/admin/units", unit); setUnit({ key: "", name_el: "", name_en: "" }); reloadMeta(); } catch (x) { err(x); } };
  return <>
    <div className="row" style={{ marginBottom: 12 }}><span className="sp" /><button className="btn p" onClick={() => setEdit(blank)}>+ {L("Νέος λογαριασμός", "New account")}</button></div>
    <table className="t resp"><thead><tr><th>{L("Δίκτυο", "Network")}</th><th>{L("Όνομα", "Name")}</th><th>{L("Νοσοκομείο", "Hospital")}</th><th>{L("Διεύθυνση", "Address")}</th><th>{L("Κατάσταση", "Status")}</th><th /></tr></thead>
      <tbody>{meta.accounts.map((a: any) => <tr key={a.id}><td data-l={L("Δίκτυο", "Network")}>{meta.nets[a.network].n}</td><td data-l={L("Όνομα", "Name")}>{B(a)}</td>
        <td data-l={L("Νοσοκομείο", "Hospital")}>{B(meta.units.find((u: any) => u.key === a.unit))}</td>
        <td data-l={L("Διεύθυνση", "Address")} style={{ wordBreak: "break-all" }}>{a.url ? <a href={a.url} target="_blank" rel="noreferrer noopener">{a.url.replace(/^https:\/\/(www\.)?/, "")}</a> : "—"}</td>
        <td data-l={L("Κατάσταση", "Status")}>{!a.active ? <span className="pill draft">{L("Ανενεργός", "Switched off")}</span> : a.status === "unconfirmed" ? <span className="pill review">{L("Χρειάζεται επιβεβαίωση", "Needs confirming")}</span> : <span className="pill approved">{L("Ενεργός", "Active")}</span>}</td>
        <td><button className="btn sm" onClick={() => setEdit({ ...a })}>{L("Αλλαγή", "Edit")}</button></td></tr>)}</tbody></table>
    <p className="small muted">{L("«Χρειάζεται επιβεβαίωση»: ο λογαριασμός προέρχεται από τον αρχικό κατάλογο και δεν έχει επιβεβαιωθεί ότι υπάρχει. Ένας λογαριασμός δεν διαγράφεται, γιατί τον χρησιμοποιούν αναρτήσεις και στατιστικά· απενεργοποιείται.",
      "“Needs confirming”: the account comes from the starting list and has not been confirmed to exist. An account is never deleted, because posts and statistics use it; it is switched off.")}</p>
    {can("admin.users") && <><h3 style={{ marginTop: 18 }}>{L("Νοσοκομεία και μονάδες", "Hospitals and units")}</h3>
      <p className="small">{meta.units.map((u: any) => `${B(u)} (${u.key})`).join(" · ")}</p>
      <form className="row" style={{ alignItems: "flex-end" }} onSubmit={addUnit}>
        <Field label={L("Κωδικός", "Code")} opt={L("λατινικά πεζά", "lower-case Latin")}><input type="text" value={unit.key} onChange={e => setUnit({ ...unit, key: e.target.value })} required pattern="[a-z0-9]{2,20}" style={{ width: 120 }} /></Field>
        <Field label={L("Όνομα", "Name")}><input type="text" value={unit.name_el} onChange={e => setUnit({ ...unit, name_el: e.target.value })} required /></Field>
        <Field label={L("Όνομα στα αγγλικά", "Name in English")}><input type="text" value={unit.name_en} onChange={e => setUnit({ ...unit, name_en: e.target.value })} required /></Field>
        <button className="btn">{L("Προσθήκη", "Add")}</button></form></>}
    {edit && <Modal title={edit.id ? B(edit) : L("Νέος λογαριασμός", "New account")} onClose={() => setEdit(null)}><form onSubmit={save}>
      <Field label={L("Δίκτυο", "Network")}><select className="w" value={edit.network} onChange={e => setEdit({ ...edit, network: e.target.value })}>{Object.entries(meta.nets).map(([k, n]: any) => <option key={k} value={k}>{n.n}</option>)}</select></Field>
      <Field label={L("Όνομα σελίδας ή λογαριασμού", "Page or account name")}><input className="w" type="text" value={edit.name_el} onChange={e => setEdit({ ...edit, name_el: e.target.value })} required /></Field>
      <Field label={L("Όνομα στα αγγλικά", "Name in English")} opt={L("προαιρετικό", "optional")}><input className="w" type="text" value={edit.name_en || ""} onChange={e => setEdit({ ...edit, name_en: e.target.value })} /></Field>
      <Field label={L("Νοσοκομείο", "Hospital")}><select className="w" value={edit.unit} onChange={e => setEdit({ ...edit, unit: e.target.value })}>{meta.units.map((u: any) => <option key={u.key} value={u.key}>{B(u)}</option>)}</select></Field>
      <Field label={L("Διεύθυνση της σελίδας", "Address of the page")} opt="https://"><input className="w" type="text" inputMode="url" value={edit.url || ""} onChange={e => setEdit({ ...edit, url: e.target.value })} pattern="https://\S+" /></Field>
      <label className="check"><input type="checkbox" checked={edit.status !== "unconfirmed"} onChange={e => setEdit({ ...edit, status: e.target.checked ? "manual" : "unconfirmed" })} /><span>{L("Επιβεβαιώθηκε ότι είναι επίσημος λογαριασμός του ΟΚΥπΥ", "Confirmed as an official SHSO account")}</span></label>
      <label className="check"><input type="checkbox" checked={edit.active} onChange={e => setEdit({ ...edit, active: e.target.checked })} /><span>{L("Ενεργός: μπορεί να επιλεγεί σε αναρτήσεις", "Active: can be chosen for posts")}</span></label>
      <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={() => setEdit(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
    </form></Modal>}
  </>;
}

/** Kept by whoever writes posts (editors and approvers) and by the administrator. `start` opens the form with a text to save as a new template. */
export function Templates({ start, onChange }: { start?: { text_el: string; text_en: string }; onChange?: () => void }) {
  const { L, B, err, toast } = useApp();
  const [rows, setRows] = useState<any[]>([]);
  const [edit, setEdit] = useState<any>(start ? { id: null, name_el: "", name_en: "", ...start, active: true } : null);
  const load = () => api.get("/templates").then(r => { setRows(r); onChange?.(); }).catch(err);
  useEffect(() => { load(); }, []);
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body = { name_el: edit.name_el, name_en: edit.name_en === edit.name_el ? "" : edit.name_en || "", text_el: edit.text_el, text_en: edit.text_en || "", active: edit.active };
    try { edit.id ? await api.put(`/templates/${edit.id}`, body) : await api.post("/templates", body); setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); load(); } catch (x) { err(x); }
  };
  const del = async (t: any) => { if (!await ask(L(`Διαγραφή του προτύπου «${t.name_el}»;`, `Delete the template “${B(t, "name")}”?`))) return; try { await api.del(`/templates/${t.id}`); load(); } catch (x) { err(x); } };
  return <>
    <div className="row" style={{ marginBottom: 8 }}><p className="muted small" style={{ margin: 0, flex: "1 1 260px" }}>{L("Έτοιμα κείμενα για αναρτήσεις που επαναλαμβάνονται. Ό,τι είναι σε αγκύλες [ ] το συμπληρώνει ο συντάκτης· η ανάρτηση δεν υποβάλλεται όσο μένουν αγκύλες.",
      "Ready texts for recurring posts. The editor fills in whatever is in square brackets [ ]; a post can't be submitted while any brackets remain.")}</p>
      <button className="btn p" onClick={() => setEdit({ id: null, name_el: "", name_en: "", text_el: "", text_en: "", active: true })}>+ {L("Νέο πρότυπο", "New template")}</button></div>
    <div className="list">{rows.map(t => <div key={t.id} className="item"><div className="body"><b>{B(t)}</b> {!t.active && <span className="pill draft">{L("Εκτός χρήσης", "Not in use")}</span>}{t.card && <span className="pill scheduled" title={L("Δεν εμφανίζεται στη λίστα προτύπων. Μπαίνει στην ανάρτηση όταν αποθηκεύεται κάρτα αυτού του είδους.", "Not shown in the template list. It is written into the post when a card of this kind is saved.")}>{L("Κείμενο κάρτας", "Card caption")}</span>}
      <div className="small" style={{ whiteSpace: "pre-wrap" }}>{t.text_el}</div></div>
      <div className="row" style={{ gap: 6 }}><button className="btn sm" onClick={() => setEdit({ ...t })}>{L("Αλλαγή", "Edit")}</button><button className="btn sm d" onClick={() => del(t)}>{L("Διαγραφή", "Delete")}</button></div></div>)}</div>
    {edit && <Modal wide title={edit.id ? B(edit, "name") : L("Νέο πρότυπο", "New template")} onClose={() => setEdit(null)}><form onSubmit={save}>
      <div className="row"><Field label={L("Όνομα", "Name")}><input type="text" value={edit.name_el} onChange={e => setEdit({ ...edit, name_el: e.target.value })} required minLength={2} /></Field>
        <Field label={L("Όνομα στα αγγλικά", "Name in English")} opt={L("προαιρετικό", "optional")}><input type="text" value={edit.name_en || ""} onChange={e => setEdit({ ...edit, name_en: e.target.value })} /></Field></div>
      <Field label={L("Κείμενο στα ελληνικά", "Greek text")} opt={L("βάλτε σε αγκύλες ό,τι αλλάζει κάθε φορά, π.χ. [ονοματεπώνυμο]", "put whatever changes each time in square brackets, e.g. [name]")}><textarea lang="el" value={edit.text_el} onChange={e => setEdit({ ...edit, text_el: e.target.value })} required minLength={5} style={{ minHeight: 160 }} /></Field>
      <Field label={L("Κείμενο στα αγγλικά", "English text")} opt={L("προαιρετικό", "optional")}><textarea lang="en" value={edit.text_en || ""} onChange={e => setEdit({ ...edit, text_en: e.target.value })} style={{ minHeight: 80 }} /></Field>
      <label className="check"><input type="checkbox" checked={edit.active} onChange={e => setEdit({ ...edit, active: e.target.checked })} /><span>{L("Σε χρήση: εμφανίζεται στη νέα ανάρτηση", "In use: offered in a new post")}</span></label>
      <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={() => setEdit(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p">{L("Αποθήκευση", "Save")}</button></div>
    </form></Modal>}
  </>;
}

function AccessReviews() {
  const { L, err, toast } = useApp();
  const [rows, setRows] = useState<any[]>([]);
  const [open, setOpen] = useState<any>(null);
  const load = () => api.get("/admin/access-reviews").then(setRows).catch(err);
  useEffect(() => { load(); }, []);
  const make = async () => { try { setOpen(await api.post("/admin/access-reviews")); load(); } catch (x) { err(x); } };
  const sign = async () => {
    if (!await ask(L("Επιβεβαιώνετε ότι ελέγξατε τη λίστα και ότι όλοι χρειάζονται ακόμη την πρόσβασή τους; Η επιβεβαίωση καταγράφεται με το όνομά σας.", "Do you confirm that you checked the list and that everyone still needs their access? The confirmation is recorded under your name."))) return;
    try { setOpen(await api.post(`/admin/access-reviews/${open.id}/sign`)); toast(L("Ο έλεγχος καταγράφηκε.", "The review is recorded.")); load(); } catch (x) { err(x); }
  };
  return <>
    <div className="row" style={{ marginBottom: 8 }}><p className="muted small" style={{ margin: 0, flex: "1 1 260px" }}>{L("Κάθε τρίμηνο βγάζετε τη λίστα όσων έχουν πρόσβαση, το Μάρκετινγκ την ελέγχει και η επιβεβαίωση καταγράφεται. Όποιος δεν χρειάζεται πια πρόσβαση απενεργοποιείται στην καρτέλα «Χρήστες» πριν από την επιβεβαίωση.",
      "Every quarter you produce the list of who has access, Marketing checks it and the confirmation is recorded. Anyone who no longer needs access is switched off on the Users tab before confirming.")}</p>
      <button className="btn p" onClick={make}>{L("Νέα λίστα για το τρέχον τρίμηνο", "New list for this quarter")}</button></div>
    {rows.length === 0 && <Empty>{L("Δεν έχει γίνει έλεγχος πρόσβασης ακόμη.", "No access review has been done yet.")}</Empty>}
    <table className="t resp"><thead><tr><th>{L("Τρίμηνο", "Quarter")}</th><th>{L("Λίστα από", "List by")}</th><th className="num">{L("Χρήστες", "Users")}</th><th className="num">{L("Χωρίς πρόσφατη σύνδεση", "No recent sign-in")}</th><th>{L("Επιβεβαίωση", "Confirmed")}</th><th /></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}><td data-l={L("Τρίμηνο", "Quarter")}>{r.quarter}</td><td data-l={L("Λίστα από", "List by")}>{r.generated_by}, {fmtDT(r.generated_at)}</td>
        <td className="num" data-l={L("Χρήστες", "Users")}>{r.count}</td><td className="num" data-l={L("Χωρίς πρόσφατη σύνδεση", "No recent sign-in")}>{r.flagged}</td>
        <td data-l={L("Επιβεβαίωση", "Confirmed")}>{r.signed_at ? `${r.signed_by}, ${fmtDT(r.signed_at)}` : <span className="pill review">{L("Εκκρεμεί", "Pending")}</span>}</td>
        <td><button className="btn sm" onClick={() => api.get(`/admin/access-reviews/${r.id}`).then(setOpen).catch(err)}>{L("Προβολή", "View")}</button></td></tr>)}</tbody></table>
    {open && <Modal wide title={L("Έλεγχος πρόσβασης ", "Access review ") + open.quarter} onClose={() => setOpen(null)}>
      <table className="t resp"><thead><tr><th>{L("Όνομα", "Name")}</th><th>Email</th><th>{L("Ρόλοι", "Roles")}</th><th>{L("Τελευταία σύνδεση", "Last sign-in")}</th></tr></thead>
        <tbody>{open.users.map((u: any) => <tr key={u.email}><td data-l={L("Όνομα", "Name")}>{u.name}</td><td data-l="Email">{u.email}</td><td data-l={L("Ρόλοι", "Roles")}>{u.roles.join(", ")}</td>
          <td data-l={L("Τελευταία σύνδεση", "Last sign-in")}>{fmtDT(u.last_login) || "—"} {u.inactive && <span className="pill review">{u.idle_days == null ? L("ποτέ", "never") : L(`${u.idle_days} ημέρες`, `${u.idle_days} days`)}</span>}</td></tr>)}</tbody></table>
      <div className="row" style={{ marginTop: 14 }}><a className="btn" href={`/api/admin/access-reviews/${open.id}/csv`} download>{L("Κατεβάστε το αρχείο (CSV)", "Download the file (CSV)")}</a><span className="sp" />
        {open.signed_at ? <span className="small muted">{L("Επιβεβαιώθηκε από ", "Confirmed by ")}{open.signed_by}, {fmtDT(open.signed_at)}</span>
          : <button className="btn g" onClick={sign}>{L("Επιβεβαίωση ελέγχου", "Confirm the review")}</button>}</div>
    </Modal>}
  </>;
}

export function Admin() {
  const { L, can } = useApp();
  const tabs = [["users", L("Χρήστες", "Users"), can("admin.users")], ["accounts", L("Λογαριασμοί δικτύων", "Network accounts"), can("admin.accounts")], ["rights", L("Δικαιώματα ανά ρόλο", "Rights by role"), true],
    ["review", L("Έλεγχος πρόσβασης", "Access review"), can("admin.users")], ["templates", L("Πρότυπα αναρτήσεων", "Post templates"), can("admin.settings")], ["reports", L("Αποστολή αναφορών", "Reports by e-mail"), can("stats.share")],
    ["settings", L("Ρυθμίσεις συνδέσεων", "Connection settings"), can("admin.settings")], ["audit", L("Ημερολόγιο ελέγχου", "Audit log"), can("admin.audit")], ["days", L("Ημέρες υγείας", "Health days"), can("admin.settings")]].filter(t => t[2]) as [string, string, boolean][];
  const [tab, setTab] = useState(tabs[0][0]);
  return <section className="card adm">
    <nav className="adm-nav" aria-label={L("Ενότητες διαχείρισης", "Administration sections")}>
      {tabs.map(([k, l]) => <button key={k} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{l}</button>)}
    </nav>
    <label className="adm-pick">{L("Ενότητα", "Section")}
      <select value={tab} onChange={e => setTab(e.target.value)}>{tabs.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
    <div className="adm-body">
      <h2 className="adm-title">{tabs.find(t => t[0] === tab)![1]}</h2>
      {tab === "users" && <Users />}{tab === "accounts" && <Accounts />}{tab === "review" && <AccessReviews />}{tab === "templates" && <Templates />}{tab === "reports" && <Schedules />}{tab === "rights" && <Rights />}{tab === "settings" && <Settings />}{tab === "audit" && <Audit />}{tab === "days" && <HealthDays />}
    </div>
  </section>;
}
