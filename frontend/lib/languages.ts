"use client";
/** The languages the server has files for (backend/app/locales). Nothing about a language is written in the app. */
import { useEffect, useState } from "react";
import { getLanguages, type Language } from "./api";

const KEY = "anvaya.languages";
let cache: Language[] = [];
let request: Promise<Language[]> | null = null;

export function loadLanguages(): Promise<Language[]> {
  request ||= getLanguages().then((list) => {
    cache = list;
    localStorage.setItem(KEY, JSON.stringify(list));
    return list;
  }).catch(() => { request = null; return cache; }); // try again next time
  return request;
}

/** Re-renders when the list arrives; the last list seen shows at once on a return visit. */
export function useLanguages(): Language[] {
  const [list, setList] = useState<Language[]>(cache);
  useEffect(() => {
    if (!cache.length) {
      try { cache = JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { cache = []; }
    }
    setList(cache);
    let live = true;
    loadLanguages().then((l) => { if (live) setList(l); });
    return () => { live = false; };
  }, []);
  return list;
}

export const languageInfo = (code: string) => cache.find((l) => l.code === code);
export const bcp47 = (code: string) => languageInfo(code)?.bcp47 ?? `${code}-IN`;
export const langName = (list: Language[], code: string) => list.find((l) => l.code === code)?.name ?? code;
/** Languages the family dashboard speaks, English first. */
export const dashboardLanguages = (list: Language[]) =>
  list.filter((l) => l.assistant).sort((a, b) => Number(b.code === "en") - Number(a.code === "en"));
