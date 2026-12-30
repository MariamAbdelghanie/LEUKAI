import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import tr from "./locales/tr.json";
import en from "./locales/en.json";

export const DILLER = ["tr", "en"] as const;
export type Dil = (typeof DILLER)[number];

function baslangic(): Dil {
  const kayit = localStorage.getItem("leukai.lang");
  if (kayit && (DILLER as readonly string[]).includes(kayit)) return kayit as Dil;
  const n = navigator.language.slice(0, 2);
  return (DILLER as readonly string[]).includes(n) ? (n as Dil) : "tr";
}

export function dilUygula(d: Dil) {
  document.documentElement.lang = d;
  document.documentElement.dir = "ltr";
  localStorage.setItem("leukai.lang", d);
}

i18n.use(initReactI18next).init({
  resources: { tr: { translation: tr }, en: { translation: en } },
  lng: baslangic(),
  fallbackLng: "tr",
  interpolation: { escapeValue: false },
});
dilUygula(i18n.language as Dil);
i18n.on("languageChanged", (d) => dilUygula(d as Dil));

/** Sayıları dile göre biçimlendirir (TR: 0,736 · EN: 0.736). */
export function sayi(x: number | null | undefined, basamak = 3): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  const s = x.toFixed(basamak);
  return i18n.language === "tr" ? s.replace(".", ",") : s;
}

export function yuzde(x: number | null | undefined): string {
  if (x === null || x === undefined) return "—";
  return i18n.language === "tr" ? `%${Math.round(x * 100)}` : `${Math.round(x * 100)}%`;
}

export function tarih(iso: string | null | undefined, saat = true): string {
  if (!iso) return "—";
  const loc = { tr: "tr-TR", en: "en-GB" }[i18n.language as Dil] ?? "tr-TR";
  return new Date(iso).toLocaleString(loc, saat ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" });
}

export default i18n;
