import { useSyncExternalStore } from "react";

export type Tema = "acik" | "koyu";
const ANAHTAR = "leukai.tema";
const dinleyiciler = new Set<() => void>();

function baslangic(): Tema {
  try { const k = localStorage.getItem(ANAHTAR); if (k === "acik" || k === "koyu") return k; } catch { /* yok */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "koyu" : "acik";
}

let simdiki: Tema = baslangic();

function uygula(t: Tema) {
  const kok = document.documentElement;
  kok.classList.toggle("dark", t === "koyu");
  kok.style.colorScheme = t === "koyu" ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", t === "koyu" ? "#0b1120" : "#7A0B2C");
}
uygula(simdiki);

function ayarla(t: Tema) {
  simdiki = t;
  uygula(t);
  try { localStorage.setItem(ANAHTAR, t); } catch { /* yok */ }
  dinleyiciler.forEach((f) => f());
}

/** Açık/koyu tema: tek ortak durum; seçim tarayıcıda saklanır, ilk açılışta sistem tercihi kullanılır. */
export function useTema() {
  const tema = useSyncExternalStore((f) => { dinleyiciler.add(f); return () => dinleyiciler.delete(f); }, () => simdiki);
  return { tema, degistir: () => ayarla(simdiki === "koyu" ? "acik" : "koyu") };
}
