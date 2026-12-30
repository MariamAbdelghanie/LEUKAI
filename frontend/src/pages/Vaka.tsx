import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, CircleAlert, FileDown, FileText, MapPin, Printer, RefreshCw, Send, MessageSquareText, TriangleAlert, Wrench, X } from "lucide-react";
import { api, ApiHata, belirtec, dosyaUrl, type Rapor, type SoruCevap, type VakaAyrinti, type VakaOzet } from "../api";
import { hekimMi, useAuth, yuklerMi } from "../auth";
import { sayi, tarih, yuzde } from "../i18n";
import { Bolum, Cubuk, Dugme, DurumEtiketi, HataMetni, Ik, IstatKart, Yukleniyor, sinifAdi } from "../ui";
import { ChevronLeft, ChevronRight, CircleCheckBig, Dna, Filter, ListChecks, MousePointerClick, ScanLine, Trash2 } from "lucide-react";
import doktor from "../assets/doktor.webp";

const SIN = ["ALL", "AML", "CLL", "CML"] as const;
type Sekme = "seg" | "cls" | "report" | "evidence" | "qa";


export function VakaSayfasi() {
  const { kod = "" } = useParams();
  const { t } = useTranslation();
  const [sp, setSp] = useSearchParams();
  const sekme = (sp.get("tab") as Sekme) || "seg";
  const q = useQuery({ queryKey: ["vaka", kod], queryFn: () => api<VakaAyrinti>(`/api/cases/${encodeURIComponent(kod)}`),
    refetchInterval: (s) => (s.state.data?.durum === "isleniyor" ? 3000 : false) });
  const liste = useQuery({ queryKey: ["vakalar", "", "", ""], queryFn: () => api<VakaOzet[]>("/api/cases") });
  const i = (liste.data ?? []).findIndex((x) => x.kod === kod);
  const onceki = i > 0 ? liste.data![i - 1] : null, sonraki = i >= 0 && liste.data && i < liste.data.length - 1 ? liste.data[i + 1] : null;
  const bas = (icerik: ReactNode) => (
    <div className="chead"><div className="wrap">
      <Link to="/history" className="ico" aria-label={t("case.back")}><Ik ad="left" /></Link>
      {icerik}
      <span className="ms-auto row" style={{ gap: 2 }}>
        {onceki && <Link className="ico" to={`/cases/${encodeURIComponent(onceki.kod)}`} aria-label={t("case.prev")} title={onceki.kod}><Ik ad="left" /></Link>}
        {sonraki && <Link className="ico" to={`/cases/${encodeURIComponent(sonraki.kod)}`} aria-label={t("case.next")} title={sonraki.kod}><Ik ad="right" /></Link>}
      </span>
    </div></div>);
  if (q.isLoading) return <div className="wrap"><Yukleniyor /></div>;
  if (q.error || !q.data) return <>{bas(<h1>{kod}</h1>)}<div className="wrap"><HataMetni hata={q.error} /></div></>;
  const v = q.data;
  const sekmeler: Sekme[] = ["seg", "cls", "evidence", "report", "qa"];
  return (
    <>
      {bas(<><h1>{v.kod}</h1><DurumEtiketi durum={v.durum} />
        <span className="s">{[tarih(v.olusturma), v.kabul_hucre != null ? t("history.cells", { n: v.kabul_hucre }) : "", t("history.images", { n: v.goruntu_sayisi })].filter(Boolean).join(", ")}{v.kaynak === "demo" ? " · demo" : ""}</span>
        <VakaSil v={v} /></>)}
      <div className="wrap work !grid-cols-1">
        <div className="min-w-0">
          {v.kaynak === "demo" && <p className="note mb-4"><Ik ad="info" />{t("source.demo")}</p>}
          {v.durum === "isleniyor" && <p className="note"><Loader2 className="size-5 animate-spin" />{t("case.processing")}</p>}
          {v.durum === "hata" && <p className="note"><CircleAlert className="size-5" />{t("case.error", { msg: v.veri.hata ?? "" })}</p>}
          {v.turev && (<>
            <div role="tablist" aria-label={v.kod} className="tabs">
              {sekmeler.map((s) => (
                <button key={s} role="tab" aria-selected={sekme === s} onClick={() => setSp({ tab: s }, { replace: true })}>{t(`case.tabs.${s}`)}</button>))}
            </div>
            <div role="tabpanel" id="panel" className="stk page-in" key={sekme}>
              {sekme === "seg" && <Bolutleme v={v} ileri={() => setSp({ tab: "cls" })} />}
              {sekme === "cls" && <Siniflandirma v={v} ileri={() => setSp({ tab: "report" })} />}
              {sekme === "report" && <RaporBolumu v={v} />}
              {sekme === "evidence" && <Kanit v={v} />}
              {sekme === "qa" && <SoruBolumu v={v} />}
            </div>
          </>)}
        </div>
      </div>
    </>
  );
}


/* ------------------------------------------------------------------ hücre kırpması */
type HucreT = VakaAyrinti["veri"]["hucreler"][number];
/** Kayıtlı kırpma varsa onu, yoksa tam görüntüden kutu çevresini (PAD_K karesi) gösterir. */
function HucreKirp({ v, h, alt }: { v: VakaAyrinti; h: HucreT; alt: string }) {
  if (h.kirpma) return <img src={dosyaUrl(v.kod, h.kirpma)} alt={alt} className="aspect-square w-full object-cover" loading="lazy" />;
  const k = v.veri.kutular.find((x) => String(x.id) === String(h.id));
  const g = v.veri.goruntuler.find((x) => x.id === h.goruntu);
  if (!k || !g) return <div className="aspect-square w-full" aria-label={alt} />;
  const cx = (k.x1 + k.x2) / 2, cy = (k.y1 + k.y2) / 2, r = PAD_K * Math.max(k.x2 - k.x1, k.y2 - k.y1) / 2;
  return (
    <svg viewBox={`${cx - r} ${cy - r} ${2 * r} ${2 * r}`} className="block aspect-square w-full" role="img" aria-label={alt} preserveAspectRatio="xMidYMid slice">
      <image href={dosyaUrl(v.kod, g.dosya)} width={g.w} height={g.h} />
    </svg>
  );
}

/* ------------------------------------------------------------------ bölütleme */
const PAD_K = 2.5; // kırpma karesi = PAD_K × kutunun uzun kenarı (backend ayarlar.PAD_K)
type Gorunum = "box" | "mask" | "effect";

/** Hücre no (H12) → hücre kimliği; kanıt kaydında olan hücreler için. */
function noHaritasi(v: VakaAyrinti) {
  const m: Record<number, string> = {};
  for (const [id, e] of Object.entries(v.kanit_hucreler ?? {})) m[e.no] = id;
  return m;
}

/** Kutunun kenar oranı / alanı olağan dışıysa (yatay şerit, minik parça) tespit büyük olasılıkla hatalıdır. */
function bozukKutu(k: { x1: number; y1: number; x2: number; y2: number }) {
  const w = k.x2 - k.x1, h = k.y2 - k.y1;
  return Math.max(w, h) / Math.max(1, Math.min(w, h)) > 2.2;
}

/** Başka bir kabul edilmiş hücrenin içine düşen küçük kutular (çift tespit). llm/girdi.ic_ice ile aynı kural. */
type KutuT = VakaAyrinti["veri"]["kutular"][number];
function icIce(kutular: KutuT[]) {
  const kb = kutular.filter((k) => k.durum === "kabul");
  const alan = (k: KutuT) => Math.max(0, k.x2 - k.x1) * Math.max(0, k.y2 - k.y1);
  const out = new Set<string>();
  for (const a of kb) {
    const aa = alan(a);
    for (const b of kb) {
      if (a === b || a.goruntu !== b.goruntu || alan(b) < 1.4 * aa) continue;
      const iw = Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1), ih = Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1);
      if (iw > 0 && ih > 0 && iw * ih >= 0.6 * aa) { out.add(String(a.id)); break; }
    }
  }
  return out;
}

function Bolutleme({ v, ileri }: { v: VakaAyrinti; ileri: () => void }) {
  const { t } = useTranslation();
  const icice = useMemo(() => icIce(v.veri.kutular), [v.veri.kutular]);
  const supheliK = (k: KutuT) => bozukKutu(k) || icice.has(String(k.id)) || !!v.veri.supheli?.[String(k.id)];
  const [sp, setSp] = useSearchParams();
  const kh = v.kanit_hucreler ?? {};
  const c = v.analiz?.kanit.c ?? (v.veri.tahmin ? Object.entries(v.veri.tahmin.olasiliklar).sort((a, b) => b[1] - a[1])[0][0] : "");
  const noId = useMemo(() => noHaritasi(v), [v]);
  const vurgu = useMemo(() => new Set((sp.get("h") ?? "").split(",").map((x) => noId[Number(x.replace(/\D/g, ""))]).filter(Boolean)), [sp, noId]);
  const ilkVurgu = v.veri.kutular.find((k) => vurgu.has(String(k.id)));
  const [gi, setGi] = useState(() => Math.max(0, v.veri.goruntuler.findIndex((g) => g.id === ilkVurgu?.goruntu)));
  // hekim tam görüntüde istediği hücreyi seçip çıkarabilir (kırmızı kan hücresi, artefakt…)
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const cikarabilir = yuklerMi(kullanici) && v.durum === "onay_bekliyor";
  const [cikMod, setCikMod] = useState(false);
  const [cikSec, setCikSec] = useState<Set<string>>(new Set());
  const [cikNeden, setCikNeden] = useState("");
  const cik = useMutation({
    mutationFn: () => api<VakaAyrinti & { yeniden_siniflandirildi: boolean }>(`/api/cases/${encodeURIComponent(v.kod)}/cells/exclude`, { method: "POST", json: { ids: [...cikSec], neden: cikNeden || t("case.pickReasonDefault") } }),
    onSuccess: (d) => { qc.setQueryData(["vaka", v.kod], d); setCikSec(new Set()); setCikNeden(""); setCikMod(false); },
  });
  const cikDegistir = (id: string) => setCikSec((x) => { const n = new Set(x); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const etkiVar = Object.values(kh).some((e) => e.katki && c in e.katki);
  const [gorunum, setGorunum] = useState<Gorunum>(vurgu.size || etkiVar ? "effect" : "box");
  const [elenen, setElenen] = useState(false);
  const [hepsi, setHepsi] = useState(false);
  const [katman, setKatman] = useState<"img" | "mask">("mask");
  const g = v.veri.goruntuler[gi];
  const oz = v.turev!.ozet;
  const hucreById = useMemo(() => Object.fromEntries(v.veri.hucreler.map((h) => [String(h.id), h])), [v.veri.hucreler]);
  const katki = (id: string) => kh[id]?.katki?.[c];
  // güvenilir = kalite kapısından geçmiş ve şüpheli olmayan kutu; şüpheli = hücre parçası / şerit / çekirdeksiz nesne
  const guven = useMemo(() => {
    const goster = new Set(v.veri.goruntuler.map((x) => x.id));
    const bos = () => ({ guvenilir: 0, supheli: 0 });
    const tum = bos(), gos = bos(), bg: Record<string, { guvenilir: number; supheli: number }> = {};
    for (const k of v.veri.kutular) {
      const sup = k.durum === "supheli" || (k.durum === "kabul" && supheliK(k));
      if (k.durum !== "kabul" && !sup) continue;
      const a = sup ? "supheli" : "guvenilir";
      tum[a]++;
      if (goster.has(k.goruntu)) { gos[a]++; (bg[k.goruntu] ??= bos())[a]++; }
    }
    return { tum, gos, bg };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [v.veri.kutular, v.veri.goruntuler, icice, v.veri.supheli]);
  const tamSayi = v.veri.goruntu_sayisi_tam ?? v.veri.goruntuler.length;
  const kismi = tamSayi > v.veri.goruntuler.length;
  // bu görüntüdeki en etkili hücreler: 8 lehine + 4 aleyhine (+ seçilenler)
  const buGoruntu = v.veri.kutular.filter((k) => k.goruntu === g?.id && k.durum === "kabul");
  const sirali = buGoruntu.filter((k) => katki(String(k.id)) !== undefined && !supheliK(k)).sort((a, b) => katki(String(b.id))! - katki(String(a.id))!);
  const enLehine = sirali.filter((k) => katki(String(k.id))! > 0).slice(0, 8);
  const enAleyhine = sirali.filter((k) => katki(String(k.id))! < 0).slice(-4).reverse();
  const onemli = new Set([...enLehine, ...enAleyhine].map((k) => String(k.id)).concat([...vurgu]));
  const kutular = gorunum === "box"
    ? v.veri.kutular.filter((k) => k.goruntu === g?.id && (elenen || (k.durum === "kabul" && !supheliK(k))))
    : gorunum === "effect" && !hepsi ? buGoruntu.filter((k) => onemli.has(String(k.id))) : buGoruntu.filter((k) => !supheliK(k));
  const hucreler = v.veri.hucreler.filter((h) => h.goruntu === g?.id).slice(0, 24);
  const maxK = Math.max(1e-12, ...sirali.map((k) => Math.abs(katki(String(k.id))!)));
  const yazi = g ? g.w / 34 : 30;
  const sec = (id: string) => { const e = kh[id]; if (e) setSp((p) => { const n = new URLSearchParams(p); n.set("tab", "seg"); n.set("h", String(e.no)); return n; }, { replace: true }); };
  const Satir = ({ k }: { k: (typeof buGoruntu)[number] }) => {
    const id = String(k.id); const e = kh[id]; const x = katki(id)!; const h = hucreById[id];
    return (
      <li>
        <button type="button" onClick={() => sec(id)} className={`flex w-full cursor-pointer items-center gap-3 rounded-2xl p-1.5 text-start transition hover:bg-white ${vurgu.has(id) ? "bg-amber-50 ring-2 ring-amber-400" : ""}`}>
          <span className="w-12 shrink-0 overflow-hidden rounded-xl bg-wine-50">{h && <HucreKirp v={v} h={h} alt={`H${e.no}`} />}</span>
          <span className="min-w-0 flex-1">
            <b className="block text-sm text-wine-800">H{e.no}</b>
            <span className="mt-1 block h-1.5 overflow-hidden rounded-full bg-line"><span className={`block h-full rounded-full ${x >= 0 ? "bg-wine-600" : "bg-teal-500"}`} style={{ width: `${Math.max(6, 100 * Math.abs(x) / maxK)}%` }} /></span>
          </span>
          <span className="num text-xs text-muted">{sayi(x * 1e4, 1)}</span>
        </button>
      </li>
    );
  };
  return (
    <>
      <Bolum baslik={t("case.tabs.seg")}>
        <div className="sg">
          <aside className="sg-sol">
            <div className="sg-bas"><b>{t("case.images")}</b><span className="num">{gi + 1} / {v.veri.goruntuler.length}</span></div>
            <ul className="sg-liste" role="listbox" aria-label={t("case.images")}>
              {v.veri.goruntuler.map((x, i) => (
                <li key={x.id}><button type="button" role="option" aria-selected={i === gi} onClick={() => setGi(i)} aria-label={t("case.image", { n: i + 1 })} className={i === gi ? "on" : ""}>
                  <img src={dosyaUrl(v.kod, x.dosya)} alt="" loading="lazy" />
                  <span><b>#{String(i + 1).padStart(2, "0")}</b><small className="num">{t("case.cellsTrusted", { n: guven.bg[x.id]?.guvenilir ?? 0, s: guven.bg[x.id]?.supheli ?? 0 })}</small></span>
                </button></li>))}
            </ul>
          </aside>
          <div className="sg-orta">
            <div className="sg-ust">
              <span className="sg-kod">{t("case.imageNo", { n: String(gi + 1).padStart(2, "0") })} · {t(`case.views.${gorunum}`)}</span>
              <div role="group" aria-label={t("case.view")} className="sg-sec">
                {(["box", "mask", ...(etkiVar ? ["effect"] : [])] as Gorunum[]).map((x) => <button key={x} onClick={() => setGorunum(x)} aria-pressed={gorunum === x} className={gorunum === x ? "on" : ""}>{t(`case.views.${x}`)}</button>)}
              </div>
              {cikarabilir && <button type="button" onClick={() => { setCikMod((m) => !m); setCikSec(new Set()); if (!cikMod) setGorunum("box"); }} aria-pressed={cikMod}
                className={`btn ${cikMod ? "" : "ghost"}`} style={{ minHeight: 36, padding: "4px 14px", fontSize: 13, ...(cikMod ? { background: "var(--red)", color: "#fff", borderColor: "var(--red)" } : {}) }}>
                <MousePointerClick className="size-4" />{t(cikMod ? "case.pickDone" : "case.pickMode")}</button>}
            </div>
            {g && (
              <figure className="sg-gor">
                <svg viewBox={`0 0 ${g.w} ${g.h}`} className="block max-h-[76vh] w-auto max-w-full" role="img" aria-label={t("case.image", { n: gi + 1 })}>
                  <defs>
                    <filter id="parilti" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation={g.w / 400} result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
                  </defs>
                  <image href={dosyaUrl(v.kod, g.dosya)} width={g.w} height={g.h} />
                  {gorunum === "effect" && <rect width={g.w} height={g.h} fill="#1a0610" opacity={0.18} />}
                  {kutular.map((k) => {
                    const id = String(k.id);
                    const cx = (k.x1 + k.x2) / 2, cy = (k.y1 + k.y2) / 2, rx = (k.x2 - k.x1) / 2, ry = (k.y2 - k.y1) / 2;
                    const h = hucreById[id];
                    if (gorunum === "mask") {
                      const bos = <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="none" stroke="#ffffff" strokeOpacity={0.7} strokeWidth={1.5} strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />;
                      return <HucreSekli key={id} url={h?.maske ? dosyaUrl(v.kod, h.maske) : undefined} k={k} stil="renk" yedek={bos} />;
                    }
                    if (gorunum === "effect") {
                      const e = kh[id]; const x = katki(id);
                      if (e === undefined || x === undefined) return null;
                      const guc = Math.abs(x) / maxK;
                      const renk = x >= 0 ? "#e11d48" : "#14b8d4";
                      const secili = vurgu.has(id); const one = onemli.has(id);
                      return (
                        <g key={id} className="cursor-pointer" onClick={() => sec(id)}>
                          <title>{`H${e.no} · ${t(x >= 0 ? "case.for" : "case.againstShort", { c })} · ${sayi(x, 4)}`}</title>
                          <HucreSekli url={h?.maske ? dosyaUrl(v.kod, h.maske) : undefined} k={k} stil={`d:${secili ? "#fbbf24" : renk}`}
                            opaklik={secili ? 1 : one ? 0.55 + 0.45 * guc : 0.35}
                            yedek={<ellipse cx={cx} cy={cy} rx={rx * 1.08} ry={ry * 1.08} fill={renk} fillOpacity={0.06 + 0.16 * guc}
                              stroke={secili ? "#fbbf24" : renk} strokeOpacity={one ? 0.95 : 0.45} strokeWidth={secili ? 3.5 : one ? 2.2 : 1.2}
                              vectorEffect="non-scaling-stroke" filter={one ? "url(#parilti)" : undefined} />} />
                          <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="transparent" stroke="none" />
                          {(secili || enLehine.slice(0, 4).includes(k) || enAleyhine.slice(0, 2).includes(k)) && (
                            <g transform={`translate(${cx} ${k.y1 - yazi * 0.9})`}>
                              <rect x={-yazi * 1.6} y={-yazi * 0.75} width={yazi * 3.2} height={yazi * 1.3} rx={yazi * 0.65} fill={secili ? "#fbbf24" : x >= 0 ? "#9f1239" : "#0e6577"} />
                              <text y={yazi * 0.28} textAnchor="middle" fontSize={yazi * 0.8} fontWeight={800} fill={secili ? "#3b0a1a" : "#fff"}>H{e.no}</text>
                            </g>)}
                        </g>
                      );
                    }
                    const supheli = k.durum === "kabul" && supheliK(k);
                    if (k.durum === "kabul" && !supheli && h?.maske)
                      return <HucreSekli key={id} url={dosyaUrl(v.kod, h.maske)} k={k} stil="k:#4ade80"
                        yedek={<ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="none" stroke="#4ade80" strokeWidth={1.8} vectorEffect="non-scaling-stroke" />} />;
                    const renk = supheli ? "#f59e0b" : k.durum === "kabul" ? "#4ade80" : k.durum === "kopya" ? "#ffffff" : k.durum === "hekim_haric" ? "#f43f5e" : "#fbbf24";
                    const ipucu = supheli
                      ? t("case.flags.kutu_bozuk") + " · " + ((v.veri.supheli?.[id] ?? []).length
                        ? (v.veri.supheli?.[id] ?? []).map((n) => t(`case.supheliNeden.${n}`)).join(", ")
                        : t(bozukKutu(k) ? "case.supheliNeden.serit" : "case.supheliNeden.parca"))
                      : k.durum === "kopya" ? t("case.kutuDurum.kopya") : k.durum === "hekim_haric" ? t("case.kutuDurum.hekim_haric")
                      : k.durum !== "kabul" ? t("case.kutuDurum.elendi", { s: sayi(k.skor) }) : "";
                    // fill="transparent": imleç kutunun içinde de ipucunu görsün (fill="none" yalnız ince çizgide yakalar)
                    return <ellipse key={id} cx={cx} cy={cy} rx={rx} ry={ry} fill="transparent" stroke={renk} strokeWidth={supheli ? 2.4 : 1.8}
                      strokeDasharray={k.durum === "kabul" && !supheli ? undefined : "5 4"} vectorEffect="non-scaling-stroke"
                      style={ipucu ? { cursor: "help" } : undefined}><title>{ipucu}</title></ellipse>;
                  })}
                  {cikMod && buGoruntu.map((k) => {
                    const id = String(k.id); const on = cikSec.has(id);
                    const cx = (k.x1 + k.x2) / 2, cy = (k.y1 + k.y2) / 2;
                    return <ellipse key={`c${id}`} cx={cx} cy={cy} rx={(k.x2 - k.x1) / 2} ry={(k.y2 - k.y1) / 2} className="cursor-pointer"
                      fill={on ? "#e11d48" : "#ffffff"} fillOpacity={on ? 0.38 : 0.04} stroke={on ? "#e11d48" : "#ffffff"} strokeOpacity={on ? 1 : 0.55}
                      strokeWidth={on ? 3 : 1.4} strokeDasharray={on ? undefined : "4 3"} vectorEffect="non-scaling-stroke" onClick={() => cikDegistir(id)}>
                      <title>{t("case.pickHint")}</title></ellipse>;
                  })}
                </svg>
              </figure>
            )}
            {cikMod && (
              <div className="mt-3 flex flex-wrap items-end gap-3 rounded-2xl border border-line bg-white/70 p-3">
                <p className="w-full text-sm text-muted">{t("case.pickSub")}</p>
                <label className="flex min-w-[220px] flex-1 flex-col gap-1 text-sm font-semibold">{t("case.excludeReason")}
                  <input value={cikNeden} maxLength={500} onChange={(e) => setCikNeden(e.target.value)} placeholder={t("case.pickReasonDefault")} className="min-h-11 rounded-2xl border border-line bg-white px-4 font-normal" /></label>
                <Dugme tur="tehlike" disabled={!cikSec.size} yukleniyor={cik.isPending} onClick={() => cik.mutate()} className="rounded-full">
                  {cikSec.size ? t("case.excludeBtn", { n: cikSec.size }) : t("case.excludePick")}</Dugme>
                {cik.error && <HataMetni hata={cik.error} />}
              </div>)}
            {cik.data && !cikMod && <p className="mt-3 text-sm font-semibold text-ok">{t(cik.data.yeniden_siniflandirildi ? "case.reclassified" : "case.excludedOnly")}</p>}
            <div className="sg-alt">
              <button type="button" className="btn" disabled={gi === 0} onClick={() => setGi(gi - 1)}><ChevronLeft className="size-4" />{t("case.prevImage")}</button>
              <span className="num">{t("case.cellsInImage", { n: buGoruntu.length })}</span>
              <button type="button" className="btn" disabled={gi >= v.veri.goruntuler.length - 1} onClick={() => setGi(gi + 1)}>{t("case.nextImage")}<ChevronRight className="size-4" /></button>
            </div>
          </div>
          <aside className="sg-sag">
            <dl className="sg-ist">
              <IstatKart i={0} ikon={ScanLine} deger={oz.kutu_sayisi} etiket={t("case.detected")} />
              <IstatKart i={1} ikon={CircleCheckBig} ton="teal" deger={oz.kabul_hucre} etiket={t("case.accepted")} />
              <IstatKart i={2} ikon={Filter} ton="amber" deger={oz.elenen_kutu} etiket={t("case.rejected")} />
              <IstatKart i={3} ikon={Dna} ton="violet" deger={oz.nc_medyan} ondalik={3} etiket={t("case.medianNC")} oran={oz.nc_medyan ?? undefined} />
            </dl>
            <div className="sg-panel text-sm leading-6">
              <h3 className="font-bold text-wine-800">{t("case.trust.title")}</h3>
              {kismi && <p className="text-muted">{t("case.trust.partial", { tam: tamSayi, n: v.veri.goruntuler.length })}</p>}
              <dl className="grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-1">
                <span />
                <dt className="text-xs font-semibold text-teal-700">{t("case.trust.trusted")}</dt>
                <dt className="text-xs font-semibold text-amber-600">{t("case.trust.suspicious")}</dt>
                <span className="text-muted">{t("case.trust.thisImage", { n: gi + 1 })}</span>
                <dd className="num font-bold">{guven.bg[g?.id ?? ""]?.guvenilir ?? 0}</dd><dd className="num">{guven.bg[g?.id ?? ""]?.supheli ?? 0}</dd>
                {kismi && <><span className="text-muted">{t("case.trust.shown", { n: v.veri.goruntuler.length })}</span>
                  <dd className="num font-bold">{guven.gos.guvenilir}</dd><dd className="num">{guven.gos.supheli}</dd></>}
                <span className="text-muted">{t("case.trust.all", { n: tamSayi })}</span>
                <dd className="num font-bold">{guven.tum.guvenilir}</dd><dd className="num">{guven.tum.supheli}</dd>
              </dl>
              <p className="text-xs text-muted">{t(kismi ? "case.trust.notePartial" : "case.trust.note")}</p>
            </div>
            <div className="sg-panel">
            {gorunum === "effect" && <>
              <p className="text-[15px] leading-6 text-muted">{t("case.effectSub", { c })}</p>
              <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
                <span className="inline-flex items-center gap-2"><span className="size-3 rounded-full bg-[#e11d48]" />{t("case.for", { c })}</span>
                <span className="inline-flex items-center gap-2"><span className="size-3 rounded-full bg-[#14b8d4]" />{t("case.againstShort", { c })}</span>
                <span className="inline-flex items-center gap-2"><span className="size-3 rounded-full bg-amber-400" />{t("case.selected")}</span>
              </div>
              <label className="flex min-h-10 cursor-pointer items-center gap-2 text-sm font-semibold text-muted">
                <input type="checkbox" checked={hepsi} onChange={(e) => setHepsi(e.target.checked)} className="size-5 accent-wine-700" />{t("case.showAllCells")}</label>
              {enLehine.length > 0 && <div><h3 className="mb-2 text-sm font-bold text-wine-800">{t("case.topFor", { c })}</h3><ul className="stagger flex flex-col gap-1">{enLehine.map((k) => <Satir key={k.id} k={k} />)}</ul></div>}
              {enAleyhine.length > 0 && <div><h3 className="mb-2 text-sm font-bold text-teal-700">{t("case.topAgainst", { c })}</h3><ul className="stagger flex flex-col gap-1">{enAleyhine.map((k) => <Satir key={k.id} k={k} />)}</ul></div>}
              <p className="text-xs text-muted">{t("case.effectUnit")}</p>
            </>}
            {gorunum === "mask" && <div className="flex flex-col gap-2 text-sm">
              <span className="inline-flex items-center gap-2"><span className="size-3.5 rounded bg-amber-400" />{t("case.nucleus")}</span>
              <span className="inline-flex items-center gap-2"><span className="size-3.5 rounded bg-teal-500" />{t("case.cytoplasm")}</span>
              <span className="inline-flex items-center gap-2"><span className="size-3.5 rounded border border-dashed border-ink" />{t("case.noMaskStored")}</span>
            </div>}
            {gorunum === "box" && <div className="flex flex-col gap-2 text-sm">
              <span className="inline-flex items-center gap-2"><span className="size-3.5 rounded-full border-2 border-[#4ade80]" />{t("case.accepted")}</span>
{elenen && <span className="inline-flex items-center gap-2"><span className="size-3.5 rounded-full border-2 border-dashed border-[#f59e0b]" />{t("case.flags.kutu_bozuk")}</span>}
              <label className="flex min-h-10 cursor-pointer items-center gap-2 font-semibold text-muted">
                <input type="checkbox" checked={elenen} onChange={(e) => setElenen(e.target.checked)} className="size-5 accent-wine-700" />{t("case.showRejected")}</label>
            </div>}
            </div>
          </aside>
        </div>
      </Bolum>
      {hucreler.length > 0 && (
        <Bolum baslik={t("case.cells")} sag={
          <div role="group" aria-label={t("case.overlay")} className="inline-flex rounded-2xl border border-line bg-white p-1">
            {(["img", "mask"] as const).map((k) => <button key={k} onClick={() => setKatman(k)} aria-pressed={katman === k}
              className={`min-h-10 cursor-pointer rounded-xl px-4 text-sm font-semibold ${katman === k ? "bg-wine-700 text-white" : "text-muted"}`}>{k === "img" ? t("case.ovNone") : t("case.ovMask")}</button>)}
          </div>}>
          <ul className="stagger grid grid-cols-3 gap-3 sm:grid-cols-6 lg:grid-cols-8 2xl:grid-cols-12">
            {hucreler.map((h, idx) => (
              <li key={h.id} style={{ ["--i" as string]: idx }} className={`lift relative overflow-hidden rounded-2xl bg-wine-50 ${vurgu.has(String(h.id)) ? "ring-4 ring-amber-400" : ""}`}>
                <HucreKirp v={v} h={h} alt={h.id} />
                {katman === "mask" && h.maske && <RenkliMaskeImg url={dosyaUrl(v.kod, h.maske)} />}
                {kh[String(h.id)] && <span className="absolute top-1 start-1 rounded-md bg-wine-800/85 px-1.5 text-[11px] font-bold text-white">H{kh[String(h.id)].no}</span>}
                <span className="num absolute bottom-1 start-1 rounded-md bg-ink/70 px-1.5 text-[11px] text-white">N:C {sayi(h.nc as number, 2)}</span>
              </li>
            ))}
          </ul>
        </Bolum>
      )}
      <IncelemeHucreleri v={v} />
      <div className="flex flex-wrap items-center gap-4 border-t border-line pt-6">
        <span className="inline-flex items-center gap-2 font-bold text-ok"><Check className="size-5" />{t("case.segDone")}</span>
        <Dugme onClick={ileri} className="ms-auto">{t("case.toCls")}</Dugme>
      </div>
    </>
  );
}


/** IG haritası: hücre maskesi tutarlıysa hücre içi tam renk, hücre dışı (komşu hücre, zemin) soluk gösterilir.
 *  Model kırpmanın tamamını gördüğü için hücre dışına düşen dikkat gerçektir; silinmez, yalnız geri plana alınır. */
function IgKatmani({ v, id, url, opak = 1 }: { v: VakaAyrinti; id: string; url: string; opak?: number }) {
  const k = v.veri.kutular.find((x) => String(x.id) === id);
  const hc = v.veri.hucreler.find((x) => String(x.id) === id);
  const mUrl = hc?.maske ? dosyaUrl(v.kod, hc.maske) : "";
  const m = useRenkliMaske(mUrl, "dolu");
  const tutarli = !!(k && mUrl && m && maskeTutarli(m, k.x2 - k.x1, k.y2 - k.y1));
  // opaklık sarmalayıcıda: .fade-in animasyonu img'nin kendi opacity değerini ezer
  const cls = "fade-in pointer-events-none absolute inset-0 size-full object-cover";
  const kat = (o: number, ek?: object, f?: string) => (
    <div className="pointer-events-none absolute inset-0" style={{ opacity: o, filter: f }}><img src={url} alt="" className={cls} style={ek} /></div>);
  if (!tutarli) return kat(0.85 * opak);
  const maske = { WebkitMaskImage: `url("${m!.url}")`, maskImage: `url("${m!.url}")`, WebkitMaskSize: "100% 100%", maskSize: "100% 100%" };
  return (<>
    {kat(0.3 * opak, undefined, "saturate(.55)")}
    {kat(opak, maske)}
  </>);
}

/* ------------------------------------------------------------------ maske renklendirme */
// Maske PNG'si: çekirdek alfa 150, sitoplazma 115, sınır 255. Ekranda: çekirdek kehribar, sitoplazma camgöbeği, sınır beyaz.
type Maske = { url: string; kutu: [number, number, number, number] | null };   // kutu: maskenin kırpmadaki sınırları (0–1)
const maskeOnbellek = new Map<string, Promise<Maske>>();
// stil: "renk" = çekirdek/sitoplazma ayrı renkli; "k:#rrggbb" = yalnız hücre sınırı (kalın); "d:#rrggbb" = hücre dolgusu + sınır (tek renk)
function hex(h: string) { return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); }
function renkliMaske(url: string, stil = "renk") {
  const anahtar = `${stil}|${url}`;
  let p = maskeOnbellek.get(anahtar);
  if (!p) {
    p = new Promise<Maske>((coz) => {
      const im = new Image();
      im.onload = () => {
        const W = im.width, H = im.height;
        const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
        const x = cv.getContext("2d")!; x.drawImage(im, 0, 0);
        const d = x.getImageData(0, 0, W, H); const a = d.data;
        let x0 = W, y0 = H, x1 = -1, y1 = -1;
        for (let i = 0; i < a.length; i += 4) if (a[i + 3] > 0) { const px = (i / 4) % W, py = Math.floor(i / 4 / W); if (px < x0) x0 = px; if (px > x1) x1 = px; if (py < y0) y0 = py; if (py > y1) y1 = py; }
        const kutu: Maske["kutu"] = x1 < 0 ? null : [x0 / W, y0 / H, (x1 + 1) / W, (y1 + 1) / H];
        if (stil === "dolu") {          // IG için düz hücre maskesi (CSS mask-image)
          for (let i = 0; i < a.length; i += 4) { const ic = a[i + 3] > 0; a[i] = a[i + 1] = a[i + 2] = 255; a[i + 3] = ic ? 255 : 0; }
        } else if (stil === "renk") {
          for (let i = 0; i < a.length; i += 4) {
            const al = a[i + 3];
            if (al === 0) continue;
            if (al > 200) { a[i] = 255; a[i + 1] = 255; a[i + 2] = 255; a[i + 3] = 235; }
            else if (al > 130) { a[i] = 251; a[i + 1] = 191; a[i + 2] = 36; a[i + 3] = 120; }
            else { a[i] = 20; a[i + 1] = 184; a[i + 2] = 212; a[i + 3] = 95; }
          }
        } else {
          const [r, gg, b] = hex(stil.slice(2)); const dolgu = stil[0] === "d";
          const sinir = new Uint8Array(W * H);
          for (let k = 0; k < W * H; k++) sinir[k] = a[k * 4 + 3] > 200 ? 1 : 0;
          // sınırı kalınlaştır: tam görüntüde küçülse de görünsün
          const rr = Math.max(1, Math.round(W / (dolgu ? 110 : stil[0] === "i" ? 260 : 75)));
          const kalin = new Uint8Array(W * H);
          for (let py = 0; py < H; py++) for (let px = 0; px < W; px++) if (sinir[py * W + px])
            for (let dy = -rr; dy <= rr; dy++) for (let dx = -rr; dx <= rr; dx++) {
              const qx = px + dx, qy = py + dy;
              if (qx >= 0 && qy >= 0 && qx < W && qy < H && dx * dx + dy * dy <= rr * rr) kalin[qy * W + qx] = 1;
            }
          for (let k = 0; k < W * H; k++) {
            const ic = a[k * 4 + 3] > 0;
            a[k * 4] = r; a[k * 4 + 1] = gg; a[k * 4 + 2] = b;
            a[k * 4 + 3] = kalin[k] ? 255 : dolgu && ic ? 140 : 0;
          }
        }
        x.putImageData(d, 0, 0); coz({ url: cv.toDataURL(), kutu });
      };
      im.onerror = () => coz({ url, kutu: null });
      im.src = url;
    });
    maskeOnbellek.set(anahtar, p);
  }
  return p;
}
function useRenkliMaske(url: string, stil = "renk") {
  const [s, setS] = useState<Maske | null>(null);
  useEffect(() => { let ok = true; renkliMaske(url, stil).then((x) => ok && setS(x)); return () => { ok = false; }; }, [url, stil]);
  return s;
}
/** Maske hücre kutusuyla tutarlı mı? Kutu kırpmanın ortasında 1/PAD_K boyutundadır; maske bundan çok taşıyorsa
 *  (ör. mikroskop alanının siyah kenarına yayılmış) bölütleme hatalıdır ve gösterilmez. */
function maskeTutarli(m: Maske | null, w: number, h: number) {
  if (!m?.kutu) return false;
  const kenar = PAD_K * Math.max(w, h);
  const [x0, y0, x1, y1] = m.kutu;
  const bw = (x1 - x0) / (w / kenar), bh = (y1 - y0) / (h / kenar);
  const mx = (x0 + x1) / 2 - 0.5, my = (y0 + y1) / 2 - 0.5;
  return bw <= 1.8 && bh <= 1.8 && Math.abs(mx) <= 0.12 && Math.abs(my) <= 0.12;
}
function RenkliMaskeImg({ url, stil }: { url: string; stil?: string }) {
  const s = useRenkliMaske(url, stil);
  return s ? <img src={s.url} alt="" className="fade-in pointer-events-none absolute inset-0 aspect-square w-full object-cover" /> : null;
}
/** Tam görüntüde bir hücre: maske tutarlıysa gerçek şekli, değilse kutu elipsi. */
function HucreSekli({ url, k, stil, opaklik, yedek }: { url?: string; k: { x1: number; y1: number; x2: number; y2: number }; stil: string; opaklik?: number; yedek: ReactNode }) {
  const m = useRenkliMaske(url ?? "", stil);
  const w = k.x2 - k.x1, h = k.y2 - k.y1;
  if (!url || !m || !maskeTutarli(m, w, h)) return <>{yedek}</>;
  const s = PAD_K * Math.max(w, h) / 2, cx = (k.x1 + k.x2) / 2, cy = (k.y1 + k.y2) / 2;
  return <image href={m.url} x={cx - s} y={cy - s} width={2 * s} height={2 * s} preserveAspectRatio="none" opacity={opaklik} pointerEvents="none" />;
}

/* ------------------------------------------------------------------ insan-döngüde: şüpheli hücreler */
function IncelemeHucreleri({ v }: { v: VakaAyrinti }) {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const [secim, setSecim] = useState<Set<string>>(new Set());
  const [neden, setNeden] = useState("");
  const liste = v.incelenecek ?? [];
  const hucre = useMemo(() => Object.fromEntries(v.veri.hucreler.map((h) => [String(h.id), h])), [v.veri.hucreler]);
  const m = useMutation({
    mutationFn: () => api<VakaAyrinti & { yeniden_siniflandirildi: boolean }>(`/api/cases/${encodeURIComponent(v.kod)}/cells/exclude`, { method: "POST", json: { ids: [...secim], neden } }),
    onSuccess: (d) => { qc.setQueryData(["vaka", v.kod], d); setSecim(new Set()); setNeden(""); },
  });
  const duzenleyebilir = yuklerMi(kullanici) && v.durum === "onay_bekliyor";
  if (!liste.length && !(v.haric ?? []).length) return null;
  const degistir = (id: string) => setSecim((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  return (
    <Bolum baslik={t("case.reviewCells")} alt={t("case.reviewCellsSub", { n: liste.length })}>
      {(v.haric ?? []).length > 0 && <p className="mb-4 text-sm font-semibold text-wine-700">{t("case.excludedCount", { n: v.haric!.length })}</p>}
      {m.data && <p className="mb-4 text-sm font-semibold text-ok">{t(m.data.yeniden_siniflandirildi ? "case.reclassified" : "case.excludedOnly")}</p>}
      <ul className="stagger grid grid-cols-3 gap-3 sm:grid-cols-6 lg:grid-cols-8">
        {liste.slice(0, 48).map(({ id, neden: n }) => {
          const h = hucre[id];
          if (!h) return null;
          const sec = secim.has(id);
          return (
            <li key={id}>
              <button type="button" disabled={!duzenleyebilir} onClick={() => degistir(id)} aria-pressed={sec}
                className={`relative block w-full overflow-hidden rounded-2xl bg-wine-50 ${duzenleyebilir ? "cursor-pointer" : "cursor-default"} ${sec ? "ring-4 ring-bad" : ""}`}>
                <HucreKirp v={v} h={h} alt={id} />
                {h.maske && <RenkliMaskeImg url={dosyaUrl(v.kod, h.maske)} />}
                {sec && <span className="absolute inset-0 grid place-items-center bg-bad/30"><X className="size-8 text-white" /></span>}
              </button>
              <p className="mt-1 text-[11px] leading-4 text-muted">{n.map((x) => t(`case.flags.${x}`)).join(" · ")}</p>
            </li>
          );
        })}
      </ul>
      {duzenleyebilir && (
        <div className="mt-5 flex max-w-3xl flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex flex-1 flex-col gap-1.5">
            <label htmlFor="haric-neden" className="text-sm font-semibold">{t("case.excludeReason")}</label>
            <input id="haric-neden" value={neden} maxLength={500} onChange={(e) => setNeden(e.target.value)} className="min-h-12 rounded-2xl border border-line bg-white px-4" />
          </div>
          <Dugme tur="tehlike" disabled={!secim.size} yukleniyor={m.isPending} onClick={() => m.mutate()} className="rounded-full">{secim.size ? t("case.excludeBtn", { n: secim.size }) : t("case.excludePick")}</Dugme>
        </div>
      )}
      <HataMetni hata={m.error} />
    </Bolum>
  );
}

/* ------------------------------------------------------------------ sınıflandırma */
const TON: Record<string, string> = { ALL: "#e11d48", AML: "#ea580c", CLL: "#0891b2", CML: "#7c3aed" };

/** Halka gösterge: oranı yay olarak çizer, görününce dolar. */
function Halka({ oran, renk, boy = 132, kalin = 12, children }: { oran: number; renk: string; boy?: number; kalin?: number; children?: ReactNode }) {
  const r = (boy - kalin) / 2, c = 2 * Math.PI * r;
  const [dolu, setDolu] = useState(false);
  useEffect(() => { const z = setTimeout(() => setDolu(true), 120); return () => clearTimeout(z); }, []);
  return (
    <div className="sk-halka" style={{ width: boy, height: boy }}>
      <svg viewBox={`0 0 ${boy} ${boy}`} aria-hidden="true">
        <circle cx={boy / 2} cy={boy / 2} r={r} className="iz" strokeWidth={kalin} />
        <circle cx={boy / 2} cy={boy / 2} r={r} stroke={renk} strokeWidth={kalin} strokeLinecap="round" fill="none"
          style={{ strokeDasharray: `${dolu ? Math.max(0, oran) * c : 0} ${c}`, transition: "stroke-dasharray 1.2s cubic-bezier(.2,.8,.2,1)" }} />
      </svg>
      <div className="ic">{children}</div>
    </div>
  );
}

function Siniflandirma({ v, ileri }: { v: VakaAyrinti; ileri: () => void }) {
  const { t, i18n } = useTranslation();
  const s = v.turev!.sonuc;
  const ol = v.veri.tahmin?.olasiliklar ?? {};
  const a = v.analiz!;
  const tahmin = s.dort_sinif_verildi ? s.tahmin! : null;
  const sirali = [...SIN].sort((x, y) => (ol[y] ?? 0) - (ol[x] ?? 0));
  const onemli = new Map(a.shap.map((x, i) => [x.anahtar, { ...x, sira: i + 1 }]));
  const smax = Math.max(...a.shap.map((x) => x.katki), 1e-9);
  const terim = (c: string) => t(`terms.${c}`, { defaultValue: c });
  return (
    <>
      <Bolum baslik={t("case.tabs.cls")}>
        <div className="sk-ust">
          <div className="sk-karar" style={{ ["--ton" as string]: TON[tahmin ?? sirali[0]] }}>
            <div>
              <p className="sk-et">{t("case.predicted")}</p>
              {tahmin ? <>
                <p className="sk-sinif">{tahmin}</p>
                <p className="sk-ad">{sinifAdi(tahmin, i18n.language)}</p>
              </> : <p className="sk-sinif sm">{t("case.noDecision")}</p>}
              {s.bant && <p className="sk-bant">
                <span>{t("case.bandShort", { lo: sayi(s.bant.alt, 2), hi: sayi(Math.min(s.bant.ust, 1), 2) })}</span>
                <mark>{t("case.bandAcc", { acc: sayi(s.bant.gozlenen_dogruluk), n: s.bant.arsiv_sayisi })}</mark>
                <small>{t("case.bandNote")}</small></p>}
            </div>
            <Halka oran={s.guven ?? ol[sirali[0]] ?? 0} renk="#fff" boy={150} kalin={13}>
              <b className="num">{sayi(s.guven ?? ol[sirali[0]])}</b><small>{t("case.probability")}</small>
            </Halka>
          </div>
          <div className="sk-olas">
            <h3>{t("case.probabilities")}</h3>
            <ul>
              {sirali.map((c, i) => (
                <li key={c} className={c === tahmin ? "on" : ""} style={{ ["--ton" as string]: TON[c], ["--i" as string]: i }}>
                  <div className="ust"><b>{c}</b>{c === tahmin && <span className="rozet">{t("case.suggestion")}</span>}<span className="num deger">{sayi(ol[c])}</span></div>
                  <small>{sinifAdi(c, i18n.language)}</small>
                  <span className="cubuk"><i style={{ width: `${(ol[c] ?? 0) * 100}%` }} /></span>
                </li>))}
            </ul>
          </div>
        </div>
        {s.akut_kronik && s.lenfoid_miyeloid && (
          <>
            <h3 className="sk-baslik">{t("case.hierarchy")}</h3>
            <ol className="sk-zincir">
              {[[t("case.level1"), s.akut_kronik.sinif, s.akut_kronik.olasilik], [t("case.level2"), s.lenfoid_miyeloid.sinif, s.lenfoid_miyeloid.olasilik], [t("case.level3"), s.tahmin, s.guven]].map(([ad, c, p], i) => (
                <li key={String(ad)} style={{ ["--i" as string]: i }}>
                  <Halka oran={p as number} renk={i === 2 ? TON[String(c)] ?? "var(--act)" : "var(--act)"} boy={64} kalin={7}><span className="num">{Math.round((p as number) * 100)}</span></Halka>
                  <div><small>{ad}</small><b>{terim(String(c))}</b><span className="num">{sayi(p as number)}</span></div>
                </li>))}
            </ol>
          </>
        )}
        {v.turev!.uyarilar.length > 0 && (
          <ul className="mt-8 space-y-2" aria-label={t("case.warnings")}>
            {v.turev!.uyarilar.map((u) => (
              <li key={u.kod} className={`flex gap-3 rounded-2xl px-4 py-3 text-sm ${u.duzey === "uyari" ? "bg-bad-bg text-bad" : "bg-warn-bg text-warn"}`} lang="tr">
                <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{u.metin}</li>
            ))}
          </ul>
        )}
      </Bolum>
      <Bolum baslik={t("case.features")} alt={t("case.featuresSub")}>
        <div className="sk-lej"><span><i className="yildiz">★</i>{t("case.keyFeature")}</span><span><i className="yak" />{t("case.closestRef")}</span></div>
        <div className="overflow-x-auto">
          <table className="sk-tablo">
            <thead><tr>
              <th>{t("case.feature")}</th><th className="sag">{t("case.value")}</th><th>{t("case.nearest")}</th>
              {SIN.map((c) => <th key={c} className="sag" style={{ color: TON[c] }}>{c}</th>)}</tr></thead>
            <tbody>
              {a.ozellikler.map((f) => {
                const o = onemli.get(f.anahtar);
                return (
                  <tr key={f.anahtar} className={o ? "onemli" : ""}>
                    <td lang="tr">{o && <i className="yildiz" title={t("case.keyFeature")}>★</i>}{f.ad}{o && <span className={`etki ${o.lehine ? "le" : "al"}`}>{o.lehine ? t("case.supports", { c: tahmin ?? "" }) : t("case.against", { c: tahmin ?? "" })}</span>}</td>
                    <td className="sag"><span className="deger num">{sayi(f.deger)}</span></td>
                    <td><span className="yakin" style={{ ["--ton" as string]: TON[f.en_yakin] }}>{f.en_yakin}</span></td>
                    {SIN.map((c) => <td key={c} className={`sag num ${c === f.en_yakin ? "secili" : ""}`} style={{ ["--ton" as string]: TON[c] }}>{sayi(f.referans[c])}</td>)}
                  </tr>);
              })}
            </tbody>
          </table>
        </div>
      </Bolum>
      <div className="grid gap-x-8 lg:grid-cols-2">
        <Bolum baslik={t("case.cellTypes")} alt={a.hucre_tipi.var ? t("case.cellTypesSub", { n: a.hucre_tipi.tiplenen }) : t("case.noTypeModel")}>
          {a.hucre_tipi.var && <>
            {a.hucre_tipi.blast_orani !== null && <div className="sk-blast"><span>{t("case.blast")}</span><b className="num">{sayi(a.hucre_tipi.blast_orani)}</b></div>}
            <div className="sk-yigin" aria-hidden="true">{a.hucre_tipi.dagilim.map((d, i) => <i key={d.tip} style={{ flexGrow: d.oran, background: d.tip === "BLAST" ? "#f59e0b" : `hsl(${300 - i * 34} 55% ${58 - i * 3}%)` }} />)}</div>
            <ul className="sk-tipler">
              {a.hucre_tipi.dagilim.map((d, i) => (
                <li key={d.tip} className={d.tip === "BLAST" ? "blast" : ""}><i style={{ background: d.tip === "BLAST" ? "#f59e0b" : `hsl(${300 - i * 34} 55% ${58 - i * 3}%)` }} /><span lang="tr">{d.ad}</span><b className="num">{sayi(d.oran)}</b></li>
              ))}
            </ul>
            {a.hucre_tipi.blast_orani === null && <p className="mt-4 text-sm">{t("case.blastNone", { min: a.hucre_tipi.min_tipli })}</p>}
          </>}
        </Bolum>
        <Bolum baslik={t("case.shap")}>
          {a.shap.length ? <div className="olcu-fig rv on">
            {a.shap.map((x, i) => (
              <div key={x.anahtar} className="olcu-k" style={{ ["--i" as string]: i }}>
                <div className="olcu-ust"><span className="olcu-no">{i + 1}</span><b lang="tr">{x.ad} <small className="text-muted">({x.yon})</small></b>
                  <em className={x.lehine ? "le" : "al"}>{x.lehine ? t("case.supports", { c: tahmin }) : t("case.against", { c: tahmin })}</em></div>
                <div className="olcu-alt"><span className="olcu-bar"><i style={{ width: `${(x.katki / smax) * 100}%` }} /></span><strong className="num">{sayi(x.katki)}</strong></div>
              </div>))}
          </div> : <p className="text-sm text-muted">—</p>}
        </Bolum>
      </div>
      <div className="flex justify-end border-t border-line pt-6"><Dugme onClick={ileri} ><FileText className="size-5" />{t("case.makeReport")}</Dugme></div>
    </>
  );
}

function RaporBelgesi({ v }: { v: VakaAyrinti }) {
  const { t, i18n } = useTranslation();
  const ref = useRef<HTMLIFrameElement>(null);
  const [yuk, setYuk] = useState(1100);
  const [hazir, setHazir] = useState(false);
  const kap = useRef<HTMLDivElement>(null);
  const [olcek, setOlcek] = useState(1);
  useEffect(() => {
    const el = kap.current; if (!el) return;
    const ro = new ResizeObserver(() => setOlcek(Math.min(1, (el.clientWidth - 2 * (el.clientWidth < 700 ? 10 : 28)) / 794)));
    ro.observe(el); return () => ro.disconnect();
  }, []);
  const url = `/api/cases/${encodeURIComponent(v.kod)}/print?lang=${i18n.language}&token=${encodeURIComponent(belirtec.al() ?? "")}`;
  const anahtar = `${v.durum}|${v.rapor?.yorum ?? ""}|${i18n.language}`;
  const olc = () => {
    const d = ref.current?.contentDocument;
    if (d) { setYuk(d.documentElement.scrollHeight + 4); setHazir(true); }
  };
  useEffect(() => { setHazir(false); }, [anahtar]);
  useEffect(() => {
    const f = () => olc();
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  const durumAd = v.durum === "onaylandi" ? t("case.docFinal") : v.durum === "reddedildi" ? t("case.docRejected") : t("case.docDraft");
  return (
    <section className="belge">
      <header className="belge-ust">
        <div className="row" style={{ gap: 12 }}>
          <span className="belge-ik"><FileText className="size-5" /></span>
          <div><h2>{t("case.docTitle")}</h2><p className="s">{t("case.docSub")}</p></div>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <span className={`tag ${v.durum === "onaylandi" ? "ok" : "wait"}`}>{durumAd}</span>
          <button type="button" className="btn" onClick={() => ref.current?.contentWindow?.print()}><Printer className="size-4" />{t("case.docPrint")}</button>
          <a className="btn" href={url} target="_blank" rel="noreferrer"><FileDown className="size-4" />{t("case.docOpen")}</a>
        </div>
      </header>
      <div className="belge-kagit" ref={kap}>
        {!hazir && <div className="belge-yuk"><Yukleniyor /></div>}
        <div style={{ width: 794 * olcek, height: yuk * olcek, margin: "0 auto" }}>
          <iframe key={anahtar} ref={ref} title={t("case.docTitle")} src={`${url}&gomulu=true`} onLoad={olc}
            style={{ width: 794, height: yuk, opacity: hazir ? 1 : 0, transform: `scale(${olcek})`, transformOrigin: "0 0" }} />
        </div>
      </div>
    </section>
  );
}

function RaporBolumu({ v }: { v: VakaAyrinti }) {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const r = v.rapor;
  const yenile = useMutation({ mutationFn: () => api<Rapor>(`/api/cases/${encodeURIComponent(v.kod)}/report`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["vaka", v.kod] }) });
  return (
    <div className="rapor-dz">
      <RaporBelgesi v={v} />
      <aside className="rapor-yan">
        <Bolum baslik={t("case.reportTitle")} alt={r ? `${t(`case.reportBy.${r.kaynak}`)} · ${t("case.reportTr")}` : undefined}>
          <HataMetni hata={yenile.error} />
          {r ? (
            <>
              <h3 className="mb-2 font-bold text-wine-800">{t("case.checks")}</h3>
              <ul className="space-y-2 text-[15px]">
                {[[t("case.checkNumbers"), !(r.kontroller.sayi_disi?.length)], [t("case.checkCells"), !(r.kontroller.uydurma_hucre?.length)], [t("case.checkAlphabet"), !r.kontroller.yabanci_alfabe]].map(([a, ok]) => (
                  <li key={String(a)} className="flex items-center gap-2">{ok ? <Check className="size-5 text-ok" /> : <CircleAlert className="size-5 text-bad" />}{a}</li>
                ))}
              </ul>
              {r.reddedilen && <p className="mt-3 text-sm text-warn">{t("case.rejectedOut")}</p>}
              {r.hekim_duzeltti && <p className="mt-3 text-sm font-semibold text-wine-700">{t("case.editedByPhysician")}</p>}
              {r.kontroller.duzeltmeler.length > 0 && (
                <details className="mt-4">
                  <summary className="flex cursor-pointer items-center gap-2 font-bold text-wine-800"><Wrench className="size-4" />{t("case.corrections")} ({r.kontroller.duzeltmeler.length})</summary>
                  <ul className="mt-2 space-y-1.5 text-sm text-muted" lang="tr">{r.kontroller.duzeltmeler.map((d) => <li key={d}>{d}</li>)}</ul>
                </details>
              )}
            </>
          ) : <p className="text-muted">—</p>}
          {yuklerMi(kullanici) && v.durum === "onay_bekliyor" && (
            <Dugme tur="ikincil" className="mt-5 w-full" onClick={() => yenile.mutate()} yukleniyor={yenile.isPending}><RefreshCw className="size-4" />{r ? t("case.remake") : t("case.makeReport")}</Dugme>)}
        </Bolum>
        <Inceleme v={v} />
      </aside>
    </div>
  );
}

function Inceleme({ v }: { v: VakaAyrinti }) {
  const { t, i18n } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const sistem = v.turev?.sonuc.dort_sinif_verildi ? v.turev.sonuc.tahmin! : null;
  const [metin, setMetin] = useState(v.rapor?.yorum ?? "");
  const [duzenle, setDuzenle] = useState(false);
  const [altTip, setAltTip] = useState<string>(sistem ?? "YOK");
  const [yorum, setYorum] = useState("");
  const [puan, setPuan] = useState<number | null>(null);
  const [halu, setHalu] = useState<boolean | null>(null);
  const [blast, setBlast] = useState("");
  const blastSayi = blast.trim() === "" ? null : Number(blast.replace(",", "."));
  const blastHatali = blastSayi !== null && (Number.isNaN(blastSayi) || blastSayi < 0 || blastSayi > 100);
  const m = useMutation({
    mutationFn: (karar: "onay" | "reddet") => api<VakaAyrinti>(`/api/cases/${encodeURIComponent(v.kod)}/review`, { method: "POST",
      json: { karar, alt_tip: altTip, yorum, rapor_metni: duzenle ? metin : null, puan, halusinasyon: halu, manuel_blast: blastHatali ? null : blastSayi } }),
    onSuccess: (d) => { qc.setQueryData(["vaka", v.kod], d); qc.invalidateQueries({ queryKey: ["ozet"] }); },
  });
  if (v.durum === "onaylandi" || v.durum === "reddedildi") {
    const ad = v.onaylayan ? `${v.onaylayan.ad}${v.onaylayan.unvan ? `, ${v.onaylayan.unvan}` : ""}` : "";
    return (
      <Bolum baslik={t("case.review")}>
        <p className={`flex items-center gap-2 text-lg font-bold ${v.durum === "onaylandi" ? "text-ok" : "text-bad"}`}>
          {v.durum === "onaylandi" ? <Check className="size-6" /> : <CircleAlert className="size-6" />}
          {t(v.durum === "onaylandi" ? "case.signedBy" : "case.rejectedBy", { name: ad, date: tarih(v.onay_zamani) })}</p>
        {v.hekim_alt_tip && <p className="mt-2">{t("case.subtypeChoice")}: <b>{v.hekim_alt_tip}</b> · {sinifAdi(v.hekim_alt_tip, i18n.language)}</p>}
        {v.hekim_yorum && <p className="mt-2 max-w-2xl text-muted">{v.hekim_yorum}</p>}
        {(v.hekim_puan !== null || v.hekim_halusinasyon !== null || v.manuel_blast !== null) && (
          <dl className="mt-5 flex flex-wrap gap-x-10 gap-y-3 text-[15px]">
            {v.hekim_puan !== null && <div><dt className="text-sm text-muted">{t("case.score")}</dt><dd className="num text-xl font-extrabold text-wine-800">{v.hekim_puan} / 5</dd></div>}
            {v.hekim_halusinasyon !== null && <div><dt className="text-sm text-muted">{t("case.hallucination")}</dt><dd className={`text-xl font-extrabold ${v.hekim_halusinasyon ? "text-bad" : "text-ok"}`}>{t(v.hekim_halusinasyon ? "common.yes" : "common.no")}</dd></div>}
            {v.manuel_blast !== null && <div><dt className="text-sm text-muted">{t("case.manualBlast")}</dt><dd className="num text-xl font-extrabold text-wine-800">{yuzde(v.manuel_blast)}</dd></div>}
          </dl>)}
        {v.durum === "onaylandi" && <div className="mt-6 flex flex-wrap gap-3">
          <a href={`/api/cases/${encodeURIComponent(v.kod)}/print?lang=${i18n.language}&token=${encodeURIComponent(belirtec.al() ?? "")}`} target="_blank" rel="noreferrer"
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-wine-700 px-7 font-bold text-white hover:bg-wine-800"><Printer className="size-5" />{t("case.print")}</a>
          <a href={`/api/cases/${encodeURIComponent(v.kod)}/fhir?token=${encodeURIComponent(belirtec.al() ?? "")}`} download={`${v.kod}-fhir.json`}
            className="inline-flex min-h-12 items-center gap-2 rounded-full border border-wine-200 px-7 font-bold text-wine-700 hover:bg-wine-50"><FileDown className="size-5" />{t("case.fhir")}</a>
        </div>}
      </Bolum>
    );
  }
  if (v.durum !== "onay_bekliyor") return null;
  if (!hekimMi(kullanici)) return <Bolum baslik={t("case.review")}><p className="text-muted">{t("case.physicianOnly")}</p></Bolum>;
  const gonder = (e: FormEvent) => e.preventDefault();
  return (
    <Bolum baslik={t("case.review")} alt={t("case.reviewSub")}>
      <form onSubmit={gonder} className="flex max-w-3xl flex-col gap-5">
        <label className="flex min-h-11 cursor-pointer items-center gap-3 font-semibold"><input type="checkbox" checked={duzenle} onChange={(e) => setDuzenle(e.target.checked)} className="size-5 accent-wine-700" />{t("case.editReport")}</label>
        {duzenle && <textarea value={metin} onChange={(e) => setMetin(e.target.value)} rows={9} lang="tr" dir="ltr" className="rounded-2xl border border-line bg-white p-4 text-base leading-7" aria-label={t("case.editReport")} />}
        <fieldset>
          <legend className="mb-2 text-sm font-semibold">{t("case.subtypeChoice")}</legend>
          <div className="flex flex-wrap gap-2">
            {[...(sistem ? [sistem] : []), ...SIN.filter((c) => c !== sistem), "YOK"].map((c) => (
              <label key={c} className={`flex min-h-12 cursor-pointer items-center rounded-2xl border px-4 font-bold ${altTip === c ? "border-wine-700 bg-wine-700 text-white" : "border-line bg-white text-wine-800"}`}>
                <input type="radio" name="alt" value={c} checked={altTip === c} onChange={() => setAltTip(c)} className="sr-only" />
                {c === "YOK" ? t("case.noneSubtype") : c === sistem ? t("case.keepSystem", { c }) : c}</label>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-1 text-sm font-semibold">{t("case.score")}</legend>
          <p className="mb-2 text-sm text-muted">{t("case.scoreHelp")}</p>
          <div className="flex gap-2">
            {[1, 2, 3, 4, 5].map((n) => (
              <label key={n} className={`grid size-12 cursor-pointer place-items-center rounded-2xl border text-lg font-extrabold ${puan === n ? "border-wine-700 bg-wine-700 text-white" : "border-line bg-white text-wine-800"}`}>
                <input type="radio" name="puan" checked={puan === n} onChange={() => setPuan(n)} className="sr-only" />{n}</label>))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-2 text-sm font-semibold">{t("case.hallucinationQ")}</legend>
          <div className="flex gap-2">
            {[[false, "common.no"], [true, "common.yes"]].map(([x, k]) => (
              <label key={String(x)} className={`flex min-h-12 cursor-pointer items-center rounded-2xl border px-5 font-bold ${halu === x ? "border-wine-700 bg-wine-700 text-white" : "border-line bg-white text-wine-800"}`}>
                <input type="radio" name="halu" checked={halu === x} onChange={() => setHalu(x as boolean)} className="sr-only" />{t(k as string)}</label>))}
          </div>
        </fieldset>
        <div className="flex max-w-xs flex-col gap-1.5">
          <label htmlFor="mblast" className="text-sm font-semibold">{t("case.manualBlast")} (%)</label>
          <input id="mblast" inputMode="decimal" value={blast} onChange={(e) => setBlast(e.target.value)} aria-invalid={blastHatali}
            className={`min-h-12 rounded-2xl border bg-white px-4 text-base ${blastHatali ? "border-bad" : "border-line"}`} />
          <p className={`text-sm ${blastHatali ? "text-bad" : "text-muted"}`}>{t(blastHatali ? "case.manualBlastErr" : "case.manualBlastHelp")}</p>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="yorum" className="text-sm font-semibold">{t("case.comment")}</label>
          <textarea id="yorum" rows={3} maxLength={4000} value={yorum} onChange={(e) => setYorum(e.target.value)} className="rounded-2xl border border-line bg-white px-4 py-3 text-base" />
        </div>
        <HataMetni hata={m.error} />
        <div className="flex flex-wrap gap-3">
          <Dugme type="button" onClick={() => m.mutate("onay")} yukleniyor={m.isPending && m.variables === "onay"} className="rounded-full"><Check className="size-5" />{t("case.approve")}</Dugme>
          <Dugme type="button" tur="tehlike" onClick={() => m.mutate("reddet")} yukleniyor={m.isPending && m.variables === "reddet"} className="rounded-full">{t("case.reject")}</Dugme>
        </div>
      </form>
    </Bolum>
  );
}

/* ------------------------------------------------------------------ görüntü kanıtı */
function Kanit({ v }: { v: VakaAyrinti }) {
  const { t } = useTranslation();
  const k = v.analiz!.kanit;
  const kh = v.kanit_hucreler ?? {};
  const hucre = useMemo(() => Object.fromEntries(v.veri.hucreler.map((h) => [String(h.id), h])), [v.veri.hucreler]);
  // Grad-CAM kaldırıldı: DinoBloom (ViT) ile haritası çoğunlukla zemine/komşu hücrelere düşüyordu; kanıt IG + hücre katkısı.
  const [katman, setKatman] = useState<"img" | "mask" | "ig">("ig");
  if (k.yok) return <Bolum baslik={t("case.tabs.evidence")}><p className="text-muted">{t("case.noEvidence")}</p></Bolum>;
  const liste = [...k.ust_id.map((id) => ({ id, rol: "for" as const })), ...(k.karsi_id ? [{ id: k.karsi_id, rol: "against" as const }] : [])];
  return (
    <Bolum baslik={t("case.tabs.evidence")} alt={t("case.evidenceSub")} sag={
      <div role="group" aria-label={t("case.overlay")} className="inline-flex rounded-2xl border border-line bg-white p-1">
        {(["img", "mask", "ig"] as const).map((x) => <button key={x} onClick={() => setKatman(x)} aria-pressed={katman === x}
          className={`min-h-10 cursor-pointer rounded-xl px-3 text-sm font-semibold ${katman === x ? "bg-wine-700 text-white" : "text-muted"}`}>{t(x === "img" ? "case.ovNone" : x === "mask" ? "case.ovMask" : "case.ovIg")}</button>)}
      </div>}>
      <div className="mb-6 flex flex-wrap items-center gap-4">
        {k.pay && <p className="text-[15px]">{t("case.share3", { p: k.pay })}</p>}
        <Link to={{ search: `?tab=seg&h=${liste.map(({ id }) => kh[id]?.no).filter(Boolean).join(",")}` }}
          className="inline-flex min-h-11 items-center gap-2 rounded-full border border-wine-200 px-5 text-sm font-bold text-wine-700 hover:bg-wine-50"><MapPin className="size-4" />{t("case.showOnImage")}</Link>
      </div>
      <ul className="stagger grid gap-x-8 gap-y-10 sm:grid-cols-2 xl:grid-cols-3">
        {liste.map(({ id, rol }, idx) => {
          const e = kh[id]; const h = hucre[id];
          if (!e || !h) return null;
          const ig = e.ig?.[k.c]; const al = e.alan;
          // kırpmanın %5'inden küçük bölgede (ör. ince sitoplazma halkası) piksel başına yoğunluk kararsızdır: gösterilmez
          const yog = ig && al && Math.max(...al) >= 0.05 ? ig.map((x, i) => (al[i] >= 0.05 ? x / al[i] : null)) : null;
          const enY = yog ? yog.indexOf(Math.max(...yog.map((x) => x ?? -1))) : -1;
          return (
            <li key={id} style={{ ["--i" as string]: idx }}>
              <div className="lift relative overflow-hidden rounded-3xl bg-wine-50">
                <HucreKirp v={v} h={h} alt={`H${e.no}`} />
                {katman === "mask" && h.maske && <RenkliMaskeImg url={dosyaUrl(v.kod, h.maske)} />}
                {katman === "ig" && e.ig_harita && <IgKatmani v={v} id={id} url={dosyaUrl(v.kod, e.ig_harita)} />}
                {katman === "ig" && !e.ig_harita && <span className="absolute inset-x-2 bottom-2 rounded-lg bg-ink/70 px-2 py-1 text-xs text-white">{t("case.noMap")}</span>}
              </div>
              {(() => { const kt = v.veri.kutular.find((x) => String(x.id) === id); return kt && bozukKutu(kt)
                ? <p className="mt-2 inline-flex rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">{t("case.flags.kutu_bozuk")}</p> : null; })()}
              <div className="mt-3 flex items-baseline justify-between gap-2"><b className="text-2xl font-extrabold text-wine-800">H{e.no}</b>
                <span className="text-sm text-muted" lang="tr">{t("case.location", { img: e.goruntu, loc: e.konum ?? "" })}</span></div>
              <p className={`text-sm font-semibold ${rol === "for" ? "text-wine-700" : "text-teal-700"}`}>
                {rol === "for" ? t("case.for", { c: k.c }) : t("case.against2", { c: k.c, o: k.karsi?.[1] ?? "" })}</p>
              <p className="num mt-1 text-sm text-muted">{t("case.contribution")}: {sayi(e.katki[k.c], 4)}</p>
              {yog && (
                <dl className="mt-3 space-y-1.5 text-sm">
                  {[t("case.nucleus"), t("case.cytoplasm"), t("case.background")].map((ad, i) => (
                    <div key={ad} className="grid grid-cols-[6rem_1fr_3rem] items-center gap-2">
                      <dt className={i === enY ? "font-bold text-wine-700" : "text-muted"}>{ad}</dt>
                      <dd>{yog[i] != null ? <Cubuk deger={Math.min(1, yog[i]! / 3)} vurgu={i === enY} /> : <span className="text-xs text-muted">{t("case.regionSmall")}</span>}</dd>
                      <dd className="num text-end font-semibold">{yog[i] != null ? sayi(yog[i]!, 2) : "—"}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </li>
          );
        })}
      </ul>
    </Bolum>
  );
}

/* ------------------------------------------------------------------ soru-cevap */
const H_DESEN = /\bH(\d{1,4})\b/g;
function hNolari(metin: string, gecerli: Set<number>) {
  return [...new Set([...metin.matchAll(H_DESEN)].map((m) => Number(m[1])).filter((n) => gecerli.has(n)))];
}
/** Cevaptaki H12 gibi hücre numaraları, bölütleme sekmesinde o hücreyi işaretleyen bağlantıya dönüşür. */
function HucreBaglantili({ metin, gecerli }: { metin: string; gecerli: Set<number> }) {
  const parca: ReactNode[] = [];
  let son = 0;
  for (const m of metin.matchAll(H_DESEN)) {
    const n = Number(m[1]);
    if (!gecerli.has(n)) continue;
    parca.push(metin.slice(son, m.index));
    parca.push(<Link key={m.index} to={{ search: `?tab=seg&h=${n}` }} className="font-bold text-wine-700 underline decoration-wine-300 underline-offset-2 hover:decoration-wine-700">{m[0]}</Link>);
    son = (m.index ?? 0) + m[0].length;
  }
  parca.push(metin.slice(son));
  return <>{parca}</>;
}
/** Cevapta geçen hücreler: küçük görüntü + katkı; tıklayınca bölütlemede işaretli açılır. */
function CevaptakiHucreler({ v, nolar }: { v: VakaAyrinti; nolar: number[] }) {
  const { t } = useTranslation();
  const noId = useMemo(() => noHaritasi(v), [v]);
  const c = v.analiz?.kanit.c ?? "";
  const hucre = useMemo(() => Object.fromEntries(v.veri.hucreler.map((h) => [String(h.id), h])), [v.veri.hucreler]);
  return (
    <ul className="stagger mt-3 flex flex-wrap gap-3">
      {nolar.slice(0, 6).map((n, i) => {
        const id = noId[n]; const h = hucre[id]; const e = v.kanit_hucreler?.[id];
        if (!h || !e) return null;
        const x = e.katki?.[c];
        return (
          <li key={n} style={{ ["--i" as string]: i }} className="w-32">
            <Link to={{ search: `?tab=seg&h=${n}` }} className="lift block overflow-hidden rounded-2xl border border-line bg-wine-50">
              <div className="relative">
                <HucreKirp v={v} h={h} alt={`H${n}`} />
              </div>
              <div className="flex flex-col px-2.5 py-1.5">
                <b className="text-sm text-wine-800">H{n}</b>
                {x !== undefined && <span className={`text-[11px] leading-4 font-semibold ${x >= 0 ? "text-wine-700" : "text-teal-700"}`}>{t(x >= 0 ? "case.for" : "case.againstShort", { c })}</span>}
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

type Asama = "bekliyor" | "kartlar" | "yaziyor" | "kontrol";

/** POST + Server-Sent Events: kartlar → taslak belirteçler → kontrol → doğrulanmış cevap. */
function useSoruAkisi(kod: string, bitti: (c: SoruCevap) => void) {
  const [d, setD] = useState<{ calisiyor: boolean; soru: string; asama: Asama; kartlar: { kod: string; baslik: string }[]; taslak: string; hata: unknown; sure: number; ajan: AjanAdim[] | null }>(
    { calisiyor: false, soru: "", asama: "bekliyor", kartlar: [], taslak: "", hata: null, sure: 0, ajan: null });
  const sor = (soru: string, hizli = true) => akis(`/api/cases/${encodeURIComponent(kod)}/qa/stream`, JSON.stringify({ soru, hizli }), soru, false);
  const rehber = (baslik: string) => akis(`/api/cases/${encodeURIComponent(kod)}/rehber/stream`, "{}", baslik, true);
  const akis = async (url: string, govde: string, soru: string, ajan: boolean) => {
    const t0 = Date.now();
    setD({ calisiyor: true, soru, asama: "bekliyor", kartlar: [], taslak: "", hata: null, sure: 0, ajan: ajan ? [] : null });
    const saat = window.setInterval(() => setD((x) => ({ ...x, sure: Math.round((Date.now() - t0) / 1000) })), 1000);
    try {
      const r = await fetch(url, {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${belirtec.al() ?? ""}` }, body: govde });
      if (!r.ok || !r.body) {
        const j = await r.json().catch(() => ({} as { detail?: string }));
        throw new ApiHata(r.status === 401 ? "auth.required" : (typeof j.detail === "string" ? j.detail : "common.error"), r.status);
      }
      const okuyucu = r.body.getReader(); const coz = new TextDecoder(); let tampon = "";
      for (;;) {
        const { value, done } = await okuyucu.read();
        if (done) break;
        tampon += coz.decode(value, { stream: true });
        let ayrac;
        while ((ayrac = tampon.indexOf("\n\n")) >= 0) {
          const blok = tampon.slice(0, ayrac); tampon = tampon.slice(ayrac + 2);
          const tur = /^event: (.+)$/m.exec(blok)?.[1]; const veri = /^data: (.*)$/m.exec(blok)?.[1];
          if (!tur || veri === undefined) continue;
          const j = JSON.parse(veri);
          if (tur === "kartlar") setD((x) => ({ ...x, asama: "yaziyor", kartlar: j }));
          else if (tur === "adim") setD((x) => ({ ...x, asama: "yaziyor", ajan: [...(x.ajan ?? []), j] }));
          else if (tur === "parca") setD((x) => ({ ...x, asama: "yaziyor", taslak: x.taslak + j }));
          else if (tur === "kontrol") setD((x) => ({ ...x, asama: "kontrol" }));
          else if (tur === "son") { bitti(j); setD((x) => ({ ...x, calisiyor: false })); }
          else if (tur === "hata") throw new ApiHata(j.kod ?? "common.error", 500);
        }
      }
      setD((x) => ({ ...x, calisiyor: false }));
    } catch (e) {
      setD((x) => ({ ...x, calisiyor: false, hata: e instanceof ApiHata ? e : new ApiHata("common.network", 0) }));
    } finally { window.clearInterval(saat); }
  };
  return { ...d, sor, rehber };
}
type AjanAdim = { tur: number; arac: string; arg?: Record<string, unknown>; ozet?: string };

/** Cevap şablona düştüyse nedeni: dil modeli cevabı korumaya takıldı mı, süre mi doldu, modele mi ulaşılamadı. */
/** Cevabın nasıl üretildiği: niyet, takip birleştirmesi, kart seçimi, kaynak ve kontroller (backend kontroller.iz). */
type Iz = { ajan_adimlari?: AjanAdim[]; yazan?: string; gorsel?: string[]; karsilastirma?: string[]; kod_hesap?: boolean; niyet?: string | null; takip?: string | null; onceki_baglam?: boolean; kart_secimi?: { kod: string; neden: string; benzerlik: number }[]; sure_sn?: number; kaynak?: string };
function CevapIzi({ q }: { q: SoruCevap }) {
  const { t, i18n } = useTranslation();
  const k = (q.kontroller ?? {}) as unknown as Record<string, unknown>;
  const iz = k.iz as Iz | undefined;
  if (!iz) return null;
  const sayi = (x: number) => x.toFixed(2).replace(".", i18n.language === "en" ? "." : ",");
  const duz = ((k.duzeltmeler as string[]) ?? []).length;
  const adim = [
    iz.niyet ? t("case.izNiyet", { n: t(`case.niyetAd.${iz.niyet}`, { defaultValue: iz.niyet }) }) : t("case.izNiyetYok"),
    ...(iz.takip ? [t("case.izTakip", { q: iz.takip })] : []),
    ...(iz.onceki_baglam && q.kaynak !== "kod" ? [t("case.izOnceki")] : []),
  ];
  return (
    <details className="cevap-iz" style={{ marginTop: 8, fontSize: 14 }}>
      <summary>{t("case.izBaslik")}{iz.sure_sn != null && iz.sure_sn >= 0.1 ? ` · ${t("case.izSure", { s: iz.sure_sn.toFixed(1).replace(".", i18n.language === "en" ? "." : ",") })}` : ""}</summary>
      <ol>
        {adim.map((a) => <li key={a}>{a}</li>)}
        {!!iz.kart_secimi?.length && <li>{t("case.izKartlar")}: {iz.kart_secimi.map((c) => (
          <span key={c.kod} className="iz-kart"><b>{c.kod}</b> <small>({c.neden === "zorunlu" ? t("case.izZorunlu") : t("case.izArama", { b: sayi(c.benzerlik) })})</small></span>))}</li>}
        {q.kaynak === "model" && iz.kod_hesap && <li>{t("case.izKodHesap")}</li>}
        {q.kaynak === "model" && String(q.cevap ?? "").includes("[Genel]") && <li>{t("case.izGenel")}</li>}
        {q.kaynak === "model" && !!iz.gorsel?.length && <li>{t("case.izGorsel", { h: iz.gorsel.join(", ") })}</li>}
        {!!iz.karsilastirma?.length && <li>{t("case.izKarsi", { v: iz.karsilastirma.join(", ") })}</li>}
        {!!iz.ajan_adimlari?.length && <li>{t("case.izAjan", { n: iz.ajan_adimlari.length })}<ol style={{ marginTop: 4 }}>{iz.ajan_adimlari.map((x, i) => (
          <li key={i}>{t("case.guideTur", { n: x.tur })}: <b>{t(`case.arac.${x.arac}`, { defaultValue: x.arac })}</b>{Array.isArray(x.arg?.hucreler) ? ` (${(x.arg?.hucreler as string[]).join(", ")})` : typeof x.arg?.sorgu === "string" ? ` (“${x.arg?.sorgu}”)` : ""}</li>))}</ol></li>}
        <li>{q.kaynak === "model" ? t(iz.yazan?.startsWith("gemini") ? "case.izGemini" : iz.yazan?.startsWith("claude") ? "case.izClaude" : "case.izModel", { m: iz.yazan?.split(":")[1] ?? "" }) : q.kaynak === "sablon" ? t("case.izSablon") : t("case.izKod")}</li>
        {q.kaynak === "model" && <li>{t("case.izKontrol")}{duz ? ` · ${t("case.izDuzeltme", { n: duz })}` : ""}</li>}
      </ol>
    </details>);
}

/** Yüklenmiş, imzalanmamış vakayı silme (arşiv/demo ve imzalı vakalar silinmez; sunucu da reddeder). */
function VakaSil({ v }: { v: VakaAyrinti }) {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const git = useNavigate();
  const [sor, setSor] = useState(false);
  const m = useMutation({
    mutationFn: () => api(`/api/cases/${encodeURIComponent(v.kod)}`, { method: "DELETE" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["vakalar"] }); qc.removeQueries({ queryKey: ["vaka", v.kod] }); git("/history"); },
  });
  if (v.kaynak !== "canli" || v.durum === "onaylandi" || v.durum === "isleniyor" || !yuklerMi(kullanici)) return null;
  if (!sor) return <button type="button" className="lnk" style={{ minHeight: 40, fontSize: 14, color: "var(--red)" }} onClick={() => setSor(true)}>
    <Trash2 className="me-1 size-4" />{t("case.delete")}</button>;
  return (
    <span role="alertdialog" aria-label={t("case.delete")} className="row" style={{ gap: 8, flexWrap: "wrap", fontSize: 14 }}>
      <span style={{ maxWidth: "46ch" }}>{t("case.deleteAsk", { kod: v.kod })}</span>
      <button type="button" className="btn" style={{ minHeight: 36, background: "var(--red)", color: "#fff", borderColor: "var(--red)" }} disabled={m.isPending} onClick={() => m.mutate()}>
        {m.isPending ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}{t("case.deleteYes")}</button>
      <button type="button" className="btn ghost" style={{ minHeight: 36 }} onClick={() => setSor(false)}>{t("case.deleteNo")}</button>
      {m.error && <HataMetni hata={m.error} />}
    </span>);
}

/** Sohbet geçmişini temizler (iki adımlı onay); takip soruları için önceki bağlam da sıfırlanır. */
function SohbetTemizle({ kod }: { kod: string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [sor, setSor] = useState(false);
  const m = useMutation({
    mutationFn: () => api(`/api/cases/${encodeURIComponent(kod)}/qa`, { method: "DELETE" }),
    onSuccess: () => { setSor(false); qc.invalidateQueries({ queryKey: ["vaka", kod] }); },
  });
  if (!sor) return <button type="button" className="ico" title={t("case.clearChat")} aria-label={t("case.clearChat")} onClick={() => setSor(true)}><Trash2 className="size-4" /></button>;
  return (
    <span className="row" style={{ gap: 6, fontSize: 13 }}>
      <span>{t("case.clearChatAsk")}</span>
      <button type="button" className="btn" style={{ minHeight: 32, padding: "4px 12px", background: "var(--red)", color: "#fff" }} disabled={m.isPending} onClick={() => m.mutate()}>
        {m.isPending ? <Loader2 className="size-4 animate-spin" /> : t("case.clearChatYes")}</button>
      <button type="button" className="btn ghost" style={{ minHeight: 32, padding: "4px 12px" }} onClick={() => setSor(false)}>{t("case.deleteNo")}</button>
    </span>);
}

export function sablonNedeni(q: SoruCevap, t: TFunction): string {
  const k = (q.kontroller ?? {}) as unknown as Record<string, unknown>;
  const red = k.reddedilen as { kontroller?: Record<string, unknown> } | null | undefined;
  if (red) {
    const kk = red.kontroller ?? {};
    const neden = [...((kk.koruma as string[]) ?? []), ...(kk.kart_yok ? ["kart_yok"] : []),
      ...(((kk.sayi_disi as unknown[]) ?? []).length ? ["sayi_disi"] : []), ...(((kk.uydurma_hucre as unknown[]) ?? []).length ? ["uydurma_hucre"] : [])];
    const ad = neden.map((n) => t(`case.guard.${n}`)).join(", ");
    return t("case.fallback.rejected", { why: ad || t("case.guard.diger") });
  }
  if (k.zaman_asimi) return t("case.fallback.timeout");
  if (k.llm_hata) return t("case.fallback.noModel");
  return "";
}

/** Sohbet balonları bileşen dışında tanımlı: her durum güncellemesinde yeniden kurulup titremesinler. */
function Ben({ metin, bas }: { metin: string; bas: string }) {
  return <div className="bal ben"><span className="av" aria-hidden="true">{bas}</span><div className="ic" lang="tr" dir="auto">{metin}</div></div>;
}
function Dr({ children, sabit }: { children: ReactNode; sabit?: boolean }) {
  return <div className={`bal${sabit ? " sabit" : ""}`}><img src={doktor} alt="" /><div className="ic">{children}</div></div>;
}

function SoruBolumu({ v }: { v: VakaAyrinti }) {
  const { t, i18n } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const [soru, setSoru] = useState("");
  // "Önce dil modeli": açıkken her soru önce dil modeline gider; kod yalnız model cevabı kontrolden geçmezse cevaplar.
  const [onceModel, setOnceModel] = useState(() => { try { return localStorage.getItem("leukai.onceModel") === "1"; } catch { return false; } });
  const onceModelDegis = (x: boolean) => { setOnceModel(x); try { localStorage.setItem("leukai.onceModel", x ? "1" : "0"); } catch { /* yalnız bu oturum */ } };
  const gecerliNo = useMemo(() => new Set(Object.values(v.kanit_hucreler ?? {}).map((e) => e.no)), [v.kanit_hucreler]);
  const a = useSoruAkisi(v.kod, (c) => { qc.setQueryData<VakaAyrinti>(["vaka", v.kod], (o) => o && { ...o, soru_cevaplar: [...o.soru_cevaplar, c] }); setSoru(""); });
  const govde = useRef<HTMLDivElement>(null);
  useEffect(() => { const g = govde.current; if (g) g.scrollTo({ top: g.scrollHeight, behavior: "smooth" }); }, [v.soru_cevaplar.length, a.calisiyor]);
  const sor = (x: string) => { if (x.trim().length >= 3 && !a.calisiyor) a.sor(x.trim(), !onceModel); };
  const gonder = (e?: FormEvent) => { e?.preventDefault(); sor(soru); };
  const bas = (kullanici?.ad ?? "?").trim().split(/\s+/).map((x) => x[0]).slice(0, 2).join("").toUpperCase();
  const ol = v.veri.tahmin?.olasiliklar ?? {};
  const s_ = v.turev?.sonuc;
  const model = s_?.dort_sinif_verildi ? s_.tahmin : v.tahmin;
  return (
    <div className="sohbet" role="region" aria-label={t("case.qaTitle")}>
      {/* sol: asistan kartı */}
      <aside className="kim">
        <header>
          <img src={doktor} alt={t("case.assistantName")} /><span className="cev" aria-hidden="true" />
          <div><h2 style={{ color: "#fff" }}>{t("case.assistantName")}</h2><small>{t("case.assistantRole")}</small></div>
        </header>
        <div className="bd">
          <dl>
            <dt>{t("case.caseLabel")}</dt><dd>{v.kod}</dd>
            {model && <><dt>{t("case.modelSuggestion")}</dt><dd>{model} <span className="num">{ol[model] != null ? sayi(ol[model]) : ""}</span></dd></>}
            <dt>{t("case.sourcesLabel")}</dt><dd>{t("case.assistantCards")}</dd>
          </dl>
          <label className="anahtar" title={t("case.modelFirstHelp")}><span>{t("case.modelFirst")}<small className="s" style={{ display: "block", fontWeight: 400, fontSize: 13 }}>{onceModel ? t("case.modelFirstOn") : t("case.modelFirstOff")}</small></span>
            <input type="checkbox" role="switch" checked={onceModel} onChange={(e) => onceModelDegis(e.target.checked)} /><i aria-hidden="true" /></label>
          <p className="s" style={{ fontSize: 13 }}>{t("case.assistantNote")}</p>
        </div>
      </aside>

      {/* sağ: konuşma */}
      <div className="pencere">
        <header>
          <img src={doktor} alt="" />
          <div style={{ flex: 1 }}><h3>{t("case.assistantName")}</h3>
            <p className="s">{a.calisiyor ? (a.asama === "yaziyor" ? t("case.typing") : t("case.thinking")) : t("case.assistantStatus", { kod: v.kod })}</p></div>
          <span className={`rozet ${onceModel ? "model" : "kod"}`}>{onceModel ? t("case.modeModel") : t("case.modeFast")}</span>
          {!a.calisiyor && <button type="button" className="btn ghost" style={{ minHeight: 36, fontSize: 14 }} title={t("case.guideHelp")} onClick={() => a.rehber(t("case.guideQ"))}>
            <ListChecks className="size-4" />{t("case.guide")}</button>}
          {v.soru_cevaplar.length > 0 && !a.calisiyor && <SohbetTemizle kod={v.kod} />}
        </header>
        <div ref={govde} className="akis" aria-live="polite">
          {v.soru_cevaplar.length === 0 && !a.calisiyor && (
            <div className="hos">
              <img src={doktor} alt="" />
              <h3>{t("case.assistantHello")}</h3>
              <p className="s" style={{ maxWidth: "52ch" }}>{t("case.qaSub")} {t("case.qaLang")}</p>
            </div>)}
          {v.soru_cevaplar.map((q) => (
            <div key={q.id} className="stk fade-in" style={{ gap: 12 }}>
              <Ben metin={q.soru} bas={bas} />
              <Dr>
                <p lang={i18n.language === "en" ? undefined : "tr"} dir="auto" style={{ whiteSpace: "pre-line" }}><HucreBaglantili metin={q.cevap} gecerli={gecerliNo} /></p>
                {hNolari(q.cevap, gecerliNo).length > 0 && <>
                  <CevaptakiHucreler v={v} nolar={hNolari(q.cevap, gecerliNo)} />
                  <Link className="lnk" style={{ fontSize: 14 }} to={{ search: `?tab=seg&h=${hNolari(q.cevap, gecerliNo).join(",")}` }}>
                    <MapPin className="me-1 size-4" />{t("case.showCellsOnImage", { list: hNolari(q.cevap, gecerliNo).map((n) => `H${n}`).join(", ") })}</Link></>}
                <div className="alt">
                  <span className={`rozet ${q.kaynak}`}>{q.kaynak === "model" && /^(gemini|claude)/.test(String(((q.kontroller ?? {}) as unknown as Record<string, unknown>).yazan ?? "")) ? t(`case.answerBy.${String(((q.kontroller ?? {}) as unknown as Record<string, unknown>).yazan).split(":")[0]}`) : t(`case.answerBy.${q.kaynak}`)}</span>
                  <span>{tarih(q.zaman)}</span>
                  {q.kaynak === "kod" && !a.calisiyor && <button type="button" className="lnk" style={{ minHeight: 0, fontSize: 13 }} onClick={() => a.sor(q.soru, false)}>
                    <MessageSquareText className="me-1 size-3.5" />{t("case.askModel")}</button>}
                </div>
                <CevapIzi q={q} />
                {q.kartlar.length > 0 && (
                  <details style={{ marginTop: 8, fontSize: 14 }}>
                    <summary>{t("case.sources")} ({q.kartlar.map((k) => k.kod).join(", ")})</summary>
                    <ul className="stk" style={{ gap: 6, marginTop: 6 }}>
                      {q.kartlar.map((k) => <li key={k.kod} lang="tr"><b>[{k.kod}] {k.baslik}</b>{!k.onayli && <span className="ms-2 text-warn">· {t("case.unverifiedCard")}</span>}<br /><span className="s">{k.kaynak}</span></li>)}
                    </ul>
                  </details>)}
              </Dr>
            </div>))}
          {a.calisiyor && (
            <div className="stk" style={{ gap: 12 }} aria-busy="true">
              <Ben metin={a.soru} bas={bas} />
              <Dr sabit>
                <div className="dusun">
                  <span className="dusun-ik" aria-hidden="true"><i /><i /><i /></span>
                  <div><b>{t(a.ajan ? "case.guideRunning" : "case.thinkingTitle")}</b><small>{a.ajan ? t("case.guideSteps", { n: a.ajan.length }) : t(`case.qaStepNow.${a.asama}`, { n: a.kartlar.length })}</small></div>
                </div>
                {a.ajan && a.ajan.length > 0 && <ol className="s" style={{ fontSize: 14, margin: "6px 0 0 18px" }}>{a.ajan.map((x, i) => (
                  <li key={i}>{t(`case.arac.${x.arac}`, { defaultValue: x.arac })}{Array.isArray(x.arg?.hucreler) ? ` (${(x.arg?.hucreler as string[]).join(", ")})` : ""}</li>))}</ol>}
                <div className="alt dusun-adim">
                  {(["kartlar", "yaziyor", "kontrol"] as const).map((x, i) => {
                    const sira = { bekliyor: -1, kartlar: 0, yaziyor: 1, kontrol: 2 }[a.asama];
                    const durum = i < sira ? "bitti" : i === sira ? "simdi" : "sonra";
                    return <span key={x} className={`adim ${durum}`}>{durum === "bitti" ? <Check className="size-3.5" /> : <i />}{t(x === "kartlar" && !a.kartlar.length ? "case.qaStepSearch" : `case.qaStep.${x}`, { n: a.kartlar.length })}</span>;
                  })}
                  <span className="num sure">{a.sure} sn</span>
                </div>
              </Dr>
            </div>)}
        </div>
        <form onSubmit={gonder} className="yaz">
          <label htmlFor="soru" className="sr-only">{t("case.question")}</label>
          <div className="kutu">
            <textarea id="soru" rows={1} value={soru} onChange={(e) => setSoru(e.target.value)} maxLength={500} dir="auto" placeholder={t("case.questionPh")}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); gonder(); } }} />
            <button type="submit" className="gonder" disabled={soru.trim().length < 3 || a.calisiyor} aria-label={t("case.ask")}>
              {a.calisiyor ? <Loader2 className="size-5 animate-spin" /> : <Send className="size-5 rtl:-scale-x-100" />}</button>
          </div>
          <HataMetni hata={a.hata} />
        </form>
      </div>
    </div>
  );
}
