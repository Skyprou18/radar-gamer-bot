"""Tráilers y capturas OFICIALES de la tienda de Xbox (material promocional público, sin claves).

Sirve para los juegos que NO están en Steam pero sí en Xbox: Fortnite, Valorant, Forza, Halo, Minecraft,
muchos de PlayStation/Nintendo multiplataforma… Misma forma de ficha que bot/steam.py:
{'juego', 'trailer', 'url' (HLS o None), 'capturas' [urls]}.
"""
from __future__ import annotations

import requests

from .steam import _COLETILLAS, _siguiente_palabra
from .video import _tokens

H = {"User-Agent": "Mozilla/5.0 (compatible; GamingNewsBot/1.0)"}
CATALOGO = "https://displaycatalog.mp.microsoft.com/v7.0"
# Productos que no son el juego (monedas, pases, packs…)
_NO_JUEGO = ("voucher", "v-bucks", "vbucks", "points", "coins", "pack", "bundle", "upgrade", "season pass",
             "battle pass", "dlc", "expansion", "add-on", "soundtrack", "demo", "currency", "crew", "starter")
# Vídeos que no sirven de fondo (mucho texto en pantalla o no son del juego)
_VIDEO_MALO = ("accolade", "review", "specs", "pc features", "dlss", "performance", "comparison", "rating",
               "esrb", "developer diary", "dev diary", "interview")


def _buscar_productos(nombre: str) -> list[dict]:
    r = requests.get(f"{CATALOGO}/productFamilies/autosuggest",
                     params={"market": "US", "languages": "en-US", "query": nombre, "productFamilyNames": "Games"},
                     headers=H, timeout=20)
    return [p for fam in r.json().get("Results", []) for p in fam.get("Products", [])]


def _detalles(ids: list[str]) -> list[dict]:
    r = requests.get(f"{CATALOGO}/products",
                     params={"bigIds": ",".join(ids), "market": "US", "languages": "en-US",
                             "fieldsTemplate": "details"}, headers=H, timeout=25)
    return r.json().get("Products", [])


def buscar_juego(nombre_juego: str, titulo: str | None = None) -> dict | None:
    """Ficha del juego en la tienda de Xbox, o None. Mismas reglas que Steam para no confundir juegos:
    el nombre debe estar entero, como mucho 1 palabra de más, y la entrega correcta según el titular."""
    sig = _siguiente_palabra(titulo, nombre_juego) if titulo else None
    if sig:
        return buscar_juego(f"{nombre_juego} {sig}")
    claves = {t for t in _tokens(nombre_juego) if not t.isdigit()}
    if not claves:
        return None
    try:
        productos = _buscar_productos(nombre_juego)
    except (requests.RequestException, ValueError):
        return None
    validos = []
    for p in productos[:8]:
        nombre = p.get("Title", "")
        if any(x in nombre.lower() for x in _NO_JUEGO) or not claves <= _tokens(nombre):
            continue
        extra = {t for t in _tokens(nombre) - claves if not t.isdigit() and t not in _COLETILLAS}
        if len(extra) > 1:
            continue
        validos.append(p["ProductId"])
    if not validos:
        return None
    try:
        detalles = _detalles(validos[:4])
    except (requests.RequestException, ValueError):
        return None
    mejor = None
    for d in detalles:
        lp = (d.get("LocalizedProperties") or [{}])[0]
        capturas = ["https:" + i["Uri"] if i.get("Uri", "").startswith("//") else i.get("Uri", "")
                    for i in lp.get("Images", []) if i.get("ImagePurpose") == "Screenshot"]
        videos = [v for v in lp.get("CMSVideos") or [] if v.get("HLS")
                  and not any(x in (v.get("Caption") or "").lower() for x in _VIDEO_MALO)]
        # Primero el tráiler principal del producto ("HeroTrailer"), después los demás
        videos.sort(key=lambda v: (v.get("VideoPurpose", "").lower() != "herotrailer",
                                   "trailer" not in (v.get("Caption") or "").lower()))
        ficha = {"juego": lp.get("ProductTitle", ""), "trailer": videos[0].get("Caption", "") if videos else "",
                 "url": videos[0]["HLS"] if videos else None, "capturas": capturas[:10]}
        if ficha["url"]:
            return ficha
        mejor = mejor or (ficha if capturas else None)
    return mejor
