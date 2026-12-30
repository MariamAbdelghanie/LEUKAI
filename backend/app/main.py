# -*- coding: utf-8 -*-
"""LEUKAI API. Çalıştır: uvicorn app.main:app --port 8000   →   http://localhost:8000/docs"""
from __future__ import annotations
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from . import config as C
from . import guvenlik as GV
from .auth import yonetici_olustur
from .db import Oturum, kur
from .llm import rag
from .routers import kimlik, vakalar, vitrin, yonetim


@asynccontextmanager
async def omur(app: FastAPI):
    kur()
    with Oturum() as s:
        yonetici_olustur(s)
        rag.yukle(s)
    import threading
    from .llm import ollama
    threading.Thread(target=ollama.isit, daemon=True).start()   # dil modelini arka planda belleğe al
    from .pipeline.suzgec import eksikleri_isaretle
    threading.Thread(target=eksikleri_isaretle, daemon=True).start()   # eski vakalarda şüpheli kutuları bir kez işaretle
    yield


app = FastAPI(title="LEUKAI API", version="2.0", lifespan=omur,
              description="Periferik kan yayması analizi — araştırma prototipidir, tanı koymaz.",
              docs_url="/docs" if C.API_BELGELERI else None, redoc_url=None,
              openapi_url="/openapi.json" if C.API_BELGELERI else None)   # API şeması yalnız istenirse açık
app.add_middleware(CORSMiddleware, allow_origins=C.CORS, allow_methods=["*"], allow_headers=["*"], allow_credentials=False)
app.include_router(kimlik.r)
app.include_router(vakalar.r)
app.include_router(yonetim.r)
app.include_router(vitrin.r)

_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
_CSP = {}


@app.middleware("http")
async def guvenlik_basliklari(istek: Request, sonraki):
    yanit = await sonraki(istek)
    for k, v in GV.BASLIKLAR.items():
        yanit.headers.setdefault(k, v)
    yol = istek.url.path
    if not (C.API_BELGELERI and yol in ("/docs", "/openapi.json")):
        satir_ici = yol.endswith("/print")                 # rapor belgesindeki "Yazdır" düğmesi
        if satir_ici not in _CSP:
            _CSP[satir_ici] = GV.csp(_DIST / "index.html", satir_ici)
        yanit.headers.setdefault("Content-Security-Policy", _CSP[satir_ici])
    if yol.startswith("/api/"):
        yanit.headers.setdefault("Cache-Control", "no-store")
    return yanit


@app.get("/{yol:path}", include_in_schema=False)
def spa(yol: str):
    if yol.startswith("api/"):
        raise HTTPException(404, "not_found")
    if not (_DIST / "index.html").exists():
        return HTMLResponse("<p>Frontend is not built. Run <code>npm run build</code> in frontend/.</p>", 503)
    p = (_DIST / yol).resolve()
    if yol and p.is_file() and _DIST.resolve() in p.parents:
        return FileResponse(p)
    return FileResponse(_DIST / "index.html")
