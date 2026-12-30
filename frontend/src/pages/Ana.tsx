import { Link, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { api, type Durum, type VakaOzet } from "../api";
import { hekimMi, useAuth, yuklerMi } from "../auth";
import { sayi, tarih } from "../i18n";
import { DurumEtiketi, Ik, LamCizimi, Sahne, Yukleniyor, sinifAdi } from "../ui";
import { VakaSatiri } from "./Liste";

interface Ozet { sayilar: Record<Durum, number>; toplam: number; son: VakaOzet | null; bildirimler: unknown[] }

/** Hekim masası: bekleyen vakalar (en belirsiz önce), yeni analiz, son analiz. */
export function AnaSayfa() {
  const { t, i18n } = useTranslation();
  const { kullanici } = useAuth();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["ozet"], queryFn: () => api<Ozet>("/api/cases/summary") });
  const bek = useQuery({ queryKey: ["vakalar", "", "onay_bekliyor", ""], queryFn: () => api<VakaOzet[]>("/api/cases?durum=onay_bekliyor") });
  const onay = useQuery({ queryKey: ["vakalar", "", "onaylandi", ""], queryFn: () => api<VakaOzet[]>("/api/cases?durum=onaylandi") });
  const sira = [...(bek.data ?? [])].sort((a, b) => (a.olasilik ?? 1) - (b.olasilik ?? 1));
  const n = q.data?.sayilar.onay_bekliyor ?? sira.length;
  const son = q.data?.son;
  const sonOnay = onay.data?.[0];
  const yukler = yuklerMi(kullanici);
  return (
    <div className="stk" style={{ gap: 20, paddingTop: 22 }}>
      <section className="band tam in1">
        <Sahne />
        <div className="tx">
          <h1>{hekimMi(kullanici) && n ? t("home.waiting", { count: n }) : t("home.hello", { name: kullanici?.ad.split(" ")[0] ?? "" })}</h1>
          <p>{n ? t("home.waitingSub") : t("app.tagline")}</p>
          <div className="row">
            {sira[0] && <Link className="btn lt" to={`/cases/${encodeURIComponent(sira[0].kod)}`}>{t("home.next")}<Ik ad="right" /></Link>}
            {yukler && <Link className="btn gl" to="/new">{t("home.actions.upload")}</Link>}
          </div>
          {q.data && <dl className="count">
            <div><dd className="num">{q.data.sayilar.onaylandi}</dd><dt>{t("home.approved")}</dt></div>
            <div><dd className="num">{q.data.sayilar.isleniyor}</dd><dt>{t("home.processing")}</dt></div>
          </dl>}
        </div>
      </section>

      <div className="cols">
        <section className="in2">
          <h2 className="row sp">{t("home.first")}<Link className="lnk" style={{ fontSize: 15 }} to="/history?durum=onay_bekliyor">{t("home.allCases")}</Link></h2>
          <div style={{ marginTop: 14 }}>
            {bek.isLoading ? <Yukleniyor /> : !sira.length ? <p className="s" style={{ padding: "24px 0" }}>{t("home.noneWaiting")}</p>
              : sira.slice(0, 5).map((v) => <VakaSatiri key={v.kod} v={v} />)}
          </div>
        </section>

        <div className="stk in3" style={{ gap: 20 }}>
          {son && (
            <Link to={`/cases/${encodeURIComponent(son.kod)}`} className="dec group block" style={{ position: "static", textDecoration: "none", color: "inherit" }}>
              <header>
                <div className="row sp"><span className="s">{t("home.last")} · {son.kod}</span><DurumEtiketi durum={son.durum} /></div>
                <div style={{ marginTop: 6 }}><strong>{son.hekim_alt_tip ?? son.tahmin ?? "—"}</strong>
                  {son.olasilik != null && !son.hekim_alt_tip && <b className="num">{sayi(son.olasilik)}</b>}</div>
                {(son.hekim_alt_tip ?? son.tahmin) && <p className="s">{sinifAdi((son.hekim_alt_tip ?? son.tahmin)!, i18n.language)}</p>}
              </header>
              <div className="bd">
                <dl className="grid grid-cols-3 gap-3 text-sm">
                  <div><dt className="s">{t("case.accepted")}</dt><dd className="num text-lg font-semibold">{son.kabul_hucre ?? "—"}</dd></div>
                  <div><dt className="s">{t("case.images")}</dt><dd className="num text-lg font-semibold">{son.goruntu_sayisi}</dd></div>
                  <div><dt className="s">{t("home.date")}</dt><dd className="num font-semibold">{tarih(son.olusturma)}</dd></div>
                </dl>
                <span className="btn w">{t("home.open")}<Ik ad="right" /></span>
              </div>
            </Link>
          )}

          <section className="card stk" style={{ gap: 14 }}>
            <h2>{t("home.newAnalysis")}</h2>
            {yukler ? (
              <button type="button" className="yukle kucuk w-full" onClick={() => nav("/new")}>
                <div className="resim"><LamCizimi /></div>
                <div className="tx"><strong style={{ fontSize: 18 }}>{t("home.drop")}</strong><span className="s">{t("home.dropSub")}</span>
                  <div className="tur">{["JPG", "PNG", "TIFF"].map((x) => <span key={x}>{x}</span>)}</div></div>
              </button>) : null}
            {sonOnay && <Link className="go" to={`/cases/${encodeURIComponent(sonOnay.kod)}`}><Ik ad="ok" /><span>{t("home.lastSigned")}<small className="s">{sonOnay.kod}, {sonOnay.hekim_alt_tip ?? sonOnay.tahmin}</small></span><Ik ad="right" /></Link>}
            <Link className="go" to="/model"><Ik ad="chart" /><span>{t("home.modelLink")}<small className="s">{t("home.modelLinkSub")}</small></span><Ik ad="right" /></Link>
          </section>
        </div>
      </div>
    </div>
  );
}
