import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useApp } from "../ctx";
import { Empty, Field, Modal } from "../ui";

const TYPES: Record<string, [string, string]> = { doctor: ["Προφίλ γιατρού", "Doctor profile"], equipment: ["Νέος εξοπλισμός", "Equipment update"] };

/** Draws a post card from a library photo. The card is saved to the library and shares the photo's consent. */
// A captioned group that is not a <label>: buttons and ticks inside a label get pressed by a click on the caption.
function Group({ label, opt, children }: { label: string; opt?: string; children: any }) {
  return <div role="group" aria-label={label} style={{ fontWeight: "bold", margin: "12px 0 4px", fontSize: 14 }}>{label}{opt && <span style={{ fontWeight: "normal", color: "var(--muted)" }}> ({opt})</span>}<div style={{ marginTop: 4, fontWeight: "normal" }}>{children}</div></div>;
}

/** The menu line under "New post": make the card, then start a post with it or just keep it. */
export function CardPage() {
  const { L, B } = useApp();
  const [made, setMade] = useState<any>(null);
  const [open, setOpen] = useState(true);
  const post = () => { try { sessionStorage.setItem("esocial_card", String(made.id)); } catch { /* the post simply starts without it */ } location.hash = "#/compose/new"; };
  return <div className="stack">
    {open && <CardMaker onClose={() => setOpen(false)} onDone={a => { setMade(a); setOpen(false); }} />}
    {!open && <div className="card stack">
      {made ? <><p style={{ margin: 0 }}><b>{L("Η κάρτα αποθηκεύτηκε στη βιβλιοθήκη, στον φάκελο «Κάρτες».", "The card is saved in the library, in the “Cards” folder.")}</b> {B(made)}</p>
        {made.has_thumb && <img src={`/api/assets/${made.id}/thumb`} alt={B(made, "alt")} style={{ width: 220, borderRadius: 8, border: "1px solid #C9D3DC" }} />}</>
        : <p style={{ margin: 0 }}>{L("Φτιάξτε κάρτα προφίλ γιατρού ή νέου εξοπλισμού από φωτογραφία της βιβλιοθήκης.", "Make a doctor profile or new equipment card from a library photo.")}</p>}
      <div className="row" style={{ gap: 8 }}>
        {made && <button className="btn p" onClick={post}>{L("Νέα ανάρτηση με την κάρτα", "New post with the card")}</button>}
        <button className={"btn" + (made ? "" : " p")} onClick={() => setOpen(true)}>{made ? L("Άλλη κάρτα", "Another card") : L("Δημιουργία κάρτας", "Make a card")}</button>
        <a className="btn" href="#/library">{L("Στη βιβλιοθήκη", "To the library")}</a></div>
    </div>}
  </div>;
}

export function CardMaker({ onDone, onClose }: { onDone: (asset: any) => void; onClose: () => void }) {
  const { L, B, meta, err } = useApp();
  const [assets, setAssets] = useState<any[] | null>(null);
  const [f, setF] = useState<any>({ kind: "doctor", photo_id: 0, logo_ids: [] as number[], focus: "", cover: false, prefix: "Δρ.", name: "", specialty: "", hospital: "", website: "www.shso.org.cy",
    headline: "Χτίζουμε σήμερα\nτη φροντίδα του αύριο", caption_el: "", caption_en: "", title: "", alt_el: "" });
  const [q, setQ] = useState("");
  const [url, setUrl] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const last = useRef("");
  useEffect(() => { api.get("/assets?kind=image").then(setAssets).catch(err); }, []);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const photo = (assets || []).find(a => a.id === f.photo_id);
  const logos = (assets || []).filter(a => a.brand);
  const photos = (assets || []).filter(a => !a.brand && a.source !== "card" && (!q.trim() || (a.name_el + " " + a.tags.join(" ")).toLowerCase().includes(q.trim().toLowerCase()))).slice(0, 60);
  const ready = !!f.photo_id && (f.kind === "doctor" ? f.name.trim().length >= 2 : f.caption_el.trim().length >= 3);
  const needsTick = f.kind === "doctor" && photo && !photo.has_people;

  // the preview follows the form, a moment after the last keystroke
  useEffect(() => {
    if (!ready || needsTick) { setUrl(""); return; }
    const body = JSON.stringify(f);
    const t = setTimeout(async () => {
      last.current = body;
      const r = await fetch("/api/cards/preview", { method: "POST", credentials: "same-origin", headers: { "X-ESocial": "1", "Content-Type": "application/json" }, body }).catch(() => null);
      if (last.current !== body) return;   // a newer preview is on its way
      if (!r || !r.ok) { const d = r ? await r.json().catch(() => null) : null; setMsg(typeof d?.detail === "string" ? d.detail : L("Η προεπισκόπηση δεν έγινε.", "The preview could not be made.")); setUrl(""); return; }
      setMsg(""); const blob = await r.blob(); setUrl(old => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(blob); });
    }, 500);
    return () => clearTimeout(t);
  }, [JSON.stringify(f), ready, needsTick]);

  const save = async () => {
    setBusy(true); setMsg("");
    try { onDone(await api.post("/cards", f)); } catch (x: any) { typeof x.detail === "string" ? setMsg(x.detail) : err(x); } finally { setBusy(false); }
  };
  const pickUnit = (a: any) => f.kind === "doctor" && !f.hospital ? (B(meta.units.find((u: any) => u.key === a.unit)) || "") : f.hospital;
  return <Modal wide title={L("Δημιουργία κάρτας", "Make a card")} onClose={onClose}>
    <div className="row" style={{ alignItems: "flex-start", gap: 18 }}>
      <div style={{ flex: "1 1 320px", minWidth: 0 }} className="stack">
        <div className="seg" role="group" aria-label={L("Είδος κάρτας", "Card type")}>{Object.keys(TYPES).map(k => <button type="button" key={k} aria-pressed={f.kind === k} onClick={() => setF({ ...f, kind: k, focus: "" })}>{L(...TYPES[k])}</button>)}</div>
        <Group label={L("Φωτογραφία από τη βιβλιοθήκη", "Photo from the library")}>
          {photo ? <div className="box info"><b>{B(photo)}</b> <button type="button" className="btn sm" onClick={() => setF({ ...f, photo_id: 0 })}>{L("Άλλη φωτογραφία", "Another photo")}</button></div> : <>
            <input className="w" type="search" value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση σε τίτλο και ετικέτες", "Search title and tags")} aria-label={L("Αναζήτηση φωτογραφίας", "Search for a photo")} />
            <div className="cardpick" role="list">{assets === null && <Empty>…</Empty>}{assets && photos.length === 0 && <Empty>{L("Δεν βρέθηκαν εικόνες. Ανεβάστε πρώτα τη φωτογραφία στη βιβλιοθήκη.", "No images found. Upload the photo to the library first.")}</Empty>}
              {photos.map(a => <button type="button" role="listitem" key={a.id} onClick={() => setF({ ...f, photo_id: a.id, hospital: pickUnit(a) })} title={B(a)}>
                {a.has_thumb ? <img src={`/api/assets/${a.id}/thumb`} alt={B(a, "alt")} loading="lazy" /> : <span>{B(a)}</span>}<span className="small">{B(a)}</span></button>)}</div></>}</Group>
        {needsTick && <div className="box err" role="alert">{L("Η φωτογραφία δεν έχει δηλωθεί ότι δείχνει πρόσωπο. Ανοίξτε τη στη Βιβλιοθήκη, πατήστε «Αλλαγή» και σημειώστε «Εικονίζεται προσωπικό του ΟΚΥπΥ», ή ανεβάστε τη ξανά με έντυπο συγκατάθεσης.", "The photo is not marked as showing a person. Open it in the Library, click “Edit” and tick “SHSO staff appear”, or upload it again with a consent form.")}</div>}
        {f.kind === "doctor" ? <>
          <div className="row"><Field label={L("Τίτλος", "Title")}><input type="text" value={f.prefix} onChange={set("prefix")} maxLength={20} style={{ width: 90 }} /></Field>
            <Field label={L("Όνομα και επώνυμο", "First and last name")}><input type="text" value={f.name} onChange={set("name")} maxLength={80} required /></Field></div>
          <Field label={L("Ειδικότητα", "Specialty")}><input className="w" type="text" value={f.specialty} onChange={set("specialty")} maxLength={120} /></Field>
          <Field label={L("Νοσοκομείο", "Hospital")}><input className="w" type="text" value={f.hospital} onChange={set("hospital")} maxLength={120} /></Field>
          <Field label={L("Ιστοσελίδα", "Website")}><input className="w" type="text" value={f.website} onChange={set("website")} maxLength={60} /></Field>
        </> : <>
          <Field label={L("Τίτλος κάρτας", "Headline")} opt={L("δύο γραμμές", "two lines")}><textarea value={f.headline} onChange={set("headline")} maxLength={120} style={{ minHeight: 60 }} /></Field>
          <Field label={L("Κείμενο στα ελληνικά", "Greek caption")}><textarea lang="el" value={f.caption_el} onChange={set("caption_el")} maxLength={220} style={{ minHeight: 70 }} /></Field>
          <Field label={L("Κείμενο στα αγγλικά", "English caption")} opt={L("προαιρετικό", "optional")}><input className="w" lang="en" type="text" value={f.caption_en} onChange={set("caption_en")} maxLength={220} /></Field>
          <label className="check"><input type="checkbox" checked={f.cover} onChange={set("cover")} /><span>{L("Η φωτογραφία γεμίζει όλο το πλαίσιο (κόβεται στις άκρες)", "The photo fills the whole frame (cropped at the edges)")}</span></label>
        </>}
        {(f.kind === "doctor" || f.cover) && <label className="small">{L("Ποιο μέρος της φωτογραφίας κρατιέται", "Which part of the photo is kept")} <select value={f.focus} onChange={set("focus")}>
          <option value="">{L("Προεπιλογή", "Default")}</option><option value="top">{L("Πάνω", "Top")}</option><option value="center">{L("Κέντρο", "Centre")}</option><option value="bottom">{L("Κάτω", "Bottom")}</option></select></label>}
        <Group label={L("Λογότυπα συνεργατών", "Partner logos")} opt={f.kind === "doctor" ? L("έως 2, π.χ. ΓεΣΥ", "up to 2, e.g. GeSY") : L("έως 3, π.χ. Ευρωπαϊκή Ένωση", "up to 3, e.g. European Union")}>
          {logos.length === 0 ? <span className="small muted">{L("Δεν υπάρχουν λογότυπα. Ανεβάστε τα στη Βιβλιοθήκη με το σημάδι «Γραφιστικό υλικό του ΟΚΥπΥ». Το λογότυπο του ΟΚΥπΥ μπαίνει μόνο του.", "No logos yet. Upload them to the Library with the “SHSO brand kit” tick. The SHSO logo is added by itself.")}</span>
            : <div className="row" style={{ gap: 6 }}>{logos.map(a => { const on = f.logo_ids.includes(a.id), full = f.logo_ids.length >= (f.kind === "doctor" ? 2 : 3);
              return <label key={a.id} className="check" style={{ padding: 0 }}><input type="checkbox" checked={on} disabled={!on && full} onChange={() => setF({ ...f, logo_ids: on ? f.logo_ids.filter((i: number) => i !== a.id) : [...f.logo_ids, a.id] })} /><span>{B(a)}</span></label>; })}</div>}</Group>
      </div>
      <div style={{ flex: "1 1 300px", minWidth: 0 }} className="stack">
        <b className="small">{L("Προεπισκόπηση", "Preview")}</b>
        <div className="cardprev" aria-live="polite">{url ? <img src={url} alt={L("Προεπισκόπηση της κάρτας", "Preview of the card")} /> : <span className="muted small">{L("Διαλέξτε φωτογραφία και συμπληρώστε τα στοιχεία.", "Choose a photo and fill in the details.")}</span>}</div>
        <p className="small muted" style={{ margin: 0 }}>{L("Η κάρτα βγαίνει 1080 × 1080 και αποθηκεύεται στη Βιβλιοθήκη. Έχει την ίδια συγκατάθεση με τη φωτογραφία· αν η φωτογραφία διαγραφεί, διαγράφεται και η κάρτα.", "The card is 1080 × 1080 and is saved to the Library. It has the same consent as the photo; if the photo is deleted, so is the card.")}</p>
        <Field label={L("Περιγραφή για όσους δεν βλέπουν την εικόνα", "Description for people who can't see it")} opt={L("κενό: γράφεται από τα στοιχεία της κάρτας", "blank: written from the card's details")}><textarea value={f.alt_el} onChange={set("alt_el")} maxLength={1000} style={{ minHeight: 56 }} /></Field>
      </div>
    </div>
    {msg && <div className="box err" role="alert" style={{ marginTop: 10 }}>{msg}</div>}
    <div className="row" style={{ marginTop: 14 }}><span className="sp" /><button type="button" className="btn" onClick={onClose}>{L("Ακύρωση", "Cancel")}</button>
      <button type="button" className="btn p" disabled={busy || !ready || !!needsTick} onClick={save}>{busy ? L("Αποθηκεύεται…", "Saving…") : L("Αποθήκευση στη βιβλιοθήκη", "Save to library")}</button></div>
  </Modal>;
}
