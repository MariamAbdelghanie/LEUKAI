# -*- coding: utf-8 -*-
"""Ollama istemcisi. Model: leukai-q8_0.gguf'tan 'ollama create leukai -f Modelfile' ile oluşturulan model."""
from __future__ import annotations
import httpx
from .. import config as C


TUT = "60m"   # model bellekte kalsın: her soruda 1.6 GB yeniden yüklenmesin


def acik() -> bool:
    return bool(C.LLM_MODEL)


def erisilebilir() -> bool:
    if not acik():
        return False
    try:
        r = httpx.get(f"{C.OLLAMA_URL}/api/tags", timeout=2)
        return r.status_code == 200 and any(m.get("name", "").split(":")[0] == C.LLM_MODEL.split(":")[0]
                                            for m in r.json().get("models", []))
    except Exception:
        return False


def sohbet(sistem: str, kullanici: str, maks_token: int) -> str | None:
    """Eğitimdeki gibi açgözlü (temperature 0) üretim. Hata/erişilemezlikte None döner (şablona düşülür)."""
    if not acik():
        return None
    try:
        r = httpx.post(f"{C.OLLAMA_URL}/api/chat", timeout=C.LLM_ZAMAN_ASIMI, json={
            "model": C.LLM_MODEL, "stream": False,
            "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}],
            "keep_alive": TUT, "options": {"temperature": 0, "num_predict": maks_token, "num_ctx": 4096}})
        r.raise_for_status()
        return (r.json().get("message") or {}).get("content", "").strip() or None
    except Exception:
        return None


def isit() -> None:
    """Açılışta modeli belleğe yükler (üretim yapmaz) ki ilk soru yükleme süresini beklemesin."""
    if not acik():
        return
    try:
        httpx.post(f"{C.OLLAMA_URL}/api/generate", timeout=300, json={"model": C.LLM_MODEL, "keep_alive": TUT})
    except Exception:
        pass


SON_HATA: str | None = None


def sohbet_akis(sistem: str, kullanici: str, maks_token: int):
    """Belirteçleri geldikçe verir. Hata olursa sessizce biter (çağıran şablona düşer)."""
    import json
    global SON_HATA
    SON_HATA = None
    if not acik():
        SON_HATA = "dil modeli kapalı (LEUKAI_LLM boş)"
        return
    try:
        zaman = httpx.Timeout(connect=10, read=C.LLM_ILK_SURE, write=30, pool=10)   # okuma: belirteçler arası en fazla
        with httpx.stream("POST", f"{C.OLLAMA_URL}/api/chat", timeout=zaman, json={
                "model": C.LLM_MODEL, "stream": True, "keep_alive": TUT,
                "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}],
                "options": {"temperature": 0, "num_predict": maks_token, "num_ctx": 4096}}) as r:
            r.raise_for_status()
            for satir in r.iter_lines():
                if not satir:
                    continue
                d = json.loads(satir)
                parca = (d.get("message") or {}).get("content", "")
                if parca:
                    yield parca
                if d.get("done"):
                    break
    except Exception as e:                      # nedeni kaydedilir: soru-cevap kontrollerinde görünür
        SON_HATA = f"{type(e).__name__}: {str(e)[:200]}"
        return
