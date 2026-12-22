import { useState } from "react";
import { api } from "../api";
import { Frame } from "../app";
import { pick, useApp, useModule, useT } from "../ctx";
import { BarList, Col, Columns, Delta, Donut, Heatmap, Kpi, LineChart, NotMeasured, pageCell, Panel, Seg, Spark, Table, useFmt } from "../ui";

const useLabel = () => { const { meta, lang } = useApp(); return (k: string) => pick(meta.kpi_labels[k], lang) || k; };
const SEVERITY: Record<string, [string, string]> = { high: ["Σοβαρό", "Serious"], medium: ["Μέτριο", "Moderate"], low: ["Μικρό", "Minor"] };

// ------------------------------------------------------------------ A
function Dashboard() {
  const m = useModule("a"); const T = useT(); const f = useFmt(); const L = useLabel(); const { meta, lang, user, filters } = useApp();
  const [metric, setMetric] = useState("sessions"); const [note, setNote] = useState<{ date: string; text: string } | null>(null); const [bump, setBump] = useState(0);
  void bump;
  const show = (k: string, v: any) => (k === "avg_engagement" ? f.secs(v) : k === "engagement_rate" ? f.pct(v) : k === "conversion_rate" ? f.n(v, 2) : f.n(v));
  return (
    <Frame m={m} mkey="a">{(d) => (<>
      <div className="kpis">{d.kpis.map((k: any) => <Kpi key={k.key} label={L(k.key).replace(/ \(.*\)| %$/g, "")} value={show(k.key, k.value)} delta={filters.compare === "none" ? undefined : k.delta} yoy={filters.compare === "yoy" ? undefined : k.yoy}
        target={d.targets[k.key] ? { value: k.value, of: d.targets[k.key] } : null} note={d.targets[k.key] ? `${T("στόχος", "target")} ${show(k.key, d.targets[k.key])}` : undefined} />)}</div>
      {d.users_basis === "file" && d.kpis[0].value != null && <p className="note">{T("Χρήστες, νέοι και επαναλαμβανόμενοι προέρχονται από το αρχείο «User acquisition» του Google Analytics. Για περισσότερους από έναν μήνες είναι άθροισμα των μηνών: όποιος ήρθε σε δύο μήνες μετρά δύο φορές.", "Users, new and returning users come from the Google Analytics \"User acquisition\" file. Over more than one month they are the months added up: someone who came in two months counts twice.")}</p>}
      {d.users_basis !== "month" && d.users_basis !== "file" && <p className="note">{d.users_basis === "day_sum" ? T("Οι χρήστες είναι άθροισμα ημερήσιων τιμών: όποιος ήρθε δύο ημέρες μετρά δύο φορές. Για ακριβή αριθμό διαλέξτε ολόκληρους μήνες.", "Users are a sum of daily values: someone who came on two days counts twice. Pick whole months for an exact number.")
        : T("Με φίλτρα, οι χρήστες είναι άθροισμα επιμέρους τιμών και μπορεί να μετρούν το ίδιο άτομο περισσότερες από μία φορές.", "With filters on, users are a sum of partial values and may count the same person more than once.")}</p>}
      <Panel title={T("Ημερήσια πορεία", "Daily trend")} sub={T("Η πράσινη κουκκίδα είναι σημείωση της ομάδας.", "A green dot is a note left by the team.")}
        actions={<div className="row"><Seg value={metric} onChange={setMetric} options={[["sessions", L("sessions")], ["users", L("users")], ["views", L("views")]]} />
          {user.perms.annotate && <button className="btn" onClick={() => setNote({ date: filters.end, text: "" })}>{T("Προσθήκη σημείωσης", "Add a note")}</button>}</div>}>
        {note && <div className="row" style={{ marginBottom: 10 }}><input type="date" className="in" style={{ width: 160 }} value={note.date} onChange={(e) => setNote({ ...note, date: e.target.value })} />
          <input className="in" style={{ flex: 1, minWidth: 220 }} placeholder={T("Π.χ. Ξεκίνησε η εκστρατεία για τη γρίπη", "E.g. The flu campaign started")} value={note.text} onChange={(e) => setNote({ ...note, text: e.target.value })} />
          <button className="btn pri" disabled={!note.text.trim()} onClick={() => api.post("/annotations", note).then(() => { setNote(null); setBump((b) => b + 1); location.reload(); })}>{T("Αποθήκευση", "Save")}</button><button className="btn" onClick={() => setNote(null)}>{T("Άκυρο", "Cancel")}</button></div>}
        <LineChart lines={[{ key: "cur", label: T("Αυτή η περίοδος", "This period"), data: d.series.map((s: any) => ({ x: s.date, y: s[metric] })) },
          ...(d.series_prev.length ? [{ key: "prev", label: T("Περίοδος σύγκρισης", "Comparison period"), color: "#B7BABD", dashed: true, data: d.series_prev.map((s: any) => ({ x: s.date, y: s[metric] })) }] : [])]}
          marks={d.annotations.map((a: any) => ({ x: a.date, text: a.text }))} />
      </Panel>
      <div className="grid g3">
        <Panel title={T("Από πού έρχονται", "Where visits come from")} sub={d.channels_metric === "users" ? T("Χρήστες, κατά την πηγή που τους έφερε πρώτη φορά (αρχείο)", "Users, by the source that first brought them (file)") : L("sessions")}><BarList rows={d.channels} /></Panel>
        <Panel title={T("Συσκευές", "Devices")} sub={L("sessions")}><Donut rows={d.devices} /></Panel>
        <Panel title={T("Υπηρεσίες με τις περισσότερες προβολές", "Most viewed services")} sub={L("views")}><BarList rows={d.top_services} color="#8BC53F" /></Panel>
      </div>
      <div className="grid g21">
        <Panel title={T("Σελίδες με τις περισσότερες προβολές", "Most viewed pages")}>
          <Table rows={d.top_pages} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "views", label: L("views"), num: true }, { k: "users", label: L("users"), num: true },
            { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }, { k: "avg_engagement", label: T("Χρόνος", "Time"), num: true, fmt: (v) => f.secs(v) }]} />
        </Panel>
        <div className="grid">
          <Panel title={T("Επισκέψεις ανά μήνα", "Sessions per month")} sub={T("Τελευταίοι 13 μήνες", "Last 13 months")}><Columns rows={d.monthly.filter((r: any) => r.sessions !== null).map((r: any) => ({ label: f.month(r.month), value: r.sessions }))} /></Panel>
          <Panel title={T("Για σύγκριση: τι ανέφερε ο συνεργάτης", "For reference: what the agency reported")} sub={`${pick(meta.baseline.source, lang)} · ${meta.baseline.month.slice(5)}/${meta.baseline.month.slice(0, 4)}`}>
            <table><tbody>{[["views", L("views")], ["users", L("users")], ["new_users", L("new_users")], ["returning_users", L("returning_users")], ["organic_search", T("Από οργανική αναζήτηση", "From organic search")], ["ai_assistant", T("Από βοηθούς τεχνητής νοημοσύνης", "From AI assistants")],
              ["appointment_requests", L("appointment_requests")], ["doctor_contact", T("Φόρμα επικοινωνίας με ιατρό", "Doctor contact form")]].map(([k, l]) => <tr key={k}><td>{l}</td><td className="num"><b>{f.n(meta.baseline.figures[k])}</b></td></tr>)}</tbody></table>
            <p className="note">{T("Πραγματικά στοιχεία από την αναφορά του συνεργάτη, όχι από το ePulse. Θα επαληθευτούν όταν συνδεθεί το GA4.", "Real figures from the agency's report, not from ePulse. They will be checked once GA4 is connected.")}</p>
          </Panel>
        </div>
      </div>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ B
function Audience() {
  const m = useModule("b"); const T = useT(); const f = useFmt(); const L = useLabel();
  const eng: Col[] = [{ k: "sessions", label: L("sessions"), num: true }, { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }, { k: "avg_engagement", label: T("Χρόνος", "Time"), num: true, fmt: (v) => f.secs(v) }];
  return (
    <Frame m={m} mkey="b">{(d) => (<>
      <div className="grid g3">
        <Panel title={T("Νέοι και όσοι επέστρεψαν", "New and returning")} sub={L("users")}><Donut rows={[{ label: T("Νέοι", "New"), value: d.new_returning.new }, { label: T("Επέστρεψαν", "Returning"), value: d.new_returning.returning }]} /></Panel>
        <Panel title={T("Γλώσσα", "Language")}><Table rows={d.langs} cols={[{ k: "label", label: T("Γλώσσα", "Language") }, ...eng]} /></Panel>
        <Panel title={T("Συσκευή", "Device")}><Table rows={d.devices} cols={[{ k: "label", label: T("Συσκευή", "Device") }, ...eng]} /></Panel>
      </div>
      <div className="grid g2">
        <Panel title={T("Επαρχία", "District")} sub={T("Κατά προσέγγιση: το Google την εκτιμά από τη σύνδεση του επισκέπτη.", "Approximate: Google infers it from the visitor's connection.")}>
          <Table rows={d.districts} cols={[{ k: "label", label: T("Επαρχία", "District") }, { k: "share", label: T("Μερίδιο", "Share"), num: true, fmt: (v) => f.pct(v) }, ...eng]} /></Panel>
        <Panel title={T("Χώρα", "Country")} sub={L("sessions")}><BarList rows={d.countries} /><h3 style={{ margin: "16px 0 8px" }}>{T("Φυλλομετρητής", "Browser")}</h3><BarList rows={d.browsers} max={6} color="#9BD3F5" /></Panel>
      </div>
      <Panel title={T("Πότε έρχονται", "When they come")} sub={T("Επισκέψεις ανά ημέρα και ώρα. Πιο σκούρο σημαίνει περισσότερες.", "Sessions by day and hour. Darker means more.")}><Heatmap grid={d.heatmap} /></Panel>
      <Panel title={T("Τι τους ενδιαφέρει", "What they are interested in")} sub={T("Προβολές ανά κατηγορία σελίδων. Δεν γίνεται καμία εκτίμηση για την υγεία του επισκέπτη.", "Views per page category. No inference is made about a visitor's health.")}>
        <Table rows={d.categories} cols={[{ k: "label", label: T("Κατηγορία", "Category") }, { k: "views", label: L("views"), num: true }, { k: "users", label: L("users"), num: true }, ...eng.slice(1)]} /></Panel>
      <div className="grid g2">
        <Panel title={T("Σελίδες εισόδου", "Landing pages")}><Table rows={d.landing} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "entrances", label: T("Είσοδοι", "Entrances"), num: true }, { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }]} /></Panel>
        <Panel title={T("Σελίδες εξόδου", "Exit pages")}><Table rows={d.exits} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "exits", label: T("Έξοδοι", "Exits"), num: true }, { k: "exit_rate", label: T("Ποσοστό εξόδου", "Exit rate"), num: true, fmt: (v) => f.pct(v) }]} /></Panel>
      </div>
      <p className="note">{T("Ηλικία, φύλο και ενδιαφέροντα δεν συλλέγονται: θα απαιτούσαν διαφημιστικά σήματα της Google, που δεν ταιριάζουν σε ιστοσελίδα υπηρεσιών υγείας.", "Age, gender and interests are not collected: they would need Google's advertising signals, which do not belong on a health-services website.")}</p>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ C
function Services() {
  const [by, setBy] = useState("category"); const m = useModule("c", { by }); const T = useT(); const f = useFmt(); const L = useLabel();
  return (
    <Frame m={m} mkey="c">{(d) => (<>
      <Seg value={by} onChange={setBy} options={[["category", T("Ανά υπηρεσία", "By service")], ["hospital", T("Ανά νοσοκομείο", "By hospital")], ["health_centre", T("Ανά κέντρο υγείας", "By health centre")], ["district", T("Ανά επαρχία", "By district")]]} />
      <Panel title={T("Επίδοση", "Performance")} sub={T("Ενέργειες = κλικ για ραντεβού, τηλέφωνο, email και φόρμες, ανά 100 προβολές.", "Actions = appointment, phone and email clicks and forms, per 100 views.")}>
        <Table limit={25} rows={d.rows} cols={[
          { k: "label", label: "", fmt: (v, r) => <><b>{v}</b>{r.flag_low_interaction && <div><span className="chip medium">{T("Πολύ ενδιαφέρον, λίγες ενέργειες", "High interest, few actions")}</span></div>}{r.flag_low_visibility && <div><span className="chip blue">{T("Ζήτηση στο Google, χαμηλή θέση", "Demand on Google, low position")}</span></div>}</> },
          { k: "views", label: L("views"), num: true }, { k: "users", label: L("users"), num: true },
          { k: "trend", label: T("Τάση", "Trend"), num: true, fmt: (v) => <Delta v={v} /> }, { k: "spark", label: T("12 εβδομάδες", "12 weeks"), sort: false, fmt: (v) => <Spark data={v} /> },
          { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }, { k: "organic_share", label: T("Από αναζήτηση", "From search"), num: true, fmt: (v) => f.pct(v) },
          { k: "impressions", label: T("Εμφανίσεις Google", "Google impressions"), num: true }, { k: "position", label: T("Θέση", "Position"), num: true, fmt: (v) => f.n(v, 1) },
          { k: "appointment_clicks", label: T("Κλικ ραντεβού", "Appt clicks"), num: true }, { k: "contact_clicks", label: T("Κλικ επικοινωνίας", "Contact clicks"), num: true },
          { k: "requests", label: T("Αιτήματα", "Requests"), num: true }, { k: "interaction_rate", label: T("Ενέργειες /100", "Actions /100"), num: true, fmt: (v) => f.n(v, 2) }]} />
      </Panel>
      <div className="grid g2">
        <Panel title={T("Πολύ ενδιαφέρον, λίγες ενέργειες", "High interest, few actions")} sub={T("Πολλές προβολές, αλλά λίγοι προχωρούν σε ραντεβού ή επικοινωνία.", "Many views, but few go on to an appointment or contact.")}>
          <BarList rows={d.rows.filter((r: any) => r.flag_low_interaction).map((r: any) => ({ label: r.label, value: r.views, sub: `${f.n(r.interaction_rate, 2)} / 100` }))} color="#E0A030" /></Panel>
        <Panel title={T("Ζήτηση στο Google, χαμηλή θέση", "Demand on Google, low position")} sub={T("Ο κόσμος ψάχνει, αλλά η σελίδα μας εμφανίζεται χαμηλά.", "People search, but our page shows low down.")}>
          <BarList rows={d.rows.filter((r: any) => r.flag_low_visibility).map((r: any) => ({ label: r.label, value: r.impressions, sub: `${T("θέση", "position")} ${f.n(r.position, 1)}` }))} /></Panel>
      </div>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ D
function Appointments() {
  const m = useModule("d"); const T = useT(); const f = useFmt(); const L = useLabel();
  return (
    <Frame m={m} mkey="d">{(d) => { if (!d.funnel) return <></>; const top = Math.max(1, ...d.funnel.map((s: any) => s.value || 0)); return (<>
      <Panel title={T("Η διαδρομή ως το αίτημα", "The path to a request")} sub={T("Αίτημα δεν σημαίνει ραντεβού που έγινε. Το τελευταίο βήμα το γνωρίζει μόνο το σύστημα ραντεβού.", "A request is not a kept appointment. Only the booking system knows the last step.")}>
        <div className="funnel">{d.funnel.map((s: any) => (
          <div className="st" key={s.key}><div><b>{L(s.key)}</b></div>
            {s.measured ? <div><div className="fb" style={{ width: Math.max(.5, (s.value / top) * 100) + "%" }} /></div> : <div><div className="fb none" /></div>}
            <div className="right">{s.measured ? <><b style={{ fontSize: 18, color: "var(--ink-2)" }}>{f.n(s.value)}</b>{s.rate_from_previous !== null && <div className="rt">{f.pct(s.rate_from_previous)} {T("από το προηγούμενο", "of previous")}</div>}</> : <span className="muted small">{T("Δεν μετριέται", "Not measured")}</span>}</div></div>))}</div>
        <p className="note">{T("Αιτήματα ανά 100 επισκέψεις", "Requests per 100 sessions")}: <b>{f.n(d.overall_rate, 2)}</b></p>
      </Panel>
      <div className="kpis">{d.cards.map((c: any) => <Kpi key={c.key} label={c.label} value={f.n(c.value)} delta={c.delta} />)}</div>
      <div className="grid g21">
        <Panel title={T("Αιτήματα ραντεβού ανά ημέρα", "Appointment requests per day")}><LineChart height={200} lines={[{ key: "c", label: L("appointment_requests"), color: "#4F8A12", data: d.series.map((s: any) => ({ x: s.date, y: s.count })) }]} /></Panel>
        <Panel title={T("Ολοκλήρωση φόρμας ανά συσκευή", "Form completion by device")}><Table rows={d.devices} cols={[{ k: "label", label: T("Συσκευή", "Device") }, { k: "starts", label: T("Έναρξη", "Started"), num: true }, { k: "submits", label: T("Στάλθηκαν", "Sent"), num: true }, { k: "completion", label: T("Ολοκλήρωση", "Completion"), num: true, fmt: (v) => f.pct(v) }]} /></Panel>
      </div>
      <Panel title={T("Πού σκοντάφτει ο επισκέπτης", "Where visitors get stuck")} sub={T("Σελίδες όπου πολλοί ξεκινούν τη φόρμα και λίγοι τη στέλνουν.", "Pages where many start the form and few send it.")}>
        <Table rows={d.friction} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "starts", label: T("Έναρξη φόρμας", "Form started"), num: true }, { k: "submits", label: T("Στάλθηκαν", "Sent"), num: true }, { k: "abandoned", label: T("Εγκατέλειψαν", "Abandoned"), num: true }, { k: "completion", label: T("Ολοκλήρωση", "Completion"), num: true, fmt: (v) => f.pct(v) }]} /></Panel>
      <Panel title={T("Ανά σελίδα", "Per page")}>
        <Table limit={15} rows={d.pages} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "views", label: L("views"), num: true }, { k: "clicks", label: T("Κλικ ραντεβού", "Appt clicks"), num: true }, { k: "click_rate", label: T("Κλικ /100 προβολές", "Clicks /100 views"), num: true, fmt: (v) => f.n(v, 2) },
          { k: "starts", label: T("Έναρξη", "Started"), num: true }, { k: "submits", label: T("Αιτήματα", "Requests"), num: true }, { k: "phone", label: T("Τηλέφωνο", "Phone"), num: true }, { k: "external", label: T("Εξωτερικό σύστημα", "External system"), num: true }]} /></Panel>
    </>); }}</Frame>
  );
}

// ------------------------------------------------------------------ E
function Search() {
  const m = useModule("e"); const T = useT(); const f = useFmt(); const L = useLabel(); const { filters } = useApp();
  const qcols: Col[] = [{ k: "query", label: T("Αναζήτηση", "Query") }, { k: "clicks", label: T("Κλικ", "Clicks"), num: true }, { k: "impressions", label: T("Εμφανίσεις", "Impressions"), num: true }, { k: "ctr", label: "CTR", num: true, fmt: (v) => f.pct(v, 2) }, { k: "position", label: T("Θέση", "Position"), num: true, fmt: (v) => f.n(v, 1) }];
  return (
    <Frame m={m} mkey="e">{(d) => !d.kpis ? <></> : (<>
      <div className="kpis">{d.kpis.map((k: any) => <Kpi key={k.key} label={L(k.key).replace(" %", "")} value={k.key === "ctr" ? f.pct(k.value, 2) : k.key === "position" ? f.n(k.value, 1) : f.n(k.value)} delta={filters.compare === "none" ? undefined : k.delta} inverse={k.key === "position"} />)}
        <Kpi label={T("Επισκέψεις από βοηθούς τεχνητής νοημοσύνης", "Sessions from AI assistants")} value={f.n(d.ai_sessions.value)} delta={d.ai_sessions.delta} note="ChatGPT, Gemini, Copilot…" /></div>
      <Panel title={T("Κλικ από το Google ανά ημέρα", "Clicks from Google per day")}><LineChart height={200} lines={[{ key: "c", label: T("Κλικ", "Clicks"), data: d.series.map((s: any) => ({ x: s.date, y: s.clicks })) }]} /></Panel>
      <div className="grid g2">
        <Panel title={T("Εμφανιζόμαστε, αλλά δεν μας πατούν", "We show up, but do not get the click")} sub={T("Καλή θέση, CTR κάτω από το συνηθισμένο για αυτή τη θέση. Συνήθως φταίει ο τίτλος ή η περιγραφή.", "Good position, CTR below what is usual for it. The title or description is usually the cause.")}>
          <Table rows={d.low_ctr} cols={[...qcols.slice(0, 1), qcols[2], qcols[3], { k: "expected_ctr", label: T("Συνηθισμένο CTR", "Usual CTR"), num: true, fmt: (v) => f.pct(v, 1) }, { k: "missed_clicks", label: T("Κλικ που χάνονται", "Clicks missed"), num: true }]} /></Panel>
        <Panel title={T("Ένα βήμα πριν την πρώτη σελίδα", "One step from page one")} sub={T("Αναζητήσεις στις θέσεις 8 έως 20 με πολλές εμφανίσεις.", "Queries in positions 8 to 20 with many impressions.")}><Table rows={d.striking} cols={[qcols[0], qcols[2], qcols[4], qcols[1]]} /></Panel>
      </div>
      <Panel title={T("Τι ψάχνει ο κόσμος", "What people search for")}><Table limit={15} rows={d.queries} cols={[...qcols, { k: "clicks_delta", label: T("Μεταβολή κλικ", "Clicks change"), num: true, fmt: (v) => <Delta v={v} /> }]} /></Panel>
      <div className="grid g2">
        <Panel title={T("Σελίδες που κερδίζουν", "Pages gaining")}><Table rows={d.gaining} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "clicks", label: T("Κλικ", "Clicks"), num: true }, { k: "change", label: T("Μεταβολή", "Change"), num: true, fmt: (v) => <span className="up">+{f.n(v)}</span> }]} /></Panel>
        <Panel title={T("Σελίδες που χάνουν", "Pages losing")}><Table rows={d.losing} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "clicks", label: T("Κλικ", "Clicks"), num: true }, { k: "change", label: T("Μεταβολή", "Change"), num: true, fmt: (v) => <span className="down">{f.n(v)}</span> }]} /></Panel>
      </div>
      <Panel title={T("Ζήτηση ανά κατηγορία υπηρεσίας", "Search demand per service category")}><Table limit={16} rows={d.demand} cols={[{ k: "label", label: T("Κατηγορία", "Category") }, ...qcols.slice(1)]} /></Panel>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ F
function Content() {
  const m = useModule("f"); const T = useT(); const f = useFmt(); const L = useLabel();
  return (
    <Frame m={m} mkey="f">{(d) => (<>
      <Panel title={T("Ανά είδος περιεχομένου", "Per type of content")} sub={`${T("Αλληλεπίδραση σε όλη την ιστοσελίδα", "Engagement across the site")}: ${f.pct(d.site_engagement_rate)}`}>
        <Table rows={d.rows} cols={[{ k: "label", label: T("Είδος", "Type") }, { k: "pages", label: T("Σελίδες", "Pages"), num: true }, { k: "views", label: L("views"), num: true }, { k: "reach", label: T("Χρήστες", "Users"), num: true }, { k: "views_per_page", label: T("Προβολές ανά σελίδα", "Views per page"), num: true },
          { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }, { k: "avg_engagement", label: T("Χρόνος", "Time"), num: true, fmt: (v) => f.secs(v) }, { k: "social", label: T("Από social", "From social"), num: true },
          { k: "interactions", label: T("Ενέργειες", "Actions"), num: true }, { k: "trend", label: T("Τάση", "Trend"), num: true, fmt: (v) => <Delta v={v} /> }]} />
        <p className="note">{T("Ενέργειες = κλικ για ραντεβού ή επικοινωνία που ξεκίνησαν από αυτές τις σελίδες.", "Actions = appointment or contact clicks that started on these pages.")}</p>
      </Panel>
      <div className="grid g21">
        <Panel title={T("Περιεχόμενο με τις περισσότερες προβολές", "Most viewed content")}><Table limit={15} rows={d.top} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "category", label: T("Είδος", "Type") }, { k: "views", label: L("views"), num: true }, { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }]} /></Panel>
        <Panel title={T("Θέματα που ζητά ο κόσμος", "Topics people ask for")} sub={T("Από αναζητήσεις στο Google και μέσα στην ιστοσελίδα, όπου δεν έχουμε καλή απάντηση.", "From Google and on-site searches where we have no good answer.")}>
          <Table limit={14} rows={d.topics} cols={[{ k: "topic", label: T("Θέμα", "Topic") }, { k: "source", label: T("Πηγή", "Source"), fmt: (v) => (v === "google" ? "Google" : T("Αναζήτηση ιστοσελίδας", "Site search")) }, { k: "evidence", label: T("Αναζητήσεις", "Searches"), num: true }]} /></Panel>
      </div>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ G
function Ads() {
  const m = useModule("g"); const T = useT(); const f = useFmt(); const { filters } = useApp();
  const lab: Record<string, [string, string]> = { reach: ["Άτομα που είδαν", "Reach"], impressions: ["Εμφανίσεις", "Impressions"], clicks: ["Κλικ", "Clicks"], ctr: ["CTR", "CTR"], cpc: ["Κόστος ανά κλικ", "Cost per click"], cost: ["Δαπάνη", "Spend"], conversions: ["Μετατροπές (όπως τις μετρά η πλατφόρμα)", "Conversions (as the platform counts them)"], cost_per_conversion: ["Κόστος ανά μετατροπή", "Cost per conversion"] };
  const show = (k: string, v: any) => (["cpc", "cost", "cost_per_conversion"].includes(k) ? f.eur(v) : k === "ctr" ? f.pct(v, 2) : f.n(v, k === "conversions" ? 1 : 0));
  const plat: Record<string, string> = { google: "Google Ads", facebook: "Facebook", instagram: "Instagram", other: "Meta" };
  return (
    <Frame m={m} mkey="g">{(d) => !d.kpis ? <></> : (<>
      <div className="kpis">{d.kpis.map((k: any) => <Kpi key={k.key} label={T(...lab[k.key])} value={show(k.key, k.value)} delta={filters.compare === "none" ? undefined : k.delta} inverse={["cpc", "cost_per_conversion"].includes(k.key)} />)}</div>
      <div className="grid g21">
        <Panel title={T("Δαπάνη ανά ημέρα", "Spend per day")}><LineChart height={200} fmt={(v) => f.eur(v)} lines={[{ key: "c", label: T("Δαπάνη", "Spend"), data: d.series.map((s: any) => ({ x: s.date, y: s.cost })) }]} /></Panel>
        <Panel title={T("Προϋπολογισμός μήνα", "Month's budget")} sub={f.month(d.pacing.month)}>
          <div className="kpi" style={{ border: 0, padding: 0 }}><div className="v">{f.eur(d.pacing.spent)}</div>
            {d.pacing.budget ? <><div className="bar-t" style={{ height: 8 }}><i style={{ width: Math.min(100, (d.pacing.spent / d.pacing.budget) * 100) + "%", background: d.pacing.projected > d.pacing.budget * 1.05 ? "#C0392B" : "#8BC53F" }} /></div>
              <p className="note">{T("Προϋπολογισμός", "Budget")}: {f.eur(d.pacing.budget, 0)} · {T("ημέρα", "day")} {d.pacing.day}/{d.pacing.days} · {T("με αυτόν τον ρυθμό", "at this rate")}: <b>{f.eur(d.pacing.projected, 0)}</b></p></>
              : <p className="note">{T("Δεν έχει οριστεί μηνιαίος προϋπολογισμός. Ορίζεται στη Διαχείριση, Στόχοι.", "No monthly budget is set. Set it under Administration, Targets.")}</p>}</div>
        </Panel>
      </div>
      <Panel title={T("Ανά πλατφόρμα", "Per platform")}><Table rows={d.platforms} cols={[{ k: "platform", label: T("Πλατφόρμα", "Platform"), fmt: (v) => plat[v] || v }, { k: "impressions", label: T("Εμφανίσεις", "Impressions"), num: true }, { k: "clicks", label: T("Κλικ", "Clicks"), num: true }, { k: "ctr", label: "CTR", num: true, fmt: (v) => f.pct(v, 2) },
        { k: "cost", label: T("Δαπάνη", "Spend"), num: true, fmt: (v) => f.eur(v) }, { k: "cpc", label: T("Ανά κλικ", "Per click"), num: true, fmt: (v) => f.eur(v) }, { k: "conversions", label: T("Μετατροπές", "Conversions"), num: true, fmt: (v) => f.n(v, 1) }]} /></Panel>
      <Panel title={T("Ανά εκστρατεία", "Per campaign")} sub={T("Αιτήματα = φόρμες που στάλθηκαν από τη σελίδα προορισμού, όπως τις μετρά η ιστοσελίδα και όχι η πλατφόρμα.", "Requests = forms sent from the landing page, as counted by the website and not by the platform.")}>
        <Table limit={20} rows={d.campaigns} cols={[{ k: "campaign", label: T("Εκστρατεία", "Campaign"), fmt: (v, r) => <><b>{v}</b> <span className="muted">· {plat[r.platform] || r.platform}</span>{r.inefficient && <div><span className="chip high">{T("Ακριβή για ό,τι αποδίδει", "Costly for what it returns")}</span></div>}<span className="p">{r.landing_title || r.landing}</span></> },
          { k: "cost", label: T("Δαπάνη", "Spend"), num: true, fmt: (v) => f.eur(v) }, { k: "clicks", label: T("Κλικ", "Clicks"), num: true }, { k: "cpc", label: T("Ανά κλικ", "Per click"), num: true, fmt: (v) => f.eur(v) }, { k: "ctr", label: "CTR", num: true, fmt: (v) => f.pct(v, 2) },
          { k: "landing_engagement", label: T("Αλληλεπίδραση στη σελίδα", "Landing engagement"), num: true, fmt: (v) => f.pct(v) }, { k: "landing_requests", label: T("Αιτήματα", "Requests"), num: true }]} /></Panel>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ H
function Revenue() {
  const m = useModule("h"); const T = useT(); const f = useFmt(); const L = useLabel();
  const lab: Record<string, [string, string]> = { paid_views: ["Προβολές σελίδων επί πληρωμή", "Paid-service page views"], paid_users: ["Χρήστες", "Users"], paid_engagement: ["Αλληλεπίδραση", "Engagement"], paid_enquiries: ["Ερωτήματα που στάλθηκαν", "Enquiries sent"], enquiry_rate: ["Ερωτήματα ανά 100 επισκέψεις", "Enquiries per 100 sessions"], abroad_sessions: ["Επισκέψεις από το εξωτερικό", "Sessions from abroad"], english_sessions: ["Επισκέψεις στα αγγλικά", "Sessions in English"] };
  const fin: [string, string, string][] = [["revenue", "Έσοδα", "Revenue"], ["revenue_per_conversion", "Έσοδο ανά αίτημα", "Revenue per request"], ["conversion_value", "Αξία αιτημάτων", "Value of requests"], ["cost_per_acquisition", "Κόστος ανά νέο περιστατικό", "Cost per new episode"], ["revenue_trend", "Τάση εσόδων", "Revenue trend"], ["estimated_opportunity", "Εκτίμηση ευκαιρίας σε ευρώ", "Opportunity in euro"]];
  return (
    <Frame m={m} mkey="h">{(d) => (<>
      <Panel title={T("Έσοδα", "Revenue")} sub={T("Οι επισκέψεις δεν είναι έσοδα. Κανένα ποσό δεν εκτιμάται από την κίνηση της ιστοσελίδας.", "Visits are not revenue. No amount is estimated from website traffic.")}>
        <div className="grid g3">{fin.map(([k, el, en]) => <NotMeasured key={k} label={T(el, en)} why={T("Χρειάζονται οικονομικά στοιχεία", "Needs financial data")} />)}</div>
        <p className="note">{T("Για να εμφανιστούν, χρειάζεται μηνιαίο αρχείο από τις Οικονομικές Υπηρεσίες με", "To show these, a monthly file from Finance is needed with")}: {d.finance_fields.join(" · ")}.</p>
      </Panel>
      <h3>{T("Τι μετριέται σήμερα: ενδιαφέρον για υπηρεσίες επί πληρωμή", "What is measured today: interest in paid services")}</h3>
      <div className="kpis">{d.kpis.map((k: any) => <Kpi key={k.key} label={T(...lab[k.key])} value={k.key === "paid_engagement" ? f.pct(k.value) : k.key === "enquiry_rate" ? f.n(k.value, 2) : f.n(k.value)} delta={k.delta ?? undefined}
        note={k.key === "abroad_sessions" ? f.pct(d.abroad_share) : k.key === "english_sessions" ? f.pct(d.english_share) : undefined} />)}</div>
      <div className="grid g2">
        <Panel title={T("Σελίδες για υπηρεσίες επί πληρωμή", "Paid-service pages")}><Table rows={d.pages} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "views", label: L("views"), num: true }, { k: "users", label: L("users"), num: true }, { k: "engagement_rate", label: T("Αλληλεπίδραση", "Engagement"), num: true, fmt: (v) => f.pct(v) }]} /></Panel>
        <Panel title={T("Τι ψάχνουν στο Google", "What they search on Google")}><Table rows={d.queries} cols={[{ k: "query", label: T("Αναζήτηση", "Query") }, { k: "impressions", label: T("Εμφανίσεις", "Impressions"), num: true }, { k: "clicks", label: T("Κλικ", "Clicks"), num: true }, { k: "position", label: T("Θέση", "Position"), num: true, fmt: (v) => f.n(v, 1) }]} /></Panel>
      </div>
      <div className="grid g2">
        <Panel title={T("Επισκέπτες από το εξωτερικό", "Visitors from abroad")} sub={L("sessions")}><BarList rows={d.countries} /></Panel>
        <Panel title={T("Ενδιαφέρον ανά επαρχία", "Interest per district")} sub={L("sessions")}><BarList rows={d.districts} color="#8BC53F" /></Panel>
      </div>
      <Panel title={T("Υπηρεσίες με περιθώριο", "Services with headroom")} sub={T("Υπόθεση προς έλεγχο: υπάρχει ενδιαφέρον που δεν γίνεται ενέργεια. Δεν είναι εκτίμηση εσόδων.", "A hypothesis to check: there is interest that does not turn into action. This is not a revenue estimate.")}>
        <Table rows={d.potential} cols={[{ k: "label", label: T("Υπηρεσία", "Service") }, { k: "views", label: L("views"), num: true }, { k: "interaction_rate", label: T("Ενέργειες /100", "Actions /100"), num: true, fmt: (v) => f.n(v, 2) }, { k: "impressions", label: T("Εμφανίσεις Google", "Google impressions"), num: true }, { k: "position", label: T("Θέση", "Position"), num: true, fmt: (v) => f.n(v, 1) }]} /></Panel>
    </>)}</Frame>
  );
}

// ------------------------------------------------------------------ I
function Ux() {
  const m = useModule("i"); const T = useT(); const f = useFmt(); const L = useLabel();
  const sev = (v: string) => <span className={"chip " + v}>{T(...(SEVERITY[v] || [v, v]))}</span>;
  return (
    <Frame m={m} mkey="i">{(d) => (<>
      <div className="kpis">
        <Kpi label={T("Σελίδες χωρίς σοβαρό ή μέτριο εύρημα", "Pages with no serious or moderate finding")} value={f.pct(d.health.score, 0)} note={`${f.n(d.health.pages - d.health.with_issues)} / ${f.n(d.health.pages)}`} />
        <Kpi label={T("Αλληλεπίδραση στο κινητό", "Engagement on mobile")} value={f.pct(d.mobile_gap.mobile)} note={`${T("υπολογιστής", "desktop")} ${f.pct(d.mobile_gap.desktop)}`} />
        <Kpi label={T("Τελευταίος έλεγχος", "Last check")} value={<span style={{ fontSize: 20 }}>{d.last_run ? f.stamp(d.last_run) : "–"}</span>} />
      </div>
      <Panel title={T("Οι δέκα πρώτες διορθώσεις", "The first ten fixes")} sub={T("Σειρά: βαρύτητα του προβλήματος επί σοβαρότητα επί προβολές της σελίδας.", "Order: weight of the problem times severity times the page's views.")}>
        <Table limit={10} rows={d.top10} cols={[{ k: "score", label: "#", sort: false, w: 30, fmt: (_v, r) => d.top10.indexOf(r) + 1 }, { k: "title", label: T("Σελίδα", "Page"), sort: false, fmt: pageCell }, { k: "label", label: T("Πρόβλημα", "Problem"), sort: false, fmt: (v, r) => <>{v}<span className="p">{r.detail}</span></> },
          { k: "severity", label: T("Σοβαρότητα", "Severity"), sort: false, fmt: sev }, { k: "views", label: L("views"), num: true, sort: false }]} /></Panel>
      <div className="grid g2">
        <Panel title={T("Ανά είδος προβλήματος", "Per kind of problem")}><Table rows={d.groups} cols={[{ k: "label", label: T("Πρόβλημα", "Problem") }, { k: "pages", label: T("Σελίδες", "Pages"), num: true }, { k: "high", label: T("Σοβαρά", "Serious"), num: true }, { k: "views", label: L("views"), num: true }]} /></Panel>
        <Panel title={T("Αναζήτηση μέσα στην ιστοσελίδα", "Search inside the website")} sub={T("Ό,τι δεν βρίσκεται είναι περιεχόμενο που λείπει ή δύσκολη πλοήγηση.", "What is not found is missing content or hard navigation.")}>
          <Table rows={d.site_search} cols={[{ k: "term", label: T("Όρος", "Term") }, { k: "searches", label: T("Αναζητήσεις", "Searches"), num: true }, { k: "no_result_rate", label: T("Χωρίς αποτέλεσμα", "No result"), num: true, fmt: (v) => (v > 50 ? <span className="down">{f.pct(v, 0)}</span> : f.pct(v, 0)) }]} /></Panel>
      </div>
      <Panel title={T("Όλα τα ευρήματα", "All findings")}><Table limit={15} rows={d.issues} cols={[{ k: "title", label: T("Σελίδα", "Page"), fmt: pageCell }, { k: "label", label: T("Πρόβλημα", "Problem"), fmt: (v, r) => <>{v}<span className="p">{r.detail}</span></> }, { k: "severity", label: T("Σοβαρότητα", "Severity"), fmt: sev }, { k: "views", label: L("views"), num: true }]} /></Panel>
      <Panel title={T("Κώδικας τρίτων στην ιστοσελίδα", "Third-party code on the website")} sub={T("Για έλεγχο από τον Υπεύθυνο Προστασίας Δεδομένων: τι φορτώνει η ιστοσελίδα και αν φορτώνει σε σελίδες με φόρμα.", "For the Data Protection Officer to review: what the site loads, and whether it loads on pages with a form.")}>
        {d.tags.length ? <ul style={{ margin: 0, paddingLeft: 18 }}>{d.tags.map((t: any, i: number) => <li key={i}>{t.detail}</li>)}</ul> : <span className="muted">{T("Δεν έχει γίνει έλεγχος ακόμη.", "No check has run yet.")}</span>}
        <p className="note">{T("Ο αυτόματος έλεγχος βρίσκει περίπου τα μισά προβλήματα προσβασιμότητας. Δεν αντικαθιστά έλεγχο από άνθρωπο με βάση το WCAG 2.1 AA.", "Automated checks find about half of accessibility problems. They do not replace a manual review against WCAG 2.1 AA.")}</p>
      </Panel>
    </>)}</Frame>
  );
}

export const MODULE_PAGES: Record<string, () => JSX.Element> = { a: Dashboard, b: Audience, c: Services, d: Appointments, e: Search, f: Content, g: Ads, h: Revenue, i: Ux };
