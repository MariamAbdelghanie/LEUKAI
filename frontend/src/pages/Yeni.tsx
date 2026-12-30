import { useEffect, useRef, useState, type DragEvent } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";
import { useQueryClient } from "@tanstack/react-query";
import { X, Loader2, CircleAlert } from "lucide-react";
import { api, ApiHata, belirtec } from "../api";
import { useAuth, yuklerMi } from "../auth";
import { Dugme, HataMetni, Ik, LamCizimi, SayfaBasi } from "../ui";

type AdimDurum = "bekliyor" | "calisiyor" | "tamam";

export function YeniAnaliz() {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const qc = useQueryClient();
  const [dosyalar, setDosyalar] = useState<File[]>([]);
  const [buyutme, setBuyutme] = useState("100x");
  const [kaynak, setKaynak] = useState("mikroskop");
  const [not_, setNot] = useState("");
  const [surukle, setSurukle] = useState(false);
  const [hata, setHata] = useState<unknown>(null);
  const [bekle, setBekle] = useState(false);
  const [kod, setKod] = useState<string | null>(null);
  const [adimlar, setAdimlar] = useState<AdimDurum[]>(Array(7).fill("bekliyor"));
  const [metin, setMetin] = useState<string[]>(Array(7).fill(""));
  const [bitti, setBitti] = useState<null | "tamam" | "hata">(null);
  const [hataMsg, setHataMsg] = useState("");
  const girdi = useRef<HTMLInputElement>(null);
  const adimEtiket = t("new.steps", { returnObjects: true }) as string[];

  const ekle = (fl: FileList | null) => {
    if (!fl) return;
    const yeni = Array.from(fl).filter((f) => /\.(jpe?g|png|tiff?|bmp)$/i.test(f.name));
    setDosyalar((d) => [...d, ...yeni].slice(0, 200));
  };

  useEffect(() => {
    if (!kod) return;
    const es = new EventSource(`/api/cases/${encodeURIComponent(kod)}/progress?token=${encodeURIComponent(belirtec.al() ?? "")}`);
    es.onmessage = (m) => {
      const o = JSON.parse(m.data);
      if (typeof o.adim === "number") {
        setAdimlar((a) => a.map((x, i) => (i === o.adim ? o.durum : i < o.adim && x !== "tamam" ? "tamam" : x)));
        if (o.metin) setMetin((a) => a.map((x, i) => (i === o.adim ? o.metin : x)));
      }
      if (o.bitti) {
        es.close();
        if (o.hata || o.durum === "hata") { setBitti("hata"); setHataMsg(o.hata ?? ""); }
        else { setBitti("tamam"); setAdimlar(Array(7).fill("tamam")); }
        qc.invalidateQueries();
      }
    };
    es.onerror = () => { es.close(); };
    return () => es.close();
  }, [kod, qc]);

  const baslat = async () => {
    setHata(null); setBekle(true);
    const f = new FormData();
    dosyalar.forEach((d) => f.append("dosyalar", d));
    f.append("buyutme", buyutme); f.append("kaynak", kaynak); f.append("not", not_);
    try { const r = await api<{ kod: string }>("/api/cases", { method: "POST", body: f }); setKod(r.kod); }
    catch (x) { setHata(x); } finally { setBekle(false); }
  };

  if (!yuklerMi(kullanici)) return <div className="stk"><SayfaBasi baslik={t("new.title")} /><p className="note"><Ik ad="info" />{t("new.labOnly")}</p></div>;

  const eksik = hata instanceof ApiHata && hata.kod === "case.models_missing" ? (hata.ham as { eksik_agirlik?: string[] })?.eksik_agirlik ?? [] : null;

  const idNo = /(?<!\d)\d{11}(?!\d)/.test(not_);
  if (kod) return (
    <div className="stk" style={{ gap: 22 }}>
      <SayfaBasi baslik={bitti === "tamam" ? t("new.done") : bitti === "hata" ? t("new.failed") : t("new.running")} alt={kod} />
      <section className="card stk" style={{ maxWidth: 620 }}>
        <ul className="steps" aria-live="polite">
          {adimEtiket.map((a, i) => (
            <li key={a} className={adimlar[i] === "tamam" ? "d" : adimlar[i] === "calisiyor" ? "c" : ""}>
              {adimlar[i] === "calisiyor" ? <Loader2 className="size-[22px] shrink-0 animate-spin text-[var(--red)]" /> : <i />}
              <span className="min-w-0"><span className="block">{a}</span>{metin[i] && <small lang="tr">{metin[i]}</small>}</span>
            </li>
          ))}
        </ul>
        {bitti === "hata" && <p className="note"><CircleAlert className="size-5 shrink-0 text-[var(--red)]" />{hataMsg}</p>}
        {bitti === "tamam" && <Link to={`/cases/${encodeURIComponent(kod)}`} className="btn p lg">{t("new.goCase")}<Ik ad="right" /></Link>}
      </section>
    </div>
  );

  return (
    <div className="stk" style={{ gap: 26 }}>
      <SayfaBasi baslik={t("new.title")} />
      <div className="stk" style={{ gap: 20 }}>
        <section className="stk" style={{ gap: 16 }}>
          <label className={`yukle ${surukle ? "on" : ""}`} onDragOver={(e: DragEvent) => { e.preventDefault(); setSurukle(true); }} onDragLeave={() => setSurukle(false)}
            onDrop={(e: DragEvent) => { e.preventDefault(); setSurukle(false); ekle(e.dataTransfer.files); }}>
            <div className="tx">
              <h2>{t("new.drop")}</h2>
              <p className="s" style={{ fontSize: 16 }}>{t("new.types")}</p>
              <div className="tur">{["JPG", "PNG", "TIFF", "40x · 60x · 100x"].map((x) => <span key={x}>{x}</span>)}</div>
              <ol>{(t("new.howSteps", { returnObjects: true }) as string[]).map((x) => <li key={x}>{x}</li>)}</ol>
              <span className="btn p" style={{ justifySelf: "start", marginTop: 6 }}><Ik ad="up" />{t("new.choose")}</span>
            </div>
            <div className="resim"><LamCizimi /></div>
            <input ref={girdi} type="file" multiple accept=".jpg,.jpeg,.png,.tif,.tiff,.bmp" onChange={(e) => ekle(e.target.files)} />
          </label>
          {dosyalar.length > 0 && (<>
            <p style={{ fontWeight: 550 }}>{t("new.selected", { count: dosyalar.length })}</p>
            <ul className="ups">
              {dosyalar.map((d, i) => (
                <li key={`${d.name}-${i}`} title={d.name}>
                  {/\.tiff?$/i.test(d.name) ? <span className="x">{d.name}</span> : <img src={URL.createObjectURL(d)} alt={d.name} onLoad={(e) => URL.revokeObjectURL((e.target as HTMLImageElement).src)} />}
                  <button type="button" onClick={() => setDosyalar(dosyalar.filter((_, j) => j !== i))} aria-label={`${t("new.remove")} ${d.name}`}><i><X className="size-4" /></i></button>
                </li>))}
            </ul></>)}
          <p className="note"><Ik ad="lock" />{t("new.kvkk")}</p>
        </section>
        <section className="card" style={{ display: "grid", gap: 18, gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,260px),1fr))", alignItems: "end" }}>
          <fieldset className="stk" style={{ gap: 8, border: 0, padding: 0, margin: 0 }}>
            <legend className="f" style={{ marginBottom: 8 }}>{t("new.magnification")}</legend>
            <div className="seg">{["40x", "60x", "100x"].map((b) => <button key={b} type="button" aria-pressed={buyutme === b} onClick={() => setBuyutme(b)} className="num">{b}</button>)}</div>
          </fieldset>
          <label className="f" htmlFor="kaynak">{t("new.source")}
            <select id="kaynak" value={kaynak} onChange={(e) => setKaynak(e.target.value)}>
              {["mikroskop", "telefon", "tarayici"].map((k) => <option key={k} value={k}>{t(`new.sources.${k}`)}</option>)}
            </select></label>
          <label className="f" htmlFor="not">{t("new.note")}
            <textarea id="not" rows={4} maxLength={2000} value={not_} onChange={(e) => setNot(e.target.value)} placeholder={t("new.notePh")} aria-invalid={idNo} /></label>
          {idNo && <p className="err" role="alert">{t("errors.case.id_in_note")}</p>}
          {eksik ? <p className="note">{t("new.modelsMissing", { files: eksik.join(", ") || "torch/timm/ultralytics" })}</p> : <HataMetni hata={hata} />}
          <Dugme onClick={baslat} disabled={!dosyalar.length || idNo} yukleniyor={bekle} className="w lg" style={{ gridColumn: "1 / -1" }}>{t("new.start")}</Dugme>
        </section>
      </div>
    </div>
  );
}
