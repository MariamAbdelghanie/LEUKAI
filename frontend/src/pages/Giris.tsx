import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { Araclar } from "../Shell";
import { Alan, Dugme, HataMetni, Ik, Logo, LogoIsaret, Sahne, SifreAlani, sinifAdi, useBelirme } from "../ui";
import cALL from "../assets/cizim_ALL.webp";
import cAML from "../assets/cizim_AML.webp";
import cCLL from "../assets/cizim_CLL.webp";
import cCML from "../assets/cizim_CML.webp";
import cYayma from "../assets/cizim_yayma.webp";
import robot from "../assets/doktor.webp";
import igT0 from "../assets/ig_taban0.webp";
import igH0 from "../assets/ig_isi0.webp";
import igT1 from "../assets/ig_taban1.webp";
import igH1 from "../assets/ig_isi1.webp";
import igT2 from "../assets/ig_taban2.webp";
import igH2 from "../assets/ig_isi2.webp";
import igT3 from "../assets/ig_taban3.webp";
import igH3 from "../assets/ig_isi3.webp";

interface Vitrin {
  kod: string; tahmin: string; olasiliklar: Record<string, number>; hucre: number; goruntu: number;
  shap: { anahtar: string; ad: string; katki: number; lehine: boolean }[];
  haritalar: { kirpma: string; ig: string }[];
  kesit: { url: string; w: number; h: number; hucreler: { x1: number; y1: number; x2: number; y2: number; lehine: boolean }[] } | null;
}
const SIN = ["ALL", "AML", "CLL", "CML"];
const IPUCU = { tr: { ALL: "lenfoblast", AML: "miyeloblast · Auer", CLL: "olgun lenfosit", CML: "granülosit serisi" }, en: { ALL: "lymphoblasts", AML: "myeloblasts · Auer", CLL: "mature lymphocytes", CML: "granulocyte series" } } as const;
const IG: [string, string][] = [[igT0, igH0], [igT1, igH1], [igT2, igH2], [igT3, igH3]];
const CIZIM: Record<string, string> = { ALL: cALL, AML: cAML, CLL: cCLL, CML: cCML };
/** İllüstrasyondaki beyaz hücreler (x, y, yarıçap; 1600×888 tuval). Blastlar öneriyi destekler, diğerleri karşı çıkar. */
const YAYMA_HUCRE: [number, number, number, boolean][] = [[288, 337, 123, true], [640, 551, 133, true], [960, 266, 117, true], [1280, 551, 128, true], [1472, 178, 104, false], [480, 142, 96, false], [1056, 764, 107, false]];
const TON: Record<string, string> = { ALL: "#e11d48", AML: "#ea580c", CLL: "#0891b2", CML: "#7c3aed" };

/** Dört olasılık halkası: her alt tip bir yay, ortada önerilen alt tip. Görününce yaylar sırayla dolar. */
function OlasilikHalkasi({ o, sayi, tah }: { o: Record<string, number>; sayi: (x: number) => string; tah: string }) {
  const R = 54, C = 2 * Math.PI * R, bosluk = 3;
  let bas = 0;
  return (
    <div className="halka">
      <svg viewBox="0 0 140 140" aria-hidden="true">
        <circle cx="70" cy="70" r={R} className="halka-iz" />
        {SIN.map((x, i) => {
          const uz = Math.max(0, o[x] * C - bosluk), off = bas; bas += o[x] * C;
          return <circle key={x} cx="70" cy="70" r={R} className="halka-yay" stroke={TON[x]}
            style={{ ["--uz" as string]: `${uz}`, ["--c" as string]: `${C}`, ["--i" as string]: i, strokeDashoffset: -off }} />;
        })}
      </svg>
      <div className="halka-ic"><b>{tah}</b><span>{sayi(o[tah])}</span></div>
    </div>
  );
}

/** Karşılama sayfası: 3B kan akışı, dört ilke, gerçek bir arşiv vakasından vitrin, alt tipler, araçlar, akış, SSS. */
export function Karsilama() {
  const { i18n } = useTranslation();
  const { kullanici } = useAuth();
  const L = (tr: string, en: string) => (i18n.language === "en" ? en : tr);
  const sayiB = (v: number, d = 3) => (i18n.language === "en" ? v.toFixed(d) : v.toFixed(d).replace(".", ","));
  const q = useQuery({ queryKey: ["vitrin"], queryFn: () => api<Vitrin>("/api/vitrin"), staleTime: 300000 });
  useBelirme([q.data, i18n.language]);
  if (kullanici) return <Navigate to="/home" replace />;
  const v = q.data;
  const git = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  const tipBilgi: [string, string][] = [
    ["ALL", L("Çekirdek hücreyi neredeyse doldurur, sitoplazma ince bir halkadır.", "The nucleus almost fills the cell and the cytoplasm is a thin rim.")],
    ["AML", L("Daha iri blastlar. Sitoplazmada granül, bazen Auer çubuğu görülür.", "Larger blasts. Granules, and sometimes an Auer rod, show in the cytoplasm.")],
    ["CLL", L("Küçük, olgun lenfositler. Ezilmiş “gölge” hücreler sıktır.", "Small, mature lymphocytes. Crushed smudge cells are common.")],
    ["CML", L("Miyeloid serinin farklı olgunluk evreleri bir arada, bazofiller artmıştır.", "Myeloid cells at several stages of maturity, with more basophils.")],
  ];
  const sss: [string, string][] = [
    [L("LEUKAI tanı koyar mı?", "Does LEUKAI make the diagnosis?"), L("Hayır. Bir alt tip önerir ve gerekçesini gösterir. Kesin tanı için akım sitometrisi, kemik iliği ve genetik testler gerekir, raporu hekim onaylar.", "No. It suggests a subtype and shows its reasons. The final diagnosis needs flow cytometry, bone marrow and genetic tests, and a physician approves the report.")],
    [L("Modelle aynı fikirde değilsem ne olur?", "What if I disagree with the model?"), L("Alt tipi değiştirip onaylarsınız. Rapor hem kararınızı hem modelin ilk sonucunu kaydeder. Hatalı ayrılmış hücreleri de değerlendirmeden çıkarabilirsiniz.", "You change the subtype and approve. The report records both your decision and the model’s first result. You can also exclude cells that were outlined wrongly.")],
    [L("Hangi görüntüleri yükleyebilirim?", "Which images can I upload?"), L("JPG, PNG ve TIFF. Mikroskop, telefon kamerası veya lam tarayıcıdan gelen görüntüler, 40x, 60x veya 100x büyütmeyle.", "JPG, PNG and TIFF, from a microscope, phone camera or slide scanner, at 40x, 60x or 100x.")],
    [L("Hasta bilgileri tutuluyor mu?", "Is patient information stored?"), L("Vakalar yalnızca arşiv numarası taşır. Not alanına 11 haneli bir kimlik numarası yazılırsa analiz başlamaz.", "Cases carry only an archive number. If an 11-digit ID number is typed into the note, the analysis does not start.")],
  ];
  const shapAd = (k: string, ad: string) => ({ nc: L("N:C oranı", "N:C ratio"), cek_alan: L("çekirdek alanı", "nucleus area"), blast_or: L("olası blast oranı", "likely blast ratio") }[k] ?? ad);
  const tah = v?.tahmin ?? "ALL";
  const tipIpucu = IPUCU[i18n.language === "en" ? "en" : "tr"] as Record<string, string>;
  const ikinci = v ? SIN.filter((x) => x !== tah).reduce((a, b) => (v.olasiliklar[b] > v.olasiliklar[a] ? b : a)) : "AML";
  const smax = Math.max(...(v?.shap ?? []).map((x) => x.katki), 1e-9);

  return (
    <div className="land">
      <a href="#ana" className="skip">{L("İçeriğe geç", "Skip to content")}</a>
      <header className="top">
        <div className="pill">
          <Link to="/" className="logo"><LogoIsaret />LEUKAI</Link>
          <nav className="nav" aria-label={L("Ana menü", "Main menu")}>
            {[["hucreler", L("Hücreler", "Cells")], ["tipler", L("Alt tipler", "Subtypes")], ["araclar", L("Araçlar", "Tools")], ["sss", L("Sorular", "Questions")]].map(([id, ad]) =>
              <button key={id} type="button" onClick={() => git(id)}>{ad}</button>)}
          </nav>
          <Araclar><Link className="btn p" to="/login">{L("Giriş yap", "Sign in")}</Link></Araclar>
        </div>
      </header>
      <main id="ana" tabIndex={-1} style={{ outline: 0 }} className="enter">
        <section className="lhero">
          <Sahne />
          <div className="wrap">
            <h1 className="in1">{L("Kan yaymasına ikinci bir göz", "A second eye on the blood smear")}</h1>
            <p className="in2">{L("LEUKAI her hücreyi ayırır, lösemi alt tipini önerir ve nedenini gösterir. Son sözü hekim söyler.", "LEUKAI outlines every cell, suggests the leukemia subtype and shows why. The physician has the last word.")}</p>
            <div className="row in3">
              <Link className="btn lt lg" to="/login">{L("Giriş yapın", "Sign in")}<Ik ad="right" /></Link>
              <Link className="btn gl lg" to="/register">{L("Hesap oluşturun", "Create an account")}</Link>
            </div>
          </div>
        </section>
        <div className="wrap">
          <ul className="four in4">
            {([["user", L("Karar hekimin", "The physician decides"), L("Onaylayın, alt tipi değiştirin ya da reddedin.", "Approve, change the subtype or reject.")],
              ["scan", L("Her hücre görünür", "Every cell is visible"), L("Kararı etkileyen hücreler yaymanın üzerinde.", "The cells behind the result, marked on the smear.")],
              ["chart", L("Belirsizlik açık", "Uncertainty is open"), L("Olasılık, geçmiş doğrulukla birlikte verilir.", "Probabilities come with past accuracy.")],
              ["lock", L("Hasta adı yok", "No patient names"), L("Vakalar yalnızca arşiv numarası taşır.", "Cases carry only an archive number.")]] as const).map(([i, a, b]) =>
              <li key={a}><span className="ilk-ik"><Ik ad={i} /></span><h2 style={{ fontSize: 19 }}>{a}</h2><p>{b}</p></li>)}
          </ul>

          <section className="lsec" id="hucreler">
            <div className="split rv">
              <div>
                <h2>{L("Yaymaya dokunun, kararın nedenini görün", "Touch the smear and see the reason")}</h2>
                <p className="s" style={{ fontSize: 17 }}>{L("Kırmızı hücreler öneriyi destekler, turkuaz olanlar karşı çıkar. Yakınlaştırın, ölçümlerine bakın, hatalı olanı çıkarın.", "Red cells support the suggestion, turquoise cells speak against it. Zoom in, check the measurements, exclude the wrong ones.")}</p>
                <ul>{[L("Çekirdek ve sitoplazma ayrı ayrı", "Nucleus and cytoplasm separately"), L("Her hücrenin karara katkısı", "Each cell’s contribution to the result"), L("Kontrol isteyen hücrelerin listesi", "A list of the cells that need a check")].map((x) => <li key={x}><Ik ad="ok" /><span>{x}</span></li>)}</ul>
                <div><Link className="btn p" to="/login">{L("Yaymayı açın", "Open the smear")}<Ik ad="right" /></Link></div>
              </div>
              <div className="smear">
                <svg viewBox="0 0 1600 888" preserveAspectRatio="xMidYMid slice" role="img" aria-label={L("Etkili hücreleri işaretlenmiş kan yayması (illüstrasyon)", "Blood smear with the influential cells marked (illustration)")}>
                  <image href={cYayma} width={1600} height={888} />
                  {YAYMA_HUCRE.map(([x, y, r, le], i) => {
                    const renk = le ? "#ff5c7c" : "#2fc6d3";
                    return <g key={i} style={{ ["--i" as string]: i }} className="smear-g">
                      <circle cx={x} cy={y} r={r * 1.16} fill="none" stroke={renk} strokeWidth={16} className="smear-hale" />
                      <circle cx={x} cy={y} r={r * 1.12} fill="none" stroke={renk} strokeWidth={5} pathLength={100} className="smear-el" />
                      <g className="smear-et" transform={`translate(${x + r * 0.62} ${y - r * 1.02})`}>
                        <rect x={0} y={-22} width={68} height={40} rx={20} fill={renk} /><text x={34} y={5} textAnchor="middle" fontSize={22} fontWeight={700} fill="#fff">H{i + 1}</text></g>
                    </g>;
                  })}
                </svg>
                <span className="ill-et">{L("İllüstrasyon", "Illustration")}</span>
                {v && <div className="gbar">
                  <div><b>{v.hucre.toLocaleString(i18n.language === "en" ? "en-GB" : "tr-TR")}</b><small>{L("hücre ayrıldı", "cells outlined")}</small></div>
                  <div><b>{v.goruntu}</b><small>{L("görüntü", "images")}</small></div>
                  <div><b>{tah} {sayiB(v.olasiliklar[tah])}</b><small>{L(`öneri ve olasılığı · ${v.kod}`, `suggestion, probability · ${v.kod}`)}</small></div>
                </div>}
              </div>
            </div>
          </section>

          <section className="lsec" id="tipler">
            <div className="lh rv"><span className="kas">{L("Alt tipler", "Subtypes")}</span><h2>{L("Dört alt tip, dört farklı hücre tablosu", "Four subtypes, four different pictures")}</h2>
              <p>{L("Çizimler her alt tipin tipik yayma görünümünü anlatır. Alt tipler birbirine benzeyebilir, bu yüzden LEUKAI tek bir cevap değil, dört olasılık verir.", "The illustrations show the typical smear of each subtype. Subtypes can resemble each other, so LEUKAI gives four probabilities instead of one answer.")}</p></div>
            <ul className="types">
              {tipBilgi.map(([x, d], i) => (
                <li key={x} className="rv" style={{ ["--i" as string]: i }}>
                  <div className="tip-foto"><img src={CIZIM[x]} alt={L(`${x} için tipik yayma görünümü (illüstrasyon)`, `Typical ${x} smear (illustration)`)} loading="lazy" /><i className="tarama" /><span className="tip-kaynak">{tipIpucu[x]}</span></div>
                  <div><h3>{x}</h3><strong>{sinifAdi(x, i18n.language)}</strong><p>{d}</p></div>
                </li>))}
            </ul>
          </section>

          <section className="lsec" id="araclar">
            <div className="lh rv"><span className="kas">{L("Araçlar", "Tools")}</span><h2>{L("Yüklemeden onaya, tek ekranda", "From upload to approval on one screen")}</h2></div>
            <ul className="bento">
              <li className="w7 rv"><h3>{L("Modelin nereye baktığını görün", "See where the model looked")}</h3>
                <p>{L("Dikkat haritası (Integrated Gradients), hücrenin kararda en çok kullanılan bölgesini sarıyla gösterir.", "The attention map (Integrated Gradients) marks the part of the cell that mattered most in yellow.")}</p>
                <div className="fig maps">{IG.map(([tb, hm], i) => (
                  <div key={i} className="ig-k" style={{ ["--i" as string]: i }}><img src={tb} alt="" /><img src={hm} alt={`${L("Dikkat haritası", "Attention map")} ${i + 1}`} className="ig-isi" /></div>))}</div>
                <div className="ig-lej"><span>{L("az dikkat", "low attention")}</span><i /><span>{L("çok dikkat", "high attention")}</span><em>{L("İllüstrasyon", "Illustration")}</em></div></li>
              <li className="w5 dk rv" style={{ ["--i" as string]: 1 }}><h3>{L("Dört olasılık yan yana", "Four probabilities side by side")}</h3><p>{v?.kod}</p>
                {v && <div className="fig olas-fig"><OlasilikHalkasi o={v.olasiliklar} sayi={sayiB} tah={tah} />
                  <ul className="olas-lej">{[...SIN].sort((a, b) => v.olasiliklar[b] - v.olasiliklar[a]).map((x) => (
                    <li key={x} className={x === tah ? "on" : ""}><i style={{ background: TON[x] }} /><b>{x}</b><span>{sayiB(v.olasiliklar[x])}</span></li>))}</ul></div>}</li>
              <li className="vi w5 rv bot-li"><h3>{L("Vakaya soru sorun", "Ask the case a question")}</h3><p>{L("Yanıtlar vakanın sayılarına ve kaynak kartlarına dayanır.", "Answers rest on the case’s numbers and source cards.")}</p>
                {v && <div className="fig bot">
                  <div className="bot-ust"><span className="bot-av"><img src={robot} alt="" /><i /></span>
                    <div><b>LEUKAI {L("Asistan", "Assistant")}</b><small>{L(`Çevrimiçi · ${v.kod}`, `Online · ${v.kod}`)}</small></div><span className="bot-rozet">{L("Kaynaklı", "Cited")}</span></div>
                  <div className="bot-akis">
                    <span className="bm sen">{L(`Neden ${ikinci} değil?`, `Why not ${ikinci}?`)}</span>
                    <span className="bm o"><img src={robot} alt="" />{L(`${ikinci} dışlanmış değil, yalnızca daha düşük olasılıklı (${sayiB(v.olasiliklar[ikinci])}). Öneri ${tah} ${sayiB(v.olasiliklar[tah])}.`, `${ikinci} is not ruled out, only less likely (${sayiB(v.olasiliklar[ikinci])}). The suggestion is ${tah} ${sayiB(v.olasiliklar[tah])}.`)}</span>
                    <span className="bm sen">{L("Hangi hücreler etkiledi?", "Which cells mattered?")}</span>
                    <span className="bm o yaz"><img src={robot} alt="" /><i /><i /><i /></span>
                  </div>
                  <div className="bot-giris"><span>{L("Sorunuzu yazın…", "Type your question…")}</span><b aria-hidden="true"><Ik ad="right" /></b></div>
                </div>}</li>
              <li className="w7 rv" style={{ ["--i" as string]: 1 }}><h3>{L("Önerinin dayandığı ölçümler", "The measurements behind the suggestion")}</h3>
                <p>{L(`N:C oranı, çekirdek alanı ve blast oranı gibi 11 özellik, dört alt tipin referans değerleriyle karşılaştırılır. Çubuklar, ${v?.kod ?? ""} kararındaki en güçlü üç etkiyi (SHAP) gösterir.`, `11 features such as N:C ratio, nucleus area and blast ratio are compared with the reference values of the four subtypes. The bars show the three strongest effects (SHAP) on ${v?.kod ?? ""}.`)}</p>
                <div className="fig olcu-fig">{(v?.shap ?? []).map((x, i) => (
                  <div key={x.anahtar} className="olcu-k" style={{ ["--i" as string]: i }}>
                    <div className="olcu-ust"><span className="olcu-no">{i + 1}</span><b>{shapAd(x.anahtar, x.ad)}</b>
                      <em className={x.lehine ? "le" : "al"}>{x.lehine ? L(`${tah} lehine`, `for ${tah}`) : L(`${tah} aleyhine`, `against ${tah}`)}</em></div>
                    <div className="olcu-alt"><span className="olcu-bar"><i style={{ width: `${(x.katki / smax) * 100}%` }} /></span><strong>{sayiB(x.katki)}</strong></div>
                  </div>))}</div></li>
            </ul>
          </section>

          <section className="lsec">
            <div className="lh rv"><span className="kas">{L("Akış", "Workflow")}</span><h2>{L("Üç adımda rapor", "A report in three steps")}</h2></div>
            <ol className="way">
              {[[L("Görüntüleri yükleyin", "Upload the images"), L("Aynı hastanın tüm alanlarını birlikte bırakın. Kalite kendiliğinden kontrol edilir.", "Drop all fields of one patient together. Quality is checked for you.")],
                [L("Hücreleri inceleyin", "Inspect the cells"), L("Kanıt, ölçüm ve rapor yan yana durur; asistana vakayı sorabilirsiniz.", "Evidence, measurements and report sit side by side; you can ask the assistant about the case.")],
                [L("Kararınızı onaylayın", "Approve your decision"), L("Rapor onayınızla kesinleşir, denetim kaydına tarihiyle yazılır.", "The report becomes final with your approval and enters the audit log with its date.")]].map(([a, b], i) =>
                <li key={a} className="rv" style={{ ["--i" as string]: i }}><h3>{a}</h3><p>{b}</p></li>)}
            </ol>
          </section>

          <section className="lsec faq" id="sss">
            <div className="lh rv" style={{ margin: 0 }}><span className="kas">{L("SSS", "FAQ")}</span><h2>{L("Hekimlerin sorabilecekleri", "What physicians may ask")}</h2><p>{L("Güvenmeden önce bilmeniz gerekenler.", "What to know before you rely on it.")}</p></div>
            <div className="rv">{sss.map(([s, c], i) => <details key={s} open={i === 0}><summary>{s}</summary><p>{c}</p></details>)}</div>
          </section>

          <section className="lsec">
            <div className="cta rv"><span className="cta-bg" aria-hidden="true" /><span className="cta-hucreler" aria-hidden="true">{Array.from({ length: 9 }, (_, i) => <i key={i} style={{ ["--i" as string]: i }} />)}</span><div>
              <h2>{L("Sıradaki vaka sizi bekliyor", "The next case is waiting")}</h2>
              <p>{L("Giriş yapın, arşiv vakalarıyla baştan sona deneyin.", "Sign in and try the whole flow with the archive cases.")}</p>
              <div className="row"><Link className="btn lt lg" to="/login">{L("Hekim panelini açın", "Open the doctor’s desk")}<Ik ad="right" /></Link></div>
            </div></div>
          </section>
        </div>
      </main>
      <footer className="foot wrap"><Link to="/" className="logo"><LogoIsaret />LEUKAI</Link><p>{L("LEUKAI bir araştırma prototipidir, tanı koymaz. Sonuçlar hekim onayı olmadan kullanılmaz.", "LEUKAI is a research prototype and does not diagnose. Results are not used without a physician’s approval.")}</p></footer>
    </div>
  );
}

/** Giriş / kayıt: solda 3B kan akışlı afiş, sağda form. */
function FormSayfa({ baslik, alt, children, alt_link }: { baslik: string; alt: string; children: ReactNode; alt_link: ReactNode; genis?: boolean }) {
  const { i18n } = useTranslation();
  const L = (tr: string, en: string) => (i18n.language === "en" ? en : tr);
  return (
    <div className="auth enter">
      <section className="poster">
        <Sahne />
        <Link to="/" className="logo"><Logo acik /></Link>
        <div>
          <h1>{L("Kan yaymasına ikinci bir göz", "A second eye on the blood smear")}</h1>
          <p>{L("Hücreleri LEUKAI ayırır, kararı hekim verir.", "LEUKAI outlines the cells, the physician decides.")}</p>
        </div>
      </section>
      <main>
        <Araclar />
        <div className="stk in1" style={{ gap: 22, width: "min(460px,100%)" }}>
          <div className="stk" style={{ gap: 4 }}><h1 style={{ fontSize: 34 }}>{baslik}</h1><p className="s">{alt}</p></div>
          {children}
          <div className="s">{alt_link}</div>
        </div>
      </main>
    </div>
  );
}

export function GirisSayfasi() {
  const { t } = useTranslation();
  const { giris, kullanici } = useAuth();
  const nav = useNavigate();
  const [hata, setHata] = useState<unknown>(null);
  const [bekle, setBekle] = useState(false);
  const [unuttum, setUnuttum] = useState(false);
  if (kullanici) return <Navigate to="/home" replace />;
  const gonder = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBekle(true); setHata(null);
    try { await giris(String(f.get("eposta")), String(f.get("sifre"))); nav("/home"); }
    catch (x) { setHata(x); } finally { setBekle(false); }
  };
  return (
    <FormSayfa baslik={t("auth.login")} alt={t("auth.loginSub")}
      alt_link={<>{t("auth.noAccount")} <Link to="/register" className="lnk">{t("auth.register")}</Link></>}>
      <form onSubmit={gonder} className="stk" style={{ gap: 17 }}>
        <Alan etiket={t("auth.email")} name="eposta" type="email" autoComplete="email" required inputMode="email" />
        <SifreAlani etiket={t("auth.password")} name="sifre" autoComplete="current-password" required />
        <HataMetni hata={hata} />
        <Dugme type="submit" yukleniyor={bekle} className="w">{t("auth.login")}</Dugme>
        <div className="row sp">
          <button type="button" onClick={() => setUnuttum(!unuttum)} aria-expanded={unuttum} className="lnk">{t("auth.forgot")}</button>
          <Link to="/register" className="lnk">{t("auth.register")}</Link>
        </div>
        {unuttum && <p className="note"><Ik ad="info" />{t("auth.forgotHelp")}</p>}
      </form>
    </FormSayfa>
  );
}

export function KayitSayfasi() {
  const { t } = useTranslation();
  const { kayit, kullanici } = useAuth();
  const nav = useNavigate();
  const [hata, setHata] = useState<unknown>(null);
  const [bekle, setBekle] = useState(false);
  const [onay, setOnay] = useState(false);
  if (kullanici) return <Navigate to="/home" replace />;
  const gonder = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBekle(true); setHata(null);
    try {
      const bekliyor = await kayit({ ad: String(f.get("ad")), eposta: String(f.get("eposta")), sifre: String(f.get("sifre")), unvan: String(f.get("unvan") ?? "") });
      if (bekliyor) setOnay(true); else nav("/home");
    } catch (x) { setHata(x); } finally { setBekle(false); }
  };
  return (
    <FormSayfa baslik={t("auth.register")} alt={t("auth.registerSub")}
      alt_link={<>{t("auth.haveAccount")} <Link to="/login" className="lnk">{t("auth.login")}</Link></>}>
      <form onSubmit={gonder} className="stk" style={{ gap: 15 }}>
        <div className="two" style={{ gap: 15 }}>
          <Alan etiket={t("auth.name")} name="ad" autoComplete="name" required minLength={2} />
          <Alan etiket={t("auth.title")} name="unvan" autoComplete="organization-title" />
        </div>
        <Alan etiket={t("auth.email")} name="eposta" type="email" autoComplete="email" required />
        <SifreAlani etiket={t("auth.password")} name="sifre" autoComplete="new-password" required minLength={8} ipucu={t("auth.pwHint")} />
        <p className="note"><Ik ad="lock" />{t("auth.roleNote")}</p>
        <HataMetni hata={hata} />
        {onay && <p className="note" role="status"><Ik ad="lock" />{t("auth.pendingCreated")}</p>}
        <Dugme type="submit" yukleniyor={bekle} disabled={onay} className="w">{t("auth.register")}</Dugme>
      </form>
    </FormSayfa>
  );
}
