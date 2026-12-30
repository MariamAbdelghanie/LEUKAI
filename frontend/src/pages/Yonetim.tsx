import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Check, CircleAlert, FileCheck2, MessageSquareText, Target } from "lucide-react";
import { api, type Degerlendirme as DegerlendirmeT, type Kullanici, type Rol } from "../api";
import { useAuth } from "../auth";
import { sayi, tarih, yuzde } from "../i18n";
import { Bolum, Dugme, HataMetni, IstatKart, Sayac, SayfaBasi, Yukleniyor } from "../ui";

interface Kart { kod: string; baslik: string; metin: string; kaynak: string; tur: string; durum: string; onayli: boolean }
interface Kayit { id: number; zaman: string; kullanici: string | null; eylem: string; vaka: string | null; ayrinti: Record<string, unknown>; ozet: string }
interface Saglik { veritabani: string; canli_mod: { hazir: boolean; eksik_agirlik: string[] }; dil_modeli: { model: string | null; erisilebilir: boolean }; gomme_modeli: string;
  yardimci: Record<string, boolean> }

export function Yonetim() {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const [sekme, setSekme] = useState<"users" | "cards" | "audit">("users");
  const saglik = useQuery({ queryKey: ["saglik"], queryFn: () => api<Saglik>("/api/health") });
  const kullanicilar = useQuery({ queryKey: ["users"], queryFn: () => api<Kullanici[]>("/api/users"), enabled: sekme === "users" });
  const kartlar = useQuery({ queryKey: ["cards"], queryFn: () => api<Kart[]>("/api/cards"), enabled: sekme === "cards" });
  const kayitlar = useQuery({ queryKey: ["audit"], queryFn: () => api<Kayit[]>("/api/audit?limit=300"), enabled: sekme === "audit" });
  const zincir = useMutation({ mutationFn: () => api<{ saglam: boolean; kontrol_edilen: number; bozuk_kayit?: number }>("/api/audit/verify") });
  const kGuncelle = useMutation({ mutationFn: ({ id, ...v }: { id: number; rol?: Rol; aktif?: boolean }) => api(`/api/users/${id}`, { method: "PATCH", json: v }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }) });
  const kartOnay = useMutation({ mutationFn: ({ kod, onayli }: { kod: string; onayli: boolean }) => api(`/api/cards/${kod}`, { method: "PUT", json: { onayli } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["cards"] }) });
  const s = saglik.data;
  return (
    <>
      <SayfaBasi baslik={t("admin.title")} />
      {s && (
        <Bolum baslik={t("admin.health")}>
          <dl className="grid gap-x-10 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
            {[[t("admin.db"), s.veritabani, true], [t("admin.llm"), s.dil_modeli.model ? `${s.dil_modeli.model} · ${s.dil_modeli.erisilebilir ? t("admin.ready") : t("admin.missing")}` : t("admin.off"), s.dil_modeli.erisilebilir],
              [t("admin.embed"), s.gomme_modeli, s.gomme_modeli !== "ngram-yedek"], [t("admin.live"), s.canli_mod.hazir ? t("admin.ready") : `${t("admin.missing")}: ${s.canli_mod.eksik_agirlik.join(", ") || "torch/timm"}`, s.canli_mod.hazir]].map(([a, b, ok]) => (
              <div key={String(a)}><dt className="text-sm text-muted">{a}</dt><dd className={`flex items-center gap-2 font-semibold ${ok ? "text-ok" : "text-warn"}`}>{ok ? <Check className="size-4 shrink-0" /> : <CircleAlert className="size-4 shrink-0" />}<span className="ltr break-all">{String(b)}</span></dd></div>
            ))}
          </dl>
        </Bolum>
      )}
      <div role="tablist" className="mb-2 flex gap-1 border-b border-line">
        {(["users", "cards", "audit"] as const).map((x) => (
          <button key={x} role="tab" aria-selected={sekme === x} onClick={() => setSekme(x)}
            className={`relative min-h-13 cursor-pointer px-4 font-bold ${sekme === x ? "text-wine-700" : "text-muted"}`}>{t(`admin.${x}`)}
            {sekme === x && <span className="absolute inset-x-3 bottom-0 h-[3px] rounded-lg bg-wine-700" />}</button>
        ))}
      </div>
      {sekme === "users" && (kullanicilar.isLoading ? <Yukleniyor /> : (
        <div className="overflow-x-auto">
          <HataMetni hata={kGuncelle.error} />
          <table className="w-full min-w-[640px] text-[15px]">
            <tbody>
              {kullanicilar.data?.map((k) => (
                <tr key={k.id} className="border-b border-line">
                  <td className="py-3 pe-4"><b>{k.ad}</b><br /><span className="text-sm text-muted ltr">{k.eposta}</span></td>
                  <td className="px-3"><label className="sr-only" htmlFor={`rol-${k.id}`}>{t("profile.role")}</label>
                    <select id={`rol-${k.id}`} value={k.rol} disabled={k.id === kullanici?.id} onChange={(e) => kGuncelle.mutate({ id: k.id, rol: e.target.value as Rol })}
                      className="min-h-11 rounded-xl border border-line bg-white px-3">{(["lab", "hekim", "yonetici"] as Rol[]).map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}</select></td>
                  <td className="px-3"><label className="flex min-h-11 cursor-pointer items-center gap-2"><input type="checkbox" checked={k.aktif} disabled={k.id === kullanici?.id}
                    onChange={(e) => kGuncelle.mutate({ id: k.id, aktif: e.target.checked })} className="size-5 accent-wine-700" />{k.aktif ? t("admin.active") : t("admin.inactive")}</label></td>
                  <td className="px-3 text-sm text-muted">{tarih(k.olusturma, false)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      {sekme === "cards" && (kartlar.isLoading ? <Yukleniyor /> : (<>
        <YeniKart />
        <ul className="divide-y divide-line">
          {kartlar.data?.map((k) => (
            <li key={k.kod} className="grid gap-3 py-5 sm:grid-cols-[1fr_auto]" lang="tr">
              <div><p className="font-bold text-wine-800">[{k.kod}] {k.baslik} <span className={`ms-2 text-sm font-semibold ${k.onayli ? "text-ok" : "text-warn"}`}>{k.onayli ? t("admin.approved") : t("admin.pending")}</span></p>
                <p className="mt-1 text-[15px]">{k.metin}</p><p className="mt-1 text-sm text-muted">{t("admin.source")}: {k.kaynak}</p></div>
              <Dugme tur={k.onayli ? "sade" : "ikincil"} onClick={() => kartOnay.mutate({ kod: k.kod, onayli: !k.onayli })} className="self-start">{k.onayli ? t("admin.unapprove") : t("admin.approveCard")}</Dugme>
            </li>
          ))}
        </ul>
      </>))}
      {sekme === "audit" && (
        <>
          <div className="my-4 flex flex-wrap items-center gap-4">
            <Dugme tur="ikincil" onClick={() => zincir.mutate()} yukleniyor={zincir.isPending}>{t("admin.verify")}</Dugme>
            {zincir.data && <p className={`font-semibold ${zincir.data.saglam ? "text-ok" : "text-bad"}`}>{zincir.data.saglam ? t("admin.chainOk", { n: zincir.data.kontrol_edilen }) : t("admin.chainBad", { id: zincir.data.bozuk_kayit })}</p>}
          </div>
          {kayitlar.isLoading ? <Yukleniyor /> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-sm">
              <thead><tr className="border-b border-line text-muted">{[t("admin.time"), t("admin.user"), t("admin.action"), t("admin.case"), "SHA-256"].map((h) => <th key={h} className="py-2 pe-3 text-start font-semibold">{h}</th>)}</tr></thead>
              <tbody>{kayitlar.data?.map((k) => (
                <tr key={k.id} className="border-b border-line/70"><td className="py-2.5 pe-3 whitespace-nowrap">{tarih(k.zaman)}</td><td className="pe-3">{k.kullanici ?? "—"}</td>
                  <td className="pe-3 font-semibold">{k.eylem}</td><td className="pe-3">{k.vaka ?? "—"}</td><td className="num pe-3 text-muted ltr">{k.ozet}</td></tr>))}</tbody>
            </table></div>
          )}
        </>
      )}
    </>
  );
}

interface ModelKart {
  akis: string[];
  siniflandirici: { dogrulama: string; basarim: { dort_sinif: { dogruluk: number }; akut_kronik: { dogruluk: number } }; sinif: Record<string, number>; cml_arsiv: number };
  dil_modeli: { ad: string; test: string; satirlar: { olcut: string; sablon: number; temel: number; ince: number }[]; teshis_dogrulugu: number };
  ig: { cekirdek: number; sitoplazma: number; arka_plan: number; cekirdek_arkadan_yuksek: number };
}

export function ModelSayfasi() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["model"], queryFn: () => api<ModelKart>("/api/model") });
  const m = q.data;
  return (
    <div className="stk" style={{ gap: 20 }}>
      <SayfaBasi baslik={t("model.title")} alt={t("model.sub")} />
      {!m ? <Yukleniyor /> : (
        <>
          {(() => {
            const sat = m.dil_modeli.satirlar;
            const r0 = sat[0], rk = sat.find((r) => /kart|card/.test(r.olcut)) ?? sat[1];
            return (
              <dl className="istler">
                <IstatKart i={0} ikon={Target} deger={m.siniflandirici.basarim.dort_sinif.dogruluk} ondalik={3} etiket={t("model.accuracy")} oran={m.siniflandirici.basarim.dort_sinif.dogruluk} alt={t("model.validation")} />
                <IstatKart i={1} ikon={Activity} ton="violet" deger={m.siniflandirici.basarim.akut_kronik.dogruluk} ondalik={3} etiket={t("model.acuteChronic")} oran={m.siniflandirici.basarim.akut_kronik.dogruluk} />
                {r0 && <IstatKart i={2} ikon={FileCheck2} ton="teal" deger={r0.ince} ondalik={3} etiket={t(`model.metrics.${r0.olcut}`)} oran={r0.ince} alt={`${t("model.base")}: ${sayi(r0.temel)}`} />}
                {rk && <IstatKart i={3} ikon={MessageSquareText} ton="amber" deger={rk.ince} ondalik={3} etiket={t(`model.metrics.${rk.olcut}`)} oran={rk.ince} alt={`${t("model.base")}: ${sayi(rk.temel)}`} />}
              </dl>);
          })()}
          <Bolum baslik={t("model.flow")}>
            <ol className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-5">
              {m.akis.map((a, i) => <li key={a} className="ist" style={{ ["--i" as string]: i, padding: "14px 16px", alignItems: "center" }}>
                <span className="ist-ik" style={{ width: 38, height: 38, borderRadius: 12, fontWeight: 650, fontSize: 14 }}>{String(i + 1).padStart(2, "0")}</span>
                <span style={{ fontWeight: 550, fontSize: 15 }}>{t(`model.flowSteps.${a}`)}</span></li>)}
            </ol>
          </Bolum>
          <div className="two">
            <Bolum baslik={t("model.classifier")} alt={t("model.validation")}>
              <h3>{t("model.perClass")}</h3>
              <div>{Object.entries(m.siniflandirici.sinif).map(([c, v]) => (
                <div key={c} className="hb"><span style={{ fontWeight: 600 }}>{c}{c === "CML" && <small className="s ms-2">({t("model.archives", { n: m.siniflandirici.cml_arsiv })})</small>}</span>
                  <span className="bar"><i style={{ width: `${v * 100}%` }} /></span><em><Sayac deger={v} ondalik={2} /></em></div>))}</div>
              <h3>{t("model.ig")}</h3>
              <div>{([[t("case.nucleus"), m.ig.cekirdek], [t("case.cytoplasm"), m.ig.sitoplazma], [t("case.background"), m.ig.arka_plan]] as [string, number][]).map(([a, b]) => (
                <div key={a} className="hb"><span>{a}</span><span className="bar v"><i style={{ width: `${Math.min(1, b / 3) * 100}%` }} /></span><em><Sayac deger={b} ondalik={2} /></em></div>))}</div>
            </Bolum>
            <Bolum baslik={t("model.llm")} alt={`${m.dil_modeli.ad} · ${t("model.llmTest")}`}>
              <div className="overflow-x-auto"><table className="w-full min-w-[460px] text-[15px]">
                <thead><tr><th>{t("model.metric")}</th>
                  {[t("model.template"), t("model.base"), t("model.tuned")].map((h) => <th key={h}>{h}</th>)}</tr></thead>
                <tbody>{m.dil_modeli.satirlar.map((r) => (
                  <tr key={r.olcut}><td>{t(`model.metrics.${r.olcut}`)}</td>
                    <td className="num s">{sayi(r.sablon)}</td><td className="num s">{sayi(r.temel)}</td>
                    <td><span className="inline-flex items-center justify-end gap-2" style={{ minWidth: 110 }}><span className="bar" style={{ width: 54 }}><i style={{ width: `${r.ince * 100}%` }} /></span><b className="num" style={{ color: "var(--act)" }}>{sayi(r.ince)}</b></span></td></tr>))}</tbody>
              </table></div>
            </Bolum>
          </div>
          <Degerlendirme />
          <Bolum baslik={t("model.limits")}>
            <ul className="max-w-3xl list-disc space-y-2 ps-5">{(t("model.limitList", { returnObjects: true }) as string[]).map((x) => <li key={x}>{x}</li>)}</ul>
          </Bolum>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ hekim değerlendirmesi + Bland-Altman */
function Degerlendirme() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["degerlendirme"], queryFn: () => api<DegerlendirmeT>("/api/model/evaluation") });
  const d = q.data;
  if (!d) return null;
  const kutu = (ad: string, deger: string, alt: string) => (
    <div className="ist"><div><dt>{ad}</dt><dd className="ist-d num">{deger}</dd><dd className="s" style={{ fontSize: 13 }}>{alt}</dd></div></div>);
  return (
    <Bolum baslik={t("model.evalTitle")} alt={t("model.evalSub", { n: d.incelenen })}>
      {d.incelenen === 0 ? <p className="text-muted">{t("model.evalEmpty")}</p> : <>
        <dl className="istler">
          {kutu(t("model.evalScore"), d.puan.ortalama === null ? "—" : `${sayi(d.puan.ortalama, 2)} / 5`, t("model.nCases", { n: d.puan.n }))}
          {kutu(t("model.evalHalu"), yuzde(d.halusinasyon.oran), t("model.nCases", { n: d.halusinasyon.n }))}
          {kutu(t("model.evalAgree"), yuzde(d.alt_tip_uyumu.oran), t("model.nCases", { n: d.alt_tip_uyumu.n }))}
          {kutu(t("model.evalSource"), `${d.rapor_kaynagi.model} / ${d.rapor_kaynagi.sablon}`, t("model.evalSourceSub"))}
        </dl>
        <h3 className="mt-10 mb-1 font-bold text-wine-800">{t("model.baTitle")}</h3>
        <p className="mb-4 max-w-3xl text-sm text-muted">{t("model.baSub")}</p>
        {d.bland_altman ? <>
          <BlandAltman d={d} />
          <p className="num mt-3 text-[15px]">{t("model.baStats", { n: d.bland_altman.n, b: sayi(d.bland_altman.yanlilik, 2), lo: sayi(d.bland_altman.alt, 2), hi: sayi(d.bland_altman.ust, 2) })}</p>
          {d.bland_altman.n < 10 && <p className="mt-1 text-sm text-warn">{t("model.baFew")}</p>}
        </> : <p className="text-muted">{t("model.baNeed", { n: d.noktalar.length })}</p>}
      </>}
    </Bolum>
  );
}

function BlandAltman({ d }: { d: DegerlendirmeT }) {
  const { t } = useTranslation();
  const ba = d.bland_altman!;
  const W = 640, H = 300, P = { l: 52, r: 96, t: 16, b: 40 };
  const xs = d.noktalar.map((p) => p.ort), ys = d.noktalar.map((p) => p.fark);
  const x0 = Math.min(0, ...xs), x1 = Math.max(10, ...xs) * 1.05;
  const yAlt = Math.min(ba.alt, ...ys), yUst = Math.max(ba.ust, ...ys), pay = (yUst - yAlt) * 0.15 || 5;
  const y0 = yAlt - pay, y1 = yUst + pay;
  const X = (v: number) => P.l + ((v - x0) / (x1 - x0)) * (W - P.l - P.r);
  const Y = (v: number) => P.t + (1 - (v - y0) / (y1 - y0)) * (H - P.t - P.b);
  const cizgi = (v: number, ad: string, kesik: boolean) => (
    <g key={ad}><line x1={P.l} x2={W - P.r} y1={Y(v)} y2={Y(v)} stroke={kesik ? "var(--color-muted)" : "var(--color-wine-600)"} strokeWidth={kesik ? 1.5 : 2} strokeDasharray={kesik ? "6 5" : undefined} />
      <text x={W - P.r + 6} y={Y(v) + 4} fontSize="12" fill="var(--color-muted)">{ad} {sayi(v, 1)}</text></g>);
  const adimY = Array.from({ length: 5 }, (_, i) => y0 + ((y1 - y0) * i) / 4);
  const adimX = Array.from({ length: 5 }, (_, i) => x0 + ((x1 - x0) * i) / 4);
  return (
    <figure className="max-w-3xl">
      <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" role="img" aria-label={t("model.baTitle")}>
        {adimY.map((v) => <g key={v}><line x1={P.l} x2={W - P.r} y1={Y(v)} y2={Y(v)} stroke="var(--color-line)" /><text x={P.l - 8} y={Y(v) + 4} fontSize="11" textAnchor="end" fill="var(--color-muted)">{sayi(v, 0)}</text></g>)}
        {adimX.map((v) => <text key={v} x={X(v)} y={H - P.b + 18} fontSize="11" textAnchor="middle" fill="var(--color-muted)">{sayi(v, 0)}</text>)}
        <line x1={P.l} x2={W - P.r} y1={Y(0)} y2={Y(0)} stroke="#cbb7bf" />
        {cizgi(ba.ust, "+1.96 SD", true)}{cizgi(ba.yanlilik, t("model.bias"), false)}{cizgi(ba.alt, "−1.96 SD", true)}
        {d.noktalar.map((p) => <circle key={p.kod} cx={X(p.ort)} cy={Y(p.fark)} r={5} fill="#b0103a" fillOpacity={0.75}><title>{`${p.kod}: model %${p.model} · ${t("model.physician")} %${p.hekim}`}</title></circle>)}
        <text x={(P.l + W - P.r) / 2} y={H - 4} fontSize="12" textAnchor="middle" fill="var(--color-muted)">{t("model.baX")}</text>
        <text x={14} y={(P.t + H - P.b) / 2} fontSize="12" textAnchor="middle" fill="var(--color-muted)" transform={`rotate(-90 14 ${(P.t + H - P.b) / 2})`}>{t("model.baY")}</text>
      </svg>
    </figure>
  );
}

/* ------------------------------------------------------------------ yeni bilgi kartı */
function YeniKart() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [acik, setAcik] = useState(false);
  const [f, setF] = useState({ baslik: "", metin: "", kaynak: "" });
  const m = useMutation({
    mutationFn: () => api<Kart>("/api/cards", { method: "POST", json: f }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["cards"] }); setF({ baslik: "", metin: "", kaynak: "" }); setAcik(false); },
  });
  if (!acik) return <Dugme onClick={() => setAcik(true)} className="my-4 rounded-full">{t("admin.newCard")}</Dugme>;
  const alan = (k: "baslik" | "kaynak", en: number) => (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={`kart-${k}`} className="text-sm font-semibold">{t(`admin.card_${k}`)}</label>
      <input id={`kart-${k}`} value={f[k]} maxLength={en} onChange={(e) => setF({ ...f, [k]: e.target.value })} className="min-h-12 rounded-2xl border border-line bg-white px-4" lang="tr" />
    </div>);
  return (
    <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="my-5 grid max-w-3xl gap-4 rounded-3xl border border-line bg-white/80 p-5 backdrop-blur">
      {alan("baslik", 200)}
      <div className="flex flex-col gap-1.5">
        <label htmlFor="kart-metin" className="text-sm font-semibold">{t("admin.card_metin")}</label>
        <textarea id="kart-metin" rows={5} value={f.metin} maxLength={4000} onChange={(e) => setF({ ...f, metin: e.target.value })} className="rounded-2xl border border-line bg-white p-4" lang="tr" />
        <p className="text-sm text-muted">{t("admin.cardHelp")}</p>
      </div>
      {alan("kaynak", 1000)}
      <HataMetni hata={m.error} />
      <div className="flex gap-3">
        <Dugme type="submit" yukleniyor={m.isPending} disabled={f.baslik.trim().length < 3 || f.metin.trim().length < 20 || f.kaynak.trim().length < 3} >{t("admin.saveCard")}</Dugme>
        <Dugme tur="sade" type="button" onClick={() => setAcik(false)} className="rounded-full">{t("common.cancel")}</Dugme>
      </div>
    </form>
  );
}
