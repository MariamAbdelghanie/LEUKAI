import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";
import { useMutation } from "@tanstack/react-query";
import { BarChart3, ChevronRight, LogOut, Shield, ShieldCheck, LifeBuoy, Check } from "lucide-react";
import { api, belirtec, type Kullanici } from "../api";
import { useAuth } from "../auth";
import type { Dil } from "../i18n";
import { DilSecici } from "../Shell";
import { Alan, Dugme, HataMetni, SifreAlani } from "../ui";

export function Profil() {
  const { t, i18n } = useTranslation();
  const { kullanici, guncelle, cikis } = useAuth();
  const [kayitli, setKayitli] = useState(false);
  const kaydet = useMutation({
    mutationFn: (v: Partial<Kullanici>) => api<Kullanici>("/api/auth/me", { method: "PATCH", json: v }),
    onSuccess: (k) => { guncelle(k); setKayitli(true); setTimeout(() => setKayitli(false), 2500); },
  });
  const sifre = useMutation({
    mutationFn: (v: { eski: string; yeni: string }) => api<{ ok: boolean; token?: string }>("/api/auth/password", { method: "POST", json: v }),
    onSuccess: (r) => { if (r.token) belirtec.koy(r.token); },        // parola değişince eski oturumlar kapanır; bu cihaz yeni belirteçle devam eder
  });
  if (!kullanici) return null;
  const profilGonder = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget);
    kaydet.mutate({ ad: String(f.get("ad")), unvan: String(f.get("unvan")), dil: i18n.language as Dil });
  };
  const sifreGonder = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget);
    sifre.mutate({ eski: String(f.get("eski")), yeni: String(f.get("yeni")) }, { onSuccess: () => (e.target as HTMLFormElement).reset() });
  };
  return (
    <div className="stk" style={{ gap: 26 }}>
      <div className="row sp in1" style={{ paddingTop: 28 }}>
        <div className="row" style={{ gap: 16 }}>
          <span className="av" aria-hidden="true">{kullanici.ad.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}</span>
          <div><h1>{kullanici.ad}</h1><p className="s">{[kullanici.unvan, t(`roles.${kullanici.rol}`)].filter(Boolean).join(" · ")} · <span className="ltr">{kullanici.eposta}</span></p></div>
        </div>
        <Dugme tur="ikincil" onClick={cikis}><LogOut className="size-5 rtl:-scale-x-100" />{t("auth.logout")}</Dugme>
      </div>
      <div className="two">
        <form onSubmit={profilGonder} className="stk" aria-labelledby="p1">
          <h2 id="p1">{t("profile.personal")}</h2>
          <Alan etiket={t("auth.name")} name="ad" defaultValue={kullanici.ad} required minLength={2} />
          <Alan etiket={t("auth.title")} name="unvan" defaultValue={kullanici.unvan} />
          <div className="f"><span>{t("lang.label")}</span><div><DilSecici /></div></div>
          <HataMetni hata={kaydet.error} />
          <div><Dugme type="submit" yukleniyor={kaydet.isPending}>{kayitli ? <><Check className="size-5" />{t("profile.saved")}</> : t("profile.save")}</Dugme></div>
        </form>
        <form onSubmit={sifreGonder} className="stk" aria-labelledby="p2">
          <h2 id="p2">{t("profile.password")}</h2>
          <SifreAlani etiket={t("profile.oldPw")} name="eski" autoComplete="current-password" required />
          <SifreAlani etiket={t("profile.newPw")} name="yeni" autoComplete="new-password" required minLength={8} ipucu={t("auth.pwHint")} />
          <HataMetni hata={sifre.error} />
          {sifre.isSuccess && <p className="tag ok" style={{ justifySelf: "start" }}>{t("profile.saved")}</p>}
          <div><Dugme type="submit" tur="ikincil" yukleniyor={sifre.isPending}>{t("profile.save")}</Dugme></div>
        </form>
      </div>
      <div className="sys">
        <div><b><ShieldCheck className="size-5" />{t("profile.security")}</b><p className="s" style={{ marginTop: 6 }}>{t("profile.securityText")}</p></div>
        <div><b><LifeBuoy className="size-5" />{t("profile.help")}</b><p className="s" style={{ marginTop: 6 }}>{t("profile.helpText")}</p></div>
      </div>
      <section className="card stk" style={{ gap: 4 }}>
        <Link to="/model" className="go"><BarChart3 className="size-6" /><span>{t("nav.model")}</span><ChevronRight className="size-5 rtl:-scale-x-100" /></Link>
        {kullanici.rol === "yonetici" && <Link to="/admin" className="go"><Shield className="size-6" /><span>{t("nav.admin")}</span><ChevronRight className="size-5 rtl:-scale-x-100" /></Link>}
      </section>
      <p className="s">{t("app.version")}</p>
    </div>
  );
}
