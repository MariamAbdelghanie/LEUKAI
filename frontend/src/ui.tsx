import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Eye, EyeOff, Loader2, type LucideIcon } from "lucide-react";
import i18n, { sayi } from "./i18n";
import { ApiHata, type Durum } from "./api";
import hucreler from "./assets/cells.webp";

/** Tasarımdaki logo: kan damlası içinde bir lökosit. */
export function LogoIsaret({ className = "" }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg viewBox="9 1 46 61" aria-hidden="true" className={className}>
      <defs><linearGradient id={`lg${id}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#d4335a" /><stop offset="1" stopColor="#7a0f2e" /></linearGradient></defs>
      <path d="M32 3C24 15 11 25 11 39a21 21 0 0 0 42 0C53 25 40 15 32 3z" fill={`url(#lg${id})`} />
      <g stroke="#fff" strokeWidth="2" opacity=".9" fill="none"><path d="M22 40l10-9 10 9-10 9z" /><path d="M32 31v-6" /></g>
      <g fill="#fff"><circle cx="22" cy="40" r="3.4" /><circle cx="42" cy="40" r="3.4" /><circle cx="32" cy="49" r="3.4" /><circle cx="32" cy="24" r="3.4" /></g>
      <circle cx="32" cy="31" r="4.6" fill="#e9dcfb" stroke="#fff" strokeWidth="1.5" />
    </svg>
  );
}
export function Logo({ boyut = "md", acik }: { boyut?: "sm" | "md" | "lg"; acik?: boolean }) {
  const st = { sm: {}, md: {}, lg: { fontSize: 30, gap: 12 } }[boyut];
  return <span className="logo ltr" style={{ ...st, ...(acik ? { color: "#fff" } : {}) }} aria-label="LEUKAI">
    <LogoIsaret className={boyut === "lg" ? "!h-11 !w-9" : ""} />LEUKAI</span>;
}

/** Tasarımın çizgi simgeleri (24×24, 1,7 kalınlık). */
const IK: Record<string, string> = {
  home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z", scan: "M9 3l5 2-3 8-5-2zM8 18h9M5 21h14M13 8a6 6 0 0 1 3 10", hist: "M4 5v5h5M4.5 10A8 8 0 1 1 4 13M12 8v5l3 2",
  bell: "M6 16V10a6 6 0 0 1 12 0v6l2 2H4zM10 21h4", shield: "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z",
  up: "M7 18a5 5 0 0 1-.5-10A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9M12 20v-8M8.5 15L12 11.5l3.5 3.5", right: "M9 5l7 7-7 7", left: "M15 5l-7 7 7 7",
  chart: "M4 20h16M7 16v-5M12 16V6M17 16v-8", ok: "M5 12.5l4.5 4.5L19 7", find: "", plus: "M12 5v14M5 12h14", minus: "M5 12h14",
  fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5", x: "M6 6l12 12M18 6L6 18", moon: "M20 14A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 10z", send: "M4 12l16-8-6 16-2-7z",
};
export function Ik({ ad, className = "" }: { ad: string; className?: string }) {
  return (
    <svg className={`i ${className}`} viewBox="0 0 24 24" aria-hidden="true">
      {ad === "user" ? <><circle cx="12" cy="8" r="4" /><path d="M5 20a7 7 0 0 1 14 0" /></>
        : ad === "info" ? <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 7.8v.1" /></>
        : ad === "lock" ? <><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>
        : ad === "find" ? <><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></>
        : ad === "eye" ? <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle cx="12" cy="12" r="3" /></>
        : <path d={IK[ad] ?? ""} />}
    </svg>
  );
}

/** 3B kan akışı katmanı (tasarımdaki .scene). Tuval tektir, bağlandığı yere taşınır. */
export function Sahne() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { let iptal = false; import("./sahne").then((m) => { if (!iptal) m.sahneyiBagla(ref.current); }); return () => { iptal = true; }; }, []);
  return <div ref={ref} className="scene" aria-hidden="true" />;
}

/** Kaydırınca beliren öğeler (.rv → .rv.on). */
export function useBelirme(bag: unknown[] = []) {
  useEffect(() => {
    const els = document.querySelectorAll(".rv:not(.on)");
    if (!("IntersectionObserver" in window)) { els.forEach((e) => e.classList.add("on")); return; }
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("on"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -8% 0px" });
    els.forEach((e) => io.observe(e));
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, bag);
}

/** Görünür olunca sıfırdan sayan sayı (hareketi azalt açıksa doğrudan son değer). */
export function Sayac({ deger, ondalik = 0, sonek = "", onek = "" }: { deger: number; ondalik?: number; sonek?: string; onek?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [g, setG] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) { setG(deger); return; }
    let raf = 0;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const t0 = performance.now(), sure = 1100;
      const adim = (t: number) => { const k = Math.min(1, (t - t0) / sure); setG(deger * (1 - Math.pow(1 - k, 3))); if (k < 1) raf = requestAnimationFrame(adim); };
      raf = requestAnimationFrame(adim);
    }, { threshold: 0.3 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [deger]);
  const metin = ondalik ? sayi(g, ondalik) : Math.round(g).toLocaleString(i18n.language === "en" ? "en-GB" : "tr-TR");
  return <span ref={ref} className="num">{onek}{metin}{sonek}</span>;
}

/** Hareketli simgeli sayı kartı: simge hafifçe süzülür, sayı sayarak gelir, 0–1 değerler için ince çubuk dolar. */
export function IstatKart({ ikon: I, deger, ondalik = 0, etiket, alt, ton = "wine", oran, i = 0 }: {
  ikon: LucideIcon; deger: number | null | undefined; ondalik?: number; etiket: string; alt?: string; ton?: "wine" | "violet" | "teal" | "amber"; oran?: number; i?: number }) {
  return (
    <div className={`ist ton-${ton}`} style={{ ["--i" as string]: i }}>
      <span className="ist-ik" aria-hidden="true"><I /></span>
      <div className="min-w-0">
        <dt>{etiket}</dt>
        <dd className="ist-d">{deger == null ? "—" : <Sayac deger={deger} ondalik={ondalik} />}</dd>
        {alt && <dd className="s" style={{ fontSize: 13 }}>{alt}</dd>}
        {oran != null && <span className="bar ist-bar" aria-hidden="true"><i style={{ width: `${Math.max(2, Math.min(1, oran) * 100)}%` }} /></span>}
      </div>
    </div>
  );
}

/** Yükleme çizimi: üzerinde yayma olan bir lam ve yukarı süzülen yükleme oku. */
export function LamCizimi() {
  const hucre: [number, number, number, string][] = [[118, 120, 13, "#e0526b"], [150, 104, 12, "#e0526b"], [176, 128, 13, "#d9475f"], [138, 148, 12, "#e0526b"],
    [206, 112, 12, "#e0526b"], [230, 140, 13, "#d9475f"], [196, 156, 12, "#e0526b"], [104, 158, 11, "#e86c82"], [252, 116, 11, "#e86c82"], [168, 176, 11, "#e86c82"]];
  return (
    <svg viewBox="0 0 360 260" aria-hidden="true">
      <defs>
        <linearGradient id="lamg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#ffffff" stopOpacity=".95" /><stop offset="1" stopColor="#f3e6ff" stopOpacity=".8" /></linearGradient>
        <radialGradient id="yaymag" cx=".5" cy=".5" r=".6"><stop offset="0" stopColor="#f9c9d4" /><stop offset="1" stopColor="#f1a3b6" stopOpacity=".55" /></radialGradient>
        <radialGradient id="cekg" cx=".4" cy=".35" r=".8"><stop offset="0" stopColor="#9a62d0" /><stop offset="1" stopColor="#4f2590" /></radialGradient>
        <linearGradient id="okg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#c4284a" /><stop offset="1" stopColor="#7a1e3a" /></linearGradient>
      </defs>
      <g className="lam">
        <rect x="40" y="70" width="280" height="130" rx="16" fill="url(#lamg)" stroke="#e8c9d3" strokeWidth="2" />
        <rect x="52" y="82" width="54" height="106" rx="8" fill="#f6e4ea" />
        <path d="M60 100h38M60 112h30M60 124h34" stroke="#c99aab" strokeWidth="3" strokeLinecap="round" />
        <ellipse cx="190" cy="138" rx="104" ry="52" fill="url(#yaymag)" />
        {hucre.map(([x, y, r, c], i) => <g key={i}><circle cx={x} cy={y} r={r} fill={c} opacity=".9" /><circle cx={x} cy={y} r={r * 0.42} fill="#f6b6c4" opacity=".8" /></g>)}
        <circle cx="160" cy="132" r="17" fill="#e7d6f6" stroke="#c9acf5" /><path d="M150 132c0-9 9-13 14-9 6-3 12 4 8 10-2 7-9 6-12 9-5 2-10-3-10-10z" fill="url(#cekg)" />
        <circle cx="222" cy="168" r="15" fill="#e7d6f6" stroke="#c9acf5" /><circle cx="222" cy="168" r="10" fill="url(#cekg)" />
      </g>
      <g className="ok-yukari">
        <circle cx="290" cy="58" r="30" fill="url(#okg)" />
        <path d="M290 72V46M279 56l11-11 11 11" stroke="#fff" strokeWidth="4.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </svg>
  );
}

/** Sayfa başlığı (tasarımda yalın h1). */
export function SayfaBasi({ baslik, alt, geri, sag }: { baslik: string; alt?: string; geri?: ReactNode; sag?: ReactNode }) {
  return (
    <header className="row in1" style={{ paddingTop: 28, paddingBottom: 8, alignItems: "flex-start" }}>
      {geri}
      <div className="stk" style={{ gap: 8, flex: 1 }}>
        <h1>{baslik}</h1>
        {alt && <p className="s" style={{ fontSize: 17, maxWidth: "60ch" }}>{alt}</p>}
      </div>
      {sag}
    </header>
  );
}

type BtnTur = "ana" | "ikincil" | "sade" | "tehlike";
export function Dugme({ tur = "ana", yukleniyor, children, className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { tur?: BtnTur; yukleniyor?: boolean }) {
  const st: Record<BtnTur, string> = {
    ana: "btn p disabled:opacity-45 disabled:saturate-50",
    ikincil: "btn disabled:opacity-50",
    sade: "btn !bg-transparent !shadow-none text-[var(--act)] hover:!bg-[var(--field)]",
    tehlike: "btn !text-[var(--red)] disabled:opacity-50",
  };
  return (
    <button {...p} disabled={p.disabled || yukleniyor}
      className={`${st[tur]} disabled:cursor-not-allowed ${className}`}>
      {yukleniyor && <Loader2 className="size-5 animate-spin" aria-hidden="true" />}
      {children}
    </button>
  );
}

export function Alan({ etiket, ipucu, hata, sag, ...p }: InputHTMLAttributes<HTMLInputElement> & { etiket: string; ipucu?: string; hata?: string; sag?: ReactNode }) {
  const id = p.id ?? p.name;
  return (
    <div className="f">
      <label htmlFor={id}>{etiket}</label>
      <div className="relative">
        <input id={id} {...p} aria-invalid={!!hata} aria-describedby={ipucu ? `${id}-ipucu` : undefined} className="in pe-14" />
        {sag && <div className="absolute inset-y-0 end-2 flex items-center">{sag}</div>}
      </div>
      {ipucu && <small id={`${id}-ipucu`}>{ipucu}</small>}
      {hata && <p className="text-sm text-bad" role="alert">{hata}</p>}
    </div>
  );
}

export function SifreAlani(p: InputHTMLAttributes<HTMLInputElement> & { etiket: string; ipucu?: string }) {
  const { t } = useTranslation();
  const [goster, setGoster] = useState(false);
  return (
    <Alan {...p} type={goster ? "text" : "password"}
      sag={<button type="button" onClick={() => setGoster(!goster)} aria-label={goster ? t("auth.hidePw") : t("auth.showPw")}
        className="ico">
        {goster ? <EyeOff className="size-5" /> : <Eye className="size-5" />}</button>} />
  );
}

export function HataMetni({ hata }: { hata: unknown }) {
  const { t } = useTranslation();
  if (!hata) return null;
  const kod = hata instanceof ApiHata ? hata.kod : "common.error";
  const metin = kod.includes(".") && t(`errors.${kod}`) !== `errors.${kod}` ? t(`errors.${kod}`) : t(kod.startsWith("common.") ? kod : "common.error");
  return <p role="alert" className="err">{metin}</p>;
}

export function Yukleniyor() {
  const { t } = useTranslation();
  return <div className="flex items-center gap-3 py-16 text-muted" role="status"><Loader2 className="size-5 animate-spin" />{t("common.loading")}</div>;
}

const DURUM_STIL: Record<Durum, string> = {
  isleniyor: "tag !bg-[var(--lilac)] !text-[var(--violet)]",
  onay_bekliyor: "tag wait",
  onaylandi: "tag ok",
  reddedildi: "tag !bg-bad-bg !text-bad",
  hata: "tag !bg-bad-bg !text-bad",
};
export function DurumEtiketi({ durum }: { durum: Durum }) {
  const { t } = useTranslation();
  return <span className={DURUM_STIL[durum]}>{durum === "isleniyor" && <span className="pulse-dot size-2 rounded-full bg-current" aria-hidden="true" />}{t(`status.${durum}`)}</span>;
}

export const SINIF_AD: Record<string, { tr: string; en: string }> = {
  ALL: { tr: "Akut Lenfoblastik Lösemi", en: "Acute Lymphoblastic Leukemia" },
  AML: { tr: "Akut Miyeloid Lösemi", en: "Acute Myeloid Leukemia" },
  CLL: { tr: "Kronik Lenfositik Lösemi", en: "Chronic Lymphocytic Leukemia" },
  CML: { tr: "Kronik Miyeloid Lösemi", en: "Chronic Myeloid Leukemia" },
};
export function sinifAdi(c: string, dil: string) { return SINIF_AD[c]?.[dil as "tr" | "en"] ?? c; }

/** Olasılık çubuğu: renk tek başına anlam taşımaz; değer her zaman yazılır. */
export function Cubuk({ deger, vurgu }: { deger: number; vurgu?: boolean }) {
  return <span className="bar" aria-hidden="true"><i style={{ width: `${Math.max(1, Math.round(deger * 100))}%`, opacity: vurgu === false ? 0.45 : 1, transition: "width .5s" }} /></span>;
}

/** İçerik kartı (tasarımdaki .card): başlık, alt metin, sağda isteğe bağlı denetimler. */
export function Bolum({ baslik, alt, children, sag, id }: { baslik: string; alt?: string; children: ReactNode; sag?: ReactNode; id?: string }) {
  return (
    <section aria-labelledby={id} className="card stk" style={{ gap: 18 }}>
      <div className="row sp" style={{ alignItems: "flex-start" }}>
        <div className="stk" style={{ gap: 4 }}><h2 id={id}>{baslik}</h2>{alt && <p className="s" style={{ maxWidth: "70ch" }}>{alt}</p>}</div>
        {sag}
      </div>
      {children}
    </section>
  );
}

/** Uygulama arka planı (eski tasarım, istek üzerine geri geldi): kayan renk lekeleri, belirgin şekilde süzülen
 *  büyük 3B hücre görseli ve aşağıdan yükselen 3B kırmızı/beyaz kan hücreleri. Yalnız süs; aria-hidden;
 *  "hareketi azalt" tercihinde durur. */
type Yukselen = { tip: "er" | "lk"; x: number; s: number; t: number; g: number; dx: number; r: number; d: number };
// d = derinlik (0 yakın/net, 2 uzak/bulanık). Sabit liste: her açılışta aynı düzen.
const YUKSELEN: Yukselen[] = [
  { tip: "er", x: 3, s: 96, t: 46, g: -4, dx: 5, r: 140, d: 0 },
  { tip: "er", x: 11, s: 52, t: 38, g: -20, dx: -3, r: -90, d: 2 },
  { tip: "lk", x: 17, s: 84, t: 58, g: -31, dx: 4, r: 60, d: 1 },
  { tip: "er", x: 24, s: 70, t: 44, g: -12, dx: -5, r: 170, d: 1 },
  { tip: "er", x: 31, s: 40, t: 34, g: -27, dx: 3, r: -120, d: 2 },
  { tip: "er", x: 38, s: 88, t: 52, g: -40, dx: 6, r: 110, d: 0 },
  { tip: "lk", x: 45, s: 58, t: 49, g: -8, dx: -4, r: -50, d: 2 },
  { tip: "er", x: 51, s: 62, t: 41, g: -33, dx: -6, r: 150, d: 1 },
  { tip: "er", x: 57, s: 46, t: 36, g: -16, dx: 4, r: -140, d: 2 },
  { tip: "er", x: 63, s: 100, t: 55, g: -24, dx: -3, r: 95, d: 0 },
  { tip: "lk", x: 70, s: 92, t: 62, g: -46, dx: 5, r: 40, d: 1 },
  { tip: "er", x: 76, s: 56, t: 39, g: -3, dx: 5, r: -100, d: 2 },
  { tip: "er", x: 82, s: 78, t: 47, g: -36, dx: -4, r: 130, d: 1 },
  { tip: "er", x: 88, s: 44, t: 33, g: -18, dx: -2, r: 80, d: 2 },
  { tip: "lk", x: 93, s: 66, t: 54, g: -11, dx: -5, r: -70, d: 1 },
  { tip: "er", x: 97, s: 84, t: 50, g: -29, dx: -6, r: 160, d: 0 },
  { tip: "er", x: 8, s: 60, t: 42, g: -38, dx: 3, r: -160, d: 1 },
  { tip: "er", x: 67, s: 38, t: 32, g: -6, dx: 2, r: 120, d: 2 },
];

function Eritrosit3B({ id }: { id: string }) {
  return (
    <svg viewBox="0 0 100 100" width="100%" height="100%">
      <defs>
        <radialGradient id={`${id}g`} cx="42%" cy="36%" r="68%">
          <stop offset="0%" stopColor="#f6a3b6" /><stop offset="45%" stopColor="#de5674" /><stop offset="100%" stopColor="#8f1534" />
        </radialGradient>
        <radialGradient id={`${id}c`} cx="55%" cy="60%" r="60%">
          <stop offset="0%" stopColor="#f5b3c2" /><stop offset="70%" stopColor="#e06a85" /><stop offset="100%" stopColor="#b8304f" />
        </radialGradient>
      </defs>
      <ellipse cx="50" cy="50" rx="46" ry="42" fill={`url(#${id}g)`} />
      {/* bikonkav orta çukur */}
      <ellipse cx="51" cy="52" rx="24" ry="20" fill={`url(#${id}c)`} opacity="0.9" />
      {/* parlama */}
      <path d="M20 34 Q30 14 56 12" stroke="#fff" strokeOpacity="0.45" strokeWidth="4" fill="none" strokeLinecap="round" />
    </svg>
  );
}

function Lokosit3B({ id }: { id: string }) {
  const tane = [[28, 30], [70, 26], [78, 58], [24, 66], [52, 80], [40, 20], [64, 74], [18, 48], [82, 40], [36, 84]];
  return (
    <svg viewBox="0 0 100 100" width="100%" height="100%">
      <defs>
        <radialGradient id={`${id}g`} cx="40%" cy="35%" r="70%">
          <stop offset="0%" stopColor="#fdf1f8" /><stop offset="55%" stopColor="#eec3dd" /><stop offset="100%" stopColor="#c58bb3" />
        </radialGradient>
        <radialGradient id={`${id}n`} cx="38%" cy="32%" r="75%">
          <stop offset="0%" stopColor="#b25bc0" /><stop offset="60%" stopColor="#7a2a90" /><stop offset="100%" stopColor="#4c1260" />
        </radialGradient>
      </defs>
      <circle cx="50" cy="50" r="46" fill={`url(#${id}g)`} />
      {tane.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="2.2" fill="#d79ac4" opacity="0.8" />)}
      {/* çok loblu çekirdek */}
      <g fill={`url(#${id}n)`}>
        <circle cx="38" cy="42" r="13" /><circle cx="58" cy="36" r="12" /><circle cx="62" cy="58" r="13" /><circle cx="42" cy="62" r="11" />
        <path d="M38 42 L58 36 L62 58 L42 62 Z" />
      </g>
      <path d="M18 36 Q28 14 52 10" stroke="#fff" strokeOpacity="0.6" strokeWidth="4" fill="none" strokeLinecap="round" />
    </svg>
  );
}

export function ArkaPlan() {
  return (
    <div className="arka" aria-hidden="true">
      <div className="leke leke-1" /><div className="leke leke-2" /><div className="leke leke-3" /><div className="leke leke-4" />
      <img src={hucreler} alt="" className="arka-hucre arka-hucre-1" />
      <img src={hucreler} alt="" className="arka-hucre arka-hucre-2" />
      {YUKSELEN.map((e, i) => (
        <span key={i} className={`yukselen derin-${e.d}`}
          style={{ insetInlineStart: `${e.x}%`, width: e.s, height: e.s, ["--t" as string]: `${e.t}s`, ["--g" as string]: `${e.g}s`,
            ["--dx" as string]: `${e.dx}vw`, ["--r" as string]: `${e.r}deg` }}>
          {e.tip === "er" ? <Eritrosit3B id={`y${i}`} /> : <Lokosit3B id={`y${i}`} />}
        </span>
      ))}
    </div>
  );
}

/** LEUKAI asistanı: tıbbi önlüklü, steteskoplu özgün çizim (gerçek bir kişi değildir). */
export function AsistanAvatar({ boyut = 44, className = "" }: { boyut?: number; className?: string }) {
  return (
    <svg width={boyut} height={boyut} viewBox="0 0 120 120" className={className} role="img" aria-label="LEUKAI asistan">
      <defs>
        <linearGradient id="av-zemin" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#22335a" /><stop offset="1" stopColor="#0e6577" /></linearGradient>
        <linearGradient id="av-ten" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f6d2bd" /><stop offset="1" stopColor="#e8b598" /></linearGradient>
        <clipPath id="av-daire"><circle cx="60" cy="60" r="60" /></clipPath>
      </defs>
      <g clipPath="url(#av-daire)">
        <rect width="120" height="120" fill="url(#av-zemin)" />
        <circle cx="96" cy="22" r="16" fill="#fff" opacity="0.06" /><circle cx="18" cy="96" r="22" fill="#fff" opacity="0.05" />
        {/* önlük */}
        <path d="M14 120 C16 96 34 84 60 84 C86 84 104 96 106 120 Z" fill="#ffffff" />
        {/* forma (şarap rengi) V yaka */}
        <path d="M46 86 L60 106 L74 86 C70 84.5 65 84 60 84 C55 84 50 84.5 46 86 Z" fill="#9f1239" />
        <path d="M60 106 L52 120 L68 120 Z" fill="#9f1239" />
        {/* yaka kıvrımları */}
        <path d="M44 86 L58 112 L50 120 L34 120 Z" fill="#eef1f8" /><path d="M76 86 L62 112 L70 120 L86 120 Z" fill="#eef1f8" />
        {/* boyun */}
        <path d="M51 70 L51 86 Q60 92 69 86 L69 70 Z" fill="#e8b598" />
        {/* steteskop */}
        <path d="M44 88 C40 100 44 110 54 112" fill="none" stroke="#0e9bb4" strokeWidth="3.2" strokeLinecap="round" />
        <path d="M76 88 C80 100 78 108 70 112" fill="none" stroke="#0e9bb4" strokeWidth="3.2" strokeLinecap="round" />
        <circle cx="62" cy="113" r="5" fill="#cfd8e3" stroke="#0e9bb4" strokeWidth="2.4" />
        {/* yaka kartı: LEUKAI damla */}
        <rect x="80" y="98" width="13" height="16" rx="2.5" fill="#fbbf24" />
        <path d="M86.5 101.5 C84 105 83.4 106.8 83.4 108 A3.1 3.1 0 0 0 89.6 108 C89.6 106.8 89 105 86.5 101.5 Z" fill="#9f1239" />
        {/* baş */}
        <ellipse cx="60" cy="54" rx="21" ry="23" fill="url(#av-ten)" />
        {/* saç + topuz */}
        <circle cx="60" cy="24" r="9" fill="#3b2230" />
        <path d="M38 56 C36 36 46 28 60 28 C75 28 85 37 82 56 C80 46 74 40 64 38 C56 44 46 46 38 56 Z" fill="#3b2230" />
        {/* kulaklar */}
        <ellipse cx="39" cy="57" rx="3.2" ry="5" fill="#e8b598" /><ellipse cx="81" cy="57" rx="3.2" ry="5" fill="#e8b598" />
        {/* yüz */}
        <ellipse cx="52" cy="56" rx="2.4" ry="2.9" fill="#2a1520" /><ellipse cx="68" cy="56" rx="2.4" ry="2.9" fill="#2a1520" />
        <circle cx="52.8" cy="55" r="0.8" fill="#fff" /><circle cx="68.8" cy="55" r="0.8" fill="#fff" />
        <path d="M47.5 50.5 Q52 48 56 50" fill="none" stroke="#3b2230" strokeWidth="1.6" strokeLinecap="round" />
        <path d="M64 50 Q68 48 72.5 50.5" fill="none" stroke="#3b2230" strokeWidth="1.6" strokeLinecap="round" />
        <ellipse cx="47" cy="63" rx="3.6" ry="2.2" fill="#f2a1a8" opacity="0.55" /><ellipse cx="73" cy="63" rx="3.6" ry="2.2" fill="#f2a1a8" opacity="0.55" />
        <path d="M54 66 Q60 71 66 66" fill="none" stroke="#9f1239" strokeWidth="2" strokeLinecap="round" />
        {/* başlık bandı: haç */}
        <rect x="55" y="30.5" width="10" height="7" rx="2" fill="#fff" />
        <path d="M60 31.6 V36.4 M57.6 34 H62.4" stroke="#e11d48" strokeWidth="1.6" strokeLinecap="round" />
      </g>
    </svg>
  );
}

/** Nabız çizgisi (EKG) süsü. */
export function Nabiz({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 240 40" className={`nabiz ${className}`} aria-hidden="true">
      <path d="M0 22 H70 L80 22 L88 6 L98 36 L106 14 L112 22 H150 L158 18 L164 22 H240" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

