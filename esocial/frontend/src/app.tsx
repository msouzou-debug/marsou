import type React from "react";
import { Component, Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { AppCtx, Ctx, Lang, fmtDay } from "./ctx";
import { ICON } from "./ui";
import { Overview } from "./pages/Overview";
import { Calendar } from "./pages/Calendar";
import { Compose } from "./pages/Compose";
import { Approvals } from "./pages/Approvals";
import { Library } from "./pages/Library";
import { Campaigns } from "./pages/Campaigns";
import { Ideas } from "./pages/Ideas";
import { Admin } from "./pages/Admin";
import { Stats } from "./pages/Stats";
import { Inbox, Listening } from "./pages/Inbox";
import { Spokes } from "./pages/Spokes";
import { Events } from "./pages/Events";
import { Help, HELP } from "./pages/Help";
import { Modal, setAsker } from "./ui";

const parse = () => { const [view = "overview", arg, arg2] = location.hash.replace(/^#\/?/, "").split("/"); return { view: view || "overview", arg, arg2 }; };
export const go = (path: string) => { location.hash = "#/" + path; };

function Login({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
  const [mode, setMode] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const L = (el: string, en: string) => lang === "en" ? en : el;
  useEffect(() => { api.get("/auth/mode").then(setMode).catch(() => setMsg(L("Ο διακομιστής δεν απαντά.", "The server is not responding."))); }, []);
  return <main className="login"><div className="card stack">
    <img src="/logo/esocial_logo.svg" alt="eSocial" style={{ height: 48, alignSelf: "flex-start" }} />
    <div className="row"><h1>{L("Σύνδεση", "Sign in")}</h1><span className="sp" /><LangSwitch lang={lang} setLang={setLang} /></div>
    {msg && <div className="box err" role="alert">{msg}</div>}
    {mode?.mode === "entra" && <a className="btn p" href="/api/auth/login">{L("Σύνδεση με λογαριασμό ΟΚΥπΥ (Microsoft)", "Sign in with your SHSO account (Microsoft)")}</a>}
    {mode?.mode === "ldap" && <form className="stack" onSubmit={async e => {
      e.preventDefault(); setMsg(""); const f = new FormData(e.currentTarget);
      try { await api.post("/auth/login", { username: f.get("username"), password: f.get("password") }); location.reload(); }
      catch (x: any) { setMsg(x.status === 503 ? L("Ο κατάλογος χρηστών δεν απαντά. Δοκιμάστε ξανά σε λίγο.", "The user directory is not answering. Try again in a moment.")
        : L("Λάθος όνομα χρήστη ή κωδικός, ή ο λογαριασμός είναι κλειδωμένος για λίγα λεπτά.", "Wrong user name or password, or the account is locked for a few minutes.")); }
    }}>
      <p className="muted" style={{ margin: 0 }}>{mode.ad ? L("Συνδεθείτε με το όνομα χρήστη και τον κωδικό που έχετε στα Windows.", "Sign in with your Windows user name and password.")
        : L("Συνδεθείτε με το όνομα χρήστη και τον κωδικό που σας έδωσε ο διαχειριστής του eSocial.", "Sign in with the user name and password the eSocial administrator gave you.")}</p>
      <label className="f" style={{ margin: 0 }}>{L("Όνομα χρήστη", "User name")}<input className="w" type="text" name="username" autoComplete="username" autoCapitalize="off" spellCheck={false} required style={{ display: "block", marginTop: 4 }} /></label>
      <label className="f" style={{ margin: 0 }}>{L("Κωδικός", "Password")}<PwInput L={L} name="password" autoComplete="current-password" required /></label>
      <button className="btn p">{L("Σύνδεση", "Sign in")}</button>
    </form>}
    {mode?.mode === "dev" && <>
      <div className="box warn">{L("Περιβάλλον δοκιμών: επιλέξτε χρήστη. Στην παραγωγή η σύνδεση γίνεται με όνομα χρήστη και κωδικό.", "Test environment: pick a user. In production you sign in with a user name and password.")}</div>
      {mode.users.map((u: any) => <button key={u.email} className="btn" style={{ justifyContent: "space-between", whiteSpace: "normal", textAlign: "left" }}
        onClick={() => api.post("/auth/dev-login", { email: u.email }).then(() => location.reload())}>
        <span>{u.name}</span><span className="muted small">{u.roles.join(", ")}</span></button>)}
    </>}
  </div></main>;
}

function PwInput({ L, ...props }: { L: (el: string, en: string) => string } & React.InputHTMLAttributes<HTMLInputElement>) {
  const [show, setShow] = useState(false);
  return <span className="pw">
    <input className="w" type={show ? "text" : "password"} {...props} />
    <button type="button" aria-pressed={show} onClick={() => setShow(!show)} aria-label={show ? L("Απόκρυψη κωδικού", "Hide password") : L("Εμφάνιση κωδικού", "Show password")} title={show ? L("Απόκρυψη κωδικού", "Hide password") : L("Εμφάνιση κωδικού", "Show password")}>
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />{show && <path d="M4 4l16 16" />}</svg>
    </button></span>;
}

function PasswordForm({ L, forced, onDone, onCancel }: { L: (el: string, en: string) => string; forced?: boolean; onDone: () => void; onCancel?: () => void }) {
  const [msg, setMsg] = useState("");
  const [min, setMin] = useState(8);
  useEffect(() => { api.get("/auth/mode").then((m: any) => m.pw_min && setMin(m.pw_min)).catch(() => { }); }, []);
  return <form className="stack" onSubmit={async e => {
    e.preventDefault(); setMsg(""); const f = new FormData(e.currentTarget);
    if (f.get("new") !== f.get("again")) { setMsg(L("Οι δύο νέοι κωδικοί διαφέρουν.", "The two new passwords differ.")); return; }
    try { await api.post("/auth/password", { current: f.get("current"), new: f.get("new") }); onDone(); }
    catch (x: any) { setMsg(x.status === 403 ? L("Ο τρέχων κωδικός είναι λάθος.", "The current password is wrong.")
      : L(`Ο νέος κωδικός θέλει τουλάχιστον ${min} χαρακτήρες και πρέπει να διαφέρει από τον τρέχοντα.`, `The new password needs at least ${min} characters and must differ from the current one.`)); }
  }}>
    {forced && <p className="muted" style={{ margin: 0 }}>{L("Ο κωδικός που σας δόθηκε είναι προσωρινός. Ορίστε τον δικό σας για να συνεχίσετε.", "The password you were given is temporary. Set your own to continue.")}</p>}
    {msg && <div className="box err" role="alert">{msg}</div>}
    <label className="f" style={{ margin: 0 }}>{forced ? L("Προσωρινός κωδικός", "Temporary password") : L("Τρέχων κωδικός", "Current password")}<PwInput L={L} name="current" autoComplete="current-password" required /></label>
    <label className="f" style={{ margin: 0 }}>{L(`Νέος κωδικός (τουλάχιστον ${min} χαρακτήρες)`, `New password (at least ${min} characters)`)}<PwInput L={L} name="new" autoComplete="new-password" required minLength={min} /></label>
    <label className="f" style={{ margin: 0 }}>{L("Νέος κωδικός ξανά", "New password again")}<PwInput L={L} name="again" autoComplete="new-password" required minLength={min} /></label>
    <div className="row"><span className="sp" />{onCancel && <button type="button" className="btn" onClick={onCancel}>{L("Ακύρωση", "Cancel")}</button>}<button className="btn p">{L("Αλλαγή κωδικού", "Change password")}</button></div>
  </form>;
}

function LangSwitch({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
  return <div className="seg" role="group" aria-label="Γλώσσα / Language">
    <button aria-pressed={lang === "el"} onClick={() => setLang("el")} lang="el">ΕΛ</button>
    <button aria-pressed={lang === "en"} onClick={() => setLang("en")} lang="en">EN</button>
  </div>;
}

/** If a screen fails while drawing, the user sees what happened and a way on, not an empty page. */
class Guard extends Component<{ lang: string; children: React.ReactNode }, { bad: boolean }> {
  state = { bad: false };
  static getDerivedStateFromError() { return { bad: true }; }
  componentDidCatch(e: unknown) { console.error(e); }
  render() {
    if (!this.state.bad) return this.props.children;
    const el = this.props.lang !== "en";
    return <div className="card stack" role="alert"><b>{el ? "Η οθόνη δεν μπόρεσε να εμφανιστεί." : "This screen could not be shown."}</b>
      <span>{el ? "Ό,τι αποθηκεύσατε έχει κρατηθεί. Πατήστε «Ανανέωση» για να συνεχίσετε και, αν επαναληφθεί, ενημερώστε τον διαχειριστή." : "What you saved has been kept. Click “Reload” to carry on and, if it happens again, tell the administrator."}</span>
      <div><button className="btn p" onClick={() => location.reload()}>{el ? "Ανανέωση" : "Reload"}</button></div></div>;
  }
}

export function App() {
  const [route, setRoute] = useState(parse());
  const [meta, setMeta] = useState<any>(undefined); // undefined = loading, null = signed out
  const [lang, setLangState] = useState<Lang>((localStorage.getItem("esocial.lang") as Lang) || "el");
  const [toastMsg, setToastMsg] = useState("");
  const [drawer, setDrawer] = useState(false);
  const [reviewCount, setReviewCount] = useState(0);
  const [inboxCount, setInboxCount] = useState<any>({});
  const [helpOpen, setHelpOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const [ver, setVer] = useState<any>(null);
  const [verOpen, setVerOpen] = useState(false);
  const [userOpen, setUserOpen] = useState(false);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const [asking, setAsking] = useState<{ text: string; done: (ok: boolean) => void } | null>(null);
  useEffect(() => { setAsker(text => new Promise<boolean>(done => setAsking({ text, done }))); }, []);
  const answer = (ok: boolean) => { asking?.done(ok); setAsking(null); };
  const timer = useRef<any>();

  useEffect(() => { const f = () => { setRoute(parse()); setDrawer(false); setUserOpen(false); window.scrollTo(0, 0); }; window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);

  const reloadMeta = useCallback(async () => {
    try { const m = await api.get("/meta"); setMeta(m); if (!localStorage.getItem("esocial.lang")) setLangState(m.me.lang); }
    catch (e: any) { setMeta(e?.status === 403 && e?.detail === "PASSWORD_CHANGE" ? "pw" : null); }
  }, []);
  useEffect(() => { reloadMeta(); }, []);
  useEffect(() => { if (meta && meta !== "pw") api.get("/posts?status=review").then((p: any[]) => setReviewCount(p.length)).catch(() => { }); }, [meta, route]);
  useEffect(() => { if (meta && meta !== "pw") api.get("/inbox/count").then(setInboxCount).catch(() => { }); }, [meta, route]);

  const setLang = (l: Lang) => { setLangState(l); localStorage.setItem("esocial.lang", l); if (meta && meta !== "pw") api.put("/auth/lang", { lang: l }).catch(() => { }); };
  useEffect(() => { if (meta && meta !== "pw") api.get("/version").then(setVer).catch(() => { }); }, [meta]);
  // The address of the app itself. On plain http the browser's clipboard is not available, so an older way is tried, and if that fails the address is shown to copy by hand.
  const share = async () => {
    const url = location.origin + "/";
    let ok = false;
    try { await navigator.clipboard.writeText(url); ok = true; } catch {
      const t = document.createElement("textarea"); t.value = url; t.style.position = "fixed"; t.style.opacity = "0"; document.body.appendChild(t); t.select();
      try { ok = document.execCommand("copy"); } catch { ok = false; }
      t.remove();
    }
    if (ok) toast(L(`Η διεύθυνση αντιγράφηκε: ${url}`, `Address copied: ${url}`)); else prompt(L("Αντιγράψτε τη διεύθυνση του eSocial:", "Copy the eSocial address:"), url);
  };
  // Drops what the browser stored for the app (the offline copy and its cache) and loads everything again from the server. Nothing saved in eSocial is touched.
  const hardRefresh = async () => {
    try { if ("serviceWorker" in navigator) for (const r of await navigator.serviceWorker.getRegistrations()) await r.unregister(); } catch { /* not available on plain http */ }
    try { if ("caches" in window) for (const k of await caches.keys()) await caches.delete(k); } catch { /* same */ }
    location.replace(`${location.pathname}?r=${Date.now()}${location.hash}`);
  };
  const toast = (t: string) => { setToastMsg(t); clearTimeout(timer.current); timer.current = setTimeout(() => setToastMsg(""), 4500); };

  const ctx: Ctx = useMemo(() => {
    const L = (el: string, en: string) => lang === "en" ? en : el;
    return {
      meta, lang, setLang, L, toast, reloadMeta,
      B: (o: any, key = "name") => !o ? "" : lang === "en" ? (o[key + "_en"] || o[key + "_el"] || "") : (o[key + "_el"] || ""),
      can: (p: string) => !!meta?.me?.perms[p],
      err: (e: any) => {
        if (e?.status === 401) { setMeta(null); return; }
        const d = e?.detail;
        toast(d?.blockers ? d.blockers.map((b: any) => L(b.el, b.en)).join(" ") : typeof d === "string" ? d : L("Παρουσιάστηκε σφάλμα. Δοκιμάστε ξανά.", "Something went wrong. Try again."));
      },
    };
  }, [meta, lang]);

  if (meta === undefined) return <p style={{ padding: 24 }} role="status">…</p>;
  if (meta === null) return <Login lang={lang} setLang={setLang} />;
  if (meta === "pw") return <main className="login"><div className="card stack">
    <img src="/logo/esocial_logo.svg" alt="eSocial" style={{ height: 48, alignSelf: "flex-start" }} />
    <div className="row"><h1>{ctx.L("Νέος κωδικός", "New password")}</h1><span className="sp" /><LangSwitch lang={lang} setLang={setLang} /></div>
    <PasswordForm L={ctx.L} forced onDone={() => location.reload()} />
    <button className="btn sm" style={{ alignSelf: "flex-start" }} onClick={() => api.post("/auth/logout").then(() => location.reload())}>{ctx.L("Αποσύνδεση", "Sign out")}</button>
  </div></main>;

  const { L, can } = ctx;
  // Someone who works the spokesperson's desk and writes no posts gets that desk as the first screen and on the phone's bottom bar.
  const desk = can("spokes.view") && !can("post.edit") && meta.me.roles.some((r: any) => r.role === "spokes");
  if (desk && !location.hash.replace(/^#\/?/, "")) { location.replace("#/spokes"); }
  // The menu in groups. "New post" is a button above the list; account and app actions sit in the menu behind the person's name.
  const NAV: [string, string, string, boolean, string][] = [
    ["overview", L("Επισκόπηση", "Overview"), "overview", true, "c"],
    ["calendar", L("Ημερολόγιο", "Calendar"), "calendar", true, "c"],
    ["approvals", L("Εγκρίσεις", "Approvals"), "approvals", true, "c"],
    ["campaigns", L("Εκστρατείες", "Campaigns"), "campaigns", can("camp.view"), "c"],
    ["ideas", L("Ιδέες", "Ideas"), "ideas", true, "c"],
    ["library", L("Βιβλιοθήκη πολυμέσων", "Media library"), "library", can("lib.view"), "c"],
    ["inbox", L("Εισερχόμενα", "Inbox"), "inbox", can("inbox.view"), "m"],
    ["listen", L("Παρακολούθηση αναφορών", "Listening"), "listen", can("stats.view"), "m"],
    ["spokes", L("Εκπρόσωπος Τύπου", "Spokesperson"), "spokes", can("spokes.view"), "m"],
    ["events", L("Εκδηλώσεις", "Events"), "events", can("events.view"), "m"],
    ["stats", L("Στατιστικά και αναφορές", "Statistics and reports"), "stats", can("stats.view"), "r"],
    ["admin", L("Διαχείριση", "Administration"), "admin", can("admin.users") || can("admin.audit") || can("stats.share"), "s"],
    ["help", L("Εγχειρίδια", "Manuals"), "help", true, "s"],
  ];
  const GROUP: Record<string, string> = { c: L("Περιεχόμενο", "Content"), m: L("Κοινό και ΜΜΕ", "Public and media"), r: L("Αναφορές", "Reports"), s: L("Σύστημα", "System") };
  const nav = NAV.filter(n => n[3]);
  const title = route.view === "compose" ? L("Νέα ανάρτηση", "New post") : (nav.find(n => n[0] === route.view) || NAV[0])[1];
  const cur = (v: string) => route.view === v ? "page" as const : undefined;
  const Page = { overview: Overview, calendar: Calendar, compose: Compose, approvals: Approvals, campaigns: Campaigns, ideas: Ideas, library: Library, stats: Stats, inbox: Inbox, listen: Listening, spokes: Spokes, events: Events, admin: Admin, help: Help }[route.view] as any || Overview;
  document.title = `${title} · eSocial`;
  const initials = (meta.me.name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w: string) => w[0]).join("").toUpperCase();
  const roles = meta.me.roles.map((r: any) => L(meta.rnames[r.role].el, meta.rnames[r.role].en) + (r.unit ? ` (${ctx.B(meta.units.find((u: any) => u.key === r.unit))})` : "")).join(", ");

  return <AppCtx.Provider value={ctx}>
    <div className="app">
      {drawer && <div className="scrim" style={{ zIndex: 25, background: "rgba(20,30,40,.4)" }} onClick={() => setDrawer(false)} />}
      {userOpen && <div style={{ position: "fixed", inset: 0, zIndex: 29 }} onClick={() => setUserOpen(false)} />}
      {/* while the account menu is open the side menu sits above the layer that closes it on an outside click; otherwise that layer covered the menu's own buttons on a computer screen */}
      <aside className={"side" + (drawer ? " open" : "")} style={userOpen ? { zIndex: 30 } : undefined}>
        <div className="brand"><a href="#/overview"><img src="/logo/esocial_logo.svg" alt="eSocial" /></a></div>
        {can("post.edit") && <div className="newpost"><a className="btn p" href="#/compose">{ICON.compose}{L("Νέα ανάρτηση", "New post")}</a></div>}
        <nav className="nav" aria-label={L("Κύριο μενού", "Main menu")}>
          {nav.map(([v, label, icon, , g], i) => <Fragment key={v}>
            {(i === 0 || nav[i - 1][4] !== g) && <div className="sect">{GROUP[g]}</div>}
            <a href={"#/" + v} aria-current={cur(v)}>{ICON[icon]}<span>{label}</span>
              {v === "approvals" && reviewCount > 0 && <span className="count" aria-label={L(`${reviewCount} σε αναμονή`, `${reviewCount} waiting`)}>{reviewCount}</span>}
              {v === "spokes" && inboxCount.enq > 0 && <span className="count" style={{ background: "var(--neg)" }} aria-label={L(`${inboxCount.enq} ερωτήματα λήγουν ή έληξαν`, `${inboxCount.enq} enquiries due or overdue`)}>{inboxCount.enq}</span>}
              {(v === "inbox" || v === "listen") && inboxCount[v] > 0 && <span className="count" aria-label={L(`${inboxCount[v]} νέα`, `${inboxCount[v]} new`)}>{inboxCount[v]}</span>}</a>
          </Fragment>)}
        </nav>
        <div className="foot">
          {userOpen && <div className="umenu" role="menu" aria-label={L("Λογαριασμός και εφαρμογή", "Account and app")}>
            <div className="lbl"><span>{L("Γλώσσα", "Language")}</span><LangSwitch lang={lang} setLang={setLang} /></div>
            <hr />
            {meta.me.local && <button className="mi" role="menuitem" onClick={() => { setUserOpen(false); setPwOpen(true); }}>{L("Αλλαγή κωδικού", "Change password")}</button>}
            <button className="mi" role="menuitem" onClick={() => { setUserOpen(false); share(); }} title={L("Αντιγράφει τη διεύθυνση του eSocial για να τη στείλετε σε συνάδελφο", "Copies the eSocial address to send to a colleague")}>{L("Κοινή χρήση της διεύθυνσης", "Share the address")}</button>
            <button className="mi" role="menuitem" onClick={() => { setUserOpen(false); setPhoneOpen(true); }}>{L("Εγκατάσταση στο κινητό", "Install on your phone")}</button>
            <button className="mi" role="menuitem" onClick={hardRefresh} title={L("Φορτώνει ξανά την εφαρμογή από τον διακομιστή, χωρίς αποθηκευμένα αρχεία του browser", "Loads the app again from the server, without the browser's stored files")}>{L("Πλήρης ανανέωση", "Hard refresh")}</button>
            <button className="mi" role="menuitem" onClick={() => { setUserOpen(false); setVerOpen(true); }}>{L("Έκδοση", "Version")} {ver?.version || ""}</button>
            <hr />
            <button className="mi neg" role="menuitem" onClick={() => api.post("/auth/logout").then(() => location.reload())}>{L("Αποσύνδεση", "Sign out")}</button>
            <img className="okypy" src="/okypy_logo_full.png" alt="ΟΚΥπΥ / SHSO" />
          </div>}
          <button className="ubtn" aria-haspopup="menu" aria-expanded={userOpen} onClick={() => setUserOpen(!userOpen)}>
            <span className="av" aria-hidden="true">{initials}</span>
            <span className="nm"><b>{meta.me.name}</b><span>{roles}</span></span>
            <span aria-hidden="true" style={{ width: 16, height: 16, flex: "none", color: "var(--muted)" }}>{ICON.chev}</span>
          </button>
        </div>
      </aside>
      <div className="main">
        <header className="top">
          <button className="btn menu-btn" onClick={() => setDrawer(true)} aria-label={L("Μενού", "Menu")}>{ICON.menu}</button>
          <h1>{title}</h1>
          {meta.env !== "prod" && <span className="envtag">{meta.env.toUpperCase()}</span>}
          <span className="sp" />
          <button className="btn icon" onClick={() => setHelpOpen(true)} aria-label={L("Βοήθεια για αυτή την οθόνη", "Help for this screen")} title={L("Βοήθεια για αυτή την οθόνη", "Help for this screen")} style={{ fontWeight: "bold" }}>?</button>
        </header>
        <main className="content"><Guard key={"g" + route.view + (route.arg || "") + (route.arg2 || "")} lang={lang}><Page key={route.view + (route.arg || "") + (route.arg2 || "")} arg={route.arg} arg2={route.arg2} /></Guard></main>
      </div>
      {desk ? <nav className="tabbar" aria-label={L("Γρήγορη πλοήγηση", "Quick navigation")}>
        <a href="#/spokes" aria-current={route.view === "spokes" && !route.arg ? "page" : undefined}>{ICON.spokes}{L("Ενημέρωση", "Briefing")}</a>
        {can("spokes.edit") && <a href="#/spokes/enq" aria-current={route.view === "spokes" && route.arg === "enq" ? "page" : undefined}>{ICON.inbox}{L("Ερωτήματα", "Enquiries")}{inboxCount.enq > 0 && <span className="count">{inboxCount.enq}</span>}</a>}
        <a href="#/spokes/qa" aria-current={route.view === "spokes" && route.arg === "qa" ? "page" : undefined}>{ICON.help}{L("Ε&Α", "Q&A")}</a>
        <a href="#/spokes/st" aria-current={route.view === "spokes" && route.arg === "st" ? "page" : undefined}>{ICON.campaigns}{L("Δηλώσεις", "Statements")}</a>
        <button type="button" onClick={() => setDrawer(true)}>{ICON.menu}{L("Περισσότερα", "More")}</button>
      </nav> : <nav className="tabbar" aria-label={L("Γρήγορη πλοήγηση", "Quick navigation")}>
        <a href="#/overview" aria-current={cur("overview")}>{ICON.overview}{L("Αρχική", "Home")}</a>
        <a href="#/calendar" aria-current={cur("calendar")}>{ICON.calendar}{L("Ημερολόγιο", "Calendar")}</a>
        {can("post.edit") && <a href="#/compose" aria-current={cur("compose")}>{ICON.compose}{L("Νέα", "New")}</a>}
        <a href="#/approvals" aria-current={cur("approvals")}>{ICON.approvals}{L("Εγκρίσεις", "Approvals")}{reviewCount > 0 && <span className="count">{reviewCount}</span>}</a>
        <a href="#/library" aria-current={cur("library")}>{ICON.library}{L("Αρχεία", "Files")}</a>
      </nav>}
      {helpOpen && (() => { const h = (HELP[route.view] || HELP.overview)[lang]; return <Modal title={h[0]} onClose={() => setHelpOpen(false)}>
        <p style={{ marginTop: 0 }}>{h[1]}</p>
        <div className="row"><span className="sp" /><a className="btn p" href="#/help" onClick={() => setHelpOpen(false)}>{L("Εγχειρίδια", "Manuals")}</a></div></Modal>; })()}
      {pwOpen && <Modal title={L("Αλλαγή κωδικού", "Change password")} onClose={() => setPwOpen(false)}>
        <PasswordForm L={L} onCancel={() => setPwOpen(false)} onDone={() => { setPwOpen(false); toast(L("Ο κωδικός άλλαξε.", "Password changed.")); }} /></Modal>}
      {verOpen && ver && <Modal title={L("Ιστορικό εκδόσεων", "Version log")} onClose={() => setVerOpen(false)}>
        <p className="muted" style={{ marginTop: 0 }}>{L("Εγκατεστημένη έκδοση", "Installed version")}: <b>{ver.version}</b>{ver.build && <> ({ver.build})</>}</p>
        {ver.log.map((e: any) => <div key={e.v} style={{ marginTop: 10 }}><b>{e.v}</b> <span className="muted">· {fmtDay(e.date)}</span>
          <ul style={{ margin: "2px 0 0" }}>{(lang === "el" ? e.el : e.en).map((t: string, i: number) => <li key={i}>{t}</li>)}</ul></div>)}</Modal>}
      {phoneOpen && <Modal title={L("Εγκατάσταση στο κινητό", "Install on your phone")} onClose={() => setPhoneOpen(false)}>
        <ul style={{ margin: 0, paddingLeft: 18 }}><li>{L("iPhone: ανοίξτε το eSocial στο Safari, πατήστε «Κοινή χρήση» και μετά «Προσθήκη στην οθόνη Αφετηρίας».", "iPhone: open eSocial in Safari, tap Share, then “Add to Home Screen”.")}</li>
          <li>{L("Android: ανοίξτε το στο Chrome, πατήστε το μενού με τις τρεις τελείες και μετά «Εγκατάσταση εφαρμογής».", "Android: open it in Chrome, tap the three-dot menu, then “Install app”.")}</li></ul></Modal>}
      {asking && <Modal title={L("Επιβεβαίωση", "Please confirm")} onClose={() => answer(false)}>
        <p style={{ marginTop: 0, whiteSpace: "pre-wrap" }}>{asking.text}</p>
        <div className="row"><span className="sp" /><button className="btn" onClick={() => answer(false)}>{L("Ακύρωση", "Cancel")}</button><button className="btn p" autoFocus onClick={() => answer(true)}>{L("Συνέχεια", "Continue")}</button></div></Modal>}
      {toastMsg && <div className="toast" role="status" aria-live="polite">{toastMsg}</div>}
    </div>
  </AppCtx.Provider>;
}
