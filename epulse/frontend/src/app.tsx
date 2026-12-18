import { ReactNode, useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { AppCtx, emptyFilters, Filters, pick, preset, qs, useApp, useT } from "./ctx";
import { Admin, Help, Versions } from "./pages/Admin";
import { Insights, Reports } from "./pages/Insights";
import { MODULE_PAGES } from "./pages/Modules";
import { Sources } from "./pages/Sources";
import { Missing, PulseStrip, PwInput, useFmt } from "./ui";
import { APP_VERSION, hardRefresh } from "./version";

const useHash = () => {
  const [h, set] = useState(location.hash.replace(/^#\/?/, "") || "a");
  useEffect(() => { const f = () => set(location.hash.replace(/^#\/?/, "") || "a"); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  return h;
};

export function App() {
  const [user, setUser] = useState<any>(undefined);
  const [meta, setMeta] = useState<any>(null);
  const [lang, setLangState] = useState<"el" | "en">("el");
  const [filters, setF] = useState<Filters>(emptyFilters());
  const load = useCallback(() => {
    api.get("/auth/me").then((u) => { setUser(u); setLangState(u.lang); return api.get("/meta").then(setMeta); })
      .catch((e) => { if (e.status === 403 && e.message === "PASSWORD_CHANGE") api.get("/auth/me").then(setUser).catch(() => setUser(null)); else setUser(null); });
  }, []);
  useEffect(load, [load]);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const setLang = (l: "el" | "en") => { setLangState(l); if (user) api.put("/auth/lang", { lang: l }).catch(() => {}); };
  const ctx = { user, meta, lang, setLang, filters, setFilters: (p: Partial<Filters>) => setF((f) => ({ ...f, ...p })), reload: load, signOut: () => api.post("/auth/logout").then(() => { setUser(null); setMeta(null); }) };
  if (user === undefined) return null;
  return (
    <AppCtx.Provider value={ctx}>
      {!user ? <Login onDone={load} /> : user.must_change ? <ChangePassword onDone={load} /> : !meta ? null : <Shell />}
    </AppCtx.Provider>
  );
}

function Art() {
  const T = useT();
  return (
    <div className="art">
      <img src="/logo/epulse_logo_white.svg" alt="ePulse" />
      <svg viewBox="0 0 800 160" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0,110H180l18-34 22 70 20-96 24 110 18-50H420l14-22 16 40 14-18H640l12-30 16 52 12-22H800" fill="none" stroke="#fff" strokeOpacity=".55" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        <circle cx="282" cy="110" r="5" fill="#8BC53F" />
      </svg>
      <div>
        <h1>{T("Τι κάνουν οι πολίτες στην ιστοσελίδα του ΟΚΥπΥ, και τι σημαίνει αυτό για τις υπηρεσίες μας.", "What people do on the SHSO website, and what it means for our services.")}</h1>
        <p>{T("Μόνο συγκεντρωτικά στοιχεία. Κανένα δεδομένο ασθενούς.", "Aggregated figures only. No patient data.")}</p>
      </div>
    </div>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const T = useT(); const { lang, setLang } = useApp();
  const [mode, setMode] = useState<any>(null); const [u, setU] = useState(""); const [p, setP] = useState(""); const [err, setErr] = useState("");
  useEffect(() => { api.get("/auth/mode").then(setMode); }, []);
  const go = (e: any) => { e.preventDefault(); setErr(""); api.post("/auth/login", { username: u, password: p }).then(onDone).catch((x) => setErr(x.status === 401 ? T("Λάθος όνομα χρήστη ή κωδικός, ή ο λογαριασμός είναι κλειδωμένος για λίγα λεπτά.", "Wrong user name or password, or the account is locked for a few minutes.") : x.message)); };
  return (
    <div className="login">
      <Art />
      <div className="box"><div>
        <img src="/logo/epulse_logo.svg" alt="ePulse" style={{ height: 44, justifySelf: "start" }} />
        <div><h1 style={{ fontSize: 22 }}>{T("Είσοδος", "Sign in")}</h1><p className="muted">{T("Ανάλυση ιστοσελίδας ΟΚΥπΥ", "SHSO website intelligence")}</p></div>
        {mode?.mode === "dev" ? (
          <div className="form">
            <p className="small muted">{T("Περιβάλλον ανάπτυξης: διαλέξτε ρόλο.", "Development environment: pick a role.")}</p>
            {mode.users.map((x: any) => <button key={x.username} className="btn" onClick={() => api.post("/auth/dev-login", { username: x.username }).then(onDone)}>{x.name} <span className="muted">· {x.roles.join(", ")}</span></button>)}
          </div>
        ) : (
          <form className="form" onSubmit={go}>
            <label>{T("Όνομα χρήστη", "User name")}<input value={u} onChange={(e) => setU(e.target.value)} autoFocus autoComplete="username" /></label>
            <label>{T("Κωδικός", "Password")}<PwInput value={p} onChange={setP} autoComplete="current-password" /></label>
            {err && <div className="err small">{err}</div>}
            <button className="btn pri" style={{ justifyContent: "center" }}>{T("Είσοδος", "Sign in")}</button>
          </form>
        )}
        <div className="row small"><button className="btn link" onClick={() => setLang(lang === "el" ? "en" : "el")}>{lang === "el" ? "English" : "Ελληνικά"}</button></div>
        <img src="/logo/okypy_logo_full.png" alt="ΟΚΥπΥ" style={{ height: 54, justifySelf: "start", marginTop: 12 }} />
      </div></div>
    </div>
  );
}

function ChangePassword({ onDone }: { onDone: () => void }) {
  const T = useT(); const [cur, setCur] = useState(""); const [a, setA] = useState(""); const [b, setB] = useState(""); const [err, setErr] = useState("");
  const go = (e: any) => { e.preventDefault(); if (a !== b) return setErr(T("Οι δύο νέοι κωδικοί διαφέρουν.", "The two new passwords differ.")); api.post("/auth/password", { current: cur, new: a }).then(onDone).catch((x) => setErr(x.message)); };
  return (
    <div className="login"><Art /><div className="box"><div>
      <h1 style={{ fontSize: 22 }}>{T("Ορίστε δικό σας κωδικό", "Set your own password")}</h1>
      <p className="muted">{T("Ο προσωρινός κωδικός ισχύει μόνο για την πρώτη είσοδο.", "The temporary password works for the first sign-in only.")}</p>
      <form className="form" onSubmit={go}>
        <label>{T("Προσωρινός κωδικός", "Temporary password")}<PwInput value={cur} onChange={setCur} autoFocus /></label>
        <label>{T("Νέος κωδικός", "New password")}<PwInput value={a} onChange={setA} autoComplete="new-password" /></label>
        <label>{T("Νέος κωδικός, ξανά", "New password, again")}<PwInput value={b} onChange={setB} autoComplete="new-password" /></label>
        {err && <div className="err small">{err}</div>}
        <button className="btn pri" style={{ justifyContent: "center" }}>{T("Αποθήκευση", "Save")}</button>
      </form>
    </div></div></div>
  );
}

const NAV: [string, string, string, string][] = [
  ["a", "A", "Συνοπτική εικόνα", "Executive dashboard"], ["b", "B", "Κοινό", "Audience"], ["c", "C", "Υπηρεσίες υγείας", "Healthcare services"],
  ["d", "D", "Ραντεβού και επικοινωνία", "Appointments and contact"], ["e", "E", "Αναζήτηση Google", "Google search"], ["f", "F", "Περιεχόμενο", "Content"],
  ["g", "G", "Διαφήμιση", "Advertising"], ["h", "H", "Έσοδα και ευκαιρίες", "Revenue and opportunity"], ["i", "I", "Εμπειρία χρήστη", "User experience"],
  ["j", "J", "Ευρήματα και προτάσεις", "Findings and recommendations"],
];
const SUBS: Record<string, [string, string]> = {
  a: ["Η εικόνα της περιόδου με μια ματιά.", "The period at a glance."], b: ["Ποιοι επισκέπτονται την ιστοσελίδα, από πού και πότε.", "Who visits the website, from where and when."],
  c: ["Ενδιαφέρον και ενέργειες ανά υπηρεσία, νοσοκομείο και κέντρο υγείας.", "Interest and actions per service, hospital and health centre."],
  d: ["Από την αναζήτηση ιατρού ως το αίτημα ραντεβού.", "From doctor search to the appointment request."], e: ["Πώς βρίσκουν τον ΟΚΥπΥ στο Google.", "How people find SHSO on Google."],
  f: ["Τι διαβάζεται και τι όχι.", "What gets read and what does not."], g: ["Τι αποδίδουν οι εκστρατείες σε Google και Meta.", "What the Google and Meta campaigns deliver."],
  h: ["Ενδιαφέρον για υπηρεσίες επί πληρωμή. Έσοδα μόνο όταν συνδεθούν οικονομικά στοιχεία.", "Interest in paid services. Revenue only once financial data is connected."],
  i: ["Τι δυσκολεύει τον επισκέπτη και τι να διορθωθεί πρώτα.", "What gets in the visitor's way and what to fix first."],
  j: ["Τι δείχνουν τα στοιχεία και τι προτείνεται, με τεκμήρια.", "What the figures show and what is proposed, with evidence."],
};

function Shell() {
  const { user, meta, lang, setLang, signOut, filters } = useApp(); const T = useT(); const route = useHash();
  const [pulse, setPulse] = useState<number[]>([]);
  const [menu, setMenu] = useState(false);
  useEffect(() => { setMenu(false); }, [route]);
  useEffect(() => { if (!menu) return; const k = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false); addEventListener("keydown", k); return () => removeEventListener("keydown", k); }, [menu]);
  const q = qs(filters, lang);
  useEffect(() => { api.get(`/module/a?${q}`).then((d) => setPulse(d.series.map((s: any) => s.sessions))).catch(() => setPulse([])); }, [filters.start, filters.end]);
  const extra: [string, string, string, boolean][] = [["reports", "Αναφορές", "Reports", true], ["sources", "Πηγές δεδομένων", "Data sources", true], ["admin", "Διαχείριση", "Administration", user.perms.users || user.perms.annotate], ["help", "Εγχειρίδια", "Manuals", true], ["versions", "Εκδόσεις", "Versions", true]];
  const mod = NAV.find((n) => n[0] === route);
  const titles: Record<string, [string, string, string, string]> = {
    reports: ["Αναφορές", "Reports", "Μηνιαία και τριμηνιαία αναφορά για τη Διοίκηση, σε PDF.", "Monthly and quarterly report for management, as PDF."],
    sources: ["Πηγές δεδομένων", "Data sources", "Από πού έρχονται τα στοιχεία, τι λείπει και τι χρειάζεται για να συνδεθεί.", "Where the figures come from, what is missing and what each connection needs."],
    admin: ["Διαχείριση", "Administration", "Χρήστες, στόχοι, κατάλογος σελίδων και ημερολόγιο ελέγχου.", "Users, targets, page catalogue and audit log."],
    help: ["Εγχειρίδια", "Manuals", "Ο οδηγός, το αρχείο ελέγχου αποδοχής και τι σημαίνει κάθε δείκτης.", "The guide, the acceptance-test workbook and what each indicator means."],
  };
  titles.versions = ["Εκδόσεις", "Versions", "Τι άλλαξε σε κάθε έκδοση και πώς μπαίνει το ePulse στο κινητό.", "What changed in each version and how to put ePulse on a phone."];
  const [live, setLive] = useState<string>(meta.version);
  useEffect(() => { const chk = () => { if (!document.hidden) fetch("/api/health", { cache: "no-store" }).then((r) => r.json()).then((h) => h.version && setLive(h.version)).catch(() => {}); };
    document.addEventListener("visibilitychange", chk); const t = setInterval(chk, 30 * 60 * 1000); return () => { document.removeEventListener("visibilitychange", chk); clearInterval(t); }; }, []);
  const title = mod ? T(mod[2], mod[3]) : T(titles[route]?.[0] || "", titles[route]?.[1] || "");
  const sub = mod ? T(...SUBS[route]) : T(titles[route]?.[2] || "", titles[route]?.[3] || "");
  const Page = mod && route !== "j" ? MODULE_PAGES[route] : null;
  const filtered = !!mod;
  return (
    <div className="shell">
      <header className="topbar">
        <button className="menu-btn" onClick={() => setMenu(!menu)} aria-label={T("Μενού", "Menu")} aria-expanded={menu} aria-controls="side-menu">
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">{menu ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
        </button>
        <a href="#/a" className="tb-brand"><img src="/logo/epulse_logo.svg" alt="ePulse" /></a>
        <span className="tb-title">{mod ? mod[1] : ""}</span>
      </header>
      {menu && <div className="scrim" onClick={() => setMenu(false)} />}
      <aside className={"side" + (menu ? " open" : "")} id="side-menu">
        <a className="brand" href="#/a"><img src="/logo/epulse_logo.svg" alt="ePulse" /></a>
        <nav className="nav">
          <h3>{T("Ανάλυση", "Analysis")}</h3>
          {NAV.map(([k, tag, el, en]) => <a key={k} href={"#/" + k} onClick={() => setMenu(false)} className={route === k ? "on" : ""}><span className="tag">{tag}</span>{T(el, en)}</a>)}
          <h3>{T("Εργαλεία", "Tools")}</h3>
          {extra.filter((x) => x[3]).map(([k, el, en]) => <a key={k} href={"#/" + k} onClick={() => setMenu(false)} className={route === k ? "on" : ""}>{T(el, en)}</a>)}
        </nav>
        <div className="foot">
          <div><b>{user.name}</b><div className="muted">{user.roles.map((r: string) => pick(meta.roles.find((x: any) => x.key === r), lang)).join(", ")}</div></div>
          <div className="row"><button className="btn link" onClick={() => setLang(lang === "el" ? "en" : "el")}>{lang === "el" ? "English" : "Ελληνικά"}</button><button className="btn link" onClick={signOut}>{T("Έξοδος", "Sign out")}</button></div>
          <div className="row"><a className="btn link" href="#/versions">{T("Έκδοση", "Version")} {APP_VERSION}</a><button className="btn link" onClick={hardRefresh}>{T("Ανανέωση εφαρμογής", "Refresh the app")}</button></div>
          <img src="/logo/okypy_logo_full.png" alt="ΟΚΥπΥ" />
        </div>
      </aside>
      <main className="main">
        {live !== APP_VERSION && <div className="update" role="status"><span>{T(`Υπάρχει νέα έκδοση του ePulse (${live}). Η συσκευή δείχνει την ${APP_VERSION}.`, `A new version of ePulse is available (${live}). This device shows ${APP_VERSION}.`)}</span><button className="btn" onClick={hardRefresh}>{T("Ανανέωση εφαρμογής", "Refresh the app")}</button></div>}
        {meta.demo && <div className="demo"><b>DEMO</b><span className="long">{T("Δοκιμαστικά δεδομένα. Δεν είναι μετρήσεις της ιστοσελίδας του ΟΚΥπΥ. Θα αντικατασταθούν μόλις συνδεθούν οι πηγές.", "Demo data. These are not measurements of the SHSO website. They are replaced as soon as the sources are connected.")}</span><span className="short">{T("Δοκιμαστικά δεδομένα, όχι πραγματικές μετρήσεις.", "Demo data, not real measurements.")}</span> <a href="#/sources">{T("Πηγές δεδομένων", "Data sources")}</a></div>}
        <div className="head">
          <div><h1>{title}</h1><p className="sub">{sub}</p></div>
          <div id="page-actions" />
          <PulseStrip data={pulse} />
        </div>
        {filtered && <FilterBar />}
        <div className="body">
          {Page ? <Page /> : route === "j" ? <Insights /> : route === "reports" ? <Reports /> : route === "sources" ? <Sources /> : route === "admin" ? <Admin /> : route === "versions" ? <Versions /> : <Help />}
        </div>
        <div className="accent" />
      </main>
    </div>
  );
}

function FilterBar() {
  const { meta, filters, setFilters, lang } = useApp(); const T = useT(); const f = useFmt();
  const [p, setP] = useState("month"); const [more, setMore] = useState(false);
  const sel = (k: keyof Filters, all: string, opts: { key: string; label: string }[]) => (
    <select className={filters[k] ? "set" : ""} value={filters[k]} onChange={(e) => setFilters({ [k]: e.target.value } as any)} aria-label={all}>
      <option value="">{all}</option>{opts.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
    </select>
  );
  const o = (list: any[]) => list.map((x) => ({ key: x.key, label: pick(x, lang) }));
  const active = (["category", "hospital", "health_centre", "district", "lang", "device", "channel", "campaign"] as (keyof Filters)[]).filter((k) => filters[k]).length;
  return (
    <div className="filters">
      <select value={p} onChange={(e) => { setP(e.target.value); if (e.target.value !== "custom") { const [start, end] = preset(e.target.value); setFilters({ start, end }); } }} aria-label={T("Περίοδος", "Period")}>
        <option value="month">{T("Τελευταίος πλήρης μήνας", "Last whole month")}</option><option value="prev_month">{T("Προηγούμενος μήνας", "Month before last")}</option>
        <option value="7">{T("Τελευταίες 7 ημέρες", "Last 7 days")}</option><option value="28">{T("Τελευταίες 28 ημέρες", "Last 28 days")}</option><option value="90">{T("Τελευταίες 90 ημέρες", "Last 90 days")}</option>
        <option value="quarter">{T("Τελευταίο τρίμηνο", "Last quarter")}</option><option value="12m">{T("Τελευταίοι 12 μήνες", "Last 12 months")}</option><option value="ytd">{T("Από την αρχή του έτους", "Year to date")}</option><option value="custom">{T("Άλλη περίοδος", "Custom period")}</option>
      </select>
      <button className={"btn fbtn" + (active ? " set" : "")} onClick={() => setMore(!more)} aria-expanded={more}>{T("Φίλτρα", "Filters")}{active > 0 ? ` (${active})` : ""}</button>
      <div className={"more" + (more ? " open" : "")}>
      <input type="date" value={filters.start} max={filters.end} onChange={(e) => { setP("custom"); e.target.value && setFilters({ start: e.target.value }); }} aria-label={T("Από", "From")} />
      <input type="date" value={filters.end} min={filters.start} onChange={(e) => { setP("custom"); e.target.value && setFilters({ end: e.target.value }); }} aria-label={T("Έως", "To")} />
      <select value={filters.compare} onChange={(e) => setFilters({ compare: e.target.value })} aria-label={T("Σύγκριση", "Compare")}>
        <option value="prev">{T("Σύγκριση: προηγούμενη περίοδος", "Compare: previous period")}</option><option value="yoy">{T("Σύγκριση: ίδια περίοδος πέρσι", "Compare: same period last year")}</option><option value="none">{T("Χωρίς σύγκριση", "No comparison")}</option>
      </select>
      <span className="sep" />
      {sel("category", T("Όλες οι κατηγορίες", "All categories"), o(meta.categories))}
      {sel("hospital", T("Όλα τα νοσοκομεία", "All hospitals"), o(meta.hospitals))}
      {sel("health_centre", T("Όλα τα κέντρα υγείας", "All health centres"), o(meta.health_centres))}
      {sel("district", T("Όλες οι επαρχίες", "All districts"), o(meta.districts))}
      {sel("lang", T("Όλες οι γλώσσες", "All languages"), o(meta.langs))}
      {sel("device", T("Όλες οι συσκευές", "All devices"), o(meta.devices))}
      {sel("channel", T("Όλες οι πηγές", "All sources"), o(meta.channels))}
      {sel("campaign", T("Όλες οι εκστρατείες", "All campaigns"), meta.campaigns.map((c: string) => ({ key: c, label: c })))}
      {active > 0 && <button className="btn link small" onClick={() => setFilters({ category: "", hospital: "", health_centre: "", district: "", lang: "", device: "", channel: "", campaign: "" })}>{T("Καθαρισμός φίλτρων", "Clear filters")}</button>}
      {meta.bounds.from && <span className="small muted" style={{ marginLeft: "auto" }}>{T("Στοιχεία", "Figures")}: {f.date(meta.bounds.from)} – {f.date(meta.bounds.to)}</span>}
      </div>
    </div>
  );
}

/** Wraps a module page: loading, errors, the filters a table could not apply, what is missing, Excel. */
export function Frame({ m, mkey, children }: { m: { data: any; error: string; loading: boolean; q: string }; mkey: string; children: (d: any) => ReactNode }) {
  const T = useT(); const { user } = useApp();
  if (m.error) return <div className="panel err">{m.error}</div>;
  if (!m.data) return <div className="loading">{T("Φόρτωση…", "Loading…")}</div>;
  const lab: Record<string, [string, string]> = { category: ["κατηγορία", "category"], hospital: ["νοσοκομείο", "hospital"], health_centre: ["κέντρο υγείας", "health centre"], district: ["επαρχία", "district"], lang: ["γλώσσα", "language"], device: ["συσκευή", "device"], channel: ["πηγή", "source"], campaign: ["εκστρατεία", "campaign"] };
  return (
    <div className="grid" style={{ opacity: m.loading ? .55 : 1, transition: "opacity .15s" }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="small muted">
          {m.data.ignored?.length > 0 && <span className="chip medium" style={{ marginRight: 8 }}>{T("Φίλτρα που δεν εφαρμόζονται σε όλους τους πίνακες εδώ", "Filters that do not apply to every table here")}: {m.data.ignored.map((k: string) => T(...(lab[k] || [k, k]))).join(", ")}</span>}
          {m.data.demo && <span className="chip medium">{T("Δοκιμαστικά δεδομένα", "Demo data")}</span>}
        </div>
        {user.perms.export && <a className="btn" href={`/api/module/${mkey}/xlsx?${m.q}`}>{T("Κατεβάστε σε Excel", "Download as Excel")}</a>}
      </div>
      {m.data.coverage?.file_months?.length > 0 && <div className="panel note-file" role="note">
        <b>{T("Στοιχεία από μηνιαίο αρχείο του Google Analytics", "Figures from a monthly Google Analytics file")}: {m.data.coverage.file_months.map((x: string) => `${x.slice(5, 7)}/${x.slice(0, 4)}`).join(", ")}.</b>{" "}
        {m.data.coverage.file_partial.length > 0
          ? T("Το αρχείο δίνει μόνο το σύνολο του μήνα. Διαλέξτε ολόκληρο τον μήνα για να δείτε σωστά ποσά.", "The file holds the month's total only. Pick the whole month to see correct figures.")
          : !m.data.coverage.detail && T("Περιέχει προβολές, χρήστες και χρόνο ανά σελίδα. Επισκέψεις, πηγές, συσκευές και ημερήσια πορεία δεν μετριούνται μέχρι να συνδεθεί το Google Analytics.", "It holds views, users and time per page. Sessions, sources, devices and the daily trend are not measured until Google Analytics is connected.")}
      </div>}
      {children(m.data)}
      <Missing keys={m.data.missing} />
    </div>
  );
}
