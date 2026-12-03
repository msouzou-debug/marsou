import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";

export type Filters = { start: string; end: string; compare: string; category: string; hospital: string; health_centre: string; district: string; lang: string; device: string; channel: string; campaign: string };
export type Ctx = { user: any; meta: any; lang: "el" | "en"; setLang: (l: "el" | "en") => void; filters: Filters; setFilters: (f: Partial<Filters>) => void; reload: () => void; signOut: () => void };

export const AppCtx = createContext<Ctx>(null as any);
export const useApp = () => useContext(AppCtx);

/** Text in the two languages sits next to where it is used: T("Ελληνικά", "English"). */
export function useT() {
  const { lang } = useApp();
  return useCallback((el: string, en: string) => (lang === "el" ? el : en), [lang]);
}
export const pick = (o: any, lang: string) => (o ? (lang === "el" ? o.el : o.en) : "");

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export function lastWholeMonth(ref = new Date()): [string, string] {
  const end = new Date(ref.getFullYear(), ref.getMonth(), 0);
  return [iso(new Date(end.getFullYear(), end.getMonth(), 1)), iso(end)];
}
export function preset(key: string, ref = new Date()): [string, string] {
  const y = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate() - 1);
  const back = (n: number): [string, string] => [iso(new Date(y.getFullYear(), y.getMonth(), y.getDate() - n + 1)), iso(y)];
  if (key === "7") return back(7);
  if (key === "28") return back(28);
  if (key === "90") return back(90);
  if (key === "prev_month") return lastWholeMonth(new Date(ref.getFullYear(), ref.getMonth() - 1, 1));
  if (key === "quarter") { const q = Math.floor(ref.getMonth() / 3) * 3; return [iso(new Date(ref.getFullYear(), q - 3, 1)), iso(new Date(ref.getFullYear(), q, 0))]; }
  if (key === "ytd") return [iso(new Date(ref.getFullYear(), 0, 1)), iso(y)];
  if (key === "12m") return [iso(new Date(ref.getFullYear() - 1, ref.getMonth(), 1)), iso(new Date(ref.getFullYear(), ref.getMonth(), 0))];
  return lastWholeMonth(ref);
}
export const emptyFilters = (): Filters => { const [start, end] = lastWholeMonth(); return { start, end, compare: "prev", category: "", hospital: "", health_centre: "", district: "", lang: "", device: "", channel: "", campaign: "" }; };

export function qs(f: Filters, lang: string, extra: Record<string, string> = {}) {
  const p = new URLSearchParams({ ui: lang }); // ui = screen language; lang = the visitor-language filter
  Object.entries({ ...f, ...extra }).forEach(([k, v]) => { if (v) p.set(k, v as string); });
  return p.toString();
}

/** One module's figures for the filters on screen. */
export function useModule(key: string, extra: Record<string, string> = {}) {
  const { filters, lang } = useApp();
  const [state, set] = useState<{ data: any; error: string; loading: boolean }>({ data: null, error: "", loading: true });
  const q = qs(filters, lang, extra);
  useEffect(() => {
    let live = true;
    set((s) => ({ ...s, loading: true }));
    api.get(`/module/${key}?${q}`).then((data) => live && set({ data, error: "", loading: false })).catch((e) => live && set({ data: null, error: e.message, loading: false }));
    return () => { live = false; };
  }, [key, q]);
  return { ...state, q };
}
