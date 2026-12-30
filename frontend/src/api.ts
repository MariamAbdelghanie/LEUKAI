/** API istemcisi: JWT belirteci localStorage'da; hata mesajları i18n anahtarı olarak döner. */
export type Rol = "lab" | "hekim" | "yonetici";
export interface Kullanici { id: number; ad: string; eposta: string; rol: Rol; unvan: string; dil: "tr" | "en"; aktif: boolean; olusturma: string | null }
export type Durum = "isleniyor" | "onay_bekliyor" | "onaylandi" | "reddedildi" | "hata";

export interface VakaOzet {
  kod: string; durum: Durum; kaynak: "canli" | "ice_aktarim" | "demo"; olusturma: string;
  goruntu_sayisi: number; kabul_hucre: number | null; tahmin: string | null; olasilik: number | null;
  karar_verildi: boolean; hekim_alt_tip: string | null; kapak: string | null; aciklama: string;
  olusturan: { id: number; ad: string; unvan: string; rol: Rol } | null;
}

export interface Kutu { id: string; goruntu: string; x1: number; y1: number; x2: number; y2: number; skor: number; durum: string }
export interface Hucre { id: string; goruntu: string; kirpma?: string; maske?: string; nc?: number | null; mpd?: number | null; [k: string]: unknown }
export interface Goruntu { id: string; dosya: string; w: number; h: number; olcek: number; ad?: string }
export interface Uyari { duzey: string; kod: string; metin: string; gerekce?: string }
export interface Turev {
  ozet: { goruntu_sayisi: number; kutu_sayisi: number; kabul_hucre: number; elenen_kutu: number; kopya_kutu: number; red_orani: number; nc_medyan: number | null };
  sonuc: { dort_sinif_verildi: boolean; tahmin?: string; guven?: number; akut_kronik?: { sinif: string; olasilik: number } | null;
    lenfoid_miyeloid?: { sinif: string; olasilik: number } | null; bant?: { alt: number; ust: number; gozlenen_dogruluk: number; arsiv_sayisi: number } | null };
  uyarilar: Uyari[];
}
export interface KanitHucre { no: number; goruntu: number; konum: string | null; katki: Record<string, number>; ig: Record<string, number[]>; alan?: number[]; ig_harita?: string; gc_harita?: string }
export interface Analiz {
  ozellikler: { anahtar: string; ad: string; deger: number; en_yakin: string; en_yakin_deger: number; referans: Record<string, number | null> }[];
  aralik_disi: { anahtar: string; ad: string; deger: number; alt: number; ust: number }[];
  ood: { mesafe: number; esik: number; egitim_medyan: number; arsiv: number; uzak: boolean } | null;
  shap: { anahtar: string; ad: string; katki: number; yon: string; lehine: boolean }[];
  hucre_tipi: { var: boolean; tiplenen: number; dagilim: { tip: string; ad: string; oran: number }[]; blast_orani: number | null; min_tipli: number };
  kanit: { c: string; yok: boolean; ust: string[]; pay: string | null; ig: [string, string, string, string] | null; karsi: [string, string] | null; ust_id: string[]; karsi_id: string | null; kalite_haric?: number };
}
export interface Kontroller { gecti: boolean; sayi_disi?: string[]; uydurma_hucre?: string[]; yabanci_alfabe?: boolean; duzeltmeler: string[]; gecersiz_kart?: string[] }
export interface Rapor { alt_tip: string | null; akut_kronik: string | null; lenfoid_miyeloid: string | null; yorum: string; kaynak: "model" | "sablon" | "kod";
  kontroller: Kontroller; reddedilen?: { metin: string; kontroller: Kontroller }; model: string | null; zaman: string; hekim_duzeltti?: boolean; model_metni?: string; girdi?: string }
export interface KartBilgi { kod: string; baslik: string; kaynak: string; onayli: boolean; benzerlik: number }
export interface SoruCevap { id: number; soru: string; cevap: string; kartlar: KartBilgi[]; kaynak: "model" | "sablon" | "kod"; kontroller: Kontroller; zaman: string }
export interface VakaAyrinti extends VakaOzet {
  veri: { goruntuler: Goruntu[]; kutular: Kutu[]; hucreler: Hucre[]; tahmin: { olasiliklar: Record<string, number>; kaynak?: string; egitimde_goruldu?: boolean } | null; hata?: string; goruntu_sayisi_tam?: number; supheli?: Record<string, string[]>; adimlar?: { ad: string; durum: string; metin: string }[] };
  buyutme: string; goruntu_kaynagi: string; not: string; rapor: Rapor | null; hekim_yorum: string;
  onaylayan: { ad: string; unvan: string } | null; onay_zamani: string | null; soru_cevaplar: SoruCevap[];
  turev?: Turev; analiz?: Analiz; kanit_hucreler?: Record<string, KanitHucre>; tipler?: Record<string, { tip: string; p_blast: number | null }>;
  incelenecek?: { id: string; neden: string[] }[]; haric?: string[]; yeniden_siniflandirilabilir?: boolean;
  hekim_puan: number | null; hekim_halusinasyon: boolean | null; manuel_blast: number | null;
}
export interface Degerlendirme {
  incelenen: number; puan: { n: number; ortalama: number | null; dagilim: Record<string, number> };
  halusinasyon: { n: number; oran: number | null }; alt_tip_uyumu: { n: number; oran: number | null };
  rapor_kaynagi: { model: number; sablon: number };
  bland_altman: { n: number; yanlilik: number; sd: number; alt: number; ust: number } | null;
  noktalar: { kod: string; model: number; hekim: number; ort: number; fark: number }[];
}

const ANAHTAR = "leukai.token";
export const belirtec = { al: () => localStorage.getItem(ANAHTAR), koy: (t: string) => localStorage.setItem(ANAHTAR, t), sil: () => localStorage.removeItem(ANAHTAR) };

export class ApiHata extends Error { constructor(public kod: string, public durum: number, public ham?: unknown) { super(kod); } }

export async function api<T>(yol: string, secenek: RequestInit & { json?: unknown } = {}): Promise<T> {
  const h = new Headers(secenek.headers);
  const t = belirtec.al();
  if (t) h.set("Authorization", `Bearer ${t}`);
  let body = secenek.body;
  if (secenek.json !== undefined) { h.set("Content-Type", "application/json"); body = JSON.stringify(secenek.json); }
  let r: Response;
  try { r = await fetch(yol, { ...secenek, headers: h, body }); }
  catch { throw new ApiHata("common.network", 0); }
  if (!r.ok) {
    let d: unknown = null;
    try { d = await r.json(); } catch { /* gövde yok */ }
    const detay = (d as { detail?: unknown })?.detail;
    let kod = typeof detay === "string" ? detay : "common.error";
    let ham: unknown = detay;
    if (typeof detay === "string" && detay.startsWith("{")) { try { ham = JSON.parse(detay); kod = (ham as { kod: string }).kod; } catch { /* düz metin */ } }
    if (r.status === 401) { belirtec.sil(); window.dispatchEvent(new Event("leukai:logout")); }
    throw new ApiHata(kod, r.status, ham);
  }
  return r.json() as Promise<T>;
}

/** <img> ve indirmeler başlık gönderemediği için belirteç sorgu parametresiyle eklenir. */
export const dosyaUrl = (kod: string, rel: string) => `/api/cases/${encodeURIComponent(kod)}/files/${rel}?token=${encodeURIComponent(belirtec.al() ?? "")}`;
