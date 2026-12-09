"""Descarga y limpia noticias de las fuentes RSS."""
from __future__ import annotations

import calendar
import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import feedparser
import requests

USER_AGENT = "Mozilla/5.0 (compatible; GamingNewsBot/1.0)"
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


@dataclass
class Noticia:
    id: str
    titulo: str
    resumen: str
    url: str
    fuente: str
    publicada_ts: float
    imagen: str | None

    @property
    def horas(self) -> float:
        return (time.time() - self.publicada_ts) / 3600


def _limpiar(texto: str, max_len: int = 700) -> str:
    texto = html.unescape(_TAG_RE.sub(" ", texto or ""))
    texto = _WS_RE.sub(" ", texto).strip()
    return texto[:max_len]


def _imagen(entry) -> str | None:
    for key in ("media_content", "media_thumbnail"):
        for m in entry.get(key) or []:
            if m.get("url"):
                return m["url"]
    for enc in entry.get("enclosures") or []:
        if (enc.get("type") or "").startswith("image") and enc.get("href"):
            return enc["href"]
    match = re.search(r'<img[^>]+src="([^"]+)"', entry.get("summary", "") or "")
    return match.group(1) if match else None


def _leer_fuente(nombre: str, url: str) -> list[Noticia]:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    noticias = []
    for e in feed.entries:
        fecha = e.get("published_parsed") or e.get("updated_parsed")
        link = e.get("link")
        titulo = _limpiar(e.get("title", ""), 200)
        if not (fecha and link and titulo):
            continue
        noticias.append(
            Noticia(
                id=e.get("id") or link,
                titulo=titulo,
                resumen=_limpiar(e.get("summary", "")),
                url=link,
                fuente=nombre,
                publicada_ts=calendar.timegm(fecha),
                imagen=_imagen(e),
            )
        )
    return noticias


def buscar_tema(tema: str, claves: list[str] | None = None, max_horas: float = 72) -> list[Noticia]:
    """Noticias recientes de un tema concreto en Google Noticias (para el botón "Tema exacto" cuando el
    tema no sale en las fuentes habituales). Si la frase entera no da nada, se prueba con las dos
    primeras palabras (lo esencial: "Fortnite token")."""
    from urllib.parse import quote
    consultas = [tema]
    if claves and len(claves) > 2:
        consultas.append(" ".join(claves[:2]))
    noticias = []
    for q in consultas:
        url = f"https://news.google.com/rss/search?q={quote(q)}+when:3d&hl=es-419&gl=MX&ceid=MX:es-419"
        try:
            noticias = _leer_fuente("Google Noticias", url)
        except Exception as exc:
            print(f"[aviso] No se pudo buscar el tema en Google Noticias: {exc}")
            noticias = []
        if noticias:
            break
    for n in noticias:  # el título de Google acaba en " - Nombre del medio": ese es la fuente real
        if " - " in n.titulo:
            n.titulo, n.fuente = n.titulo.rsplit(" - ", 1)
    recientes = [n for n in noticias if 0 <= n.horas <= max_horas]
    recientes.sort(key=lambda n: n.publicada_ts, reverse=True)
    return recientes[:15]


def de_youtube(video_id: str, canal_id: str, canal: str = "") -> Noticia | None:
    """La noticia ES el vídeo oficial recién subido (vigía de tráilers, consejo 08/12/2026): título y descripción
    del RSS público del canal oficial y su miniatura oficial. Así se publica antes de que lo cuenten los medios."""
    try:
        feed = feedparser.parse(requests.get("https://www.youtube.com/feeds/videos.xml",
                                             params={"channel_id": canal_id}, timeout=20,
                                             headers={"User-Agent": USER_AGENT}).content)
    except Exception as exc:
        print(f"[aviso] No se pudo leer el canal oficial de YouTube: {exc}")
        return None
    for e in feed.entries:
        if e.get("yt_videoid") == video_id:
            fecha = e.get("published_parsed")
            return Noticia(id=f"yt:{video_id}", titulo=_limpiar(e.get("title", ""), 200),
                           resumen=_limpiar(e.get("summary", ""), 1500),
                           url=f"https://www.youtube.com/watch?v={video_id}",
                           fuente=canal or feed.feed.get("title", "YouTube"),
                           publicada_ts=calendar.timegm(fecha) if fecha else time.time(),
                           imagen=f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg")
    # Canales que suben mucho (IGN: decenas al día) sacan el vídeo del RSS en pocas horas: se pide por oEmbed
    # (título y canal oficiales, sin clave). 09/12: el reel de Drácula (Marvel Rivals) se perdió por esto.
    try:
        o = requests.get("https://www.youtube.com/oembed", timeout=20, headers={"User-Agent": USER_AGENT},
                         params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"}).json()
        titulo = _limpiar(o.get("title", ""), 200)
        if titulo:
            print(f"[info] El vídeo {video_id} ya no sale en el RSS del canal: datos sacados de oEmbed.")
            fuente = canal or o.get("author_name") or "YouTube"
            return Noticia(id=f"yt:{video_id}", titulo=titulo,
                           resumen=f"{fuente} ha publicado el vídeo oficial «{titulo}» en su canal de YouTube.",
                           url=f"https://www.youtube.com/watch?v={video_id}", fuente=fuente,
                           publicada_ts=time.time(), imagen=f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg")
    except Exception as exc:
        print(f"[aviso] oEmbed de YouTube no respondió: {exc}")
    print(f"[aviso] El vídeo {video_id} ya no está entre los últimos del canal.")
    return None


# Artículos patrocinados o de publicidad (p. ej. dexerto.com/sponsored/…): nunca se publican
_PATROCINADO_RE = re.compile(r"/(sponsored|partner(-content)?|promoted|patrocinado|publirreportaje|advertorial)/", re.I)


def obtener_noticias(config: dict) -> list[Noticia]:
    """Lee todas las fuentes. Si una falla, se registra y se sigue con las demás."""
    max_horas = config["publicacion"]["max_horas_antiguedad"]
    excluir = [p.lower() for p in config.get("excluir_si_contiene", [])]
    todas: list[Noticia] = []

    def leer(fuente):
        try:
            return _leer_fuente(fuente["nombre"], fuente["url"])
        except Exception as exc:  # una fuente caída no debe parar el bot
            print(f"[aviso] No se pudo leer {fuente['nombre']}: {exc}")
            return []

    # Todas las fuentes a la vez (antes, una detrás de otra): mismo resultado, mucho menos tiempo
    with ThreadPoolExecutor(max_workers=10) as pool:
        for lote in pool.map(leer, config["fuentes"]):
            todas.extend(lote)

    filtradas = [
        n for n in todas
        if 0 <= n.horas <= max_horas
        and not any(p in n.titulo.lower() for p in excluir)
        and not _PATROCINADO_RE.search(n.url or "")
    ]
    filtradas.sort(key=lambda n: n.publicada_ts, reverse=True)
    print(f"[info] {len(todas)} noticias leídas, {len(filtradas)} recientes y válidas.")
    return filtradas
