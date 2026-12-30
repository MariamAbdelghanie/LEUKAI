import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ClipboardCheck, MessageSquareText, Microscope, ScanSearch, X, type LucideIcon } from "lucide-react";
import { useAuth } from "./auth";

/** İlk girişte açılan 4 adımlı kısa kullanım kılavuzu. Kullanıcı başına bir kez gösterilir;
 *  üst menüdeki "Kullanım kılavuzu" düğmesiyle yeniden açılır. */
const IKON: LucideIcon[] = [Microscope, ScanSearch, MessageSquareText, ClipboardCheck];
const anahtar = (id: number) => `leukai.rehber.v1.${id}`;

function okundu(id: number) {
  try { return localStorage.getItem(anahtar(id)) === "1"; } catch { return true; }
}
function isaretle(id: number) {
  try { localStorage.setItem(anahtar(id), "1"); } catch { /* depolama yoksa yalnız bu oturumda kapanır */ }
}

let disAc: (() => void) | null = null;
export function rehberiAc() { disAc?.(); }

export function Rehber() {
  const { t } = useTranslation();
  const { kullanici } = useAuth();
  const [acik, setAcik] = useState(false);
  const [adim, setAdim] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const ileriRef = useRef<HTMLButtonElement>(null);
  const maddeler = t("guide.items", { returnObjects: true }) as { t: string; d: string; yer: string }[];
  const n = maddeler.length;

  useEffect(() => {
    disAc = () => { setAdim(0); setAcik(true); };
    return () => { disAc = null; };
  }, []);
  useEffect(() => { if (kullanici && !okundu(kullanici.id)) { setAdim(0); setAcik(true); } }, [kullanici]);
  useEffect(() => {
    const d = dialog.current; if (!d) return;
    if (acik && !d.open) { d.showModal(); ileriRef.current?.focus(); }
    if (!acik && d.open) d.close();
  }, [acik]);

  const kapat = () => { if (kullanici) isaretle(kullanici.id); setAcik(false); };
  const m = maddeler[adim];
  const Ikon = IKON[adim % IKON.length];

  return (
    <dialog ref={dialog} onCancel={(e) => { e.preventDefault(); kapat(); }} aria-labelledby="rehber-baslik"
      className="rehber m-auto w-[min(560px,calc(100vw-2rem))] overflow-hidden !rounded-[28px] border border-line bg-white !p-0 text-ink shadow-[0_40px_90px_-30px_rgb(17_28_52/0.55)]">
      {m && (
        <div>
          <div className="flex items-center justify-between border-b border-line px-6 py-4">
            <div>
              <p className="text-xs font-semibold tracking-wide text-teal-700 uppercase">{t("guide.step", { n: adim + 1, total: n })}</p>
              <h2 id="rehber-baslik" className="mt-0.5 text-base font-semibold text-night-900">{t("guide.title")}</h2>
            </div>
            <button type="button" onClick={kapat} aria-label={t("guide.skip")}
              className="grid size-10 cursor-pointer place-items-center rounded-lg text-muted transition-colors hover:bg-night-50 hover:text-ink">
              <X className="size-5" aria-hidden="true" /></button>
          </div>

          {/* adım çizelgesi */}
          <ol className="flex gap-1.5 px-6 pt-5" aria-hidden="true">
            {maddeler.map((_, i) => <li key={i} className={`h-1 flex-1 rounded-full transition-colors duration-300 ${i <= adim ? "bg-wine-700" : "bg-night-100"}`} />)}
          </ol>

          <div key={adim} className="fade-in flex gap-5 px-6 pt-6 pb-7">
            <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-wine-50 text-wine-700 ring-1 ring-wine-200">
              <Ikon className="size-7" strokeWidth={1.8} aria-hidden="true" /></span>
            <div className="min-w-0">
              <h3 className="text-xl font-semibold text-night-900">{m.t}</h3>
              <p className="mt-1 inline-flex rounded-md bg-teal-50 px-2 py-0.5 text-xs font-semibold text-teal-700">{m.yer}</p>
              <p className="mt-3 text-[15px] leading-relaxed text-muted">{m.d}</p>
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 border-t border-line bg-night-50/60 px-6 py-4">
            <button type="button" onClick={kapat} className="min-h-11 cursor-pointer px-2 text-sm font-semibold text-muted hover:text-ink">{t("guide.skip")}</button>
            <div className="flex gap-2">
              {adim > 0 && <button type="button" onClick={() => setAdim(adim - 1)}
                className="btn">{t("guide.back")}</button>}
              <button ref={ileriRef} type="button" onClick={() => (adim < n - 1 ? setAdim(adim + 1) : kapat())}
                className="btn p">
                {adim < n - 1 ? t("guide.next") : t("guide.done")}</button>
            </div>
          </div>
        </div>
      )}
    </dialog>
  );
}
