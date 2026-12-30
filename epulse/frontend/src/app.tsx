import { ReactNode, useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { AppCtx, emptyFilters, Filters, pick, preset, qs, useApp, useT } from "./ctx";
import { Admin, Help, Versions } from "./pages/Admin";
import { Insights, Reports } from "./pages/Insights";
import { MODULE_PAGES } from "./pages/Modules";
import { Sources } from "./pages/Sources";
import { Missing, PulseStrip, PwInput, Seg, useFmt } from "./ui";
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

const NAV: [string, string, string][] = [
  ["a", "Συνοπτική εικόνα", "Overview"], ["b", "Κοινό", "Audience"], ["c", "Υπηρεσίες υγείας", "Healthcare services"],
  ["d", "Ραντεβού και επικοινωνία", "Appointments and contact"], ["e", "Αναζήτηση Google", "Google search"], ["f", "Περιεχόμενο", "Content"],
  ["g", "Διαφήμιση", "Advertising"], ["h", "Έσοδα και ευκαιρίες", "Revenue and opportunity"], ["i", "Εμπειρία χρήστη", "User experience"],
  ["j", "Ευρήματα και προτάσεις", "Findings and recommendations"],
];
/** The menu: the ten analysis screens in four groups, by the question they answer. */
const GROUPS: [string, string, string[]][] = [
  ["Επισκόπηση", "Overview", ["a", "j"]], ["Κοινό και προβολή", "Audience and reach", ["b", "e", "g"]],
  ["Υπηρεσίες και ραντεβού", "Services and appointments", ["c", "d", "h"]], ["Περιεχόμενο και εμπειρία", "Content and experience", ["f", "i"]],
];
const SETTINGS = ["sources", "admin", "versions"];
const IC: Record<string, string> = {
  a: "M4 4h7v7H4zM13 4h7v4h-7zM13 11h7v9h-7zM4 14h7v6H4z", j: "M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z",
  b: "M16 19v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9.5 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM21 19v-1a4 4 0 0 0-3-3.9M15.5 3.2a3.5 3.5 0 0 1 0 6.6",
  e: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4", g: "M3 10v4l3 .5v-5zM6 9.5l11-5v15l-11-5M9 15.5V18a2 2 0 0 0 4 0v-.8M20 10v4",
  c: "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM12 8v8M8 12h8", d: "M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM3 10h18M8 3v4M16 3v4",
  h: "M4 18l5-5 4 3 7-8M15 8h5v5", f: "M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM14 3v5h5M9 13h6M9 17h6", i: "M5 4l5 15 2.5-6 6-2.5z",
  reports: "M6 3h9l4 4v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM8 17v-3M12 17v-6M16 17v-4", settings: "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01", menu: "M4 7h16M4 12h16M4 17h16",
};
const Icon = ({ k, size = 20 }: { k: string; size?: number }) => <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={IC[k]} /></svg>;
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
  useEffect(() => { if (route !== "a") return; api.get(`/module/a?${q}`).then((d) => setPulse(d.series.map((s: any) => s.sessions))).catch(() => setPulse([])); }, [filters.start, filters.end, route]);
  const mod = NAV.find((n) => n[0] === route);
  const titles: Record<string, [string, string, string, string]> = {
    reports: ["Αναφορές", "Reports", "Μηνιαία και τριμηνιαία αναφορά για τη Διοίκηση, σε PDF.", "Monthly and quarterly report for management, as PDF."],
    sources: ["Ρυθμίσεις", "Settings", "Από πού έρχονται τα στοιχεία, τι λείπει και τι χρειάζεται για να συνδεθεί.", "Where the figures come from, what is missing and what each connection needs."],
    admin: ["Ρυθμίσεις", "Settings", "Χρήστες, στόχοι, κατάλογος σελίδων και ημερολόγιο ελέγχου.", "Users, targets, page catalogue and audit log."],
    versions: ["Ρυθμίσεις", "Settings", "Τι άλλαξε σε κάθε έκδοση και πώς μπαίνει το ePulse στο κινητό.", "What changed in each version and how to put ePulse on a phone."],
    help: ["Εγχειρίδια", "Manuals", "Ο οδηγός, το αρχείο ελέγχου αποδοχής και τι σημαίνει κάθε δείκτης.", "The guide, the acceptance-test workbook and what each indicator means."],
  };
  const [live, setLive] = useState<string>(meta.version);
  useEffect(() => { const chk = () => { if (!document.hidden) fetch("/api/health", { cache: "no-store" }).then((r) => r.json()).then((h) => h.version && setLive(h.version)).catch(() => {}); };
    document.addEventListener("visibilitychange", chk); const t = setInterval(chk, 30 * 60 * 1000); return () => { document.removeEventListener("visibilitychange", chk); clearInterval(t); }; }, []);
  const title = mod ? T(mod[1], mod[2]) : T(titles[route]?.[0] || "", titles[route]?.[1] || "");
  const sub = mod ? T(...SUBS[route]) : T(titles[route]?.[2] || "", titles[route]?.[3] || "");
  const Page = mod && route !== "j" ? MODULE_PAGES[route] : null;
  const filtered = !!mod;
  const isAdmin = user.perms.users || user.perms.annotate;
  const tabs: [string, string, string][] = [["sources", "Πηγές δεδομένων", "Data sources"], ...(isAdmin ? [["admin", "Διαχείριση", "Administration"] as [string, string, string]] : []), ["versions", "Εκδόσεις", "Versions"]];
  // read-only management opens on the overview; the other screens stay one tap away
  const slim = user.roles.length === 1 && user.roles[0] === "management";
  const link = (k: string, label: string, icon = k, on = route === k) => <a key={k} href={"#/" + k} onClick={() => setMenu(false)} className={on ? "on" : ""} aria-current={on ? "page" : undefined}><Icon k={icon} />{label}</a>;
  const group = ([el, en, keys]: [string, string, string[]]) => <div key={el} role="group" aria-label={T(el, en)} style={{ display: "contents" }}><h3>{T(el, en)}</h3>{keys.map((k) => { const n = NAV.find((x) => x[0] === k)!; return link(k, T(n[1], n[2])); })}</div>;
  return (
    <div className="shell">
      <header className="topbar">
        <a href="#/a" className="tb-brand"><img src="/logo/epulse_logo.svg" alt="ePulse" /></a>
        <span className="tb-title">{title}</span>
      </header>
      {menu && <div className="scrim" onClick={() => setMenu(false)} />}
      <aside className={"side" + (menu ? " open" : "")} id="side-menu">
        <a className="brand" href="#/a"><img src="/logo/epulse_logo.svg" alt="ePulse" /></a>
        <nav className="nav" aria-label={T("Μενού", "Menu")}>
          {group(GROUPS[0])}
          {slim ? <details className="navmore" open={GROUPS.slice(1).some((g) => g[2].includes(route))}><summary>{T("Όλες οι οθόνες ανάλυσης", "All analysis screens")}</summary><div>{GROUPS.slice(1).map(group)}</div></details> : GROUPS.slice(1).map(group)}
          <h3>{T("Εργαλεία", "Tools")}</h3>
          {link("reports", T("Αναφορές", "Reports"))}
          {link("help", T("Εγχειρίδια", "Manuals"))}
          {link("sources", T("Ρυθμίσεις", "Settings"), "settings", SETTINGS.includes(route))}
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
        {meta.demo && <div className="demo"><b>{T("ΔΟΚΙΜΗ", "DEMO")}</b><span className="long">{T("Δοκιμαστικά δεδομένα. Δεν είναι μετρήσεις της ιστοσελίδας του ΟΚΥπΥ. Θα αντικατασταθούν μόλις συνδεθούν οι πηγές.", "Demo data. These are not measurements of the SHSO website. They are replaced as soon as the sources are connected.")}</span><span className="short">{T("Δοκιμαστικά δεδομένα, όχι πραγματικές μετρήσεις.", "Demo data, not real measurements.")}</span> <a href="#/sources">{T("Πηγές δεδομένων", "Data sources")}</a></div>}
        <div className="head">
          <div><h1>{title}</h1><p className="sub">{sub}</p></div>
          <div id="page-actions" />
          {route === "a" && <PulseStrip data={pulse} />}
        </div>
        {filtered && <FilterBar />}
        <div className="body">
          {SETTINGS.includes(route) && <div><Seg value={route} onChange={(k) => { location.hash = "#/" + k; }} options={tabs.map(([k, el, en]) => [k, T(el, en)])} /></div>}
          {Page ? <Page /> : route === "j" ? <Insights /> : route === "reports" ? <Reports /> : route === "sources" ? <Sources /> : route === "admin" ? <Admin /> : route === "versions" ? <Versions /> : <Help />}
        </div>
      </main>
      <nav className="tabbar" aria-label={T("Γρήγορη πλοήγηση", "Quick navigation")}>
        <a href="#/a" className={route === "a" ? "on" : ""}><Icon k="a" size={24} />{T("Εικόνα", "Overview")}</a>
        <a href="#/j" className={route === "j" ? "on" : ""}><Icon k="j" size={24} />{T("Ευρήματα", "Findings")}</a>
        <a href="#/reports" className={route === "reports" ? "on" : ""}><Icon k="reports" size={24} />{T("Αναφορές", "Reports")}</a>
        <button className={"menu-btn" + (menu || !["a", "j", "reports"].includes(route) ? " on" : "")} onClick={() => setMenu(!menu)} aria-expanded={menu} aria-controls="side-menu"><Icon k="menu" size={24} />{T("Μενού", "Menu")}</button>
      </nav>
    </div>
  );
}

function FilterBar() {
  const { meta, filters, setFilters, lang } = useApp(); const T = useT(); const f = useFmt();
  const [p, setP] = useState("month"); const [more, setMore] = useState(false);
  useEffect(() => { if (!more) return; const k = (e: KeyboardEvent) => e.key === "Escape" && setMore(false); addEventListener("keydown", k); return () => removeEventListener("keydown", k); }, [more]);
  const sel = (k: keyof Filters, name: string, all: string, opts: { key: string; label: string }[]) => (
    <label>{name}<select className={filters[k] ? "set" : ""} value={filters[k]} onChange={(e) => setFilters({ [k]: e.target.value } as any)}>
      <option value="">{all}</option>{opts.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
    </select></label>
  );
  const o = (list: any[]) => list.map((x) => ({ key: x.key, label: pick(x, lang) }));
  const active = (["category", "hospital", "health_centre", "district", "lang", "device", "channel", "campaign"] as (keyof Filters)[]).filter((k) => filters[k]).length;
  return (
    <div className="filters">
      <select value={p} onChange={(e) => { setP(e.target.value); if (e.target.value !== "custom") { const [start, end] = preset(e.target.value); setFilters({ start, end }); } else setMore(true); }} aria-label={T("Περίοδος", "Period")}>
        <option value="month">{T("Τελευταίος πλήρης μήνας", "Last whole month")}</option><option value="prev_month">{T("Προηγούμενος μήνας", "Month before last")}</option>
        <option value="7">{T("Τελευταίες 7 ημέρες", "Last 7 days")}</option><option value="28">{T("Τελευταίες 28 ημέρες", "Last 28 days")}</option><option value="90">{T("Τελευταίες 90 ημέρες", "Last 90 days")}</option>
        <option value="quarter">{T("Τελευταίο τρίμηνο", "Last quarter")}</option><option value="12m">{T("Τελευταίοι 12 μήνες", "Last 12 months")}</option><option value="ytd">{T("Από την αρχή του έτους", "Year to date")}</option><option value="custom">{T("Άλλη περίοδος", "Custom period")}</option>
      </select>
      <button className={"btn fbtn" + (active ? " set" : "")} onClick={() => setMore(!more)} aria-expanded={more} aria-haspopup="dialog">{T("Φίλτρα", "Filters")}{active > 0 ? ` (${active})` : ""}</button>
      <select className="cmp" value={filters.compare} onChange={(e) => setFilters({ compare: e.target.value })} aria-label={T("Σύγκριση", "Compare")}>
        <option value="prev">{T("Σύγκριση: προηγούμενη περίοδος", "Compare: previous period")}</option><option value="yoy">{T("Σύγκριση: ίδια περίοδος πέρσι", "Compare: same period last year")}</option><option value="none">{T("Χωρίς σύγκριση", "No comparison")}</option>
      </select>
      <span className="small muted bounds">{f.date(filters.start)} – {f.date(filters.end)}{meta.bounds.from && <> · {T("στοιχεία από", "figures from")} {f.date(meta.bounds.from)} {T("έως", "to")} {f.date(meta.bounds.to)}</>}</span>
      {more && <div className="sheet-scrim" onClick={() => setMore(false)} />}
      <div className={"more" + (more ? " open" : "")} role="dialog" aria-label={T("Φίλτρα", "Filters")}>
        <div className="sheet-head"><b>{T("Φίλτρα", "Filters")}</b><button className="btn pri" onClick={() => setMore(false)}>{T("Έτοιμο", "Done")}</button></div>
        <label>{T("Από", "From")}<input type="date" lang={lang === "el" ? "el-GR" : "en-GB"} value={filters.start} max={filters.end} onChange={(e) => { setP("custom"); e.target.value && setFilters({ start: e.target.value }); }} /></label>
        <label>{T("Έως", "To")}<input type="date" lang={lang === "el" ? "el-GR" : "en-GB"} value={filters.end} min={filters.start} onChange={(e) => { setP("custom"); e.target.value && setFilters({ end: e.target.value }); }} /></label>
        {sel("category", T("Κατηγορία", "Category"), T("Όλες οι κατηγορίες", "All categories"), o(meta.categories))}
        {sel("hospital", T("Νοσοκομείο", "Hospital"), T("Όλα τα νοσοκομεία", "All hospitals"), o(meta.hospitals))}
        {sel("health_centre", T("Κέντρο υγείας", "Health centre"), T("Όλα τα κέντρα υγείας", "All health centres"), o(meta.health_centres))}
        {sel("district", T("Επαρχία", "District"), T("Όλες οι επαρχίες", "All districts"), o(meta.districts))}
        {sel("lang", T("Γλώσσα σελίδας", "Page language"), T("Όλες οι γλώσσες", "All languages"), o(meta.langs))}
        {sel("device", T("Συσκευή", "Device"), T("Όλες οι συσκευές", "All devices"), o(meta.devices))}
        {sel("channel", T("Πηγή", "Source"), T("Όλες οι πηγές", "All sources"), o(meta.channels))}
        {sel("campaign", T("Εκστρατεία", "Campaign"), T("Όλες οι εκστρατείες", "All campaigns"), meta.campaigns.map((c: string) => ({ key: c, label: c })))}
        {active > 0 && <button className="btn link clear" onClick={() => setFilters({ category: "", hospital: "", health_centre: "", district: "", lang: "", device: "", channel: "", campaign: "" })}>{T("Καθαρισμός φίλτρων", "Clear filters")}</button>}
      </div>
    </div>
  );
}

/** Wraps a module page: loading, errors, the filters a table could not apply, what is missing, Excel. */
export function Frame({ m, mkey, children }: { m: { data: any; error: string; loading: boolean; q: string }; mkey: string; children: (d: any) => ReactNode }) {
  const T = useT(); const { user, meta } = useApp(); const f = useFmt();
  if (m.error) return <div className="panel err">{m.error}</div>;
  if (!m.data) return <div className="loading">{T("Φόρτωση…", "Loading…")}</div>;
  const lab: Record<string, [string, string]> = { category: ["κατηγορία", "category"], hospital: ["νοσοκομείο", "hospital"], health_centre: ["κέντρο υγείας", "health centre"], district: ["επαρχία", "district"], lang: ["γλώσσα", "language"], device: ["συσκευή", "device"], channel: ["πηγή", "source"], campaign: ["εκστρατεία", "campaign"] };
  return (
    <div className="grid" style={{ opacity: m.loading ? .55 : 1, transition: "opacity .15s" }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="small muted">
          {m.data.ignored?.length > 0 && <span className="chip medium" style={{ marginRight: 8 }}>{T("Φίλτρα που δεν εφαρμόζονται σε όλους τους πίνακες εδώ", "Filters that do not apply to every table here")}: {m.data.ignored.map((k: string) => T(...(lab[k] || [k, k]))).join(", ")}</span>}
          {m.data.demo && !meta.demo && <span className="chip medium">{T("Δοκιμαστικά δεδομένα", "Demo data")}</span>}
        </div>
        {user.perms.export && <a className="btn" href={`/api/module/${mkey}/xlsx?${m.q}`}>{T("Κατεβάστε σε Excel", "Download as Excel")}</a>}
      </div>
      {m.data.period?.fit === "months" && <div className="panel note-file" role="note">
        <b>{T("Εμφανίζονται οι ολόκληροι μήνες της περιόδου που έχουν αρχείο", "Showing the whole months of the period that have a file")}: {f.date(m.data.period.start)} – {f.date(m.data.period.end)}.</b>{" "}
        {T("Τα αρχεία δίνουν ένα σύνολο ανά μήνα, που δεν χωρίζεται σε ημέρες.", "The files hold one total per month, which cannot be split into days.")}
      </div>}
      {m.data.period?.fit === "none" && <div className="panel note-file" role="note">
        <b>{T("Η περίοδος δεν περιέχει ολόκληρο μήνα με αρχείο, γι' αυτό δεν εμφανίζονται ποσά.", "The period holds no whole month with a file, so no figures are shown.")}</b>{" "}
        {T("Τα αρχεία δίνουν ένα σύνολο ανά μήνα. Διαλέξτε «Τελευταίος πλήρης μήνας», «Τελευταίοι 12 μήνες» ή άλλη περίοδο με ολόκληρους μήνες.", "The files hold one total per month. Pick Last whole month, Last 12 months or another period of whole months.")}
      </div>}
      {m.data.period?.fit !== "none" && m.data.coverage?.file_months?.length > 0 && <div className="panel note-file" role="note">
        <b>{T("Στοιχεία από μηνιαίο αρχείο του Google Analytics", "Figures from a monthly Google Analytics file")}: {m.data.coverage.file_months.map((x: string) => `${x.slice(5, 7)}/${x.slice(0, 4)}`).join(", ")}.</b>{" "}
        {m.data.coverage.file_partial.length > 0
          ? T("Το αρχείο δίνει μόνο το σύνολο του μήνα. Διαλέξτε ολόκληρο τον μήνα για να δείτε σωστά ποσά.", "The file holds the month's total only. Pick the whole month to see correct figures.")
          : !m.data.coverage.detail && (m.data.coverage.channel_months?.length > 0
            ? T("Προβολές, χρήστες και χρόνος ανά σελίδα, και σύνολα ανά πηγή για τους μήνες που έχουν αρχείο πηγών. Συσκευές, τοποθεσία και ημερήσια πορεία δεν μετριούνται μέχρι να συνδεθεί το Google Analytics.", "Views, users and time per page, and totals per source for the months that have a sources file. Devices, location and the daily trend are not measured until Google Analytics is connected.")
            : T("Περιέχει προβολές, χρήστες και χρόνο ανά σελίδα. Επισκέψεις, πηγές, συσκευές και ημερήσια πορεία δεν μετριούνται μέχρι να συνδεθεί το Google Analytics.", "It holds views, users and time per page. Sessions, sources, devices and the daily trend are not measured until Google Analytics is connected."))}
      </div>}
      {children(m.data)}
      <Missing keys={m.data.missing} />
    </div>
  );
}
