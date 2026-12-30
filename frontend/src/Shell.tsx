import { Outlet, Link, useLocation } from "react-router";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { CircleHelp, Sun } from "lucide-react";
import { Rehber, rehberiAc } from "./Rehber";
import { useTema } from "./tema";
import { api } from "./api";
import { useAuth } from "./auth";
import { DILLER } from "./i18n";
import { Ik, LogoIsaret } from "./ui";

export function DilSecici({ kompakt: _k }: { kompakt?: boolean }) {
  const { t, i18n } = useTranslation();
  return (
    <div className="seg" role="group" aria-label={t("lang.label")}>
      {DILLER.map((d) => (
        <button key={d} type="button" onClick={() => i18n.changeLanguage(d)} aria-pressed={i18n.language === d} lang={d}>{d.toUpperCase()}</button>
      ))}
    </div>
  );
}

export function TemaSecici() {
  const { t } = useTranslation();
  const { tema, degistir } = useTema();
  const koyu = tema === "koyu";
  return (
    <button type="button" onClick={degistir} aria-pressed={koyu} aria-label={t(koyu ? "theme.light" : "theme.dark")} title={t(koyu ? "theme.light" : "theme.dark")} className="ico">
      {koyu ? <Sun className="size-5" aria-hidden="true" /> : <Ik ad="moon" />}
    </button>
  );
}

function RehberDugmesi() {
  const { t } = useTranslation();
  return (
    <button type="button" onClick={rehberiAc} aria-label={t("guide.open")} title={t("guide.open")} className="ico">
      <CircleHelp className="size-5" aria-hidden="true" />
    </button>
  );
}

/** Sağ üst araçlar: kılavuz, tema, dil. */
export function Araclar({ rehber, children }: { rehber?: boolean; children?: React.ReactNode }) {
  return <div className="tools">{rehber && <RehberDugmesi />}<TemaSecici /><DilSecici />{children}</div>;
}

export function Altbilgi() {
  const { t } = useTranslation();
  return <footer className="foot wrap"><Link to="/" className="logo"><LogoIsaret />LEUKAI</Link><p>{t("app.disclaimer")}</p></footer>;
}

function useBildirimSayisi() {
  const { kullanici } = useAuth();
  const q = useQuery({ queryKey: ["ozet"], queryFn: () => api<{ bildirimler: unknown[] }>("/api/cases/summary"), enabled: !!kullanici, refetchInterval: 30000 });
  return q.data?.bildirimler.length ?? 0;
}

export function Kabuk() {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const bild = useBildirimSayisi();
  const yer = useLocation();
  const ogeT = [
    { to: "/home", ad: t("nav.home"), ikon: "home" },
    { to: "/new", ad: t("nav.analysis"), ikon: "scan" },
    { to: "/history", ad: t("nav.history"), ikon: "hist", ayni: (p: string) => p.startsWith("/cases/") },
    { to: "/notifications", ad: t("nav.notifications"), ikon: "bell", sayi: bild },
    { to: "/profile", ad: t("nav.profile"), ikon: "user" },
    ...(kullanici?.rol === "yonetici" ? [{ to: "/admin", ad: t("nav.admin"), ikon: "shield" }] : []),
  ];
  const vakada = yer.pathname.startsWith("/cases/");
  return (
    <div className={`app ${vakada ? "oncase" : ""}`}>
      <Rehber />
      <a href="#icerik" className="skip">{t("nav.skip", "İçeriğe geç")}</a>
      <header className="top">
        <div className="pill">
          <Link to="/home" className="logo"><LogoIsaret />LEUKAI</Link>
          <nav className="nav" aria-label={t("nav.menu")}>
            {ogeT.map((o) => (
              <Link key={o.to} to={o.to} aria-current={(o.ayni?.(yer.pathname) || yer.pathname === o.to || (o.to !== "/home" && yer.pathname.startsWith(o.to))) ? "page" : undefined}>
                <Ik ad={o.ikon} />{o.ad}{!!o.sayi && <b aria-label={String(o.sayi)}>{o.sayi}</b>}
              </Link>
            ))}
          </nav>
          <Araclar rehber />
        </div>
      </header>
      <main id="icerik" tabIndex={-1} style={{ outline: 0 }}>
        <div key={yer.pathname} className="enter">{vakada ? <Outlet /> : <div className="wrap" style={{ paddingBottom: 24 }}><Outlet /></div>}</div>
      </main>
      {!vakada && <Altbilgi />}
    </div>
  );
}
