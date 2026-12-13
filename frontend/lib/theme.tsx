"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { flushSync } from "react-dom";

/** Day / night theme. The choice is saved in this browser; until someone chooses, the OS setting is followed.
 *  The `dark` class on <html> is set before the first paint by THEME_SCRIPT, so there is no flash. */
export type Theme = "light" | "dark";
const KEY = "anvaya-theme";

export const THEME_SCRIPT = `(function(){try{var s=localStorage.getItem('${KEY}');var d=s?s==='dark':window.matchMedia('(prefers-color-scheme: dark)').matches;var e=document.documentElement;e.classList.toggle('dark',d);e.style.colorScheme=d?'dark':'light'}catch(_){}})()`;

type Ctx = { theme: Theme; toggle: (from?: { x: number; y: number }) => void };
const ThemeContext = createContext<Ctx>({ theme: "light", toggle: () => {} });

function apply(t: Theme) {
  const e = document.documentElement;
  e.classList.toggle("dark", t === "dark");
  e.style.colorScheme = t;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", t === "dark" ? "#0a0f0b" : "#eef1ec");
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("light");

  useEffect(() => {
    setTheme(document.documentElement.classList.contains("dark") ? "dark" : "light");
    // Follow the OS while nobody has chosen.
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onOs = () => {
      if (localStorage.getItem(KEY)) return;
      const t: Theme = mq.matches ? "dark" : "light";
      apply(t);
      setTheme(t);
    };
    mq.addEventListener("change", onOs);
    // Another tab changed it.
    const onStorage = (e: StorageEvent) => {
      if (e.key !== KEY || !e.newValue) return;
      apply(e.newValue as Theme);
      setTheme(e.newValue as Theme);
    };
    window.addEventListener("storage", onStorage);
    return () => { mq.removeEventListener("change", onOs); window.removeEventListener("storage", onStorage); };
  }, []);

  const toggle = useCallback((from?: { x: number; y: number }) => {
    const next: Theme = document.documentElement.classList.contains("dark") ? "light" : "dark";
    localStorage.setItem(KEY, next);
    const swap = () => { apply(next); setTheme(next); };

    const doc = document as Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } };
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!doc.startViewTransition || still) { swap(); return; }

    // Dusk (or dawn) spreads out from the toggle as a growing circle.
    const x = from?.x ?? window.innerWidth / 2;
    const y = from?.y ?? 0;
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    const t = doc.startViewTransition(() => flushSync(swap));
    t.ready.then(() => {
      document.documentElement.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
        { duration: 720, easing: "cubic-bezier(0.65, 0, 0.35, 1)", pseudoElement: "::view-transition-new(root)" },
      );
    }).catch(() => {});
  }, []);

  return <ThemeContext.Provider value={{ theme, toggle }}>{children}</ThemeContext.Provider>;
}

export const useTheme = () => useContext(ThemeContext);
