import { Link, useSearchParams } from "react-router";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { api, dosyaUrl, type Durum, type VakaOzet } from "../api";
import { sayi, tarih } from "../i18n";
import { DurumEtiketi, Ik, SayfaBasi, Yukleniyor, sinifAdi } from "../ui";

const ARALIK = ["", "today", "week", "month"] as const;

/** Listede "düşük/orta olasılık" etiketi gösterilmez (hekim isteği); satırda hücre ve görüntü sayısı görünür. */
export function neden(_v: VakaOzet, _t: (k: string) => string): string | null {
  return null;
}

export function VakaSatiri({ v, ek }: { v: VakaOzet; ek?: string }) {
  const { t, i18n } = useTranslation();
  const sonuc = v.hekim_alt_tip ?? v.tahmin;
  const w = neden(v, t);
  return (
    <Link to={`/cases/${encodeURIComponent(v.kod)}`} className="case" title={sonuc ? sinifAdi(sonuc, i18n.language) : undefined}>
      {v.kapak ? <img src={dosyaUrl(v.kod, v.kapak)} alt="" loading="lazy" /> : <span className="block h-[74px] w-24 rounded-2xl bg-[var(--field)]" />}
      <span className="t">
        <span><strong>{sonuc ?? t("case.noDecision")}</strong> {v.tahmin && !v.hekim_alt_tip && v.olasilik != null ? <span className="num">{sayi(v.olasilik)}</span> : null}</span>
        <span className="s">{v.kod}, {tarih(v.olusturma)}{v.kaynak === "demo" ? " · demo" : ""}</span>
        {ek ? <span className="why">{ek}</span> : w ? <span className="why">{w}</span>
          : v.kabul_hucre !== null && <span className="s">{t("history.cells", { n: v.kabul_hucre })}, {t("history.images", { n: v.goruntu_sayisi })}</span>}
      </span>
      <span className="r"><DurumEtiketi durum={v.durum} /><Ik ad="right" /></span>
    </Link>
  );
}

export function Gecmis() {
  const { t } = useTranslation();
  const [sp, setSp] = useSearchParams();
  const aralik = sp.get("aralik") ?? "";
  const durum = sp.get("durum") ?? "";
  const ara = sp.get("q") ?? "";
  const q = useQuery({ queryKey: ["vakalar", aralik, durum, ara], queryFn: () => {
    const p = new URLSearchParams(); if (aralik) p.set("aralik", aralik); if (durum) p.set("durum", durum); if (ara) p.set("q", ara);
    return api<VakaOzet[]>(`/api/cases?${p}`);
  } });
  const ayarla = (k: string, d: string) => { const n = new URLSearchParams(sp); if (d) n.set(k, d); else n.delete(k); setSp(n, { replace: true }); };
  return (
    <div className="stk" style={{ gap: 20 }}>
      <SayfaBasi baslik={t("history.title")} />
      <div className="row">
        <div className="seg" role="group" aria-label={t("history.range")}>
          {ARALIK.map((a) => <button key={a || "all"} onClick={() => ayarla("aralik", a)} aria-pressed={aralik === a}>{t(`history.${a || "all"}`)}</button>)}
        </div>
        <label className="find"><span className="sr-only">{t("history.search")}</span><Ik ad="find" />
          <input className="in" type="search" defaultValue={ara} placeholder={t("history.search")} onKeyDown={(e) => e.key === "Enter" && ayarla("q", (e.target as HTMLInputElement).value)}
            onBlur={(e) => ayarla("q", e.target.value)} /></label>
        <label><span className="sr-only">{t("history.statusFilter")}</span>
          <select className="in" style={{ width: "auto" }} value={durum} onChange={(e) => ayarla("durum", e.target.value)}>
            <option value="">{t("history.allStatus")}</option>
            {(["onay_bekliyor", "onaylandi", "reddedildi", "isleniyor", "hata"] as Durum[]).map((d) => <option key={d} value={d}>{t(`status.${d}`)}</option>)}
          </select></label>
      </div>
      <section className="card" id="rows" style={{ paddingBlock: 14 }}>
        {q.isLoading ? <Yukleniyor /> : !q.data?.length ? <div className="empty"><p className="s">{t("history.empty")}</p></div>
          : q.data.map((v) => <VakaSatiri key={v.kod} v={v} />)}
      </section>
    </div>
  );
}

export function Bildirimler() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["ozet"], queryFn: () => api<{ bildirimler: (VakaOzet & { tur: Durum })[] }>("/api/cases/summary") });
  const etiket = { onay_bekliyor: t("notif.pending"), onaylandi: t("notif.approved"), reddedildi: t("notif.rejected") } as Record<string, string>;
  return (
    <div className="stk" style={{ gap: 16 }}>
      <SayfaBasi baslik={t("notif.title")} alt={t("notif.sub")} />
      <section className="card" style={{ paddingBlock: 14 }}>
        {q.isLoading ? <Yukleniyor /> : !q.data?.bildirimler.length ? <div className="empty"><p className="s">{t("notif.empty")}</p></div>
          : q.data.bildirimler.map((v, i) => <VakaSatiri key={`${v.kod}-${i}`} v={v} ek={etiket[v.tur]} />)}
      </section>
    </div>
  );
}
