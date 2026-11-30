import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, useApp } from "../ctx";
import { Empty, Field, Modal } from "../ui";

const FORMATS: [string, string][] = [["pdf", "PDF"], ["xlsx", "Excel"], ["pptx", "PowerPoint"], ["html", "HTML"]];

/** Reports by e-mail: who receives them, how often and in which formats. */
export function Schedules() {
  const { L, err, toast } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  const [edit, setEdit] = useState<any>(null);
  const load = () => api.get("/stats/schedules").then(setRows).catch(err);
  useEffect(() => { load(); }, []);
  const blank = { id: null, name: "", frequency: "monthly", formats: ["pdf", "xlsx"], lang: "el", include_team: true, recipients: "", active: true };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body = { ...edit, recipients: edit.recipients.split(/[\n,; ]+/).map((x: string) => x.trim()).filter(Boolean) };
    try { edit.id ? await api.put(`/stats/schedules/${edit.id}`, body) : await api.post("/stats/schedules", body); setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); load(); }
    catch (x: any) { err(x); }
  };
  const sendNow = async (s: any) => {
    if (!confirm(L(`Να σταλεί τώρα η αναφορά σε ${s.all_recipients.length} παραλήπτες;`, `Send the report now to ${s.all_recipients.length} recipients?`))) return;
    try { const r = await api.post(`/stats/schedules/${s.id}/send`); toast(L(`Στάλθηκε σε ${r.sent} παραλήπτες.`, `Sent to ${r.sent} recipients.`)); load(); } catch (x) { err(x); }
  };
  const del = async (s: any) => { if (!confirm(L(`Διαγραφή της αποστολής «${s.name}»;`, `Delete “${s.name}”?`))) return; try { await api.del(`/stats/schedules/${s.id}`); load(); } catch (x) { err(x); } };
  const toggle = (f: string, on: boolean) => setEdit({ ...edit, formats: on ? [...edit.formats, f] : edit.formats.filter((x: string) => x !== f) });
  return <>
    <div className="row"><p className="muted small" style={{ margin: 0, flex: "1 1 260px" }}>{L("Η αναφορά στατιστικών φεύγει μόνη της: η εβδομαδιαία κάθε Δευτέρα για την εβδομάδα που πέρασε, η μηνιαία την 1η του μήνα για τον προηγούμενο μήνα.",
      "The statistics report goes out by itself: the weekly one every Monday for the week before, the monthly one on the 1st for the month before.")}</p>
      <button className="btn p" onClick={() => setEdit(blank)}>+ {L("Νέα αποστολή", "New schedule")}</button></div>
    {rows && rows.length === 0 && <Empty>{L("Δεν έχει οριστεί αποστολή αναφοράς.", "No report schedule has been set.")}</Empty>}
    <div className="list">{(rows || []).map(s => <div key={s.id} className="item">
      <div className="body"><b>{s.name}</b> <span className={"pill " + (s.active ? "approved" : "draft")}>{s.active ? L("Ενεργή", "Active") : L("Σε παύση", "Paused")}</span>
        <div className="small muted">{s.frequency === "weekly" ? L("Κάθε εβδομάδα", "Every week") : L("Κάθε μήνα", "Every month")} · {s.formats.map((f: string) => FORMATS.find(x => x[0] === f)?.[1]).join(", ")} · {s.lang === "el" ? "Ελληνικά" : "English"}
          {s.last_period_end && <> · {L("τελευταία αποστολή για περίοδο έως ", "last sent for the period to ")}{fmtDay(s.last_period_end)}</>}</div>
        <div className="small" style={{ wordBreak: "break-word" }}>{L("Παραλήπτες", "Recipients")} ({s.all_recipients.length}): {s.all_recipients.join(", ") || "—"}</div></div>
      <div className="row" style={{ gap: 6 }}><button className="btn sm" onClick={() => setEdit({ ...s, recipients: s.recipients.join("\n") })}>{L("Αλλαγή", "Edit")}</button>
        <button className="btn sm" onClick={() => sendNow(s)}>{L("Αποστολή τώρα", "Send now")}</button><button className="btn sm d" onClick={() => del(s)}>{L("Διαγραφή", "Delete")}</button></div>
    </div>)}</div>
    {edit && <Modal title={edit.id ? edit.name : L("Νέα αποστολή αναφοράς", "New report schedule")} onClose={() => setEdit(null)}><form onSubmit={save}>
      <Field label={L("Όνομα", "Name")}><input className="w" type="text" value={edit.name} onChange={e => setEdit({ ...edit, name: e.target.value })} required minLength={2} /></Field>
      <div className="row">
        <Field label={L("Συχνότητα", "How often")}><select value={edit.frequency} onChange={e => setEdit({ ...edit, frequency: e.target.value })}><option value="weekly">{L("Κάθε εβδομάδα", "Every week")}</option><option value="monthly">{L("Κάθε μήνα", "Every month")}</option></select></Field>
        <Field label={L("Γλώσσα αναφοράς", "Report language")}><select value={edit.lang} onChange={e => setEdit({ ...edit, lang: e.target.value })}><option value="el">Ελληνικά</option><option value="en">English</option></select></Field></div>
      <div className="f" style={{ fontWeight: "bold", margin: "12px 0 6px" }}>{L("Συνημμένα αρχεία", "Attached files")}</div>
      <div className="chips">{FORMATS.map(([f, l]) => <label key={f} className="chip"><input type="checkbox" checked={edit.formats.includes(f)} onChange={e => toggle(f, e.target.checked)} />{l}</label>)}</div>
      <label className="check" style={{ marginTop: 10 }}><input type="checkbox" checked={edit.include_team} onChange={e => setEdit({ ...edit, include_team: e.target.checked })} />
        <span>{L("Στην ομάδα Μάρκετινγκ: όλοι οι ενεργοί συντάκτες, υπεύθυνοι έγκρισης και διαχειριστές", "To the Marketing team: every active editor, approver and administrator")}</span></label>
      <Field label={L("Άλλοι παραλήπτες", "Other recipients")} opt={L("ένα email σε κάθε γραμμή", "one e-mail per line")}><textarea value={edit.recipients} onChange={e => setEdit({ ...edit, recipients: e.target.value })} style={{ minHeight: 80 }} inputMode="email" autoCapitalize="off" spellCheck={false} /></Field>
      <label className="check"><input type="checkbox" checked={edit.active} onChange={e => setEdit({ ...edit, active: e.target.checked })} /><span>{L("Ενεργή αποστολή", "Schedule is active")}</span></label>
      <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={() => setEdit(null)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p" disabled={!edit.formats.length}>{L("Αποθήκευση", "Save")}</button></div>
    </form></Modal>}
  </>;
}
