import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { fmtDay, useApp } from "../ctx";
import { Empty, Field, Modal, ask } from "../ui";

const FORMATS: [string, string][] = [["pdf", "PDF"], ["xlsx", "Excel"], ["pptx", "PowerPoint"], ["html", "HTML"]];

/** Reports by e-mail: who receives them, how often and in which formats. */
export function Schedules() {
  const { L, err, toast } = useApp();
  const [rows, setRows] = useState<any[] | null>(null);
  const [edit, setEdit] = useState<any>(null);
  const load = () => api.get("/stats/schedules").then(setRows).catch(err);
  useEffect(() => { load(); }, []);
  const blank = { id: null, name: "", frequency: "monthly", formats: ["pdf", "xlsx"], lang: "el", compare: "prev", include_team: true, recipients: "", active: true };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body = { ...edit, recipients: edit.recipients.split(/[\n,; ]+/).map((x: string) => x.trim()).filter(Boolean) };
    try { edit.id ? await api.put(`/stats/schedules/${edit.id}`, body) : await api.post("/stats/schedules", body); setEdit(null); toast(L("Αποθηκεύτηκε.", "Saved.")); load(); }
    catch (x: any) { err(x); }
  };
  const sendNow = async (s: any) => {
    if (!await ask(L(`Να σταλεί τώρα η αναφορά σε ${s.all_recipients.length} παραλήπτες;`, `Send the report now to ${s.all_recipients.length} recipients?`))) return;
    try { const r = await api.post(`/stats/schedules/${s.id}/send`); toast(L(`Στάλθηκε σε ${r.sent} παραλήπτες.`, `Sent to ${r.sent} recipients.`)); load(); } catch (x) { err(x); }
  };
  const del = async (s: any) => { if (!await ask(L(`Διαγραφή της αποστολής «${s.name}»;`, `Delete “${s.name}”?`))) return; try { await api.del(`/stats/schedules/${s.id}`); load(); } catch (x) { err(x); } };
  const toggle = (f: string, on: boolean) => setEdit({ ...edit, formats: on ? [...edit.formats, f] : edit.formats.filter((x: string) => x !== f) });
  return <>
    <div className="row"><p className="muted small" style={{ margin: 0, flex: "1 1 260px" }}>{L("Η αναφορά στατιστικών φεύγει μόνη της: η εβδομαδιαία κάθε Δευτέρα για την εβδομάδα που πέρασε, η μηνιαία την 1η του μήνα για τον προηγούμενο μήνα.",
      "The statistics report goes out by itself: the weekly one every Monday for the week before, the monthly one on the 1st for the month before.")}</p>
      <button className="btn p" onClick={() => setEdit(blank)}>+ {L("Νέα αποστολή", "New schedule")}</button></div>
    {rows && rows.length === 0 && <Empty>{L("Δεν έχει οριστεί αποστολή αναφοράς.", "No report schedule has been set.")}</Empty>}
    <div className="list">{(rows || []).map(s => <div key={s.id} className="item">
      <div className="body"><b>{s.name}</b> <span className={"pill " + (s.active ? "approved" : "draft")}>{s.active ? L("Ενεργή", "Active") : L("Σε παύση", "Paused")}</span>
        <div className="small muted">{s.frequency === "weekly" ? L("Κάθε εβδομάδα", "Every week") : L("Κάθε μήνα", "Every month")} · {s.formats.map((f: string) => FORMATS.find(x => x[0] === f)?.[1]).join(", ")} · {s.lang === "el" ? "Ελληνικά" : "English"} · {s.compare === "year" ? L("σύγκριση με την ίδια περίοδο πέρσι", "compared with the same period last year") : s.compare === "none" ? L("χωρίς σύγκριση", "no comparison") : L("σύγκριση με την προηγούμενη περίοδο", "compared with the previous period")}
          {s.last_period_end && <> · {L("τελευταία αποστολή για περίοδο έως ", "last sent for the period to ")}{fmtDay(s.last_period_end)}</>}</div>
        <div className="small" style={{ wordBreak: "break-word" }}>{L("Παραλήπτες", "Recipients")} ({s.all_recipients.length}): {s.all_recipients.join(", ") || "—"}</div></div>
      <div className="row" style={{ gap: 6 }}><button className="btn sm" onClick={() => setEdit({ ...s, recipients: s.recipients.join("\n") })}>{L("Αλλαγή", "Edit")}</button>
        <button className="btn sm" onClick={() => sendNow(s)}>{L("Αποστολή τώρα", "Send now")}</button><button className="btn sm d" onClick={() => del(s)}>{L("Διαγραφή", "Delete")}</button></div>
    </div>)}</div>
    {edit && <Modal title={edit.id ? edit.name : L("Νέα αποστολή αναφοράς", "New report schedule")} onClose={() => setEdit(null)}><form onSubmit={save}>
      <Field label={L("Όνομα", "Name")}><input className="w" type="text" value={edit.name} onChange={e => setEdit({ ...edit, name: e.target.value })} required minLength={2} /></Field>
      <div className="row">
        <Field label={L("Συχνότητα", "How often")}><select value={edit.frequency} onChange={e => setEdit({ ...edit, frequency: e.target.value })}><option value="weekly">{L("Κάθε εβδομάδα", "Every week")}</option><option value="monthly">{L("Κάθε μήνα", "Every month")}</option></select></Field>
        <Field label={L("Γλώσσα αναφοράς", "Report language")}><select value={edit.lang} onChange={e => setEdit({ ...edit, lang: e.target.value })}><option value="el">Ελληνικά</option><option value="en">English</option></select></Field>
        <Field label={L("Σύγκριση με", "Compare with")}><select value={edit.compare || "prev"} onChange={e => setEdit({ ...edit, compare: e.target.value })}>
          <option value="prev">{L("Προηγούμενη περίοδο", "Previous period")}</option><option value="year">{L("Ίδια περίοδο πέρσι", "Same period last year")}</option><option value="none">{L("Χωρίς σύγκριση", "No comparison")}</option></select></Field></div>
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

/** Share link: the report opens without sign-in until the link expires or is revoked. */
export function ShareLinks({ start, end, account, compare = "prev", cStart = "", cEnd = "" }: { start: string; end: string; account: string; compare?: string; cStart?: string; cEnd?: string }) {
  const { L, lang, err, toast } = useApp();
  const [rows, setRows] = useState<any[]>([]);
  const [fresh, setFresh] = useState<any>(null);
  const [days, setDays] = useState(30);
  const load = () => api.get("/stats/shares").then(setRows).catch(err);
  useEffect(() => { load(); }, []);
  const create = async () => {
    try { setFresh(await api.post("/stats/shares", { start, end, account_id: account ? Number(account) : null, lang, days, compare, compare_start: compare === "custom" && cStart ? cStart : null, compare_end: compare === "custom" && cEnd ? cEnd : null })); load(); } catch (x) { err(x); }
  };
  const copy = async () => { try { await navigator.clipboard.writeText(fresh.url); toast(L("Ο σύνδεσμος αντιγράφηκε.", "Link copied.")); } catch { toast(L("Επιλέξτε τον σύνδεσμο και αντιγράψτε τον.", "Select the link and copy it.")); } };
  const revoke = async (s: any) => { if (!await ask(L("Ακύρωση του συνδέσμου; Όποιος τον έχει δεν θα μπορεί πια να ανοίξει την αναφορά.", "Revoke the link? Anyone who has it will no longer be able to open the report."))) return; try { await api.del(`/stats/shares/${s.id}`); if (fresh?.id === s.id) setFresh(null); load(); } catch (x) { err(x); } };
  return <>
    <p className="muted small" style={{ margin: 0 }}>{L("Ο σύνδεσμος ανοίγει την αναφορά της περιόδου που βλέπετε τώρα, με τη σύγκριση που έχετε επιλέξει, χωρίς σύνδεση στο eSocial. Δώστε τον μόνο σε όσους πρέπει να δουν τα στοιχεία.",
      "The link opens the report for the period you are looking at, with the comparison you chose, without signing in to eSocial. Give it only to people who should see the figures.")}</p>
    <div className="row"><label className="row small" style={{ gap: 6 }}>{L("Λήγει σε", "Expires in")}
      <select value={days} onChange={e => setDays(Number(e.target.value))}><option value={7}>7 {L("ημέρες", "days")}</option><option value={30}>30 {L("ημέρες", "days")}</option><option value={90}>90 {L("ημέρες", "days")}</option></select></label>
      <button className="btn p" onClick={create}>{L("Δημιουργία συνδέσμου", "Create a link")}</button></div>
    {fresh && <div className="box info" role="status"><b>{L("Αντιγράψτε τον σύνδεσμο τώρα. Δεν θα εμφανιστεί ξανά.", "Copy the link now. It will not be shown again.")}</b>
      <div className="row" style={{ marginTop: 6 }}><input type="text" readOnly value={fresh.url} onFocus={e => e.target.select()} aria-label={L("Σύνδεσμος κοινοποίησης", "Share link")} style={{ flex: "1 1 240px" }} />
        <button className="btn" onClick={copy}>{L("Αντιγραφή", "Copy")}</button></div></div>}
    <div className="list">{rows.map(s => <div key={s.id} className="item"><div className="body">
      <b>{fmtDay(s.params.start)} – {fmtDay(s.params.end)}</b>{s.params.compare === "year" ? L(" · με την ίδια περίοδο πέρσι", " · against the same period last year") : s.params.compare === "custom" ? ` · ${L("με", "against")} ${fmtDay(s.params.compare_start)} – ${fmtDay(s.params.compare_end)}` : s.params.compare === "none" ? L(" · χωρίς σύγκριση", " · no comparison") : ""} <span className={"pill " + (s.live ? "approved" : "draft")}>{s.live ? L("Ισχύει", "Live") : s.revoked ? L("Ακυρώθηκε", "Revoked") : L("Έληξε", "Expired")}</span>
      <div className="small muted">{L("λήγει ", "expires ")}{fmtDay(s.expires_at.slice(0, 10))} · {L("ανοίχτηκε ", "opened ")}{s.views} {L("φορές", "times")}</div></div>
      {s.live && <button className="btn sm d" onClick={() => revoke(s)}>{L("Ακύρωση", "Revoke")}</button>}</div>)}</div>
  </>;
}
