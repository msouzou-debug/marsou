import { useEffect, useState } from "react";
import { api } from "../api";
import { pick, useApp, useT } from "../ctx";
import { Panel, Table, useFmt } from "../ui";

const STATE: Record<string, [string, string]> = { connected: ["Συνδεδεμένο", "Connected"], ready: ["Έτοιμο για πρώτη λήψη", "Ready for a first run"], missing: ["Λείπουν ρυθμίσεις", "Settings missing"], error: ["Η τελευταία λήψη απέτυχε", "Last run failed"], idle: ["Δεν έχει τρέξει", "Not run yet"] };
const FIELDS: Record<string, [string, string]> = {
  google_sa_json: ["Κλειδί λογαριασμού υπηρεσίας Google (αρχείο JSON)", "Google service-account key (JSON file)"], ga4_property: ["GA4 Property ID", "GA4 Property ID"], gsc_site: ["Property του Search Console, π.χ. sc-domain:shso.org.cy", "Search Console property, e.g. sc-domain:shso.org.cy"],
  gads_customer: ["Google Ads Customer ID", "Google Ads Customer ID"], gads_login_customer: ["Google Ads Manager ID (αν υπάρχει)", "Google Ads Manager ID (if any)"], gads_developer_token: ["Developer token του Google Ads API (προαιρετικό)", "Google Ads API developer token (optional)"], meta_account: ["Διαφημιστικός λογαριασμός Meta (act_…)", "Meta ad account (act_…)"], meta_token: ["Token του system user στο Meta (ads_read)", "Meta system-user token (ads_read)"],
  psi_key: ["Κλειδί PageSpeed Insights", "PageSpeed Insights key"], cms_url: ["Διεύθυνση WordPress REST (προαιρετικό)", "WordPress REST address (optional)"], mail_host: ["Διακομιστής αλληλογραφίας (SMTP)", "Mail server (SMTP)"], mail_port: ["Θύρα αλληλογραφίας (587, 465 ή 25)", "Mail port (587, 465 or 25)"], mail_security: ["Κρυπτογράφηση αλληλογραφίας: starttls, ssl ή none", "Mail encryption: starttls, ssl or none"],
  mail_user: ["Λογαριασμός αλληλογραφίας (αν ζητείται σύνδεση)", "Mail account (if sign-in is required)"], mail_password: ["Κωδικός λογαριασμού αλληλογραφίας", "Mail account password"], mail_from: ["Διεύθυνση αποστολέα, π.χ. epulse@shso.org.cy", "Sender address, e.g. epulse@shso.org.cy"],
  ai_key: ["Κλειδί ψηφιακού βοηθού (Anthropic)", "Assistant key (Anthropic)"], ai_model: ["Μοντέλο ψηφιακού βοηθού (προαιρετικό)", "Assistant model (optional)"],
};
const TABLES: Record<string, [string, string]> = { ga4_pages: ["Google Analytics: αρχεία σελίδων και πηγών", "Google Analytics: pages and sources files"], channel_months: ["Πηγές ανά μήνα (από αρχείο)", "Sources per month (from a file)"], totals: ["Σύνολα ιστοσελίδας", "Site totals"], traffic: ["Κίνηση ανά πηγή", "Traffic by source"], page_stats: ["Σελίδες", "Pages"], event_stats: ["Ενέργειες", "Events"], hour_stats: ["Ώρες", "Hours"], tech_stats: ["Φυλλομετρητές", "Browsers"], search_stats: ["Αναζητήσεις Google", "Google queries"], site_search: ["Αναζήτηση ιστοσελίδας", "Site search"], ad_stats: ["Διαφημίσεις", "Ads"] };

export function Sources() {
  const { user, meta, lang, reload } = useApp(); const T = useT(); const f = useFmt();
  const [d, setD] = useState<any>(null); const [runs, setRuns] = useState<any[]>([]); const [vals, setVals] = useState<Record<string, string>>({}); const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [csvTable, setCsvTable] = useState("ga4_pages"); const [up, setUp] = useState<{ ok: boolean; busy: boolean; text: string } | null>(null);
  const load = () => { api.get("/sources").then(setD); api.get("/sources/runs").then(setRuns); };
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t); }, []);
  if (!d) return <div className="loading">{T("Φόρτωση…", "Loading…")}</div>;
  const say = (ok: boolean, text: string) => setMsg({ ok, text });
  const save = () => api.put("/sources/settings", vals).then(() => { setVals({}); say(true, T("Αποθηκεύτηκε.", "Saved.")); load(); reload(); }).catch((e) => say(false, e.message));
  const sync = (k: string) => api.post(`/sources/${k}/sync`, {}).then(() => { say(true, T("Η λήψη ξεκίνησε. Η κατάσταση ανανεώνεται μόνη της.", "The run has started. The status refreshes by itself.")); load(); }).catch((e) => say(false, e.message));
  const upload = async (files: File[]) => {
    const ga = csvTable === "ga4_pages";
    if (ga && meta.demo && !confirm(T("Με τη φόρτωση πραγματικών στοιχείων σβήνονται όλα τα δοκιμαστικά δεδομένα. Να συνεχίσω;", "Loading real figures deletes all demo data. Continue?"))) return;
    const out: string[] = []; let bad = 0;
    for (const [i, file] of files.entries()) {  // one after the other, so a failed file never stops the rest
      setUp({ ok: true, busy: true, text: T(`Φόρτωση ${i + 1} από ${files.length}: ${file.name} …`, `Loading ${i + 1} of ${files.length}: ${file.name} …`) + (out.length ? "\n" + out.join("\n") : "") });
      const fd = new FormData(); fd.append("file", file);
      try { const r = await api.post(`/sources/import/${csvTable}`, fd); out.push(`✓ ${file.name}: ${T(`${r.rows} γραμμές`, `${r.rows} rows`)} (${r.dates})`); }
      catch (e: any) { bad++; out.push(`✗ ${file.name}: ${e.message}`); }
    }
    setUp({ ok: bad === 0, busy: false, text: T(`Φορτώθηκαν ${files.length - bad} από ${files.length} αρχεία.`, `${files.length - bad} of ${files.length} files loaded.`) + "\n" + out.join("\n") });
    load(); reload();
  };
  return (<>
    {msg && <div className={"panel " + (msg.ok ? "ok" : "err")} role="status" style={{ whiteSpace: "pre-line", overflowWrap: "anywhere" }}>{msg.text}</div>}
    <div className="grid g2">{d.connectors.map((c: any) => (
      <Panel key={c.key} title={pick(c, lang)} actions={<span className={"state " + c.state}>{T(...STATE[c.state])}</span>}>
        <p className="small">{pick(c.needs, lang)}</p>
        {c.last && <p className="note">{T("Τελευταία λήψη", "Last run")}: {f.stamp(c.last.started)} · {c.last.status === "ok" ? `${f.n(c.last.rows)} ${T("γραμμές", "rows")}` : c.last.status === "running" ? T("σε εξέλιξη", "in progress") : T("σφάλμα", "error")}{c.last.message && <span className="p">{c.last.message}</span>}</p>}
        <div className="row" style={{ marginTop: 10 }}>
          {user.perms.sync && <button className="btn" disabled={c.state === "missing" || c.last?.status === "running"} onClick={() => sync(c.key)}>{T("Λήψη τώρα", "Run now")}</button>}
          <span className="small muted">{T("Δεν έχει δοκιμαστεί ακόμη με τους λογαριασμούς του ΟΚΥπΥ.", "Not yet tested against SHSO's accounts.")}</span>
        </div>
      </Panel>))}
    </div>

    <Panel title={T("Πηγές που δεν συνδέονται σήμερα", "Sources that cannot be connected today")} sub={T("Τίποτα δεν εκτιμάται στη θέση τους.", "Nothing is estimated in their place.")}>
      <table><tbody>{d.not_connected.map((n: any) => <tr key={n.key}><td style={{ width: 240 }}><b>{pick(n, lang)}</b></td><td>{pick(n.what, lang)}</td></tr>)}</tbody></table>
    </Panel>

    {user.perms.sources && (
      <Panel title={T("Ρυθμίσεις σύνδεσης", "Connection settings")} sub={T("Τα κλειδιά αποθηκεύονται κρυπτογραφημένα και δεν εμφανίζονται ξανά.", "Keys are stored encrypted and are never shown again.")}>
        <div className="form" style={{ maxWidth: 760 }}>
          {Object.entries(d.settings).map(([k, s]: any) => (
            <label key={k}>{T(...(FIELDS[k] || [k, k]))} {s.set && <span className="chip green">{s.secret ? T("έχει οριστεί", "set") : s.value}</span>}
              {k === "google_sa_json" ? <textarea rows={3} placeholder={s.set ? T("Επικολλήστε νέο κλειδί για αντικατάσταση", "Paste a new key to replace it") : '{ "type": "service_account", … }'} value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
                : <input type={s.secret ? "password" : "text"} autoComplete="off" placeholder={s.secret && s.set ? "••••••••" : ""} value={vals[k] ?? (s.secret ? "" : s.value)} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />}
            </label>))}
          <div className="row"><button className="btn pri" disabled={!Object.keys(vals).length} onClick={save}>{T("Αποθήκευση", "Save")}</button>
            <button className="btn" onClick={() => api.post("/sources/ai-test").then((r) => say(r.ok, (r.ok ? T("Ο ψηφιακός βοηθός απάντησε: ", "The assistant answered: ") : T("Ο ψηφιακός βοηθός δεν απάντησε: ", "The assistant did not answer: ")) + r.answer))}>{T("Δοκιμή ψηφιακού βοηθού", "Test the assistant")}</button>
            <button className="btn" onClick={() => api.post("/sources/mail-test").then((r) => say(r.ok, (r.ok ? T("Στάλθηκε δοκιμαστικό email στο ", "A test e-mail was sent to ") : T("Το email δεν στάλθηκε: ", "The e-mail was not sent: ")) + r.answer))}>{T("Δοκιμή email", "Test e-mail")}</button></div>
          {!d.proxy && <p className="note">{T("Δεν έχει οριστεί proxy (HTTPS_PROXY) στο αρχείο ρυθμίσεων του διακομιστή. Χωρίς αυτό οι λήψεις από Google και Meta δεν θα φτάνουν έξω.", "No proxy (HTTPS_PROXY) is set in the server's settings file. Without it, runs against Google and Meta will not get out.")}</p>}
        </div>
      </Panel>)}

    {user.perms.sync && (
      <Panel title={T("Φόρτωση αρχείου CSV", "Upload a CSV file")} sub={T("Μόνο συγκεντρωτικά ποσά. Αρχείο με στήλες προσωπικών στοιχείων απορρίπτεται.", "Aggregated counts only. A file with personal columns is refused.")}>
        <div className="row"><select className="in" style={{ width: 380, maxWidth: "100%" }} value={csvTable} onChange={(e) => setCsvTable(e.target.value)}>{Object.keys(d.csv_tables).map((k) => <option key={k} value={k}>{T(...TABLES[k])}</option>)}</select>
          <label className={"btn pri" + (up?.busy ? " disabled" : "")} style={{ cursor: "pointer" }}>{T("Επιλογή αρχείων", "Choose files")}
            <input type="file" multiple disabled={up?.busy} accept=".csv,text/csv" style={{ position: "absolute", width: 1, height: 1, opacity: 0 }} onChange={(e) => { const x = Array.from(e.target.files || []); if (x.length) upload(x); e.target.value = ""; }} /></label></div>
        {up && <div className={"upres " + (up.busy ? "busy" : up.ok ? "good" : "bad")} role="status" aria-live="polite">{up.text}</div>}
        <p className="note">{T("Μπορείτε να διαλέξετε πολλά αρχεία μαζί (κρατήστε πατημένο το Ctrl). Φορτώνονται ένα ένα και βλέπετε το αποτέλεσμα για το καθένα.", "You can pick several files at once (hold Ctrl). They load one by one and you see the result for each.")}</p>
        {csvTable === "ga4_pages" && <div className="note">
          <p>{T("Το ePulse αναγνωρίζει μόνο του το είδος κάθε αρχείου. Διαβάζει τρεις αναφορές του Google Analytics, με Share → Download file → CSV:", "ePulse recognises the kind of each file by itself. It reads three Google Analytics reports, downloaded with Share → Download file → CSV:")}</p>
          <ul>
            <li>{T("Reports → Engagement → Pages and screens: προβολές, χρήστες και χρόνος ανά σελίδα.", "Reports → Engagement → Pages and screens: views, users and time per page.")}</li>
            <li>{T("Reports → Acquisition → User acquisition: χρήστες, νέοι και επαναλαμβανόμενοι ανά πηγή.", "Reports → Acquisition → User acquisition: users, new and returning users per source.")}</li>
            <li>{T("Reports → Acquisition → Traffic acquisition: επισκέψεις ανά πηγή.", "Reports → Acquisition → Traffic acquisition: sessions per source.")}</li>
          </ul>
          <p>{T("Κάθε αρχείο καλύπτει είτε έναν ολόκληρο ημερολογιακό μήνα, είτε περισσότερους μήνες με τη στήλη «Month»: στον πίνακα της αναφοράς πατήστε το + δίπλα στην πρώτη στήλη και διαλέξτε Time → Month. Αρχείο με ένα σύνολο για όλο το έτος δεν γίνεται δεκτό, γιατί δεν χωρίζεται σε μήνες. Μήνας που δεν έχει κλείσει παραλείπεται. Συσκευές, τοποθεσία και ημερήσια πορεία δεν περιέχονται και εμφανίζονται ως «Δεν μετριέται». Μήνας που έχει ήδη αρχείο αντικαθίσταται.", "Each file covers either one whole calendar month, or several months with a \"Month\" column: in the report table press + next to the first column and choose Time → Month. A file with one total for the whole year is refused, because it cannot be split into months. A month that has not closed is left out. Devices, location and the daily trend are not in the files and show as \"Not measured\". A month that already has a file is replaced.")}</p>
        </div>}
        {csvTable !== "ga4_pages" && <p className="note">{T("Στήλες", "Columns")}: <code>{d.csv_tables[csvTable].join(", ")}</code>. {csvTable === "event_stats" && T("Για ραντεβού που έκλεισαν, από το σύστημα ραντεβού: event = booking_complete.", "For appointments booked, from the booking system: event = booking_complete.")}</p>}
      </Panel>)}

    <Panel title={T("Τι πρέπει να στέλνει η ιστοσελίδα στο GA4", "What the website must send to GA4")} sub={T("Σχέδιο μέτρησης για τον συνεργάτη που διαχειρίζεται την ιστοσελίδα. Κανένα συμβάν δεν μεταφέρει προσωπικά στοιχεία.", "Tracking plan for the agency that runs the website. No event carries personal data.")}>
      <Table limit={20} rows={meta.events} cols={[{ k: "ga4", label: T("Όνομα συμβάντος στο GA4", "GA4 event name"), fmt: (v) => <code>{v}</code> }, { k: lang, label: T("Τι μετρά", "What it counts") }]} />
    </Panel>

    <div className="grid g2">
      <Panel title={T("Τι είναι αποθηκευμένο", "What is stored")} sub={T(`Ημερήσια σύνολα μόνο. Διατηρούνται ${d.retention_months} μήνες.`, `Daily totals only. Kept for ${d.retention_months} months.`)}>
        <Table limit={12} rows={Object.entries(d.counts).map(([k, v]: any) => ({ k, ...v, real: Object.entries(v.by_origin).filter(([o]) => o !== "demo").reduce((a, [, n]: any) => a + n, 0), demo: v.by_origin.demo || 0 }))}
          cols={[{ k: "k", label: T("Πίνακας", "Table"), fmt: (v) => T(...(TABLES[v] || [v, v])) }, { k: "real", label: T("Πραγματικές γραμμές", "Real rows"), num: true }, { k: "demo", label: T("Δοκιμαστικές", "Demo"), num: true }, { k: "from", label: T("Από", "From"), fmt: (v) => f.date(v) }, { k: "to", label: T("Έως", "To"), fmt: (v) => f.date(v) }]} />
        {user.perms.sources && <div className="row" style={{ marginTop: 12 }}>
          <button className="btn" onClick={() => confirm(T("Να σβηστούν όλα τα δοκιμαστικά δεδομένα;", "Delete all demo data?")) && api.del("/sources/demo").then(() => { load(); reload(); })}>{T("Διαγραφή δοκιμαστικών δεδομένων", "Delete demo data")}</button>
          <button className="btn" onClick={() => api.post("/sources/demo").then(() => { load(); reload(); }).catch((e) => say(false, e.message))}>{T("Δημιουργία δοκιμαστικών δεδομένων", "Create demo data")}</button></div>}
      </Panel>
      <Panel title={T("Ιστορικό λήψεων", "Run history")}>
        <Table limit={10} rows={runs} cols={[{ k: "started", label: T("Πότε", "When"), fmt: (v) => f.stamp(v) }, { k: "connector", label: T("Πηγή", "Source") }, { k: "status", label: T("Αποτέλεσμα", "Result"), fmt: (v) => <span className={"state " + (v === "ok" ? "connected" : v === "error" ? "error" : "ready")}>{v}</span> }, { k: "rows", label: T("Γραμμές", "Rows"), num: true }, { k: "message", label: T("Μήνυμα", "Message"), fmt: (v, r) => <span className="small">{v}<span className="p">{r.actor}</span></span> }]} />
      </Panel>
    </div>
  </>);
}
