import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { go } from "../app";
import { fmtDT, fsz, KIND, toLocalInput, useApp } from "../ctx";
import { Empty, Field, Modal, Pill, Thumb, ask } from "../ui";
import { DecisionBar, History } from "./Approvals";
import { Templates } from "./Admin";
import { CardMaker } from "./Cards";
import { BrandGuide } from "./LibraryExtras";
import { ConsentLine, UploadForm } from "./Library";

/** The caption that goes with a card: the template's text with the card's own details in place of its brackets. */
const cardCaption = (text: string, f: any, el: boolean) => {
  const put = (s: string, mark: string, v?: string) => v?.trim() ? s.split(mark).join(v.trim()) : s;
  if (f.kind === "doctor") {
    const who = [f.prefix, f.name].map((x: string) => (x || "").trim()).filter(Boolean).join(" ");
    if (!el) return text;   // the card is written in Greek; the English brackets stay for the editor
    return put(put(put(text, "Δρ. [Όνομα και επώνυμο]", who), "[Ειδικότητα]", f.specialty), "[Νοσοκομείο]", f.hospital);
  }
  const line = (el ? f.caption_el : f.caption_en || "").trim(), mark = el ? "[Εξοπλισμός]" : "[Equipment]";
  return line ? text.split("\n").map(l => l.includes(mark) ? line : l).join("\n") : text;
};

const blank = () => ({ id: null as number | null, text_el: "", text_en: "", accounts: [] as number[], asset_ids: [] as number[], formats: {} as Record<string, string>,
  checks: {} as Record<string, boolean>, sensitive: false, scheduled_at: null as string | null, campaign_id: null as number | null, health_day_id: null as number | null, event_id: null as number | null, status: "draft" });

export function Compose({ arg, arg2 }: { arg?: string; arg2?: string }) {
  const { L, B, meta, err, toast, can } = useApp();
  const [d, setD] = useState<any>(blank());
  const [post, setPost] = useState<any>(null);          // server copy, for rights, history, comments
  const [assets, setAssets] = useState<any[]>([]);       // library, to resolve attachments
  const [camps, setCamps] = useState<any[]>([]);
  const [tpls, setTpls] = useState<any[]>([]);
  const [blockers, setBlockers] = useState<any[]>([]);
  const [tab, setTab] = useState("");
  const [modal, setModal] = useState<"" | "pick" | "upload" | "card" | "brand">("");
  const [ai, setAi] = useState<any>(null);
  const [topic, setTopic] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [tplBox, setTplBox] = useState<null | "manage" | "save">(null);
  const loadTpls = () => api.get("/templates").then((t: any[]) => setTpls(t.filter(x => x.active))).catch(() => { });
  const dirty = useRef(false);

  const isNew = !arg || arg === "new";
  const editPerm = meta.me.perms["post.edit"];
  const myAccounts = meta.accounts.filter((a: any) => a.active && editPerm && (editPerm.full || editPerm.units.includes(a.unit)));
  const ro = isNew ? !can("post.edit") : !post?.can.edit;
  const set = (patch: any) => { dirty.current = true; setD((x: any) => ({ ...x, ...patch })); };

  const [evName, setEvName] = useState("");
  useEffect(() => { if (d.event_id && !evName && can("events.view")) api.get(`/events/${d.event_id}`).then((x: any) => setEvName(x.title)).catch(() => { }); }, [d.event_id]);
  const fromServer = (p: any) => { setPost(p); dirty.current = false; setD({ id: p.id, text_el: p.text_el, text_en: p.text_en, accounts: p.accounts, asset_ids: p.asset_ids, formats: p.formats, checks: p.checks, sensitive: p.sensitive, scheduled_at: p.scheduled_at, campaign_id: p.campaign_id, health_day_id: p.health_day_id ?? null, event_id: p.event_id ?? null, status: p.status }); };
  const loadAssets = () => api.get("/assets").then(setAssets).catch(err);
  useEffect(() => {
    loadAssets();
    loadTpls();
    // from the Overview's reminder for a calendar date: the date, the link to it and a first text to check
    if (isNew) try { const k = JSON.parse(sessionStorage.getItem("esocial_keyday") || "null"); sessionStorage.removeItem("esocial_keyday");
      if (k?.id) { setD((x: any) => ({ ...x, health_day_id: k.id, scheduled_at: new Date(k.date + "T10:00").toISOString() })); dirty.current = true;
        api.post(`/health-days/${k.id}/proposal`, {}).then((r: any) => { setD((x: any) => x.text_el.trim() ? x : { ...x, text_el: r.text });
          toast(r.stub ? L("Η ημερομηνία ορίστηκε. Ο βοηθός δεν είναι συνδεδεμένος: συμπληρώστε το κείμενο στις αγκύλες.", "The date is set. The assistant is not connected: complete the text in the brackets.") : L("Ο βοηθός πρότεινε κείμενο για την ημέρα. Ελέγξτε το πριν το υποβάλετε.", "The assistant proposed a text for the day. Check it before you submit.")); }).catch(err); } } catch { /* no reminder was handed over */ }
    // from an event's page: the post keeps the link to the event
    if (isNew) try { const k = JSON.parse(sessionStorage.getItem("esocial_event") || "null"); sessionStorage.removeItem("esocial_event");
      if (k?.id) { setD((x: any) => ({ ...x, event_id: k.id })); setEvName(k.title || ""); dirty.current = true; } } catch { /* no event was handed over */ }
    if (can("camp.view")) api.get("/campaigns").then((cs: any[]) => {
      setCamps(cs);
      if (isNew && arg2) { const c = cs.find(x => String(x.id) === arg2); if (c) setD((x: any) => ({ ...x, campaign_id: c.id, accounts: c.accounts.filter((id: number) => myAccounts.some((a: any) => a.id === id)) })); }
    }).catch(err);
    if (!isNew) api.get(`/posts/${arg}`).then(fromServer).catch(e => { err(e); go("calendar"); });
  }, []);

  // live checks: the same rules the server applies on submit
  useEffect(() => {
    if (ro) return;
    const t = setTimeout(() => api.post("/posts/blockers", { text_el: d.text_el, accounts: d.accounts, asset_ids: d.asset_ids, formats: d.formats, checks: d.checks }).then(setBlockers).catch(() => { }), 350);
    return () => clearTimeout(t);
  }, [d.text_el, d.accounts, d.asset_ids, d.formats, d.checks, ro, assets]);

  const acc = (id: number) => meta.accounts.find((a: any) => a.id === id);
  const nets: string[] = useMemo(() => [...new Set<string>(d.accounts.map((id: number) => acc(id).network))], [d.accounts]);
  const files = d.asset_ids.map((id: number) => assets.find(a => a.id === id)).filter(Boolean);
  const lims = d.accounts.map((id: number) => meta.nets[acc(id).network].lim), minLim = lims.length ? Math.min(...lims) : 0;
  const camp = camps.find(c => c.id === d.campaign_id);
  // the calendar date this post is for: the one it is linked to, else one that falls on the post's day
  const sd = d.scheduled_at ? new Date(d.scheduled_at) : null;
  const keyDay = meta.health_days.find((h: any) => h.id === d.health_day_id) || (sd && meta.health_days.find((h: any) => h.month === sd.getMonth() + 1 && h.day === sd.getDate())) || null;
  const curTab = nets.includes(tab) ? tab : nets[0];
  const allBlockers = [...(d.scheduled_at ? [] : [{ el: "Ορίστε ημερομηνία και ώρα.", en: "Set a date and time." }]), ...blockers];
  const manual = nets.filter(n => { const f = d.formats[n] || meta.formats[n][0][0]; return (meta.formats[n].find((z: any) => z[0] === f) || [])[2] === "manual"; });

  const payload = () => ({ text_el: d.text_el, text_en: d.text_en, accounts: d.accounts, asset_ids: d.asset_ids, formats: d.formats, checks: d.checks, sensitive: d.sensitive, scheduled_at: d.scheduled_at, campaign_id: d.campaign_id, health_day_id: d.health_day_id, event_id: d.event_id });
  const save = async (thenSubmit = false) => {
    setBusy(true);
    try {
      let p = d.id ? (dirty.current ? await api.put(`/posts/${d.id}`, payload()) : post) : await api.post("/posts", payload());
      if (thenSubmit) p = await api.post(`/posts/${p.id}/submit`);
      toast(thenSubmit ? L("Στάλθηκε για έγκριση.", "Sent for approval.") : p.status === "review" && post?.status !== "draft" ? L("Αποθηκεύτηκε. Η ανάρτηση επέστρεψε για έγκριση.", "Saved. The post went back for approval.") : L("Αποθηκεύτηκε.", "Saved."));
      if (!d.id) go(`compose/${p.id}`); else reload();
    } catch (e) { err(e); } finally { setBusy(false); }
  };
  const reload = () => api.get(`/posts/${d.id}`).then(fromServer).catch(err);
  const clear = async () => {
    const used = d.text_el || d.text_en || d.asset_ids.length || d.accounts.length || d.scheduled_at;
    if (used && !await ask(L("Να καθαριστεί η ανάρτηση; Ό,τι γράψατε θα χαθεί.", "Clear this post? What you wrote will be lost."))) return;
    setD(blank()); setAi(null); setTopic(""); setNote(""); setBlockers([]); dirty.current = false;
  };
  const del = async () => { if (!await ask(L("Διαγραφή της ανάρτησης;", "Delete this post?"))) return; try { await api.del(`/posts/${d.id}`); toast(L("Διαγράφηκε.", "Deleted.")); go("calendar"); } catch (e) { err(e); } };
  const published = async () => { if (!await ask(L("Η ανάρτηση δημοσιεύτηκε στα δίκτυα; Μετά δεν αλλάζει.", "Has this post gone out on the networks? It can't be changed afterwards."))) return; try { await api.post(`/posts/${d.id}/published`); reload(); } catch (e) { err(e); } };
  const addNote = async () => { try { await api.post(`/posts/${d.id}/comments`, { text: note }); setNote(""); reload(); } catch (e) { err(e); } };

  const assist = async (action: string, text: string, extra: any = {}) => {
    const withImages = action === "caption" || action === "check_images";
    if (!withImages && !text.trim()) { toast(action === "draft" ? L("Γράψτε πρώτα το θέμα στο πεδίο δίπλα στο κουμπί.", "Type the topic in the box next to the button first.") : L("Γράψτε πρώτα το κείμενο της ανάρτησης στο πεδίο «Κείμενο στα ελληνικά». Ο βοηθός δουλεύει πάνω σε αυτό.", "Write the post in the “Greek text” box first. The assistant works on that text.")); return; }
    setAi({ action, loading: true });
    try { const r = await api.post("/ai", { action, text, lang: L("Greek", "English"), ...extra }); setAi({ action, ...r }); }
    catch (e: any) {
      setAi(null);
      if (e?.detail === "NO_IMAGES_PEOPLE") toast(L("Οι εικόνες δείχνουν αναγνωρίσιμα πρόσωπα και δεν στέλνονται στον βοηθό.", "The images show recognisable people and are not sent to the assistant."));
      else if (e?.detail === "NO_IMAGES") toast(L("Η ανάρτηση δεν έχει εικόνες που μπορεί να διαβάσει ο βοηθός.", "The post has no images the assistant can read."));
      else err(e);
    }
  };
  const useAi = () => {
    if (ai.action === "draft" || ai.action === "shorten" || ai.action === "caption") set({ text_el: ai.text });
    if (ai.action === "translate") set({ text_en: ai.text });
    if (ai.action === "hashtags") set({ text_el: (d.text_el + " " + ai.text).trim() });
    setAi(null);
  };
  const bestTime = () => {
    const n = nets[0]; if (!n) { toast(L("Επιλέξτε πρώτα λογαριασμό.", "Choose an account first.")); return; }
    const [dow, hm] = meta.best[n]; const [h, m] = hm.split(":").map(Number);
    const t = new Date(); t.setHours(h, m, 0, 0);
    do t.setDate(t.getDate() + 1); while ((t.getDay() + 6) % 7 !== dow);
    set({ scheduled_at: t.toISOString() });
    toast(L(`Προτεινόμενη ώρα για ${meta.nets[n].n}. Η πρόταση είναι ενδεικτική μέχρι να εισαχθούν στατιστικά.`, `Suggested time for ${meta.nets[n].n}. Indicative until statistics are loaded.`));
  };
  const shortLink = async () => {
    const url = prompt(L("Η διεύθυνση που θέλετε να μπει στην ανάρτηση (https://…)", "The address you want in the post (https://…)"), "https://");
    if (!url || url === "https://") return;
    try { const r = await api.post("/links", { url: url.trim(), campaign_id: d.campaign_id }); set({ text_el: (d.text_el + " " + r.short).trim() });
      toast(L("Ο σύντομος σύνδεσμος μπήκε στο κείμενο. Τα κλικ του μετριούνται.", "The short link was added to the text. Its clicks are counted.")); }
    catch (e: any) { toast(e.status === 422 ? L("Η διεύθυνση πρέπει να ξεκινά με https:// και να μην έχει κενά.", "The address must start with https:// and have no spaces.") : L("Παρουσιάστηκε σφάλμα. Δοκιμάστε ξανά.", "Something went wrong. Try again.")); }
  };
  const move = (i: number) => { const a = [...d.asset_ids];[a[i - 1], a[i]] = [a[i], a[i - 1]]; set({ asset_ids: a }); };

  const groups = meta.units.map((u: any) => ({ u, list: (ro ? meta.accounts.filter((a: any) => d.accounts.includes(a.id)) : myAccounts).filter((a: any) => a.unit === u.key) })).filter((g: any) => g.list.length);
  const CHECKS: [string, string, string][] = [
    ["pd", "Δεν υπάρχουν προσωπικά δεδομένα ή δεδομένα υγείας, και υπάρχει συγκατάθεση για κάθε πρόσωπο που αναγνωρίζεται", "No personal or health data, and consent exists for every identifiable person"],
    ["cl", "Οι ιατρικές αναφορές έχουν ελεγχθεί", "Medical statements have been checked"],
    ["un", "Η ανάρτηση αφορά το σωστό νοσοκομείο και τους σωστούς λογαριασμούς", "The post is for the right hospital and accounts"]];

  return <div className="grid g2" style={{ alignItems: "start" }}>
    <section className="card">
      <div className="row"><h2>{d.id ? L("Ανάρτηση #", "Post #") + d.id : L("Νέα ανάρτηση", "New post")}</h2><Pill s={d.status} />
        <span className="sp" />{post && <span className="muted small">{L("Συντάκτης: ", "Owner: ")}{post.owner.name}, v{post.version}</span>}</div>
      {ro && <div className="box info" style={{ marginTop: 10 }}>{d.status === "published" ? L("Η ανάρτηση έχει δημοσιευτεί και τηρείται ως αρχείο.", "This post is published and kept as a record.") : L("Μόνο για ανάγνωση.", "Read-only.")}</div>}

      <fieldset disabled={ro} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
        <div className="f" style={{ fontWeight: "bold", margin: "14px 0 6px" }} id="accLabel">{L("Λογαριασμοί", "Accounts")}</div>
        {groups.map(({ u, list }: any) => <div key={u.key} role="group" aria-label={B(u)} style={{ marginBottom: 8 }}>
          <div className="small muted" style={{ marginBottom: 4 }}>{B(u)}</div>
          <div className="chips">{list.map((a: any) => <label key={a.id} className="chip">
            <input type="checkbox" checked={d.accounts.includes(a.id)} onChange={e => set({ accounts: e.target.checked ? [...d.accounts, a.id].sort((x, y) => x - y) : d.accounts.filter((x: number) => x !== a.id) })} />
            <span className="net" aria-hidden="true">{meta.nets[a.network].s}</span><span>{meta.nets[a.network].n}: {B(a)}</span></label>)}</div></div>)}

        {nets.some(n => meta.formats[n].length > 1) && <><div className="f" style={{ fontWeight: "bold", margin: "12px 0 6px" }}>{L("Μορφή ανά δίκτυο", "Format per network")}</div>
          <div className="row">{nets.filter(n => meta.formats[n].length > 1).map(n => <label key={n} className="row small" style={{ gap: 6 }}>{meta.nets[n].n}
            <select value={d.formats[n] || meta.formats[n][0][0]} onChange={e => set({ formats: { ...d.formats, [n]: e.target.value } })}>{meta.formats[n].map((f: any) => <option key={f[0]} value={f[0]}>{L(f[1].el, f[1].en)}</option>)}</select></label>)}</div></>}
        {manual.length > 0 && <div className="box info" style={{ marginTop: 8 }}>{L(`${manual.map(n => meta.nets[n].n).join(", ")} Story: δεν δημοσιεύεται αυτόματα. Ανεβαίνει από το κινητό.`, `${manual.map(n => meta.nets[n].n).join(", ")} Story: not published automatically. It goes out from the phone.`)}</div>}

        {tpls.some(t => !t.card) && ["draft", "changes"].includes(d.status) && <Field label={L("Ξεκινήστε από πρότυπο", "Start from a template")} opt={L("προαιρετικό", "optional")}>
          <select value="" onChange={async e => { const t = tpls.find(x => String(x.id) === e.target.value); if (!t) return;
            if ((d.text_el.trim() || d.text_en.trim()) && !await ask(L("Το κείμενο που έχετε γράψει θα αντικατασταθεί. Συνέχεια;", "The text you have written will be replaced. Continue?"))) return;
            set({ text_el: t.text_el, text_en: t.text_en || "" }); }}>
            <option value="">{L("Επιλέξτε πρότυπο…", "Choose a template…")}</option>{tpls.filter(t => !t.card).map(t => <option key={t.id} value={t.id}>{B(t)}</option>)}</select></Field>}
        {editPerm?.full && <div className="row" style={{ marginTop: 4, gap: 6 }}>
          <button type="button" className="btn sm" onClick={() => setTplBox("manage")}>{L("Πρότυπα: νέο ή αλλαγή", "Templates: new or edit")}</button>
          {d.text_el.trim().length >= 5 && <button type="button" className="btn sm" onClick={() => setTplBox("save")}>{L("Αποθήκευση του κειμένου ως πρότυπο", "Save this text as a template")}</button>}</div>}
        <Field label={L("Κείμενο στα ελληνικά", "Greek text")}><textarea lang="el" value={d.text_el} onChange={e => set({ text_el: e.target.value })} style={{ minHeight: 130 }} aria-describedby="cnt" /></Field>
        {!ro && <div className="row" style={{ justifyContent: "flex-end", marginTop: 4 }}><button type="button" className="btn sm" onClick={shortLink}>{L("Σύντομος σύνδεσμος", "Short link")}</button></div>}
        <div id="cnt" className={"small " + (minLim && d.text_el.length > minLim ? "neg" : "muted")} style={{ textAlign: "right" }}>
          {d.text_el.length}{minLim ? ` / ${minLim} ${L("χαρακτήρες (το μικρότερο όριο από τα δίκτυα που επιλέξατε)", "characters (lowest limit of the chosen networks)")}` : ` ${L("χαρακτήρες", "characters")}`}</div>
        <Field label={L("Κείμενο στα αγγλικά", "English text")} opt={L("προαιρετικό", "optional")}><textarea lang="en" value={d.text_en} onChange={e => set({ text_en: e.target.value })} style={{ minHeight: 80 }} /></Field>

        <div className="row" style={{ alignItems: "flex-end" }}>
          <Field label={L("Ημερομηνία και ώρα", "Date and time")}><input type="datetime-local" value={toLocalInput(d.scheduled_at)} onChange={e => set({ scheduled_at: e.target.value ? new Date(e.target.value).toISOString() : null })} /></Field>
          {keyDay && <label className="check" style={{ flexBasis: "100%" }}><input type="checkbox" disabled={ro} checked={d.health_day_id === keyDay.id} onChange={e => set({ health_day_id: e.target.checked ? keyDay.id : null })} /><span>{L("Η ανάρτηση είναι για: ", "This post is for: ")}<b>{B(keyDay)}</b> <span className="small muted">{L("(με το τικ σταματά η υπενθύμιση για την ημέρα)", "(the tick stops the reminder for this date)")}</span></span></label>}
          {d.event_id && <div className="box info row" style={{ flexBasis: "100%" }}><span>{L("Η ανάρτηση είναι για την εκδήλωση: ", "This post is for the event: ")}{can("events.view") ? <a href={`#/events/${d.event_id}`}><b>{evName || "#" + d.event_id}</b></a> : <b>{evName || "#" + d.event_id}</b>}</span><span className="sp" />
            {!ro && <button type="button" className="btn sm" onClick={() => set({ event_id: null })}>{L("Αποσύνδεση", "Unlink")}</button>}</div>}
          <button type="button" className="btn" onClick={bestTime}>{L("Καλύτερη ώρα", "Best time")}</button>
          {camps.length > 0 && <Field label={L("Εκστρατεία", "Campaign")}><select value={d.campaign_id || ""} onChange={e => set({ campaign_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">—</option>{camps.map(c => <option key={c.id} value={c.id}>{B(c)}</option>)}</select></Field>}
        </div>
        {camp && (camp.audience || camp.messages) && <div className="box info" style={{ marginTop: 8 }}>{camp.audience && <div><b className="small">{L("Σε ποιους απευθύνεται", "Audience")}:</b> {camp.audience}</div>}
          {camp.messages && <div><b className="small">{L("Βασικά μηνύματα", "Key messages")}:</b> {camp.messages.split("\n").filter((m: string) => m.trim()).join(" · ")}</div>}
          <span className="small muted">{L("Ο βοηθός τα λαμβάνει υπόψη στο «Πρόχειρο από τον βοηθό».", "The assistant takes them into account in “Draft from the assistant”.")}</span></div>}
        {camp && (camp.hashtags || camp.utm) && <div className="box info" style={{ marginTop: 8 }}><span>{camp.hashtags}{camp.utm && ` · utm_campaign=${camp.utm}`}</span>{" "}
          {camp.hashtags && !d.text_el.includes(camp.hashtags) && <button type="button" className="btn sm" onClick={() => set({ text_el: (d.text_el + "\n\n" + camp.hashtags).trim() })}>{L("Προσθήκη hashtags", "Add hashtags")}</button>}</div>}
        {["approved", "scheduled", "review"].includes(d.status) && !ro && <div className="box warn" style={{ marginTop: 8 }}>{L("Αν αλλάξετε κάτι, η ανάρτηση επιστρέφει για νέα έγκριση.", "If you change anything, the post goes back for a new approval.")}</div>}

        <div className="f" style={{ fontWeight: "bold", margin: "14px 0 6px" }}>{L("Συνημμένα: εικόνες, βίντεο, PDF και άλλα αρχεία", "Attachments: images, video, PDF and other files")}</div>
        {files.length === 0 && <Empty>{L("Δεν υπάρχουν συνημμένα.", "No attachments yet.")}</Empty>}
        {files.map((a: any, i: number) => <div key={a.id} className="item">
          <Thumb a={a} />
          <div className="body"><b>{B(a)}</b> <span className="small muted">{L(...KIND[a.kind])}, {fsz(a.size)}</span>
            <div className="row small" style={{ gap: 6, margin: "4px 0" }}>{nets.map(n => { const c = a.compat[n]; return <span key={n} className={"pill " + (c === "y" ? "approved" : c === "w" ? "review" : "changes")}>
              {meta.nets[n].n}: {c === "y" ? L("κανονικά", "native") : c === "w" ? L("ως σύνδεσμος λήψης", "as download link") : L("δεν υποστηρίζεται", "not supported")}</span>; })}</div>
            <ConsentLine a={a} />{!a.alt_el && <span className="neg small"> · {L("λείπει περιγραφή", "description missing")}</span>}{a.kind === "video" && !a.captions && <span className="neg small"> · {L("χωρίς υπότιτλους", "no captions")}</span>}</div>
          {!ro && <div className="row" style={{ gap: 4 }}>{i > 0 && <button type="button" className="btn sm" onClick={() => move(i)} aria-label={L("Μετακίνηση πάνω", "Move up")}>↑</button>}
            <button type="button" className="btn sm" onClick={() => set({ asset_ids: d.asset_ids.filter((x: number) => x !== a.id) })}>{L("Αφαίρεση", "Remove")}</button></div>}
        </div>)}
        {!ro && <div className="row" style={{ marginTop: 8 }}><button type="button" className="btn" onClick={() => setModal("pick")}>{L("Από τη βιβλιοθήκη", "From the library")}</button>
          {can("lib.upload") && <button type="button" className="btn" onClick={() => setModal("upload")}>{L("Ανέβασμα από τη συσκευή", "Upload from this device")}</button>}
          {can("lib.upload") && <button type="button" className="btn p" onClick={() => setModal("card")}>{L("Δημιουργία κάρτας", "Make a card")}</button>}
          <button type="button" className="btn" onClick={() => setModal("brand")}>{L("Οδηγός ταυτότητας ΟΚΥπΥ", "SHSO brand guidelines")}</button></div>}

        <div className="f" style={{ fontWeight: "bold", margin: "16px 0 2px" }}>{L("Έλεγχοι πριν από την υποβολή", "Checks before you submit")}</div>
        {CHECKS.map(([k, el, en]) => <label key={k} className="check"><input type="checkbox" checked={!!d.checks[k]} onChange={e => set({ checks: { ...d.checks, [k]: e.target.checked } })} /><span>{L(el, en)}</span></label>)}
        <label className="check"><input type="checkbox" checked={d.sensitive} onChange={e => set({ sensitive: e.target.checked })} />
          <span>{L("Ιατρικός ισχυρισμός, αναφορά σε ασθενή ή ευαίσθητο θέμα: χρειάζεται και δεύτερη έγκριση", "Medical claim, reference to a patient or sensitive topic: needs a second approval")}</span></label>
      </fieldset>

      {!ro && <div className="sticky-actions stack" style={{ gap: 10 }}>
        {["draft", "changes"].includes(d.status) && (allBlockers.length ? <div className="box warn" role="status"><b>{L("Πριν από την υποβολή:", "Before you submit:")}</b><ul>{allBlockers.map((b, i) => <li key={i}>{L(b.el, b.en)}</li>)}</ul></div>
          : <div className="box ok" role="status">{L("Όλα έτοιμα για υποβολή.", "Ready to submit.")}</div>)}
        <div className="row">
          <span className="sp" />
          {!d.id && <button className="btn d" disabled={busy} onClick={clear}>{L("Καθαρισμός", "Clear")}</button>}
          {post?.can.delete && <button className="btn d" disabled={busy} onClick={del}>{L("Διαγραφή", "Delete")}</button>}
          <button className="btn" disabled={busy} onClick={() => save(false)}>{["draft", "changes"].includes(d.status) ? L("Αποθήκευση ως πρόχειρο", "Save draft") : L("Αποθήκευση αλλαγών", "Save changes")}</button>
          {["draft", "changes"].includes(d.status) && <button className="btn p" disabled={busy || allBlockers.length > 0} onClick={() => save(true)}>{L("Υποβολή για έγκριση", "Submit for approval")}</button>}
          {post?.can.publish && <button className="btn g" onClick={published}>{L("Σήμανση ως δημοσιευμένη", "Mark as published")}</button>}
        </div>
      </div>}
    </section>

    <div className="stack">
      {post && post.can.approve && <section className="card stack"><h2>{L("Έγκριση", "Approval")}</h2><DecisionBar post={post} onDone={reload} /></section>}
      {!ro && <section className="card" style={{ background: "var(--blue-soft)", boxShadow: "none" }}>
        <h2>{L("Βοηθός σύνταξης", "Writing assistant")}</h2>
        <p className="small muted" style={{ margin: "4px 0 8px" }}>{meta.ai_stub ? L("Δοκιμαστική λειτουργία: ο βοηθός δεν έχει συνδεθεί ακόμη και δίνει έτοιμες απαντήσεις.", "Test mode: the assistant is not connected yet and gives canned answers.") : L("Ο βοηθός προτείνει, εσείς αποφασίζετε. Τίποτα δεν αποθηκεύεται ούτε στέλνεται χωρίς εσάς.", "The assistant suggests, you decide. Nothing is saved or sent without you.")}</p>
        <div className="row"><input type="text" style={{ flex: "1 1 180px" }} value={topic} onChange={e => setTopic(e.target.value)} aria-label={L("Θέμα", "Topic")} placeholder={L("Θέμα, π.χ. «αντιγριπικό εμβόλιο για άνω των 65»", "Topic, e.g. “flu vaccine for people over 65”")} />
          <button className="btn p" onClick={() => assist("draft", topic, d.campaign_id ? { campaign_id: d.campaign_id } : {})}>{L("Πρόχειρο από τον βοηθό", "Draft from the assistant")}</button></div>
        <p className="small muted" style={{ margin: "10px 0 0" }}>{L("Τα παρακάτω δουλεύουν πάνω στο «Κείμενο στα ελληνικά»:", "These work on the “Greek text” box:")}</p>
        <div className="row" style={{ marginTop: 4 }}>
          <button className="btn sm" onClick={() => assist("translate", d.text_el, { target: "English" })}>{L("Μετάφραση στα αγγλικά", "Translate to English")}</button>
          <button className="btn sm" onClick={() => assist("shorten", d.text_el, { limit: minLim || 280 })}>{L("Πιο σύντομο", "Shorten")}</button>
          <button className="btn sm" onClick={() => assist("hashtags", d.text_el)}>Hashtags</button>
          <button className="btn sm" onClick={() => assist("check", d.text_el)}>{L("Έλεγχος κειμένου", "Check text")}</button></div>
        {files.some((f: any) => f.kind === "image") && <>
          <p className="small muted" style={{ margin: "10px 0 0" }}>{L("Με τις εικόνες της ανάρτησης. Στέλνονται στον βοηθό μόνο όταν πατήσετε εδώ, και ποτέ όσες δείχνουν αναγνωρίσιμα πρόσωπα:", "With the post's images. They are sent to the assistant only when you press here, and never those showing recognisable people:")}</p>
          <div className="row" style={{ marginTop: 4 }}>
            <button className="btn sm" onClick={() => assist("caption", d.text_el, { asset_ids: d.asset_ids })}>{L("Κείμενο από τις εικόνες", "Text from the images")}</button>
            <button className="btn sm" onClick={() => assist("check_images", d.text_el, { asset_ids: d.asset_ids })}>{L("Έλεγχος κειμένου και εικόνων", "Check text and images")}</button></div></>}
        {ai && <div className="box info" style={{ marginTop: 10 }} aria-live="polite">{ai.loading ? "…" : <>
          <div style={{ whiteSpace: "pre-wrap" }}>{ai.action.startsWith("check") && ai.text === "OK" ? L("Δεν βρέθηκε κάτι που χρειάζεται προσοχή.", "Nothing found that needs attention.") : ai.text}</div>
          {ai.images > 0 && <p className="small muted" style={{ margin: "6px 0 0" }}>{L(`Ο βοηθός διάβασε ${ai.images} ${ai.images === 1 ? "εικόνα" : "εικόνες"}.`, `The assistant read ${ai.images} ${ai.images === 1 ? "image" : "images"}.`)}{ai.skipped_people > 0 && " " + L(`${ai.skipped_people} με αναγνωρίσιμα πρόσωπα δεν ${ai.skipped_people === 1 ? "στάλθηκε" : "στάλθηκαν"}.`, `${ai.skipped_people} showing recognisable people ${ai.skipped_people === 1 ? "was" : "were"} not sent.`)}</p>}
          <div className="row" style={{ marginTop: 8 }}>{!ai.action.startsWith("check") && <button className="btn sm p" onClick={useAi}>{L("Χρήση", "Use this")}</button>}<button className="btn sm" onClick={() => setAi(null)}>{L("Κλείσιμο", "Dismiss")}</button></div></>}</div>}
      </section>}

      <section className="card">
        <h2>{L("Προεπισκόπηση ανά δίκτυο", "Preview by network")}</h2>
        {!curTab ? <Empty>{L("Επιλέξτε λογαριασμό για να δείτε την προεπισκόπηση.", "Choose an account to see the preview.")}</Empty> : <>
          <div className="tabs" role="tablist">{nets.map(n => <button key={n} role="tab" aria-selected={n === curTab} onClick={() => setTab(n)}>{meta.nets[n].n}</button>)}</div>
          {(() => {
            const lim = meta.nets[curTab].lim, a = meta.accounts.find((x: any) => d.accounts.includes(x.id) && x.network === curTab);
            const txt = d.text_el + (curTab === "li" && d.text_en ? "\n\n— English —\n" + d.text_en : ""), cut = txt.length > lim;
            const vis = files.filter((f: any) => f.compat[curTab] === "y"), links = files.filter((f: any) => f.compat[curTab] === "w");
            return <><div className="prev"><b>{B(a)}</b><div className="small muted">{fmtDT(d.scheduled_at)}</div>
              <div className="txt">{(cut ? txt.slice(0, lim) : txt) || <span className="muted">{L("Εδώ θα δείτε το κείμενο", "Your text will appear here")}</span>}{cut && <span className="neg"> …{L("[κόβεται]", "[cut off]")}</span>}</div>
              {vis.filter((f: any) => f.kind === "image").map((f: any) => <img key={f.id} src={`/api/assets/${f.id}/${f.has_thumb ? "thumb" : "file"}`} alt={B(f, "alt")} style={{ marginBottom: 6 }} />)}
              {vis.filter((f: any) => f.kind !== "image").map((f: any) => <div key={f.id} className="box info" style={{ marginBottom: 6 }}>{L(...KIND[f.kind])}: {B(f)}</div>)}
              {links.map((f: any) => <div key={f.id} className="small"><span aria-hidden="true">↓ </span>{L("Σύνδεσμος λήψης: ", "Download link: ")}{f.filename}</div>)}</div>
              <p className="small muted" style={{ margin: "6px 0 0" }}>{txt.length} / {lim} {L("χαρακτήρες", "characters")}{curTab === "li" && L(". Στο LinkedIn δημοσιεύονται και οι δύο γλώσσες.", ". LinkedIn shows both languages.")}</p></>;
          })()}</>}
      </section>

      {post && <section className="card stack">
        <h2>{L("Ιστορικό και σημειώσεις", "History and notes")}</h2>
        {post.history.length === 0 && post.comments.length === 0 && <Empty>{L("Δεν υπάρχει ιστορικό ακόμη.", "No history yet.")}</Empty>}
        <History post={post} />
        {post.archive && <div className={"box " + (post.archive.status === "sent" ? "ok" : post.archive.status === "failed" ? "err" : "info")}>
          {post.archive.status === "sent" ? L(`Καταχωρίστηκε στο eArchive με αριθμό ${post.archive.protocol_number}.`, `Filed in eArchive under number ${post.archive.protocol_number}.`)
            : post.archive.status === "failed" ? L("Το eArchive δεν δέχτηκε την καταχώριση. Ενημερώστε τον διαχειριστή.", "eArchive refused the record. Tell the administrator.")
              : L("Περιμένει να σταλεί στο eArchive.", "Waiting to be sent to eArchive.")}</div>}
        {post.comments.map((c: any) => <div key={c.id} className="small"><b>{c.user}</b> <span className="muted">{fmtDT(c.at)}</span><div style={{ whiteSpace: "pre-wrap" }}>{c.text}</div></div>)}
        {(can("post.edit") || can("post.approve")) && <div className="row"><input type="text" style={{ flex: 1 }} value={note} onChange={e => setNote(e.target.value)} aria-label={L("Εσωτερική σημείωση", "Internal note")} placeholder={L("Εσωτερική σημείωση για την ομάδα", "Internal note for the team")} />
          <button className="btn" disabled={!note.trim()} onClick={addNote}>{L("Προσθήκη", "Add")}</button></div>}
      </section>}
    </div>

    {modal === "pick" && <Modal wide title={L("Επιλογή από τη βιβλιοθήκη", "Choose from the library")} onClose={() => setModal("")}>
      <div className="list">{assets.filter(a => !d.asset_ids.includes(a.id)).map(a => { const bad = ["expired", "none"].includes(a.consent_state.k); return <div key={a.id} className="item">
        <Thumb a={a} /><div className="body"><b>{B(a)}</b> <span className="small muted">{L(...KIND[a.kind])}</span><br /><ConsentLine a={a} /></div>
        <button className="btn sm" disabled={bad} title={bad ? L("Δεν μπορεί να χρησιμοποιηθεί χωρίς ισχύουσα συγκατάθεση", "Can't be used without valid consent") : undefined} onClick={() => { set({ asset_ids: [...d.asset_ids, a.id] }); setModal(""); }}>{L("Προσθήκη", "Add")}</button></div>; })}</div>
    </Modal>}
    {modal === "upload" && <Modal title={L("Ανέβασμα αρχείου", "Upload a file")} onClose={() => setModal("")}>
      <UploadForm onCancel={() => setModal("")} onDone={list => { setAssets(x => [...list, ...x]); set({ asset_ids: [...d.asset_ids, ...list.map((a: any) => a.id)] }); setModal(""); }} /></Modal>}
    {modal === "brand" && <BrandGuide onClose={() => setModal("")} />}
    {modal === "card" && <CardMaker onClose={() => setModal("")} onDone={(a, form) => { setAssets(x => [a, ...x]);
      // the card's caption goes into an empty post, with what the card already says filled in
      const t = form && !d.text_el.trim() && !d.text_en.trim() ? tpls.find(x => x.card === form.kind) : null;
      set({ asset_ids: [...d.asset_ids, a.id], ...(t ? { text_el: cardCaption(t.text_el, form, true), text_en: cardCaption(t.text_en || "", form, false) } : {}) }); setModal("");
      toast(t ? L("Η κάρτα μπήκε στην ανάρτηση, μαζί με το κείμενό της. Συμπληρώστε ό,τι είναι σε αγκύλες.", "The card was added to the post, with its caption. Fill in whatever is in brackets.") : L("Η κάρτα μπήκε στην ανάρτηση.", "The card was added to the post.")); }} />}
    {tplBox && <Modal wide title={L("Πρότυπα αναρτήσεων", "Post templates")} onClose={() => { setTplBox(null); loadTpls(); }}>
      <Templates start={tplBox === "save" ? { text_el: d.text_el, text_en: d.text_en } : undefined} onChange={loadTpls} /></Modal>}
  </div>;
}
