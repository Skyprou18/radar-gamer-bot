"""Busca el tráiler OFICIAL de un juego en la tienda de Steam (material promocional público).

Usa la API pública de la tienda de Steam (sin claves). Devuelve la emisión HLS del tráiler,
que ffmpeg puede leer directamente.
"""
from __future__ import annotations

import requests

from .video import _tokens

H = {"User-Agent": "Mozilla/5.0 (compatible; GamingNewsBot/1.0)"}
_CON_TEXTO = ("pc trailer", "pc features", "specs", "features trailer", "dlss", "rtx", "performance",
              "accolade", "review", "press", "comparison", "benchmark", "ray tracing", "rendimiento")
_COLETILLAS = {"edition", "remastered", "remake", "definitive", "deluxe", "digital", "standard", "goty",
               "year", "game", "complete", "collection", "enhanced", "director", "cut", "ultimate",
               "anniversary", "trilogy", "reloaded", "retold", "hd", "classic", "version"}
# Palabras normales de titular que pueden ir detrás del nombre del juego (no son parte del nombre)
_PALABRAS_COMUNES = set("""
is are was were be has have had gets got get will would could can may might does did do just now finally
officially already still also not no new more most first last next coming comes arrives launches launch
launched release released releases date dates update updates updated patch season seasons dlc expansion
trailer teaser gameplay review reviews preview hands interview players player fans community fan sales sold
announced announces announcement reveal revealed reveals shows showcase confirms confirmed confirm leak
leaked leaks rumor rumour report reportedly says said adds added getting gives brings returns celebrates
hits reaches tops breaks beats free sale discount price pc ps5 ps4 xbox switch nintendo steam console
consoles developer developers dev devs studio director creator boss maker for and with from the that this
these those who why how what when where after before over into onto about against during
celebra llega llegan anuncia anunciado anunciada confirma confirmado confirmada recibe recibira tendra
tiene suma supera estrena lanza lanzamiento fecha actualizacion temporada nuevo nueva nuevos nuevas ya
por para con sin sobre desde hasta segun tras que como cuando donde jugadores comunidad gratis precio
oferta rebaja ventas vende vendio tráiler trailer avance analisis revela revelado filtra filtrado
filtracion rumor podria podra sera fue es son esta estan muestra presenta regresa vuelve celebra
chapter chapters capitulo champions championship championships worlds world cup tournament esports event
events evento mode modes modo map maps mapa ranked competitive battle pass skin skins collab collaboration
crossover festival live servers server account accounts ban bans banned cheat cheaters cheating hack
item items shop store tienda character characters personaje personajes hero heroes agent agents champion
operator operators weapon weapons arma armas creator creators streamer streamers youtuber pro pros team
teams equipo movie film show anime series serie netflix leak leaks fecha dia day week weekend month year
""".split())
_NO_JUEGO = ("soundtrack", "demo", "dlc", "season pass", "artbook", "pack", "bundle", "edition upgrade")


def buscar_trailer(nombre_juego: str) -> dict | None:
    """{'juego', 'trailer', 'url'} del tráiler más reciente del juego, o None si no está en Steam."""
    ficha = buscar_juego(nombre_juego)
    return ficha if ficha and ficha.get("url") else None


def _siguiente_palabra(titulo: str, nombre_juego: str) -> str | None:
    """Palabra del titular que va JUSTO DESPUÉS del nombre del juego, si parece parte del nombre
    ("Panzer Dragoon Zwei Remake…" → "zwei"; "GTA 6" → "6"). None si es una palabra normal del titular."""
    import re
    import unicodedata

    def norm(p: str) -> str:
        return unicodedata.normalize("NFKD", p.lower()).encode("ascii", "ignore").decode()
    palabras = re.findall(r"[\wÁÉÍÓÚÜÑáéíóúüñ]+", titulo or "")
    nombre = [norm(p) for p in re.findall(r"[\wÁÉÍÓÚÜÑáéíóúüñ]+", nombre_juego or "")]
    if not nombre:
        return None
    for i in range(len(palabras) - len(nombre)):
        if [norm(p) for p in palabras[i:i + len(nombre)]] == nombre:
            sig = palabras[i + len(nombre)]
            n = norm(sig)
            if re.fullmatch(r"\d+|[ivx]{1,4}", n):
                return n  # número de entrega: 2, 4, II, IV…
            if sig[:1].isupper() and n not in _PALABRAS_COMUNES and n not in _COLETILLAS and len(n) > 2:
                return n
            return None
    return None


def buscar_juego(nombre_juego: str, titulo: str | None = None) -> dict | None:
    """Ficha del juego en Steam: {'juego', 'trailer', 'url' (tráiler o None), 'capturas' [urls]}.
    Con `titulo` (el de la noticia) se evita el tráiler de otra entrega: si el titular dice
    "Panzer Dragoon Zwei" y Steam solo tiene "Panzer Dragoon: Remake", no se usa."""
    sig = _siguiente_palabra(titulo, nombre_juego) if titulo else None
    if sig:
        # Mejor buscar directamente el nombre completo (ej. "Panzer Dragoon Zwei")
        completo = buscar_juego(f"{nombre_juego} {sig}")
        if completo:
            return completo
        print(f"[info] Steam: la noticia habla de '{nombre_juego} {sig}' y Steam no lo tiene; "
              "no se usa el tráiler de otra entrega.")
        return None
    claves = {t for t in _tokens(nombre_juego) if not t.isdigit()}
    if not claves:
        return None
    try:
        busqueda = requests.get("https://store.steampowered.com/api/storesearch/",
                                params={"term": nombre_juego, "l": "spanish", "cc": "ES"},
                                headers=H, timeout=20).json()
    except (requests.RequestException, ValueError):
        return None
    for item in busqueda.get("items", [])[:5]:
        nombre = item.get("name", "")
        if any(p in nombre.lower() for p in _NO_JUEGO):
            continue
        if not claves <= _tokens(nombre):  # el juego de Steam debe contener el nombre buscado
            continue
        # …y no ser OTRO juego que solo lo menciona: "Ruined King: A League of Legends Story" no es
        # League of Legends. Se permite como mucho 1 palabra de más (BioShock → BioShock Infinite),
        # sin contar coletillas de edición ("Remastered", "Definitive Edition"…).
        extra = {t for t in _tokens(nombre) - claves if not t.isdigit() and t not in _COLETILLAS}
        if len(extra) > 1:
            continue
        try:
            datos = requests.get("https://store.steampowered.com/api/appdetails",
                                 params={"appids": item["id"], "l": "spanish"}, headers=H,
                                 timeout=20).json()[str(item["id"])]
        except (requests.RequestException, ValueError, KeyError):
            continue
        ficha = datos.get("data") or {}
        capturas = [s.get("path_full") for s in ficha.get("screenshots") or [] if s.get("path_full")]
        peliculas = ficha.get("movies") or []
        # Preferimos los que se llaman "trailer" (Steam los ordena del más destacado al menos), y dejamos
        # para el final los de especificaciones de PC / premios / reseñas: van llenos de texto en pantalla
        # (DLSS, FPS, notas de la prensa) que choca con nuestros subtítulos.
        def _orden(m: dict) -> tuple[bool, bool]:
            nombre = m.get("name", "").lower()
            texto = any(p in nombre for p in _CON_TEXTO)
            return texto, "trailer" not in nombre
        peliculas.sort(key=_orden)
        for m in peliculas:
            url = m.get("hls_h264") or (m.get("mp4") or {}).get("max")
            if url:
                return {"juego": nombre, "trailer": m.get("name", ""), "url": url, "capturas": capturas}
        if capturas:
            return {"juego": nombre, "trailer": "", "url": None, "capturas": capturas}
    return None
