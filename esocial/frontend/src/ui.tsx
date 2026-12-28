import { ReactNode, useEffect, useRef, useState } from "react";
import { STATUS, useApp } from "./ctx";

export function Pill({ s }: { s: string }) {
  const { L } = useApp();
  return <span className={"pill " + s}>{L(...(STATUS[s] || [s, s]))}</span>;
}

export function Nets({ ids }: { ids: number[] }) {
  const { meta, B } = useApp();
  return <span className="row" style={{ gap: 4 }}>{ids.map(id => {
    const a = meta.accounts.find((x: any) => x.id === id);
    return a ? <span key={id} className="net" title={`${meta.nets[a.network].n}: ${B(a, "name")}`}>{meta.nets[a.network].s}<span className="sr"> {meta.nets[a.network].n}</span></span> : null;
  })}</span>;
}

export function Modal({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const { L } = useApp();
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus?.(); };
  }, []);
  return <div className="scrim" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
    <div className={"modal" + (wide ? " wide" : "")} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}>
      <div className="row" style={{ marginBottom: 10 }}><h2>{title}</h2><span className="sp" />
        <button className="btn q icon" onClick={onClose} aria-label={L("Κλείσιμο", "Close")}>{ICON.close}</button></div>
      {children}
    </div>
  </div>;
}

export function Field({ label, opt, children }: { label: string; opt?: string; children: ReactNode }) {
  return <label className="f" style={{ display: "block" }}>{label}{opt && <span className="opt"> ({opt})</span>}
    <div style={{ marginTop: 4, fontWeight: "normal" }}>{children}</div></label>;
}

export function Thumb({ a }: { a: any }) {
  return a.has_thumb ? <img className="thumb" src={`/api/assets/${a.id}/thumb`} alt="" loading="lazy" />
    : <span className="thumb" aria-hidden="true">{a.kind.toUpperCase()}</span>;
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="muted" style={{ padding: "18px 0", margin: 0 }}>{children}</p>;

const P = (d: string) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
export const ICON: Record<string, JSX.Element> = {
  overview: P("M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"),
  calendar: P("M4 6h16v14H4zM4 10h16M8 3v4M16 3v4"),
  compose: P("M12 5v14M5 12h14"),
  card: P("M4 5h16v14H4zM8 15h8M9 11a3 3 0 1 0 6 0 3 3 0 0 0-6 0"),
  campaigns: P("M4 14V9l11-5v15L4 14zM15 9a3 3 0 0 1 0 6M7 15v4h3"),
  approvals: P("M5 12l5 5L20 7"),
  ideas: P("M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.800 1-2.500A6 6 0 0 0 12 3z"),
  library: P("M4 5h16v14H4zM4 15l4-4 4 4 3-3 5 5M15 9.500h.010"),
  inbox: P("M4 5h16v14H4zM4 13h5l1 3h4l1-3h5"),
  spokes: P("M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v4M9 21h6"),
  events: P("M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M9 15l2 2 4-4"),
  listen: P("M4 12a8 8 0 0 1 16 0M4 12v5a2 2 0 0 0 2 2h1v-7H4zM20 12v5a2 2 0 0 1-2 2h-1v-7h3z"),
  stats: P("M4 20V10M10 20V4M16 20v-7M22 20H2"),
  help: P("M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM8 7h7M8 11h7"),
  admin: P("M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0"),
  menu: P("M4 6h16M4 12h16M4 18h16"),
  close: P("M6 6l12 12M18 6L6 18"),
  folder: P("M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"),
  stack: P("M12 4l9 4.500-9 4.500-9-4.500zM3 13l9 4.500 9-4.500"),
  more: P("M5 12h.010M12 12h.010M19 12h.010"),
  chev: P("M8 10l4-4 4 4M8 14l4 4 4-4"),
};

/** The app's own "are you sure" dialog, in place of the browser's. Resolves true when the person confirms. */
type AskFn = (text: string) => Promise<boolean>;
let asker: AskFn = async t => window.confirm(t);
export const setAsker = (f: AskFn) => { asker = f; };
export const ask: AskFn = t => asker(t);

/** A "…" button for the actions of a row that are rarely needed, so that they do not sit next to the ones used every day. */
export function More({ items, label }: { items: ([string, () => void, boolean?] | null | false | undefined)[]; label: string }) {
  const [open, setOpen] = useState(false);
  const list = items.filter(Boolean) as [string, () => void, boolean?][];
  if (!list.length) return null;
  return <span className="more" onClick={e => e.stopPropagation()} onKeyDown={e => { if (e.key === "Escape") setOpen(false); }}>
    <button type="button" className="btn sm icon" aria-haspopup="menu" aria-expanded={open} aria-label={label} title={label} onClick={() => setOpen(!open)}>{ICON.more}</button>
    {open && <><span className="morebg" onClick={() => setOpen(false)} />
      <span className="moremenu" role="menu">{list.map(([t, f, neg]) => <button key={t} type="button" role="menuitem" className={"mi" + (neg ? " neg" : "")} onClick={() => { setOpen(false); f(); }}>{t}</button>)}</span></>}
  </span>;
}


/** A list of words kept as a table: add one or paste many, search, delete. */
export function WordList({ label, help, words, onChange, max, readOnly, places, fix }: { label: string; help?: string; words: string[]; onChange: (w: string[]) => void; max: number; readOnly?: boolean; places?: string[]; fix?: string }) {
  const { L } = useApp();
  const [text, setText] = useState(""); const [q, setQ] = useState(""); const [ed, setEd] = useState<[string, string] | null>(null);
  const key = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/ς/g, "σ").trim();
  const tidy = (s: string) => s.replace(/\s+/g, " ").trim();
  const fresh = text.split(/[,;\n]/).map(tidy).filter(s => s.length >= 3 && s.length <= 80 && !words.some(w => key(w) === key(s)));
  const room = max - words.length;
  const add = () => { if (fresh.length) onChange([...words, ...fresh.filter((s, i) => fresh.findIndex(x => key(x) === key(s)) === i).slice(0, room)]); setText(""); };
  const shown = words.filter(w => !q.trim() || key(w).includes(key(q)));
  // a word that names neither the Organisation nor a place in Cyprus also finds news from elsewhere
  const wide = (w: string) => !!places && !places.some(p => (" " + key(w)).includes(" " + p));
  const edOk = !!ed && tidy(ed[1]).length >= 3 && tidy(ed[1]).length <= 80 && !ed[1].includes(",") && !words.some(w => w !== ed[0] && key(w) === key(ed[1]));
  const change = (from: string, to: string) => onChange(words.map(w => w === from ? tidy(to) : w));
  const saveEd = () => { if (ed && edOk) { change(ed[0], ed[1]); setEd(null); } };
  const nWide = places ? words.filter(wide).length : 0;
  return <div className="wl">
    <div className="row" style={{ alignItems: "baseline" }}><b>{label}</b><span className="small muted">{words.length} / {max}</span></div>
    {help && <p className="small muted" style={{ margin: "2px 0 8px" }}>{help}</p>}
    {nWide > 0 && <p className="small wlwarn">{L(`${nWide} ${nWide === 1 ? "λέξη είναι γενική" : "λέξεις είναι γενικές"}: δεν ${nWide === 1 ? "αναφέρει" : "αναφέρουν"} τον ΟΚΥπΥ ή τόπο της Κύπρου, οπότε ${nWide === 1 ? "ταιριάζει" : "ταιριάζουν"} και με ειδήσεις άλλων χωρών. Είναι σημειωμένες πιο κάτω.`,
      `${nWide} ${nWide === 1 ? "keyword is" : "keywords are"} general: no mention of ΟΚΥπΥ or a place in Cyprus, so news from other countries matches too. They are marked below.`)}</p>}
    {!readOnly && <div className="row wladd">
      <input className="w" value={text} onChange={e => setText(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); add(); } }} disabled={room <= 0}
        placeholder={room <= 0 ? L("Η λίστα είναι γεμάτη", "The list is full") : L("Νέα λέξη ή φράση. Πολλές μαζί, χωρισμένες με κόμμα.", "New word or phrase. Several at once, separated by commas.")} aria-label={L(`Προσθήκη στη λίστα «${label}»`, `Add to the list “${label}”`)} />
      <button type="button" className="btn p" onClick={add} disabled={!fresh.length || room <= 0}>+ {L("Προσθήκη", "Add")}</button></div>}
    {text.trim().length > 0 && !fresh.length && <p className="small muted" style={{ margin: "4px 0 0" }}>{L("Υπάρχει ήδη, ή είναι κάτω από 3 χαρακτήρες.", "Already listed, or shorter than 3 characters.")}</p>}
    {words.length > 10 && <input className="w wlq" value={q} onChange={e => setQ(e.target.value)} placeholder={L("Αναζήτηση στη λίστα", "Search the list")} aria-label={L("Αναζήτηση στη λίστα", "Search the list")} />}
    <div className="wlbox"><table><tbody>
      {shown.map(w => ed && ed[0] === w ? <tr key={w}><td><input className="w" autoFocus value={ed[1]} maxLength={80} onChange={e => setEd([w, e.target.value])} aria-label={L(`Αλλαγή: ${w}`, `Edit: ${w}`)}
        onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); saveEd(); } if (e.key === "Escape") setEd(null); }} />
        {!edOk && <div className="small muted">{L("3 έως 80 χαρακτήρες, χωρίς κόμμα, και να μην υπάρχει ήδη.", "3 to 80 characters, no comma, and not already listed.")}</div>}</td>
        <td><button type="button" className="btn sm p" disabled={!edOk} onClick={saveEd}>OK</button> <button type="button" className="btn sm" onClick={() => setEd(null)}>{L("Άκυρο", "Cancel")}</button></td></tr>
        : <tr key={w}><td>{w}{wide(w) && <span className="pill review wlpill">{L("γενική", "general")}</span>}</td>
          {!readOnly && <td>{wide(w) && fix && <><button type="button" className="btn sm" onClick={() => change(w, w + " " + fix)} disabled={words.some(x => key(x) === key(w + " " + fix))}>+ {fix}</button>{" "}</>}
            <button type="button" className="btn sm" onClick={() => setEd([w, w])} aria-label={L(`Αλλαγή: ${w}`, `Edit: ${w}`)}>{L("Αλλαγή", "Edit")}</button>{" "}
            <button type="button" className="btn sm d" onClick={() => onChange(words.filter(x => x !== w))} aria-label={L(`Διαγραφή: ${w}`, `Delete: ${w}`)}>{L("Διαγραφή", "Delete")}</button></td>}</tr>)}
      {!shown.length && <tr><td className="muted">{words.length ? L("Καμία λέξη δεν ταιριάζει.", "No word matches.") : L("Η λίστα είναι άδεια.", "The list is empty.")}</td></tr>}
    </tbody></table></div>
  </div>;
}
