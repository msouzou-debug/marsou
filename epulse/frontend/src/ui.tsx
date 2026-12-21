import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { pick, useApp, useT } from "./ctx";

// ---------------------------------------------------------------- numbers and dates
const loc = (lang: string) => (lang === "el" ? "el-GR" : "en-GB");
export function useFmt() {
  const { lang } = useApp();
  return useMemo(() => {
    const nf = (d: number) => new Intl.NumberFormat(loc(lang), { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: "always" } as any);
    const n = (v: any, d = 0) => (v === null || v === undefined || v === "" ? "–" : nf(d).format(v));
    return {
      n, pct: (v: any, d = 1) => (v === null || v === undefined ? "–" : n(v, d) + "%"),
      eur: (v: any, d = 2) => (v === null || v === undefined ? "–" : n(v, d) + " €"),
      secs: (v: any) => (v === null || v === undefined ? "–" : `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`),
      date: (s: string) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : ""),
      day: (s: string) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}` : ""),
      month: (s: string) => new Date(s).toLocaleDateString(loc(lang), { month: "short", year: "2-digit" }),
      stamp: (s: string) => (s ? new Date(s).toLocaleString(loc(lang), { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–"),
    };
  }, [lang]);
}

/** Change against the comparison period. `inverse` for figures where lower is better (position, cost). */
export function Delta({ v, inverse, suffix = "%" }: { v: any; inverse?: boolean; suffix?: string }) {
  const f = useFmt();
  if (v === null || v === undefined) return <span className="flat">–</span>;
  if (Math.abs(v) < 0.05) return <span className="flat">0{suffix}</span>;
  const good = inverse ? v < 0 : v > 0;
  return <span className={good ? "up" : "down"}>{v > 0 ? "▲" : "▼"} {f.n(Math.abs(v), 1)}{suffix}</span>;
}

// ---------------------------------------------------------------- building blocks
/** Shown in place of a chart or list that has nothing to draw: never an empty axis or a ring of zeros. */
export function Empty() {
  const T = useT();
  return <div className="muted">{T("Δεν υπάρχουν στοιχεία για αυτή την περίοδο.", "No figures for this period.")}</div>;
}

export function Panel({ title, sub, actions, children, className = "" }: { title?: ReactNode; sub?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={"panel " + className}>
      {(title || actions) && <header><div><h2>{title}</h2>{sub && <p>{sub}</p>}</div>{actions}</header>}
      {children}
    </section>
  );
}

export function Kpi({ label, value, delta, yoy, inverse, target, note }: { label: string; value: ReactNode; delta?: any; yoy?: any; inverse?: boolean; target?: { value: number; of: number } | null; note?: string }) {
  const T = useT(); const f = useFmt(); const { filters } = useApp();
  const against = filters.compare === "yoy" ? T("από πέρσι", "on last year") : T("από προηγ. περίοδο", "on previous period");
  return (
    <div className="kpi">
      <div className="l">{label}</div>
      <div className="v">{value}</div>
      {delta !== undefined && <div className="d"><Delta v={delta} inverse={inverse} />{delta !== null && <span className="muted">{against}</span>}</div>}
      {yoy !== undefined && yoy !== null && <div className="d2">{T("Από πέρσι", "On last year")}: {yoy > 0 ? "+" : yoy < 0 ? "−" : ""}{f.n(Math.abs(yoy), 1)}%</div>}
      {note && <div className="d2">{note}</div>}
      {target && target.of > 0 && <div className="bar-t" title={T("Πορεία προς τον στόχο", "Progress to target")}><i style={{ width: Math.min(100, (target.value / target.of) * 100) + "%" }} /></div>}
    </div>
  );
}

/** A figure that is not measured: shown as such, never as zero. */
export function NotMeasured({ label, why }: { label: string; why: string }) {
  const T = useT();
  return <div className="na"><div className="small muted" style={{ fontWeight: 600 }}>{label}</div><div className="v">{T("Δεν μετριέται", "Not measured")}</div><div className="small muted">{why}</div></div>;
}

export function Missing({ keys }: { keys: string[] }) {
  const { meta, lang } = useApp(); const T = useT();
  if (!keys?.length) return null;
  return (
    <div className="na">
      <b>{T("Τι λείπει από αυτή τη σελίδα", "What this page is missing")}</b>
      <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{keys.map((k) => <li key={k}>{pick(meta.missing_labels[k], lang) || k}</li>)}</ul>
      <div className="small" style={{ marginTop: 6 }}><a href="#/sources">{T("Δείτε τι χρειάζεται για κάθε σύνδεση", "See what each connection needs")}</a></div>
    </div>
  );
}

export function BarList({ rows, fmt, max, color }: { rows: { label: string; value: number; share?: number | null; sub?: string }[]; fmt?: (v: number) => string; max?: number; color?: string }) {
  const f = useFmt();
  const top = Math.max(1, ...rows.map((r) => r.value || 0));
  return (
    <div className="bl">
      {rows.slice(0, max || 12).map((r, i) => (
        <div className="r" key={i}>
          <span className="t" title={r.label}>{r.label}{r.sub && <span className="muted"> · {r.sub}</span>}</span>
          <span className="n">{fmt ? fmt(r.value) : f.n(r.value)}{r.share !== undefined && r.share !== null && <span className="muted" style={{ fontWeight: 400 }}> · {f.pct(r.share)}</span>}</span>
          <span className="b"><i style={{ width: ((r.value || 0) / top) * 100 + "%", background: color }} /></span>
        </div>
      ))}
      {!rows.length && <Empty />}
    </div>
  );
}

const PALETTE = ["#1B75BB", "#8BC53F", "#25A3DC", "#58595B", "#9BD3F5", "#C5E29F", "#B7BABD"];
export function Donut({ rows, size = 132 }: { rows: { label: string; value: number }[]; size?: number }) {
  const f = useFmt();
  const total = rows.reduce((a, r) => a + (r.value || 0), 0) || 1;
  const R = 15.915; let acc = 0;
  if (!rows.some((r) => r.value)) return <Empty />;
  return (
    <div className="row" style={{ gap: 18 }}>
      <svg width={size} height={size} viewBox="0 0 42 42" role="img">
        <circle cx="21" cy="21" r={R} fill="none" stroke="#EEF1F4" strokeWidth="6" />
        {rows.map((r, i) => { const p = (r.value / total) * 100; const el = <circle key={i} cx="21" cy="21" r={R} fill="none" stroke={PALETTE[i % PALETTE.length]} strokeWidth="6" strokeDasharray={`${p} ${100 - p}`} strokeDashoffset={25 - acc} />; acc += p; return el; })}
      </svg>
      <div style={{ display: "grid", gap: 4 }}>{rows.map((r, i) => <div key={i} className="small"><i style={{ display: "inline-block", width: 10, height: 10, borderRadius: 2, background: PALETTE[i % PALETTE.length], marginRight: 6 }} />{r.label} <b>{f.pct((r.value / total) * 100)}</b> <span className="muted">({f.n(r.value)})</span></div>)}</div>
    </div>
  );
}

export function Spark({ data, w = 84, h = 22, color = "#1B75BB" }: { data: number[]; w?: number; h?: number; color?: string }) {
  if (!data?.length) return null;
  const mx = Math.max(...data, 1), mn = Math.min(...data);
  const pts = data.map((v, i) => `${(i / Math.max(1, data.length - 1)) * (w - 4) + 2},${h - 3 - ((v - mn) / Math.max(1, mx - mn)) * (h - 6)}`);
  const [lx, ly] = pts[pts.length - 1].split(",");
  return <svg width={w} height={h}><polyline points={pts.join(" ")} fill="none" stroke={color} strokeWidth="1.6" strokeLinejoin="round" /><circle cx={lx} cy={ly} r="2.2" fill="#8BC53F" /></svg>;
}

type Line = { key: string; label: string; color?: string; dashed?: boolean; data: { x: string; y: number }[] };

/** Width of an element in CSS pixels. Charts draw at this width, so their text stays readable on a phone. */
export function useWidth<T extends Element>(fallback: number) {
  const ref = useRef<T>(null); const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current; if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((e) => { const x = Math.round(e[0].contentRect.width); if (x > 0) setW(x); });
    ro.observe(el); return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

/** Line chart with hover read-out. Lines may differ in length (the comparison period is drawn by position). */
export function LineChart({ lines, height = 240, marks = [], fmt }: { lines: Line[]; height?: number; marks?: { x: string; text: string }[]; fmt?: (v: number) => string }) {
  const f = useFmt(); const ref = useRef<SVGSVGElement>(null); const [hover, setHover] = useState<number | null>(null);
  const [box, cw] = useWidth<HTMLDivElement>(900); const narrow = cw < 560;
  const W = Math.max(280, Math.min(900, cw)), H = narrow ? Math.min(height, 200) : height, L = narrow ? 38 : 46, Rr = 12, Tt = 12, B = 26;
  const at = (clientX: number) => { const r = ref.current!.getBoundingClientRect(); const x = ((clientX - r.left) / r.width) * W; setHover(Math.max(0, Math.min(n, Math.round(((x - L) / (W - L - Rr)) * n)))); };
  const main = lines[0]?.data || []; const n = Math.max(1, main.length - 1);
  const mx = Math.max(1, ...lines.flatMap((l) => l.data.map((d) => d.y))) * 1.08;
  const X = (i: number) => L + (i / n) * (W - L - Rr), Y = (v: number) => Tt + (1 - v / mx) * (H - Tt - B);
  const path = (d: { y: number }[]) => d.map((p, i) => `${i ? "L" : "M"}${X(Math.min(i, n)).toFixed(1)},${Y(p.y).toFixed(1)}`).join("");
  const ticks = [0, .25, .5, .75, 1].map((t) => mx * t / 1.08);
  const step = Math.max(1, Math.ceil(main.length / (narrow ? 4 : 8)));
  const show = fmt || ((v: number) => f.n(v));
  if (!main.length) return <Empty />;
  return (
    <div ref={box} style={{ position: "relative" }}>
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto", display: "block", touchAction: "pan-y" }} role="img"
        onPointerDown={(e) => at(e.clientX)} onPointerMove={(e) => at(e.clientX)} onPointerLeave={(e) => { if (e.pointerType === "mouse") setHover(null); }}>
        {ticks.map((t, i) => <g key={i}><line x1={L} x2={W - Rr} y1={Y(t)} y2={Y(t)} stroke="#EEF1F4" /><text x={L - 8} y={Y(t) + 4} textAnchor="end" fontSize="11" fill="#8A8D91">{f.n(t, t < 10 && t > 0 ? 1 : 0)}</text></g>)}
        {main.map((d, i) => i % step === 0 && <text key={i} x={X(i)} y={H - 7} textAnchor="middle" fontSize="11" fill="#8A8D91">{f.day(d.x)}</text>)}
        {marks.map((m, i) => { const ix = main.findIndex((d) => d.x === m.x); return ix < 0 ? null : <g key={i}><line x1={X(ix)} x2={X(ix)} y1={Tt} y2={H - B} stroke="#8BC53F" strokeDasharray="3 3" /><circle cx={X(ix)} cy={Tt + 3} r="4" fill="#8BC53F"><title>{f.date(m.x)}: {m.text}</title></circle></g>; })}
        {[...lines].reverse().map((l) => <path key={l.key} d={path(l.data)} fill="none" stroke={l.color || "#1B75BB"} strokeWidth={l.dashed ? 1.4 : 2.2} strokeDasharray={l.dashed ? "4 4" : undefined} strokeLinejoin="round" />)}
        {hover !== null && <g><line x1={X(hover)} x2={X(hover)} y1={Tt} y2={H - B} stroke="#B7BABD" />{lines.map((l) => l.data[hover] && <circle key={l.key} cx={X(hover)} cy={Y(l.data[hover].y)} r="3.5" fill="#fff" stroke={l.color || "#1B75BB"} strokeWidth="2" />)}</g>}
      </svg>
      {hover !== null && main[hover] && (
        <div className="tip" style={{ left: `${Math.max(narrow ? 50 : 12, Math.min(narrow ? 50 : 88, (X(hover) / W) * 100))}%`, top: 14 }}>
          {lines.map((l) => l.data[hover] && <div key={l.key}>{f.date(l.data[hover].x)} · {l.label}: <b>{show(l.data[hover].y)}</b></div>)}
          {marks.filter((m) => m.x === main[hover].x).map((m, i) => <div key={i}>● {m.text}</div>)}
        </div>
      )}
      <div className="legend" style={{ marginTop: 4 }}>{lines.map((l) => <span key={l.key}><i style={{ background: l.color || "#1B75BB", opacity: l.dashed ? .55 : 1 }} />{l.label}</span>)}</div>
    </div>
  );
}

export function Columns({ rows, height = 190 }: { rows: { label: string; value: number }[]; height?: number }) {
  const f = useFmt(); const mx = Math.max(1, ...rows.map((r) => r.value));
  const [box, cw] = useWidth<HTMLDivElement>(560);
  const W = Math.max(280, Math.min(560, cw)), bw = (W - 20) / Math.max(1, rows.length);
  if (!rows.length) return <Empty />;
  const tight = bw < 40; // on a phone the figures do not fit over every bar: show every second one, the last always
  const short = (v: number) => (tight && v >= 10000 ? f.n(v / 1000, 0) + (f.n(1.5, 1).includes(",") ? "χιλ." : "k") : f.n(v));
  return (
    <div ref={box}><svg viewBox={`0 0 ${W} ${height}`} style={{ width: "100%", height: "auto", display: "block" }} role="img">
      {rows.map((r, i) => { const h = (r.value / mx) * (height - 44); return (
        <g key={i}><rect x={10 + i * bw + bw * .15} y={height - 24 - h} width={bw * .7} height={h} rx="3" fill={i === rows.length - 1 ? "#1B75BB" : "#9BD3F5"}><title>{r.label}: {f.n(r.value)}</title></rect>
          {(!tight || (rows.length - 1 - i) % 2 === 0) && <text x={10 + i * bw + bw / 2} y={height - 8} textAnchor="middle" fontSize="11" fill="#8A8D91">{r.label}</text>}
          {(!tight || (rows.length - 1 - i) % 2 === 0) && <text x={10 + i * bw + bw / 2} y={height - 29 - h} textAnchor="middle" fontSize="11" fill="#58595B">{short(r.value)}</text>}</g>); })}
    </svg></div>
  );
}

export function Heatmap({ grid }: { grid: number[][] }) {
  const T = useT(); const f = useFmt();
  const days = T("Δευ,Τρι,Τετ,Πεμ,Παρ,Σαβ,Κυρ", "Mon,Tue,Wed,Thu,Fri,Sat,Sun").split(",");
  if (!grid?.some((r) => r.some(Boolean))) return <Empty />;
  const mx = Math.max(1, ...grid.flat());
  return (
    <div className="heat">
      <span />{Array.from({ length: 24 }, (_, h) => <span key={h} style={{ textAlign: "center" }}>{h % 3 === 0 ? h : ""}</span>)}
      {grid.map((row, d) => [<span key={"d" + d}>{days[d]}</span>, ...row.map((v, h) => <i key={d + "-" + h} title={`${days[d]} ${h}:00 · ${f.n(v)}`} style={{ background: `rgba(27,117,187,${0.06 + 0.94 * (v / mx)})` }} />)])}
    </div>
  );
}

export type Col = { k: string; label: string; num?: boolean; fmt?: (v: any, row: any) => ReactNode; sort?: boolean; w?: number };
export function Table({ cols, rows, limit = 12, empty }: { cols: Col[]; rows: any[]; limit?: number; empty?: string }) {
  const T = useT(); const f = useFmt();
  const [sort, setSort] = useState<{ k: string; dir: number } | null>(null); const [all, setAll] = useState(false);
  const sorted = useMemo(() => {
    if (!sort) return rows || [];
    return [...(rows || [])].sort((a, b) => { const x = a[sort.k], y = b[sort.k]; return (x === y ? 0 : x === null || x === undefined ? 1 : y === null || y === undefined ? -1 : x > y ? 1 : -1) * sort.dir; });
  }, [rows, sort]);
  if (!rows?.length) return <div className="muted">{empty || T("Δεν υπάρχουν στοιχεία για αυτή την περίοδο.", "No figures for this period.")}</div>;
  return (
    <div className="tw">
      <table>
        <thead><tr>{cols.map((c) => <th key={c.k} className={(c.num ? "num " : "") + (c.sort === false ? "" : "s")} style={{ width: c.w }} onClick={() => c.sort !== false && setSort((s) => ({ k: c.k, dir: s?.k === c.k ? -s.dir : c.num ? -1 : 1 }))}>{c.label}{sort?.k === c.k ? (sort.dir > 0 ? " ↑" : " ↓") : ""}</th>)}</tr></thead>
        <tbody>{sorted.slice(0, all ? 500 : limit).map((r, i) => <tr key={i}>{cols.map((c) => <td key={c.k} className={c.num ? "num" : ""}>{c.fmt ? c.fmt(r[c.k], r) : c.num ? f.n(r[c.k]) : r[c.k]}</td>)}</tr>)}</tbody>
      </table>
      {rows.length > limit && <button className="btn link small" style={{ marginTop: 8 }} onClick={() => setAll(!all)}>{all ? T("Λιγότερες γραμμές", "Fewer rows") : T(`Όλες οι γραμμές (${rows.length})`, `All rows (${rows.length})`)}</button>}
    </div>
  );
}

/** Page title with its path underneath: the cell most tables start with. */
export const pageCell = (_: any, r: any) => <><span>{r.title || r.path}</span>{r.title && r.title !== r.path && <span className="p">{r.path}</span>}{String(r.path || "").startsWith("/") && <a className="p" href={"https://www.shso.org.cy" + r.path} target="_blank" rel="noreferrer" title={r.path} style={{ marginLeft: 6 }}>↗</a>}</>;

export function Seg({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return <div className="seg">{options.map(([k, l]) => <button key={k} className={value === k ? "on" : ""} onClick={() => onChange(k)}>{l}</button>)}</div>;
}

/** The signature: the period's daily sessions drawn as one unbroken trace across the page head. */
export function PulseStrip({ data }: { data: number[] }) {
  const W = 1200, H = 34;
  if (!data?.length) return <svg className="pulse" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none"><line x1="0" x2={W} y1={H - 6} y2={H - 6} stroke="#E3E6E9" /></svg>;
  const mx = Math.max(...data, 1), mn = Math.min(...data);
  const pts = data.map((v, i) => [(i / Math.max(1, data.length - 1)) * (W - 40) + 20, H - 6 - ((v - mn) / Math.max(1, mx - mn)) * (H - 12)]);
  const d = `M0,${H - 6}L${pts.map((p) => p.map((x) => x.toFixed(1)).join(",")).join("L")}L${W},${H - 6}`;
  const last = pts[pts.length - 1];
  return (
    <svg className="pulse" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true">
      <line x1="0" x2={W} y1={H - 6} y2={H - 6} stroke="#EEF1F4" />
      <path className="live" d={d} fill="none" stroke="#069FEC" strokeWidth="1.6" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      <circle cx={last[0]} cy={last[1]} r="3" fill="#8BC53F" />
    </svg>
  );
}

// ---------------------------------------------------------------- password field with a show/hide eye
export function PwInput(props: { value: string; onChange: (v: string) => void; autoComplete?: string; autoFocus?: boolean }) {
  const T = useT(); const [show, setShow] = useState(false);
  const label = show ? T("Απόκρυψη κωδικού", "Hide password") : T("Εμφάνιση κωδικού", "Show password");
  return (
    <span className="pw">
      <input type={show ? "text" : "password"} value={props.value} onChange={(e) => props.onChange(e.target.value)} autoComplete={props.autoComplete} autoFocus={props.autoFocus} />
      <button type="button" className="eye" onClick={() => setShow(!show)} aria-label={label} title={label} aria-pressed={show}>
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />
          {show && <path d="M4 4l16 16" />}
        </svg>
      </button>
    </span>
  );
}
