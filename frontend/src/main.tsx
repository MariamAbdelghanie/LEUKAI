import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./index.css";
import "./i18n";
import { AuthProvider, useAuth } from "./auth";
import { Kabuk } from "./Shell";
import { Yukleniyor } from "./ui";
import { GirisSayfasi, Karsilama, KayitSayfasi } from "./pages/Giris";
import { AnaSayfa } from "./pages/Ana";
import { YeniAnaliz } from "./pages/Yeni";
import { VakaSayfasi } from "./pages/Vaka";
import { Bildirimler, Gecmis } from "./pages/Liste";
import { Profil } from "./pages/Profil";
import { ModelSayfasi, Yonetim } from "./pages/Yonetim";

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 15000, refetchOnWindowFocus: false } } });

function Korumali({ rol }: { rol?: "yonetici" }) {
  const { kullanici, hazir } = useAuth();
  if (!hazir) return <div className="mx-auto max-w-[1480px] px-8"><Yukleniyor /></div>;
  if (!kullanici) return <Navigate to="/login" replace />;
  if (rol && kullanici.rol !== rol) return <Navigate to="/home" replace />;
  return <Outlet />;
}

const router = createBrowserRouter([
  { path: "/", element: <Karsilama /> },
  { path: "/login", element: <GirisSayfasi /> },
  { path: "/register", element: <KayitSayfasi /> },
  {
    element: <Korumali />,
    children: [{
      element: <Kabuk />,
      children: [
        { path: "/home", element: <AnaSayfa /> },
        { path: "/new", element: <YeniAnaliz /> },
        { path: "/cases/:kod", element: <VakaSayfasi /> },
        { path: "/history", element: <Gecmis /> },
        { path: "/notifications", element: <Bildirimler /> },
        { path: "/profile", element: <Profil /> },
        { path: "/model", element: <ModelSayfasi /> },
        { element: <Korumali rol="yonetici" />, children: [{ path: "/admin", element: <Yonetim /> }] },
      ],
    }],
  },
  { path: "*", element: <Navigate to="/" replace /> },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
