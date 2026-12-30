import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import i18n from "./i18n";
import { api, belirtec, type Kullanici } from "./api";

interface Ctx {
  kullanici: Kullanici | null;
  hazir: boolean;
  giris: (eposta: string, sifre: string) => Promise<void>;
  kayit: (v: { ad: string; eposta: string; sifre: string; unvan?: string }) => Promise<boolean>;   // true: yönetici onayı bekliyor
  cikis: () => void;
  guncelle: (k: Kullanici) => void;
}

const AuthCtx = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [kullanici, setK] = useState<Kullanici | null>(null);
  const [hazir, setHazir] = useState(false);
  const qc = useQueryClient();

  const cikis = useCallback(() => { belirtec.sil(); setK(null); qc.clear(); }, [qc]);

  useEffect(() => {
    if (!belirtec.al()) { setHazir(true); return; }
    api<Kullanici>("/api/auth/me").then(setK).catch(() => belirtec.sil()).finally(() => setHazir(true));
    const dinle = () => { setK(null); qc.clear(); };
    window.addEventListener("leukai:logout", dinle);
    return () => window.removeEventListener("leukai:logout", dinle);
  }, [qc]);

  const oturumAc = (r: { token: string; kullanici: Kullanici }) => { belirtec.koy(r.token); setK(r.kullanici); };

  const deger = useMemo<Ctx>(() => ({
    kullanici, hazir, cikis, guncelle: setK,
    giris: async (eposta, sifre) => oturumAc(await api("/api/auth/login", { method: "POST", json: { eposta, sifre } })),
    kayit: async (v) => {
      const r = await api<{ token?: string; kullanici?: Kullanici; bekliyor?: boolean }>("/api/auth/register", { method: "POST", json: { ...v, dil: i18n.language } });
      if (r.bekliyor || !r.token || !r.kullanici) return true;
      oturumAc({ token: r.token, kullanici: r.kullanici });
      return false;
    },
  }), [kullanici, hazir, cikis]);

  return <AuthCtx.Provider value={deger}>{children}</AuthCtx.Provider>;
}

export function useAuth() {
  const c = useContext(AuthCtx);
  if (!c) throw new Error("AuthProvider eksik");
  return c;
}

export const hekimMi = (k: Kullanici | null) => !!k && (k.rol === "hekim" || k.rol === "yonetici");
export const yuklerMi = (k: Kullanici | null) => !!k && (k.rol === "lab" || k.rol === "hekim" || k.rol === "yonetici");
