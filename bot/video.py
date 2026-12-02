"""Busca el vídeo oficial de YouTube relacionado con una noticia (tráiler, gameplay, evento, pase de batalla…).

No se descarga ni se vuelve a subir ningún vídeo: solo se COMPARTE el enlace oficial de YouTube,
y Facebook lo muestra reproducible. Así se respetan los derechos de autor y las normas de YouTube.

Dónde busca, por orden:
1. Los vídeos que el propio artículo incluye.
2. Los últimos vídeos de canales oficiales (lista pública RSS de YouTube, sin claves).
En ambos casos el vídeo tiene que PARECERSE a la noticia (mismo juego/compañía en el título);
si no hay uno claramente relacionado, no se usa ninguno.
"""
from __future__ import annotations

import calendar
import re
import time
import unicodedata

import feedparser
import requests

from .imagen import USER_AGENT, _descargar

_YT_RE = re.compile(
    r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)

# Palabras que no sirven para saber de qué juego habla un título
_VACIAS = set("""
the and for with from this that your you new now out its are was has have will all one two not how why what
official trailer teaser reveal gameplay launch release update season pass battle game games video edition
el la los las un una unos unas de del al y o en con por para que se su sus es ya mas más muy como nuevo nueva
nuevos nuevas trailer tráiler oficial juego juegos video vídeo temporada pase batalla lanzamiento presenta
""".split())


def _tokens(texto: str) -> set[str]:
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return {p for p in re.findall(r"[a-z0-9]+", texto) if len(p) >= 3 and p not in _VACIAS} | \
           {p for p in re.findall(r"\b[0-9]\b", texto)}  # números sueltos: "GTA 6", "Zelda 2"


def _relacionado(titulo_video: str, claves_fuertes: set[str], claves: set[str]) -> bool:
    """El vídeo debe nombrar el juego/compañía protagonista, o compartir 2+ palabras con la noticia."""
    tv = _tokens(titulo_video)
    if claves_fuertes:
        fuertes_sin_numeros = {c for c in claves_fuertes if not c.isdigit()}
        if fuertes_sin_numeros and fuertes_sin_numeros <= tv:
            return True
    return len(tv & claves) >= 2


def _info(video_id: str) -> dict | None:
    """Comprueba con oEmbed (sin clave) que el vídeo existe, es público y se puede incrustar."""
    try:
        r = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    datos = r.json()
    return {"url": f"https://www.youtube.com/watch?v={video_id}",
            "titulo": datos.get("title", ""), "canal": datos.get("author_name", "")}


_MEDIOS = {"ign", "gamespot", "eurogamer", "vandal", "3djuegos", "hobbyconsolas", "polygon", "gematsu",
           "pcgamer", "kotaku", "vgc", "nintendolife", "dexerto", "gameinformer", "theenemy"}


def _canal_fiable(canal: str, canales: list[dict], claves: set[str]) -> bool:
    """Canal oficial (de la lista), medio conocido, o canal cuyo nombre coincide con la noticia
    (p. ej. 'KOEI TECMO' en una noticia de Koei Tecmo). Descarta streamers y canales de fans."""
    nombre = re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", canal.lower()).encode("ascii", "ignore").decode())
    oficiales = {re.sub(r"[^a-z0-9]", "", c["nombre"].lower()) for c in canales}
    if nombre in oficiales or any(m in nombre for m in _MEDIOS):
        return True
    return bool(_tokens(canal) & claves)


def _desde_articulo(url_noticia: str, fuertes: set[str], claves: set[str],
                    canales: list[dict]) -> dict | None:
    html = _descargar(url_noticia, max_bytes=3 * 1024 * 1024)
    if not html:
        return None
    vistos = []
    for vid in _YT_RE.findall(html.decode("utf-8", "ignore")):
        if vid in vistos:
            continue
        vistos.append(vid)
        if len(vistos) > 6:
            break
        info = _info(vid)
        if info and _relacionado(info["titulo"], fuertes, claves) and _canal_fiable(info["canal"], canales, claves):
            return info
    return None


def _desde_canales(canales: list[dict], fuertes: set[str], claves: set[str], max_horas: int) -> dict | None:
    limite = time.time() - max_horas * 3600
    for canal in canales:
        try:
            r = requests.get("https://www.youtube.com/feeds/videos.xml",
                             params={"channel_id": canal["id"]}, headers={"User-Agent": USER_AGENT}, timeout=20)
            feed = feedparser.parse(r.content)
        except Exception:
            continue
        for e in feed.entries:
            fecha = e.get("published_parsed")
            if fecha and calendar.timegm(fecha) < limite:
                continue
            if _relacionado(e.get("title", ""), fuertes, claves):
                vid = e.get("yt_videoid") or e.get("link", "").rsplit("=", 1)[-1]
                return {"url": f"https://www.youtube.com/watch?v={vid}",
                        "titulo": e.get("title", ""), "canal": canal.get("nombre", "")}
    return None


def buscar_video(url_noticia: str, titulo: str, destacar: list[str] | None,
                 canales: list[dict] | None = None, max_horas: int = 72) -> dict | None:
    """Devuelve {url, titulo, canal} del vídeo oficial relacionado con la noticia, o None."""
    fuertes = set()
    for d in destacar or []:
        fuertes |= _tokens(d)
    claves = _tokens(titulo) | fuertes
    if not claves:
        return None
    canales = canales or []
    return (_desde_articulo(url_noticia, fuertes, claves, canales)
            or _desde_canales(canales, fuertes, claves, max_horas))
