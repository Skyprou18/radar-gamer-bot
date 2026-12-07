"""Vídeos del USUARIO en Google Drive ("Reels para Facebook/<Franquicia>/<Juego>") como fondo de los reels.

Es el primer escalón de la cascada de vídeo (material propio = original, lo que más premia Meta):
  1. la carpeta del juego exacto de la noticia ("GTA 6");
  2. si no tiene vídeos, "<Franquicia> General" u otra carpeta de la misma franquicia;
  3. si no hay nada, el bot sigue como siempre (tráiler oficial de Steam/Xbox, fotos…).

Reglas: el mismo clip no se repite en 24 h (estado.json → "clips_drive"); el bot NUNCA sube ni busca vídeos,
solo usa los que el usuario metió. El vídeo se monta entero y panorámico (reel._ENCAJE_VIDEO).
Necesita los secretos GDRIVE_SA_JSON y GDRIVE_CARPETA_REELS (ver bot/carpetas.py); sin ellos no hace nada.
"""
from __future__ import annotations

import random
import re
import time
import unicodedata
from pathlib import Path

API = "https://www.googleapis.com/drive/v3/files"
MAX_BYTES = 400 * 1024 * 1024        # vídeos de más de 400 MB no se descargan (tardarían demasiado)
_ROMANOS = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10"}
_CACHE: dict = {}
ULTIMO: str | None = None   # id del clip usado en el reel de esta ejecución (state.registrar lo apunta)


def _tokens(texto: str) -> set[str]:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return {_ROMANOS.get(p, p) for p in re.findall(r"[a-z0-9]+", t)}


def _arbol(sesion, raiz: str) -> tuple[dict, dict]:
    """Carpetas {id: {nombre, padre}} y vídeos {id_carpeta: [vídeos]} bajo la carpeta raíz."""
    if _CACHE.get("raiz") == raiz:
        return _CACHE["carpetas"], _CACHE["videos"]
    carpetas, videos, pendientes = {}, {}, [raiz]
    while pendientes and len(carpetas) < 500:
        padre = pendientes.pop()
        token = None
        while True:
            r = sesion.get(API, timeout=30, params={
                "q": f"'{padre}' in parents and trashed = false", "pageSize": 200, "pageToken": token or "",
                "fields": "nextPageToken,files(id,name,mimeType,size)",
                "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}).json()
            for f in r.get("files", []):
                if f["mimeType"] == "application/vnd.google-apps.folder":
                    carpetas[f["id"]] = {"nombre": f["name"], "padre": padre}
                    pendientes.append(f["id"])
                elif f["mimeType"].startswith("video/") and int(f.get("size") or 0) <= MAX_BYTES:
                    videos.setdefault(padre, []).append(f)
            token = r.get("nextPageToken")
            if not token:
                break
    _CACHE.update(raiz=raiz, carpetas=carpetas, videos=videos)
    return carpetas, videos


def _en_arbol(cid: str, carpetas: dict, videos: dict) -> list:
    """Vídeos de una carpeta y de todas sus subcarpetas."""
    res = list(videos.get(cid, []))
    for hijo, c in carpetas.items():
        if c["padre"] == cid:
            res += _en_arbol(hijo, carpetas, videos)
    return res


# Palabras que pueden ir tras el nombre de la saga sin señalar OTRA entrega ("Resident Evil recibe…")
_NEUTRAS = {"de", "del", "la", "el", "los", "las", "y", "e", "en", "con", "para", "por", "que", "se", "su", "sus",
            "a", "al", "un", "una", "es", "ya", "no", "o", "lo", "como", "sobre", "tras", "sin", "mas", "pero",
            "the", "of", "and", "game", "games", "juego", "juegos", "saga", "serie", "franquicia", "fans", "nuevo",
            "nueva", "nuevos", "trailer", "tráiler", "anuncio", "anuncia", "llega", "llegara", "recibe", "tendra",
            "tiene", "celebra", "cumple", "anos", "aniversario", "pelicula", "serie", "general"}
_GENERICAS_JUEGO = {"the", "of", "part", "remastered", "edition", "enhanced", "definitive", "game", "year", "ii", "2"}


def _juego_del_archivo(nombre: str) -> set[str]:
    """Tokens del juego real de un vídeo de la biblioteca (oficial_steam__resident-evil-requiem__x.mp4)."""
    partes = nombre.split("__")
    return _tokens(partes[1].replace("-", " ")) if nombre.startswith("oficial_") and len(partes) >= 3 else set()


def _otra_entrega(texto: str, saga: set[str], video: str, juego_carpeta: set[str] | None = None) -> bool:
    """True si el vídeo es de un juego concreto de la saga y la noticia habla de OTRO juego de esa saga.
    Ej.: vídeo de RE Requiem + noticia "Resident Evil Code Veronica remake" → True (no se usa).
    juego_carpeta: para vídeos sin etiqueta dentro de la carpeta de un juego concreto (el juego = la carpeta)."""
    juego = _juego_del_archivo(video) or (juego_carpeta or set())
    distintivos = juego - saga - _GENERICAS_JUEGO
    if not distintivos:
        return False   # vídeo genérico de la saga (o grabado por el usuario sin etiqueta)
    palabras_lista = [
        _ROMANOS.get(p, p) for p in re.findall(
            r"[a-z0-9]+", unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower())]
    if not saga & set(palabras_lista):
        return True       # la noticia ni nombra la saga: un vídeo de un juego concreto sería un invento
    # Primero: ¿nombra OTRA entrega ("Resident Evil Veronica", "Resident Evil 4")? Entonces no, aunque la
    # noticia mencione de pasada el juego del vídeo ("…por el feedback de Requiem").
    # Manda la PRIMERA vez que se nombra una entrega concreta (normalmente el titular): "GTA 6 … como en
    # GTA V" es de GTA 6; "Resident Evil Veronica … por Requiem" es de Veronica.
    n = len(saga)
    for i in range(len(palabras_lista) - n):
        if set(palabras_lista[i:i + n]) == saga:
            siguiente = palabras_lista[i + n]
            if siguiente not in _NEUTRAS and siguiente not in saga:
                return siguiente not in distintivos
    return False


def _de_otro_juego(texto: str, video: str) -> bool:
    """Para noticias de un juego concreto (carpeta exacta sin vídeos libres): el vídeo de la General solo vale
    si es de ese mismo juego o es genérico."""
    distintivos = _juego_del_archivo(video) - _GENERICAS_JUEGO
    return bool(distintivos) and not (distintivos & _tokens(texto))


def _usados_recientes() -> set[str]:
    try:
        from . import state
        limite = time.time() - 86400
        return {x["id"] for x in state.cargar().get("clips_drive", []) if x.get("ts", 0) >= limite}
    except Exception:
        return set()


def elegir(texto_noticia: str, carpeta_datos: Path) -> dict | None:
    """Ficha como la de un tráiler ({'juego', 'trailer', 'url', 'capturas'}) con un vídeo del usuario que
    encaje con la noticia, ya descargado; o None."""
    global ULTIMO
    from .carpetas import _drive_servicio
    sesion, raiz = _drive_servicio()
    if not sesion:
        return None
    try:
        carpetas, videos = _arbol(sesion, raiz)
    except Exception as exc:
        print(f"[aviso] Vídeos de Drive: no se pudo leer la carpeta ({exc.__class__.__name__}).")
        return None
    if not videos:
        return None
    palabras = _tokens(texto_noticia)
    # Carpetas cuyo nombre (sin "General") sale entero en la noticia; las más concretas primero
    encajan = []
    for cid, c in carpetas.items():
        nombre = _tokens(c["nombre"]) - {"general"}
        if nombre and nombre <= palabras:
            encajan.append((len(nombre), "general" not in _tokens(c["nombre"]), cid))
    usados = _usados_recientes()
    if not encajan:
        return None
    # Solo la carpeta que MEJOR encaja (si la noticia de GTA nombra a Zelda de pasada, nada de Zelda):
    # 1) esa carpeta (con sus subcarpetas); 2) la "<Franquicia> General"; 3) si la carpeta es la franquicia
    #    misma (p. ej. "Nintendo"), cualquier vídeo de dentro.
    for _n, _no_general, cid in sorted(encajan, reverse=True)[:1]:
        es_franquicia = carpetas[cid]["padre"] not in carpetas
        franquicia = cid if es_franquicia else carpetas[cid]["padre"]
        generales = [v for k, c in carpetas.items() if c["padre"] == franquicia and "general" in _tokens(c["nombre"])
                     for v in videos.get(k, [])]
        grupos = ([generales, _en_arbol(cid, carpetas, videos)] if es_franquicia
                  else [_en_arbol(cid, carpetas, videos), generales])
        saga = _tokens(carpetas[franquicia]["nombre"]) - {"general"}
        exacta = not es_franquicia and "general" not in _tokens(carpetas[cid]["nombre"])
        for grupo in grupos:
            libres = [v for v in grupo if v["id"] not in usados]
            # Nunca el vídeo de OTRA entrega de la saga (RE Requiem ≠ RE Code Veronica), ni aunque la noticia
            # mencione de pasada el juego del vídeo y por eso haya encajado su carpeta.
            juego_carpeta = _tokens(carpetas[cid]["nombre"]) if exacta and grupo is not generales else None
            descartados = [v for v in libres
                           if _otra_entrega(texto_noticia, saga, v["name"], juego_carpeta)
                           or (exacta and grupo is generales and _de_otro_juego(texto_noticia, v["name"]))]
            if descartados:
                print(f"[info] Vídeos de Drive: {len(descartados)} descartados por ser de otro juego de la saga.")
            libres = [v for v in libres if v not in descartados]
            if not libres:
                continue
            v = random.choice(libres)
            destino = carpeta_datos / f"drive_{v['id']}{Path(v['name']).suffix or '.mp4'}"
            try:
                with sesion.get(f"{API}/{v['id']}", params={"alt": "media", "supportsAllDrives": "true"},
                                stream=True, timeout=300) as r:
                    r.raise_for_status()
                    with open(destino, "wb") as fh:
                        for trozo in r.iter_content(1 << 20):
                            fh.write(trozo)
            except Exception as exc:
                print(f"[aviso] Vídeos de Drive: no se pudo descargar {v['name']} ({exc.__class__.__name__}).")
                continue
            ULTIMO = v["id"]
            oficial = v["name"].startswith("oficial_")  # de la biblioteca oficial (tiendas), no grabado por ti
            origen = "vídeo oficial (biblioteca de Drive)" if oficial else "vídeo TUYO de Drive"
            print(f"[info] {origen[0].upper() + origen[1:]} para el reel: {carpetas[cid]['nombre']} / {v['name']}")
            return {"juego": carpetas[cid]["nombre"], "trailer": f"{origen}: {v['name']}",
                    "url": str(destino), "capturas": [], "video_propio": not oficial}
    return None
