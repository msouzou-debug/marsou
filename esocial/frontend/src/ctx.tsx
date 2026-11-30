import { createContext, useContext } from "react";

export type Lang = "el" | "en";
export interface Ctx {
  meta: any; lang: Lang; setLang: (l: Lang) => void;
  L: (el: string, en: string) => string;
  B: (o: any, key?: string) => string;          // bilingual field: B(obj, "name") reads name_el / name_en
  can: (perm: string) => boolean;
  toast: (t: string) => void;
  err: (e: any) => void;
  reloadMeta: () => Promise<void>;
}
export const AppCtx = createContext<Ctx>(null as any);
export const useApp = () => useContext(AppCtx);

const pad = (n: number) => String(n).padStart(2, "0");
/** Cyprus formats: DD/MM/YYYY, 1.234,5 and the euro sign before the number. */
export const fmtDate = (iso?: string | null) => { if (!iso) return ""; const d = new Date(iso); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`; };
export const fmtTime = (iso?: string | null) => { if (!iso) return ""; const d = new Date(iso); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
export const fmtDT = (iso?: string | null) => iso ? `${fmtDate(iso)} ${fmtTime(iso)}` : "";
export const fmtDay = (ymd: string) => { const [y, m, d] = ymd.split("-"); return `${d}/${m}/${y}`; };
export const num = (n: number, dec = 0) => (n ?? 0).toLocaleString("el-GR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
export const eur = (n: number, dec = 0) => "€ " + num(n, dec);
export const pct = (v: number) => num(v * 100, 0) + "%";
export const fsz = (b: number) => b >= 1e9 ? num(b / 1e9, 1) + " GB" : b >= 1e6 ? num(b / 1e6, 1) + " MB" : num(Math.max(1, b / 1e3), 0) + " KB";
export const toLocalInput = (iso?: string | null) => { if (!iso) return ""; const d = new Date(iso); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };
export const ymd = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

export const STATUS: Record<string, [string, string]> = {
  draft: ["Πρόχειρο", "Draft"], review: ["Υπό έγκριση", "In review"], changes: ["Ζητήθηκαν αλλαγές", "Changes requested"],
  approved: ["Εγκρίθηκε", "Approved"], scheduled: ["Προγραμματίστηκε", "Scheduled"], published: ["Δημοσιεύτηκε", "Published"], failed: ["Απέτυχε", "Failed"],
};
export const KIND: Record<string, [string, string]> = { image: ["Εικόνα", "Image"], video: ["Βίντεο", "Video"], pdf: ["PDF", "PDF"], doc: ["Έγγραφο", "Document"] };
export const ACT: Record<string, [string, string]> = {
  submit: ["Υποβολή για έγκριση", "Submitted for approval"], approve: ["Έγκριση", "Approved"], changes: ["Ζητήθηκαν αλλαγές", "Changes requested"],
  reject: ["Απόρριψη", "Rejected"], moved: ["Αλλαγή ημερομηνίας, επιστροφή για έγκριση", "Date changed, sent back for approval"],
  edited: ["Αλλαγή περιεχομένου, επιστροφή για έγκριση", "Content changed, sent back for approval"],
  extsent: ["Στάλθηκε για εξωτερική έγκριση", "Sent for external approval"], extok: ["Εξωτερική έγκριση", "External approval"],
  extchanges: ["Εξωτερικός ελεγκτής ζήτησε αλλαγές", "External reviewer asked for changes"], published: ["Δημοσιεύτηκε", "Published"],
};
