import { useEffect, useState } from "react";
import { api } from "../api";
import { pick, useApp, useT } from "../ctx";
import { Panel, Table, useFmt } from "../ui";
import { APP_VERSION, hardRefresh, installed, LOG } from "../version";

function Users() {
  const { meta, lang } = useApp(); const T = useT(); const f = useFmt();
  const [rows, setRows] = useState<any[]>([]); const [n, setN] = useState({ username: "", name: "", email: "", role: "analyst" }); const [msg, setMsg] = useState<any>(null);
  const load = () => api.get("/users").then(setRows);
  useEffect(() => { load(); }, []);
  const temp = (name: string, pw: string, emailed?: boolean) => setMsg({ ok: true, text: (emailed ? T("Στάλθηκε και με email στον χρήστη. ", "Also sent to the user by e-mail. ") : "") + T(`Προσωρινός κωδικός για ${name}: `, `Temporary password for ${name}: `), pw });
  return (
    <Panel title={T("Χρήστες", "Users")} sub={T("Ο προσωρινός κωδικός εμφανίζεται μία φορά. Ο χρήστης τον αλλάζει στην πρώτη είσοδο.", "The temporary password is shown once. The user changes it at first sign-in.")}>
      {msg && <p className={msg.ok ? "ok" : "err"} style={{ marginBottom: 10 }}>{msg.text}{msg.pw && <code style={{ fontSize: 16, userSelect: "all" }}>{msg.pw}</code>}</p>}
      <Table limit={30} rows={rows} cols={[{ k: "name", label: T("Όνομα", "Name"), fmt: (v, r) => <>{v}<span className="p">{r.username} · {r.email}</span></> },
        { k: "roles", label: T("Ρόλος", "Role"), sort: false, fmt: (v, r) => <select className="in" style={{ width: 210 }} value={v[0]} onChange={(e) => api.put(`/users/${r.id}`, { role: e.target.value }).then(load).catch((x) => setMsg({ ok: false, text: x.message }))}>{meta.roles.map((x: any) => <option key={x.key} value={x.key}>{pick(x, lang)}</option>)}</select> },
        { k: "last_login", label: T("Τελευταία είσοδος", "Last sign-in"), fmt: (v) => f.stamp(v) },
        { k: "active", label: T("Κατάσταση", "Status"), fmt: (v, r) => <span className={"state " + (v ? "connected" : "missing")}>{v ? (r.locked ? T("Κλειδωμένος", "Locked") : T("Ενεργός", "Active")) : T("Ανενεργός", "Inactive")}</span> },
        { k: "id", label: "", sort: false, fmt: (v, r) => <div className="row"><button className="btn" onClick={() => api.post(`/users/${v}/reset`).then((x) => temp(r.name, x.temp_password, x.emailed))}>{T("Νέος προσωρινός κωδικός", "New temporary password")}</button>
          <button className="btn" onClick={() => api.put(`/users/${v}`, { active: !r.active }).then(load).catch((x) => setMsg({ ok: false, text: x.message }))}>{r.active ? T("Απενεργοποίηση", "Deactivate") : T("Ενεργοποίηση", "Activate")}</button></div> }]} />
      <h3 style={{ margin: "18px 0 8px" }}>{T("Νέος χρήστης", "New user")}</h3>
      <div className="row">
        <input className="in" style={{ width: 170 }} placeholder={T("Όνομα χρήστη", "User name")} value={n.username} onChange={(e) => setN({ ...n, username: e.target.value })} />
        <input className="in" style={{ width: 220 }} placeholder={T("Ονοματεπώνυμο", "Full name")} value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} />
        <input className="in" style={{ width: 240 }} placeholder="email" value={n.email} onChange={(e) => setN({ ...n, email: e.target.value })} />
        <select className="in" style={{ width: 210 }} value={n.role} onChange={(e) => setN({ ...n, role: e.target.value })}>{meta.roles.map((x: any) => <option key={x.key} value={x.key}>{pick(x, lang)}</option>)}</select>
        <button className="btn pri" onClick={() => api.post("/users", n).then((x) => { temp(n.name, x.temp_password, x.emailed); setN({ username: "", name: "", email: "", role: "analyst" }); load(); }).catch((x) => setMsg({ ok: false, text: x.message }))}>{T("Προσθήκη", "Add")}</button>
      </div>
    </Panel>
  );
}

function Targets() {
  const { meta, lang } = useApp(); const T = useT();
  const [v, setV] = useState<Record<string, string>>({}); const [saved, setSaved] = useState(false);
  useEffect(() => { api.get("/targets").then((t) => setV(Object.fromEntries(Object.entries(t).map(([k, x]) => [k, String(x)])))); }, []);
  const label = (k: string) => (k === "ad_budget" ? T("Μηνιαίος προϋπολογισμός διαφήμισης (€)", "Monthly advertising budget (€)") : k === "key_events" ? T("Αιτήματα και φόρμες συνολικά", "Requests and forms in total") : (pick(meta.kpi_labels[k], lang) || k));
  return (
    <Panel title={T("Μηνιαίοι στόχοι", "Monthly targets")} sub={T("Εμφανίζονται ως πορεία προς τον στόχο στη Συνοπτική εικόνα. Κενό σημαίνει χωρίς στόχο.", "Shown as progress to target on the Executive dashboard. Empty means no target.")}>
      <div className="grid g3">{meta.target_kpis.map((k: string) => <label key={k} className="small" style={{ display: "grid", gap: 4, fontWeight: 600 }}>{label(k)}<input className="in" inputMode="decimal" value={v[k] ?? ""} onChange={(e) => { setSaved(false); setV({ ...v, [k]: e.target.value }); }} /></label>)}</div>
      <div className="row" style={{ marginTop: 12 }}><button className="btn pri" onClick={() => api.put("/targets", Object.fromEntries(meta.target_kpis.map((k: string) => [k, v[k] ? Number(String(v[k]).replace(",", ".")) : null]))).then(() => setSaved(true))}>{T("Αποθήκευση", "Save")}</button>{saved && <span className="ok">{T("Αποθηκεύτηκε.", "Saved.")}</span>}</div>
    </Panel>
  );
}

function Pages() {
  const { meta, lang } = useApp(); const T = useT();
  const [q, setQ] = useState(""); const [cat, setCat] = useState(""); const [d, setD] = useState<any>({ total: 0, rows: [] });
  const load = () => api.get(`/pages?q=${encodeURIComponent(q)}&category=${cat}`).then(setD);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, cat]);
  const put = (r: any, patch: any) => api.put("/pages", { path: r.path, category: r.category, hospital: r.hospital, health_centre: r.health_centre, paid: r.paid, ...patch }).then(load);
  const opt = (list: any[]) => list.map((x) => <option key={x.key} value={x.key}>{pick(x, lang)}</option>);
  return (
    <Panel title={T("Κατάλογος σελίδων", "Page catalogue")} sub={T(`${d.total} σελίδες. Η κατηγορία μπαίνει αυτόματα από τη διεύθυνση. Ό,τι αλλάξετε εδώ δεν ξαναγράφεται από το σύστημα.`, `${d.total} pages. The category comes from the address. What you change here is never overwritten by the system.`)}>
      <div className="row" style={{ marginBottom: 10 }}><input className="in" style={{ width: 300 }} placeholder={T("Αναζήτηση σε τίτλο ή διεύθυνση", "Search title or address")} value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="in" style={{ width: 240 }} value={cat} onChange={(e) => setCat(e.target.value)}><option value="">{T("Όλες οι κατηγορίες", "All categories")}</option>{opt(meta.categories)}</select></div>
      <Table limit={15} rows={d.rows} cols={[{ k: "path", label: T("Σελίδα", "Page"), fmt: (v, r) => <>{(lang === "el" ? r.title_el : r.title_en) || v}<span className="p">{v}</span></> },
        { k: "category", label: T("Κατηγορία", "Category"), sort: false, fmt: (v, r) => <select className="in" value={v} onChange={(e) => put(r, { category: e.target.value })}>{opt(meta.categories)}</select> },
        { k: "hospital", label: T("Νοσοκομείο", "Hospital"), sort: false, fmt: (v, r) => <select className="in" value={v || ""} onChange={(e) => put(r, { hospital: e.target.value || null })}><option value="">–</option>{opt(meta.hospitals)}</select> },
        { k: "paid", label: T("Επί πληρωμή", "Paid service"), sort: false, fmt: (v, r) => <input type="checkbox" checked={v} onChange={(e) => put(r, { paid: e.target.checked })} /> },
        { k: "manual", label: T("Ορίστηκε από", "Set by"), fmt: (v, r) => (v ? T("Χρήστη", "A person") : r.origin === "demo" ? "DEMO" : r.origin === "cms" ? "WordPress" : T("Κανόνα", "Rule")) }]} />
    </Panel>
  );
}

function Audit() {
  const T = useT(); const f = useFmt(); const [rows, setRows] = useState<any[]>([]);
  useEffect(() => { api.get("/audit?limit=300").then(setRows); }, []);
  return (
    <Panel title={T("Ημερολόγιο ελέγχου", "Audit log")} sub={T("Κάθε είσοδος, εξαγωγή, αναφορά και αλλαγή. Δεν σβήνεται και δεν αλλάζει.", "Every sign-in, export, report and change. It cannot be deleted or edited.")}>
      <Table limit={25} rows={rows} cols={[{ k: "at", label: T("Πότε", "When"), fmt: (v) => <span className="nowrap">{f.stamp(v)}</span> }, { k: "actor", label: T("Ποιος", "Who") }, { k: "action", label: T("Συμβάν", "Event"), fmt: (v) => <code>{v}</code> },
        { k: "entity", label: T("Αφορά", "About"), fmt: (v, r) => `${v}${r.entity_id ? " " + r.entity_id : ""}` }, { k: "detail", label: T("Λεπτομέρειες", "Detail"), sort: false, fmt: (v) => <span className="small muted" style={{ overflowWrap: "anywhere" }}>{v ? JSON.stringify(v) : ""}</span> }]} />
    </Panel>
  );
}

export function Admin() {
  const { user } = useApp();
  return (<>{user.perms.annotate && <Targets />}{user.perms.users && <Users />}{user.perms.annotate && <Pages />}{user.perms.audit && <Audit />}</>);
}

export function Help() {
  const T = useT(); const { meta } = useApp();
  const defs: [string, string, string, string][] = [
    ["Χρήστες", "Users", "Διαφορετικοί φυλλομετρητές που άνοιξαν την ιστοσελίδα. Το ίδιο άτομο σε κινητό και υπολογιστή μετρά δύο φορές.", "Distinct browsers that opened the site. The same person on a phone and a computer counts twice."],
    ["Επισκέψεις", "Sessions", "Μία επίσκεψη είναι μια συνεχόμενη περιήγηση. Τελειώνει μετά από 30 λεπτά αδράνειας.", "A session is one continuous visit. It ends after 30 minutes of inactivity."],
    ["Ποσοστό αλληλεπίδρασης", "Engagement rate", "Επισκέψεις που κράτησαν πάνω από 10 δευτερόλεπτα, είχαν δεύτερη σελίδα ή κάποια ενέργεια, ως ποσοστό του συνόλου.", "Sessions that lasted over 10 seconds, had a second page or an action, as a share of all sessions."],
    ["Αίτημα ραντεβού", "Appointment request", "Φόρμα ραντεβού που στάλθηκε από την ιστοσελίδα. Δεν σημαίνει ότι το ραντεβού κλείστηκε ή έγινε.", "An appointment form sent from the website. It does not mean the appointment was booked or kept."],
    ["CTR", "CTR", "Κλικ ως ποσοστό των εμφανίσεων στο Google.", "Clicks as a share of impressions on Google."],
    ["Μέση θέση", "Average position", "Η θέση της σελίδας στα αποτελέσματα του Google, κατά μέσο όρο. Μικρότερος αριθμός είναι καλύτερος.", "Where the page shows in Google results, on average. A lower number is better."],
    ["Δοκιμαστικά δεδομένα", "Demo data", "Αριθμοί που έφτιαξε το σύστημα για να φαίνονται οι οθόνες πριν συνδεθούν οι πηγές. Φέρουν πάντα την ένδειξη DEMO και σβήνονται μόλις έρθουν πραγματικά στοιχεία.", "Numbers made up by the system so the screens can be seen before the sources are connected. They always carry the DEMO label and are deleted once real figures arrive."],
    ["Δεν μετριέται", "Not measured", "Το στοιχείο δεν υπάρχει σε καμία συνδεδεμένη πηγή. Δεν εμφανίζεται μηδέν ούτε εκτίμηση.", "The figure exists in no connected source. Neither zero nor an estimate is shown."],
  ];
  const [docs, setDocs] = useState<any[] | null>(null);
  useEffect(() => { api.get("/docs-list").then(setDocs).catch(() => setDocs([])); }, []);
  const kb = (n: number) => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.round(n / 1024) + " KB";
  return (<>
    <Panel title={T("Εγχειρίδια", "Manuals")} sub={T("Ο οδηγός χρήστη και διαχειριστή, και το αρχείο ελέγχου αποδοχής (UAT).", "The user and administrator guide, and the acceptance-test workbook (UAT).")}>
      {docs && docs.length === 0 && <p className="muted">{T("Δεν υπάρχουν αρχεία.", "No files.")}</p>}
      <table><tbody>{(docs || []).map((d) => <tr key={d.name}><td><b>{T(d.el, d.en)}</b><div className="small muted">{d.name} · {kb(d.size)}</div></td>
        <td style={{ textAlign: "right" }}><a className="btn" href={`/api/docs-file/${d.name}`} download>{T("Κατεβάστε το αρχείο", "Download the file")}</a></td></tr>)}</tbody></table>
    </Panel>
    <Panel title={T("Πώς διαβάζονται οι δείκτες", "How to read the indicators")}>
      <table><tbody>{defs.map(([a, b, c, d]) => <tr key={a}><td style={{ width: 220 }}><b>{T(a, b)}</b></td><td>{T(c, d)}</td></tr>)}</tbody></table>
    </Panel>
    <Panel title={T("Προστασία δεδομένων", "Data protection")}>
      <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
        <li>{T("Το ePulse κρατά μόνο ημερήσια σύνολα. Δεν κρατά στοιχεία επισκέπτη, διευθύνσεις IP ή δεδομένα ασθενών.", "ePulse keeps daily totals only. It keeps no visitor identifiers, IP addresses or patient data.")}</li>
        <li>{T("Δεν στέλνει τίποτα σε διαφημιστικές πλατφόρμες. Από το Google Ads και το Meta μόνο διαβάζει.", "It sends nothing to advertising platforms. It only reads from Google Ads and Meta.")}</li>
        <li>{T("Δεν βγάζει συμπεράσματα για την υγεία κανενός επισκέπτη από τις σελίδες που είδε.", "It draws no conclusion about any visitor's health from the pages they viewed.")}</li>
        <li>{T("Όσα ακολουθούν παραμέτρους στη διεύθυνση (μετά το ?) απορρίπτονται πριν αποθηκευτεί οτιδήποτε.", "Anything after ? in an address is dropped before anything is stored.")}</li>
        <li>{T("Κάθε εξαγωγή και κάθε αναφορά καταγράφεται στο ημερολόγιο ελέγχου.", "Every export and every report is written to the audit log.")}</li>
      </ul>
    </Panel>
    <p className="note">ePulse {meta.version} · {T("Οργανισμός Κρατικών Υπηρεσιών Υγείας (ΟΚΥπΥ)", "State Health Services Organisation (SHSO)")}</p>
  </>);
}

export function Versions() {
  const T = useT(); const { meta, lang } = useApp(); const app = installed();
  return (<>
    <Panel title={T("Αυτή η συσκευή", "This device")} actions={<button className="btn pri" onClick={hardRefresh}>{T("Ανανέωση εφαρμογής", "Refresh the app")}</button>}>
      <p>{T("Έκδοση στη συσκευή", "Version on this device")}: <b>{APP_VERSION}</b> · {T("Έκδοση στον διακομιστή", "Version on the server")}: <b>{meta.version}</b> · {app ? T("Ανοίγει ως εφαρμογή", "Running as an app") : T("Ανοίγει στον φυλλομετρητή", "Running in the browser")}</p>
      <p className="note">{T("Η «Ανανέωση εφαρμογής» σβήνει ό,τι κράτησε η συσκευή από παλιότερη έκδοση και φορτώνει ξανά το ePulse από τον διακομιστή. Δεν σας αποσυνδέει και δεν αλλάζει δεδομένα.", "“Refresh the app” drops whatever the device kept from an older version and loads ePulse again from the server. It does not sign you out and changes no data.")}</p>
    </Panel>
    <Panel title={T("Το ePulse ως εφαρμογή στο κινητό", "ePulse as an app on your phone")}>
      <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
        <li><b>iPhone / iPad (Safari):</b> {T("πατήστε «Κοινή χρήση» και μετά «Προσθήκη στην οθόνη Αφετηρίας».", "tap Share, then “Add to Home Screen”.")}</li>
        <li><b>Android (Chrome):</b> {T("πατήστε το μενού με τις τρεις τελείες και μετά «Προσθήκη στην αρχική οθόνη» ή «Εγκατάσταση εφαρμογής».", "tap the three-dot menu, then “Add to Home screen” or “Install app”.")}</li>
      </ul>
      {!window.isSecureContext && <p className="note">{T("Η σύνδεση είναι απλό HTTP. Στο Android το εικονίδιο ανοίγει το ePulse μέσα στο Chrome μέχρι να ενεργοποιηθεί το HTTPS. Στο iPhone ανοίγει ήδη σε πλήρη οθόνη.", "The connection is plain HTTP. On Android the icon opens ePulse inside Chrome until HTTPS is switched on. On iPhone it already opens full screen.")}</p>}
    </Panel>
    <Panel title={T("Ιστορικό εκδόσεων", "Version log")}>
      {LOG.map((x) => <div key={x.v} className="ver"><h4>{x.v} <span className="muted">· {x.date}</span>{x.v === meta.version && <span className="chip green">{T("Τρέχουσα", "Current")}</span>}</h4>
        <ul>{x[lang as "el" | "en"].map((t, i) => <li key={i}>{t}</li>)}</ul></div>)}
    </Panel>
  </>);
}
