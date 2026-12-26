"""Punto de entrada: busca noticias, redacta una publicación y la publica.

Uso:
    python -m bot.main              # ejecución normal (publica 1 noticia)
    python -m bot.main --prueba     # redacta pero NO publica (para probar)
    python -m bot.main --comprobar  # solo verifica el token de Facebook
"""
from __future__ import annotations

import argparse
import os
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

import yaml

from . import crecimiento, facebook, imagen, instagram, montaje, sources, state, steam, video, writer, xbox
from . import reel as reel_voz
from . import borrador, comunidad, pagina, revisor


_CINE_URL = re.compile(r"/(hobbycine|cine|peliculas?|series|tv|television|movies?|film|films|"
                       r"entertainment|anime)(/|-)", re.I)
_CINE_TEXTO = re.compile(r"\b(pel[ií]culas?|film|movie|serie de tv|tv series|temporada \d+ de la serie|"
                         r"live[- ]action|lucasfilm|hbo|disney\+|prime video|taquilla|box office|"
                         r"estreno en cines)(?!\w)", re.I)


def es_cine_o_serie(noticia) -> bool:
    """True si la noticia trata de una película o serie (aunque comparta nombre con un juego)."""
    return bool(_CINE_URL.search(noticia.url or "")
                or _CINE_TEXTO.search(f"{noticia.titulo} {getattr(noticia, 'resumen', '') or ''}"))


_NO_SON_JUEGOS = set("""rockstar|rockstar games|nintendo|sony|playstation|ps5|ps4|xbox|microsoft|xbox game pass|
game pass|steam|valve|epic|epic games|ubisoft|ea|electronic arts|activision|blizzard|bethesda|capcom|sega|
square enix|bandai namco|konami|riot|riot games|cd projekt|cd projekt red|naughty dog|insomniac|bungie|
santa monica studio|from software|fromsoftware|nintendo switch|nintendo switch 2|switch 2|switch|pc|
steam deck|twitch|kick|youtube|tiktok|netflix|disney|marvel|dc|lucasfilm|warner bros|warner bros. games|
take-two|embracer|tencent|netease|xbox series x|xbox series|ps plus|playstation plus|game awards|
the game awards|summer game fest|gamescom|e3|state of play|nintendo direct|xbox showcase|arkane|
absurd ventures|smilegate|undead labs|bioware|respawn|infinity ward|treyarch|mojang|epic games store"""
                     .replace("\n", "").split("|"))


def _ficha_steam(config: dict, juego: str, noticia=None):
    """Tráiler y capturas oficiales de Steam: solo en páginas de videojuegos (steam: true) y nunca en
    noticias de cine o series (Star Wars: Starfighter, la película, sacó el tráiler de un juego de 2001)."""
    if not juego or not config.get("steam", True):
        return None
    cine = noticia is not None and es_cine_o_serie(noticia)
    # 0) Vídeo PROPIO del usuario en Drive (Reels para Facebook/<Franquicia>/<Juego>): lo más original.
    #    Tráileres de películas (08/12/2026, decisión del usuario): solo los puestos a mano en Drive con
    #    nombre "oficial_cine__<pelicula>__…"; nunca salen en noticias de juegos ni al revés.
    try:
        from . import videos_drive
        propio = videos_drive.elegir(f"{juego} {noticia.titulo if noticia is not None else ''}",
                                     pagina.datos_dir())
        # Un tráiler de cine solo encaja si la noticia nombra la película ENTERA (nombre de su carpeta), así
        # que vale aunque la noticia no parezca "de cine"; en noticias de cine, nunca vídeos de juegos.
        # (oficial_vigia__ = tráiler que bajó el vigía para ESTA noticia: vale sea de cine o de juego)
        if propio and (not cine or any(m in str(propio.get("trailer")) for m in ("oficial_cine__", "oficial_vigia__"))):
            return propio
        if propio:
            videos_drive.ULTIMO = None  # descartado: no cuenta como usado
    except Exception as exc:
        print(f"[aviso] Vídeos de Drive: {str(exc)[:120]}")
    if cine:
        print("[info] Noticia de cine/series: no se busca tráiler en Steam (sería de otro producto).")
        return None
    streamers = {" ".join(str(s).lower().split()) for s in config.get("streamers_masivos", [])}
    if " ".join(juego.lower().split()) in streamers:
        # "Ninja" (el streamer) encontró en Steam el tráiler de Ninja Gaiden 4 (06/12/2026): con un streamer
        # nunca se busca tráiler de juego; se usa un clip suyo de Twitch o, si no hay, las fotos.
        print(f"[info] '{juego}' es un streamer: no se busca tráiler de juego.")
        from . import reel_respaldo
        return reel_respaldo.clip_de_streamer(juego)
    if " ".join(juego.lower().replace("’", "'").split()) in _NO_SON_JUEGOS:
        # "Rockstar" encontró en Steam "Santa Rockstar" (un juego musical de Papá Noel) para una noticia
        # de Dan Houser: el nombre de una compañía o plataforma nunca da el tráiler correcto
        print(f"[info] '{juego}' es una compañía o plataforma, no un juego: no se busca tráiler.")
        return None
    titulo = noticia.titulo if noticia is not None else None
    ficha = steam.buscar_juego(juego, titulo)
    if ficha and ficha.get("url"):
        return ficha
    # No está en Steam (o no tiene tráiler): tienda de Xbox (Fortnite, Valorant, Forza, Halo…)
    try:
        otra = xbox.buscar_juego(juego, titulo)
    except Exception as exc:
        print(f"[aviso] Tienda de Xbox no disponible ({exc.__class__.__name__}).")
        otra = None
    if otra and otra.get("url"):
        print(f"[info] Tráiler oficial de la tienda de Xbox: {otra['juego']} — {otra['trailer']}")
        if ficha:  # se suman las capturas de las dos tiendas
            otra["capturas"] = (otra.get("capturas") or []) + (ficha.get("capturas") or [])
        return otra
    if ficha or otra:
        base = dict(ficha or otra)
        base["capturas"] = ((ficha or {}).get("capturas") or []) + ((otra or {}).get("capturas") or [])
        return base
    return None


def _fotos_candidatas(post: dict, candidatas: list, config: dict | None = None):
    """Fotos posibles para el post, por orden: la de la noticia, la de otros medios que cuentan lo mismo
    y capturas oficiales de Steam del juego."""
    noticia = post["noticia"]
    yield imagen.obtener_foto(noticia.imagen, noticia.url)
    claves = crecimiento._tokens(noticia.titulo)
    for n in candidatas:
        if n is not noticia and n.fuente != noticia.fuente and len(claves & crecimiento._tokens(n.titulo)) >= 3:
            yield imagen.obtener_foto(n.imagen, n.url)
    juego = (post.get("destacar") or [""])[0]
    ficha = _ficha_steam(config or {}, juego, noticia)
    for url in (ficha or {}).get("capturas", [])[:2]:
        yield reel_voz._abrir(url)
    # Fotograma del vídeo oficial / de Drive del MISMO juego: siempre es del juego correcto
    if (ficha or {}).get("url"):
        yield _fotograma(ficha["url"])
    # Sin foto propia: una foto GENÉRICA del tema (noticia de Sonic sin imágenes → una imagen de Sonic),
    # nunca el fondo de la marca si se puede evitar. Primero Wikipedia (es del juego seguro); las fotos de
    # OTRAS noticias solo si cuentan casi lo mismo: con solo compartir "Fortnite" salió la foto de otra
    # noticia (un tipo con una Coca-Cola) en un reel de Fortnite.
    urls, otras = _fotos_genericas(juego or noticia.titulo, config or {}, excluir=noticia)
    for url in urls[:2]:
        yield reel_voz._abrir(url)
    for n in otras[:5]:
        if len(claves & crecimiento._tokens(n.titulo)) >= 3:
            yield imagen.obtener_foto(n.imagen, n.url)


def _fotograma(url: str):
    """Un fotograma (segundo ~12) de un vídeo local o remoto, como imagen; None si no se puede."""
    import tempfile
    from PIL import Image as _Image
    from . import reel as _reel
    destino = Path(tempfile.mkstemp(suffix=".jpg")[1])
    for segundo in ("12", "4"):
        try:
            _reel._ffmpeg("-ss", segundo, "-i", str(url), "-frames:v", "1", "-q:v", "2", str(destino), timeout=90)
            if destino.exists() and destino.stat().st_size > 5000:
                with _Image.open(destino) as img:
                    return img.convert("RGB")
        except Exception:
            continue
    return None


_TODAS: list = []


def _fotos_genericas(tema: str, config: dict, excluir=None) -> tuple[list[str], list]:
    """Fotos del juego/personaje aunque no sean de ESTA noticia: (urls de Wikipedia, otras noticias de las
    fuentes que hablan de lo mismo). Se usan para posts, historias y reels sin foto propia."""
    import requests as _rq
    claves = [p for p in _normalizar(tema).split() if len(p) > 2 and p not in ("the", "los", "las", "del")]
    if not claves:
        return [], []
    if not _TODAS:
        try:
            _TODAS.extend(sources.obtener_noticias({**config, "publicacion": {
                **config.get("publicacion", {}), "max_horas_antiguedad": 72}}))
        except Exception:
            pass
    otras = [n for n in _TODAS if n is not excluir and n.url != getattr(excluir, "url", None)
             and all(c in _normalizar(n.titulo) for c in claves[:2])]
    urls = []
    for lang, extra in (("es", " videojuego"), ("en", " video game"), ("es", "")):
        try:
            r = _rq.get(f"https://{lang}.wikipedia.org/w/api.php", timeout=15, headers={"User-Agent": sources.USER_AGENT},
                        params={"action": "query", "generator": "search", "gsrsearch": tema + extra, "gsrlimit": 3,
                                "prop": "pageimages", "piprop": "original", "format": "json"}).json()
            paginas = sorted((r.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
            for p in paginas:
                src = (p.get("original") or {}).get("source", "")
                titulo_pag = _normalizar(p.get("title", ""))
                if not any(c in titulo_pag for c in claves if len(c) > 3):
                    continue  # "Iron Man" no puede dar la foto de la página de "War Machine"
                ruta = src.split("?")[0].lower()
                if src and not ruta.endswith(".svg") and "logo" not in ruta and src not in urls:
                    urls.append(src)
        except Exception:
            continue
        if urls:
            break
    if urls or otras:
        print(f"[info] Fotos genéricas de '{tema}': {len(otras)} de otras noticias, {len(urls)} de Wikipedia.")
    return urls, otras


def _siguiente_foto_limpia(fotos, config: dict, max_revisiones: int = 4):
    """Primera foto válida SIN marcas de agua ni logos de otras páginas (según el revisor visual)."""
    for foto in fotos:
        if foto is None:
            continue
        res = revisor.revisar_foto(config, foto)
        if res and res.get("marca_agua"):
            print(f"[info] Revisor visual: foto descartada por marca de agua ({res.get('detalle') or 'otra página'}).")
            max_revisiones -= 1
            if max_revisiones <= 0:
                return None
            continue
        return foto
    return None


def _toca_reel(post: dict, estado: dict, config: dict) -> bool:
    """Reel con voz: siempre si la noticia es de vídeo; si no, cuando las últimas publicaciones del muro
    fueron imágenes (con reels.cada = 2, se alterna imagen / reel)."""
    if post.get("video"):
        return True
    cada = int((config.get("reels") or {}).get("cada", 2))
    if cada <= 1:
        return True
    muro = [p for p in estado["publicadas"] if not str(p.get("facebook_id") or "").startswith("historia:")]
    ultimas = [p.get("formato", "imagen") for p in muro[-(cada - 1):]]
    return len(ultimas) == cada - 1 and all(f in ("imagen", "galería") for f in ultimas)

RAIZ = Path(__file__).resolve().parent.parent
MAX_CANDIDATAS = 25

# "Solo reel": si una noticia no da para un Reel de calidad, se prueba con otra (máx. INTENTOS_REEL)
SIN_REEL = 3                # código interno de main(): "esta noticia no dio Reel"
INTENTOS_REEL = 3            # noticias probadas; si ninguna da reel, entra bot/reel_respaldo.py
_TODO_SIN_REEL: list = []    # modo Todo: la noticia no dio reel → después sale uno de respaldo
_SIN_REEL: set[str] = set()  # noticias ya probadas sin éxito en esta ejecución
_CACHE: dict = {}            # crecimiento/tendencias del primer intento (no se repiten)


def _normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar temas ("Pokémon" = "pokemon")."""
    return unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode().strip()


def _aparece(palabra: str, texto: str) -> bool:
    import re
    return re.search(rf"(?<![a-z0-9]){re.escape(palabra)}(?![a-z0-9])", texto) is not None


def es_grande(titulo: str, config: dict) -> bool:
    """¿El título nombra un juego, saga o streamer MASIVO? (las consolas y palabras como "twitch" no cuentan)."""
    fuera = {_normalizar(x) for x in config.get("marcas_masivas") or []} | {"twitch", "streamer", "youtuber", "tiktoker"}
    nombres = (list(config.get("juegos_masivos") or []) + list(config.get("streamers_masivos") or [])
               + list((config.get("vigia") or {}).get("franquicias") or []))
    norm = _normalizar(titulo)
    return any(_aparece(x, norm) for x in map(_normalizar, nombres) if x not in fuera)


def _tema(texto: str, config: dict) -> str | None:
    """El streamer o juego masivo protagonista ("gta", "ibai"…), para aprender qué temas funcionan."""
    norm = _normalizar(texto)
    nombres = config.get("streamers_masivos", []) + config.get("juegos_masivos", [])
    return next((_normalizar(x) for x in nombres if _aparece(_normalizar(x), norm)), None)


def _ordenar_por_masividad(candidatas: list, config: dict, tendencias: list | None = None,
                           ganadores: list | None = None) -> list:
    """Pone primero las noticias más prometedoras:
    streamer mainstream (+3), juego masivo (+2), consola (+1), en tendencia en Google (+4),
    cubierta por varios medios (+1 por medio, máx. +3), tema que mejor funciona en la página (+2).
    El orden es estable: a igual puntuación, se mantiene."""
    aparece = _aparece
    streamers = [_normalizar(s) for s in config.get("streamers_masivos", [])]
    juegos = [_normalizar(j) for j in config.get("juegos_masivos", [])]
    marcas = [_normalizar(m) for m in config.get("marcas_masivas", [])]
    geek = [_normalizar(g) for g in config.get("geek_masivo", [])]
    tendencias, ganadores = tendencias or [], ganadores or []
    medios = crecimiento.cobertura(candidatas)
    calientes = []

    def puntos(n) -> int:
        titulo, resumen = _normalizar(n.titulo), _normalizar(n.resumen)
        p = 0
        if any(aparece(s, titulo) for s in streamers):
            p += 3
        elif any(aparece(s, resumen) for s in streamers):
            p += 1
        if any(aparece(j, titulo) for j in juegos):
            p += 2
        elif any(aparece(j, resumen) for j in juegos):
            p += 1
        if any(aparece(m, titulo) for m in marcas):
            p += 1
        geek_hit = any(aparece(g, titulo) or aparece(g, resumen) for g in geek)
        if geek_hit and config.get("_geek_permitido") and any(aparece(g, titulo) for g in geek):
            p += 1
        gamer = p > 0 or (geek_hit and config.get("_geek_permitido"))
        p += min(medios.get(id(n), 0), 3)
        if ganadores and _tema(n.titulo, config) in ganadores:
            p += 2
        # La tendencia solo suma si la noticia es claramente gamer (evita colar cine, deportes…)
        trend = crecimiento.en_tendencia(n.titulo, tendencias) if tendencias and gamer else None
        if trend:
            p += 4
            calientes.append((trend, n.titulo))
        return p

    tabla = {id(n): puntos(n) for n in candidatas}
    ordenadas = sorted(candidatas, key=lambda n: tabla[id(n)], reverse=True)
    for trend, titulo in calientes[:5]:
        print(f"[info] 🔥 En tendencia en Google ('{trend}'): {titulo}")

    # Variedad: máximo 2 noticias por juego/streamer arriba; las demás pasan al final
    vistas: dict[str, int] = {}
    arriba, abajo = [], []
    for n in ordenadas:
        titulo = _normalizar(n.titulo)
        clave = next((x for x in streamers + juegos if aparece(x, titulo)), None)
        if clave:
            vistas[clave] = vistas.get(clave, 0) + 1
            if vistas[clave] > 2:
                abajo.append(n)
                continue
        arriba.append(n)
    ordenadas = arriba + abajo
    masivas = sum(1 for n in ordenadas if tabla[id(n)] >= 2)
    print(f"[info] Noticias con streamers o juegos masivos: {masivas} de {len(ordenadas)}.")
    return ordenadas


def cargar_config() -> dict:
    """config.yaml (+ paginas/<página>.yaml si se publica en otra página que no es Radar Gamer)."""
    return pagina.cargar_config()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prueba", action="store_true", help="No publica, solo muestra el post")
    parser.add_argument("--comprobar", action="store_true", help="Verifica la conexión con Facebook")
    args = parser.parse_args()
    prueba = args.prueba or os.environ.get("MODO_PRUEBA", "").lower() in ("1", "true", "si", "sí")

    if args.comprobar:
        facebook.comprobar()
        return 0

    config = cargar_config()
    estado = state.cargar()
    vistos = state.ids_vistos(estado)

    # Cuota geek/otaku: como mucho 1 de cada "geek_cada" publicaciones del muro
    muro = [p for p in estado["publicadas"] if not str(p.get("facebook_id") or "").startswith("historia:")]
    cada = int(config.get("geek_cada", 4))
    config["_geek_permitido"] = not any(p.get("categoria") == "geek" for p in muro[-(cada - 1):])
    print(f"[info] Noticias geek/otaku {'permitidas' if config['_geek_permitido'] else 'en pausa'} en esta ejecución.")

    # Agente de Crecimiento: mide lo publicado, aprende qué funciona y mira las tendencias de hoy
    tendencias, ganadores = [], []
    if _CACHE:  # reintento de "solo reel": lo de crecimiento y comentarios ya se hizo en el primer intento
        tendencias, ganadores, config["_aprendizaje"] = _CACHE["tendencias"], _CACHE["ganadores"], _CACHE["pista"]
    else:
        _preparar(config, estado, prueba, tendencias, ganadores)
    return _publicar(config, estado, vistos, prueba, tendencias, ganadores)


def _preparar(config: dict, estado: dict, prueba: bool, tendencias: list, ganadores: list) -> None:
    """Agente de Crecimiento + community manager (una sola vez por ejecución)."""
    try:
        medidas = crecimiento.medir(estado)
        aprendido = crecimiento.aprender(estado)
        ganadores.extend(crecimiento.temas_ganadores(aprendido))
        config["_aprendizaje"] = crecimiento.pista_para_ia(aprendido)
        tendencias.extend(crecimiento.tendencias_google())
        print(f"[info] Crecimiento: {medidas} publicaciones medidas; temas ganadores: "
              f"{', '.join(ganadores) or 'aún sin datos'}; {len(tendencias)} tendencias de Google.")
        crecimiento.informe(estado, aprendido, tendencias, pagina.datos_dir() / "ultima_informe.txt",
                            nombre=config["pagina"]["nombre"])
        if not prueba:
            state.guardar(estado)
    except Exception as exc:
        print(f"[aviso] El Agente de Crecimiento falló ({exc}); se sigue publicando igual.")

    # Community manager: contesta (o da "me gusta") a los comentarios nuevos de los últimos posts.
    # En modo prueba solo enseña lo que contestaría, sin publicar nada.
    try:
        comunidad.atender(config, estado, prueba=prueba)
    except Exception as exc:
        print(f"[aviso] El community manager falló ({exc}); se sigue publicando igual.")
    # Carpetas vacías por juego/saga (local y Google Drive) para que el usuario meta sus vídeos a mano.
    # Sin IA y sin descargar nada; si falla, no afecta a la publicación.
    try:
        from . import carpetas
        carpetas.sincronizar(config, estado)
    except Exception as exc:
        print(f"[aviso] Carpetas por juego: {str(exc)[:120]}")
    _CACHE.update(tendencias=tendencias, ganadores=ganadores, pista=config.get("_aprendizaje", ""))


def _apertura_reel(config: dict, estado: dict, post: dict, hechos: str) -> None:
    """Cambia la primera frase del guion por una de 3 aperturas (pregunta / dato / visual), por turnos,
    y apunta cuál se usó (post["gancho_tipo"] → estado.json) para comparar la retención en el informe."""
    guion = str(post.get("guion") or "").strip()
    if not guion:
        return
    try:
        opciones = writer.aperturas_reel(config, post["titular"], hechos, guion)
    except Exception as exc:
        print(f"[aviso] Ganchos del reel: {exc.__class__.__name__}; se queda el gancho original.")
        return
    if not opciones:
        return
    usados = [p.get("gancho_tipo") for p in estado.get("publicadas", []) if p.get("gancho_tipo")]
    orden = list(writer.TIPOS_APERTURA)
    tipo = orden[len(usados) % len(orden)]
    fijo = (config.get("reels") or {}).get("gancho")  # 14/12: "visual" (5,4 s vistos, el que más retuvo)
    if fijo in opciones:
        tipo = fijo
    if tipo not in opciones:
        tipo = next(iter(opciones))
    import re as _re
    m = _re.match(r"\s*(.+?[.?!])\s+(.+)", guion, _re.S)
    resto = m.group(2) if m else guion
    post["guion"] = f"{opciones[tipo]} {resto}"
    post["gancho_tipo"] = tipo
    print(f"[info] Gancho del reel ({tipo}): {opciones[tipo]}  ·  otras: "
          + " | ".join(f"{t}: {f}" for t, f in opciones.items() if t != tipo))


_VACIAS = {"the", "of", "and", "for", "with", "una", "uno", "los", "las", "del", "con", "para", "por",
            "que", "sus", "les", "des", "and"}


def _por_tema(noticias: list, claves: list[str]) -> list:
    """Noticias del tema pedido, tolerando faltas ("Fornite" = Fortnite) y palabras que no salen en el
    titular ("sábado"): basta con que aparezcan al menos 2 de cada 3 palabras. Las mejores primero."""
    import difflib
    import re as _re

    # "Beyond the spider-verse" (04/12/2026) aceptó una noticia de Kirby: "beyond" + "the" (que además
    # se encontraba DENTRO de otras palabras) daban 2 de 3. Fuera las palabras vacías y solo palabras enteras.
    claves = [c for c in claves if c not in _VACIAS] or claves

    def esta(clave: str, palabras: set[str], texto: str) -> bool:
        if _re.search(rf"(?<![a-z0-9]){_re.escape(clave)}(?![a-z0-9])", texto):
            return True
        return len(clave) >= 4 and bool(difflib.get_close_matches(clave, palabras, n=1, cutoff=0.8))

    # 1-2 palabras clave: tienen que salir todas; 3 o más: al menos 2 de cada 3
    minimo = 1 if len(claves) <= 2 else 0.6
    puntuadas = []
    for n in noticias:
        texto = _normalizar(f"{n.titulo} {n.resumen}")
        palabras = set(texto.split())
        nota = sum(esta(c, palabras, texto) for c in claves) / len(claves)
        if nota >= minimo:
            puntuadas.append((nota, n))
    puntuadas.sort(key=lambda x: x[0], reverse=True)
    return [n for _, n in puntuadas]


def _publicar(config: dict, estado: dict, vistos, prueba: bool, tendencias: list, ganadores: list) -> int:
    """Elige la noticia, crea la imagen / Reel / historia y lo publica."""
    candidatas = [n for n in sources.obtener_noticias(config)
                  if n.id not in vistos and n.url not in vistos and n.url not in _SIN_REEL]

    # Botón "Temas a evitar": descarta en esta ejecución las noticias que mencionen esas palabras
    evitar = [_normalizar(t) for t in os.environ.get("EVITAR", "").split(",") if t.strip()]
    if evitar:
        antes = len(candidatas)
        candidatas = [n for n in candidatas
                      if not any(t in _normalizar(f"{n.titulo} {n.resumen}") for t in evitar)]
        print(f"[info] Temas a evitar: {', '.join(evitar)} → descartadas {antes - len(candidatas)} noticias.")

    # Botón "Tema exacto": solo noticias de ese tema (aunque ya se haya hablado de él hace poco)
    tema = os.environ.get("TEMA", "").strip()
    if tema.startswith("yt:"):
        # Vigía de tráilers: "yt:<vídeo>:<canal>" = la noticia es el vídeo oficial recién subido
        _, vid, canal_id = (tema.split(":") + ["", ""])[:3]
        nombre = next((c["nombre"] for c in (config.get("canales_youtube") or [])
                       + ((config.get("vigia") or {}).get("canales") or []) if c.get("id") == canal_id), "")
        n = sources.de_youtube(vid, canal_id, nombre)
        if not n:
            print("[aviso] Vigía: no se encontró el vídeo oficial. No se publica nada.")
            return 0
        print(f"[info] Vigía — ÚLTIMA HORA desde el canal oficial ({n.fuente}): {n.titulo}")
        # Premios, torneos, votaciones: el vídeo solo trae el título, NO el resultado. Se busca en Google
        # Noticias; si no aparece, el redactor sabe que no lo tiene y no puede prometerlo ni preguntarlo.
        if re.search(r"\b(best|winners?|awards?|results?|ganador|ganadores|premios?|gana)\b", n.titulo, re.I):
            extra = sources.buscar_tema(n.titulo, max_horas=24)[:3]
            if extra:
                n.resumen += "\n\nRESULTADO (de medios):\n" + "\n".join(f"- {e.titulo}: {e.resumen[:300]}" for e in extra)
                print(f"[info] Vigía: resultado buscado en medios ({len(extra)} noticias).")
            else:
                config["_sin_resultado"] = True
                print("[info] Vigía: no se encontró el resultado; el post no lo prometerá.")
        candidatas = [n]
        tema = ""
        config["_tema_manual"] = n.titulo
        config["_forzar"] = True
        config["_geek_permitido"] = True
        config["_ultima_hora"] = True
        # Consejo 08/12: el aviso ÚLTIMA HORA sale como POST (rápido); el reel lo lanza el PC con el tráiler
        # nuevo de verdad. Antes salían 2 reels del mismo tráiler en 7 min (uno con un tráiler viejo).
        if ((config.get("vigia") or {}).get("bajar_video", True)
                and not os.environ.get("QUE_PUBLICAR", "").lower().startswith("solo reel")):
            os.environ["SOLO_IMAGEN"] = "1"
    if tema:
        claves = [p for p in _normalizar(tema).split()
                  if (len(p) > 2 or p.isdigit()) and p not in _VACIAS] or [_normalizar(tema)]
        todas = sources.obtener_noticias(config)
        del_tema = _por_tema(todas, claves)
        nuevas = [n for n in del_tema if n.id not in vistos and n.url not in vistos]
        if not del_tema:
            # Noticias ya publicadas esta semana (ya no salen en el RSS): se pueden rehacer, p. ej. en
            # modo Todo para sacar el reel o la historia que faltó
            hace_7 = time.time() - 7 * 86400
            pasadas = [sources.Noticia(id=f"{p['url']}#de-nuevo", titulo=p.get("titulo_original") or p["titular"],
                                       resumen=p.get("titular", ""), url=p["url"], fuente=p.get("fuente", ""),
                                       publicada_ts=p.get("ts", time.time()), imagen=None)
                       for p in reversed(estado["publicadas"]) if p.get("url") and p.get("ts", 0) >= hace_7]
            vistas_url, unicas = set(), []
            for n in pasadas:
                if n.url not in vistas_url:
                    vistas_url.add(n.url)
                    unicas.append(n)
            del_tema = _por_tema(unicas, claves)[:3]
            nuevas = del_tema
            if del_tema:
                print(f"[info] Tema exacto '{tema}': encontrado entre lo publicado esta semana; se rehace "
                      f"({del_tema[0].titulo}).")
        if not del_tema:  # último recurso: Google Noticias (no siempre deja leer el artículo entero)
            del_tema = _por_tema(sources.buscar_tema(tema, claves), claves)
            nuevas = [n for n in del_tema if n.url not in vistos]
            print(f"[info] Tema exacto '{tema}': ni en las fuentes ni en lo publicado; Google Noticias da "
                  f"{len(del_tema)} noticia(s).")
        candidatas = nuevas or del_tema  # si todas ya se publicaron, se permite repetir: lo pidió el usuario
        print(f"[info] Tema exacto '{tema}': {len(candidatas)} noticia(s) candidatas.")
        if not candidatas:
            print(f"[aviso] No hay ninguna noticia reciente sobre '{tema}'. No se publica nada.")
            return 0
        config["_tema_manual"] = tema
        config["_forzar"] = True
        config["_geek_permitido"] = True  # el tema lo eligió el usuario: anime/series también valen

    # Botón "¿Qué publicar?": Noticia + historia (por defecto), Solo historia, Solo noticia, Solo reel
    # o Todo (post con imagen + reel + historia de la MISMA noticia)
    que = os.environ.get("QUE_PUBLICAR", "").strip().lower()
    todo = que.startswith("todo")
    solo_reel = "solo reel" in que
    hacer_post = "solo historia" not in que
    hacer_historia = ("solo noticia" not in que and not solo_reel
                      and config["publicacion"].get("historias", True))
    # 26/12/2026 (decisión del usuario): en el muro de Facebook solo reels, ninguna foto. Una publicación que iba
    # a salir con imagen se queda en su historia (igual que el botón "Solo historia").
    if (hacer_post and not solo_reel and not todo and not facebook.permite("foto", config)
            and (os.environ.get("SOLO_IMAGEN") == "1" or not (config.get("reels") or {}).get("en_posts", True))):
        print("[info] Facebook: solo reels en el muro (config facebook_formatos); no se publica la foto.")
        hacer_post = False
        if not hacer_historia:
            print("[info] Esta publicación era solo una foto: no hay nada que publicar.")
            return 0
    if not hacer_post:
        print("[info] Modo: solo historia (no se publica en el muro).")
    if solo_reel:
        print("[info] Modo: solo reel (Reel con voz, sin post con imagen ni historia).")
        config["_solo_reel"] = True
    if todo:
        print("[info] Modo: TODO (post con imagen + reel + historia de la misma noticia).")
        config["_solo_reel"] = True  # que la IA elija una noticia con material para el reel

    # Sin noticia válida para el reel → SIN_REEL (entra el respaldo). Antes (25/12) la franja se quedaba sin reel.
    sin_noticia = SIN_REEL if solo_reel and not config.get("_tema_manual") else 0
    if solo_reel and os.environ.get("REEL_SOLO_GRANDES") == "1" and not config.get("_tema_manual"):
        antes = len(candidatas)
        candidatas = [n for n in candidatas if es_grande(n.titulo, config)]
        print(f"[info] Reel solo de juegos grandes: {len(candidatas)} de {antes} noticias.")

    if prueba:
        # Las pruebas no se guardan en la memoria: para no ver siempre la misma noticia,
        # se barajan (entre noticias igual de masivas, el orden cambia en cada prueba).
        random.shuffle(candidatas)
    # Primero las noticias de streamers y juegos MASIVOS (búsqueda entre TODAS las noticias)
    candidatas = _ordenar_por_masividad(candidatas, config, tendencias, ganadores)
    candidatas = candidatas[:MAX_CANDIDATAS]
    if not candidatas:
        print("[info] No hay noticias nuevas. Nada que publicar.")
        return sin_noticia

    recientes = state.titulares_recientes(estado, config["publicacion"]["memoria_titulares"])
    if config.get("_tema_manual"):
        recientes = []  # tema elegido por el usuario: puede repetir algo ya publicado (p. ej. para sustituirlo)
    solo_con_foto = config["publicacion"].get("solo_con_foto", True)

    # Palabras clave de lo publicado en las últimas 24 h (y como mínimo las 12 últimas), para no repetir tema
    hace_24h = time.time() - 86400
    temas_recientes = [video._tokens(f"{p.get('titulo_original', '')} {p.get('titular', '')}")
                       for i, p in enumerate(estado["publicadas"])
                       if i >= len(estado["publicadas"]) - 12 or (p.get("ts") or 0) >= hace_24h]

    def repetido(p: dict) -> bool:
        claves = {t for t in video._tokens(f"{p['noticia'].titulo} {p['titular']}") if not t.isdigit()}
        return any(len(claves & t) >= 2 for t in temas_recientes)

    # Antes de preguntar a la IA, fuera las noticias de temas ya publicados (para no gastar sus intentos)
    antes = len(candidatas)
    frescas = [n for n in candidatas
               # mismo umbral (2) que repetido(): lo que luego se descartaría, ni se le ofrece a la IA
               if not any(len({t for t in video._tokens(n.titulo) if not t.isdigit()} & t) >= 2
                          for t in temas_recientes)]
    if frescas and not config.get("_tema_manual"):
        candidatas = frescas
        if len(frescas) < antes:
            print(f"[info] {antes - len(frescas)} noticias descartadas por repetir un tema ya publicado.")

    # Si la noticia elegida repite tema o no tiene foto real, la IA elige otra (máx. 6 veces)
    post, foto, fotos_gen = None, None, iter(())
    sin_foto, repetidas = [], []  # descartadas: último recurso para no quedarse NUNCA sin publicar
    for _ in range(6):
        post = writer.redactar(config, candidatas, recientes)
        if post is None and not config.get("_forzar"):
            # La IA quiso saltar: segundo intento obligándola a elegir la mejor disponible
            print("[info] La IA no quiso publicar; se le pide que elija la mejor noticia disponible.")
            config["_forzar"] = True
            post = writer.redactar(config, candidatas, recientes)
        if post is None:
            break
        if post.get("categoria") == "geek" and not config["_geek_permitido"] and not config.get("_tema_manual"):
            print(f"[info] Noticia geek descartada (ya hubo una hace poco): {post['noticia'].titulo}")
            candidatas = [n for n in candidatas if n is not post["noticia"]]
            post = None
            if not candidatas:
                break
            continue
        if repetido(post) and not config.get("_tema_manual"):
            print(f"[info] Tema ya publicado hace poco, se descarta: {post['noticia'].titulo}")
            repetidas.append(post)
            candidatas = [n for n in candidatas if n is not post["noticia"]]
            post = None
            if not candidatas:
                break
            continue
        if not solo_con_foto:
            break
        fotos_gen = _fotos_candidatas(post, candidatas, config)
        foto = _siguiente_foto_limpia(fotos_gen, config)
        if foto is not None:
            break
        print(f"[info] La noticia elegida no tiene foto válida (o solo con marcas de agua), se descarta: "
              f"{post['noticia'].titulo}")
        sin_foto.append(post)
        candidatas = [n for n in candidatas if n is not post["noticia"]]
        post = None
        if not candidatas:
            break
    sin_foto_limpia = False
    if post is None and sin_foto:
        # Último recurso 1: la mejor noticia que solo falló por la foto, con el fondo de Radar Gamer
        # (nunca con la foto rechazada: podía llevar marca de agua de otra página)
        post, foto, sin_foto_limpia = sin_foto[0], None, True
        print(f"[info] Para no quedarse sin publicar: se usa '{post['noticia'].titulo}' con el fondo de la marca.")
    elif post is None and repetidas:
        # Último recurso 2: un tema ya tocado, pero con otra noticia (otro ángulo) mejor que nada
        post = repetidas[0]
        fotos_gen = _fotos_candidatas(post, candidatas, config)
        foto = _siguiente_foto_limpia(fotos_gen, config)
        sin_foto_limpia = foto is None
        print(f"[info] Para no quedarse sin publicar: se usa '{post['noticia'].titulo}' aunque el tema ya salió.")
    if post is None:
        print("[info] La IA decidió no publicar en esta ejecución.")
        return sin_noticia

    # Noticia definitiva: se reescribe con el artículo completo (todos los datos, sin depender del enlace)
    post = writer.completar(config, post)
    noticia = post["noticia"]
    if config.get("_ultima_hora"):  # vigía de tráilers: se nota que llegamos los primeros
        post["etiqueta"] = "ÚLTIMA HORA"
        # La imagen ya dice ÚLTIMA HORA: la 1ª línea (lo único antes del "más") lleva el gancho con dato.
        # Antes: "🚨 ÚLTIMA HORA… más" y nada más a la vista.
        primera, sep, resto = post["mensaje"].partition("\n\n")
        gancho = primera.split(" ", 1)[1] if " " in primera else primera
        post["mensaje"] = f"🚨 {gancho}{sep}{resto}"
    print("\n" + "=" * 60 + f"\n{post['mensaje']}\n🔗 {noticia.url}\n" + "=" * 60 + "\n")

    # Regla de la página: nunca posts con aspecto de enlace (tarjeta con vista previa).
    # Sin imagen propia no se publica nada en esta ejecución.
    try:
        archivo = str(imagen.crear_imagen(post["titular"], noticia.fuente, noticia.url,
                                          noticia.imagen, post.get("etiqueta", "ÚLTIMA HORA"),
                                          destacar=post.get("destacar"), foto=foto, sin_foto=sin_foto_limpia))
        print(f"[info] Imagen creada: {archivo}")
    except Exception as exc:
        print(f"[aviso] No se pudo crear la imagen ({exc}); no se publica nada esta vez "
              "(nunca se publica como enlace).")
        return 0

    # Agente REVISOR VISUAL: nota del post terminado; si suspende, se prueba otra foto (máx. 2 veces)
    # (en modo solo reel no se publica la imagen: no se gasta el límite de Groq en puntuarla)
    nota = None if solo_reel else revisor.puntuar_post(config, archivo, post["titular"])
    intentos = 0
    while not revisor.aprobado(config, nota) and intentos < 2:
        print(f"[info] Revisor visual: {nota['nota']}/10 — {nota.get('fallo') or 'no aprueba'}. Se prueba otra foto.")
        alternativa = _siguiente_foto_limpia(fotos_gen, config)
        if alternativa is None:
            break
        foto = alternativa
        archivo = str(imagen.crear_imagen(post["titular"], noticia.fuente, noticia.url, noticia.imagen,
                                          post.get("etiqueta", "ÚLTIMA HORA"), destacar=post.get("destacar"),
                                          foto=foto))
        nota = revisor.puntuar_post(config, archivo, post["titular"])
        intentos += 1
    if nota:
        print(f"[info] Revisor visual: {nota['nota']}/10" + (f" — {nota['fallo']}" if nota.get("fallo") else ""))
        post["nota_visual"] = nota["nota"]
        if nota.get("marca_agua"):
            print("[info] El post sigue mostrando la marca de agua de otra página: no se publica esta vez.")
            return 0

    datos_dir = pagina.datos_dir()
    musica = montaje.elegir_musica(post.get("musica"))
    if musica:
        print(f"[info] Música ({post.get('musica') or 'cualquiera'}): {musica.name}")

    # 1) Noticias de vídeo (tráiler, evento, pase de batalla…): el post es un REEL nativo.
    #    Si el juego está en Steam se usa su tráiler OFICIAL; si no, un Reel propio animado.
    reel, tipo_reel = None, ""
    juego = (post.get("destacar") or [""])[0]
    trailer = None
    # 1a) Reel de CALIDAD con voz, subtítulos animados y fotos/tráiler en movimiento:
    #     siempre en noticias de vídeo y, en el resto, 1 de cada "reels.cada" publicaciones.
    solo_imagen = os.environ.get("SOLO_IMAGEN") == "1"  # modo Todo: la parte del post es SIEMPRE con imagen
    # 18/12/2026 (decisión del usuario): reels solo en sus franjas; una publicación normal sale con imagen
    if not (solo_reel or todo) and not (config.get("reels") or {}).get("en_posts", True):
        solo_imagen = True
    if hacer_post and archivo and not solo_imagen and (solo_reel or todo or (config["publicacion"].get("reels", True)
                                                 and _toca_reel(post, estado, config))):
        try:
            # Ficha de Steam del juego: tráiler oficial (vídeo real) y capturas oficiales
            ficha = _ficha_steam(config, juego, noticia)
            trailer = ficha if ficha and ficha.get("url") else None
            if trailer:
                print(f"[info] Tráiler oficial: {trailer['juego']} — {trailer['trailer']}")
            # Otros medios que cuentan la misma noticia: más fotos distintas para el Reel
            claves = crecimiento._tokens(noticia.titulo)
            relacionadas = [n for n in candidatas if n is not noticia and n.fuente != noticia.fuente
                            and len(claves & crecimiento._tokens(n.titulo)) >= 3]
            capturas = list((ficha or {}).get("capturas") or [])
            if not trailer:
                # Sin tráiler: más fotos del juego (otras noticias suyas y Wikipedia) para que el reel salga
                urls, otras = _fotos_genericas(juego or noticia.titulo, config, excluir=noticia)
                capturas += urls[:2]
                relacionadas += [n for n in otras[:4] if n not in relacionadas]
            if os.environ.get("REEL_ULTIMO_RECURSO") == "1":
                config.setdefault("reels", {})["min_fotos"] = 2
                print("[info] Reel de último recurso: basta con 2 imágenes distintas.")
            n_palabras = len(str(post.get("guion") or "").split())
            estilo = reel_voz.estilo_reel(config)
            _lo, _hi = (config.get("reels") or {}).get("palabras", [44, 56])
            rango = (58, 75) if estilo == "A" else (_lo, _hi + 2)
            print(f"[info] Estilo de reel: {estilo} ({'clásico, ~25 s' if estilo == 'A' else 'nuevo, ~18 s'}).")
            if not rango[0] <= n_palabras <= rango[1]:
                # Retención: B = 17-21 s de voz (Meta compara con 15,2 s de media); A = ~25 s como antes
                nuevo = writer.guion_reel(config, post["titular"], f"{noticia.titulo}\n{post['mensaje']}",
                                          post.get("guion", ""), estilo=estilo)
                if nuevo:
                    print(f"[info] Guion rehecho para el reel: {n_palabras} → {len(nuevo.split())} palabras.")
                    post["guion"] = nuevo
            _apertura_reel(config, estado, post, f"{noticia.titulo}\n{post['mensaje']}")
            reel = reel_voz.crear(post, foto, datos_dir / "ultima_reel.mp4", musica,
                                  trailer_url=trailer and trailer["url"], config=config,
                                  capturas=capturas, relacionadas=relacionadas)
            if reel:
                fondo = ""
                if trailer:
                    fondo = (" + vídeo propio (Drive)" if trailer.get("video_propio") else
                             " + clip de Twitch" if trailer.get("clip_twitch") else " + tráiler oficial")
                tipo_reel = "reel con voz" + fondo + f" · estilo {estilo}"
                print(f"[info] Reel creado ({tipo_reel}): {reel}")
                print(f"[info] Guion del reel: {post.get('guion', '')}")
        except Exception as exc:
            print(f"[aviso] No se pudo crear el Reel con voz ({exc}).")
            reel = None
    if not reel and not solo_imagen and hacer_post and post.get("video") and config["publicacion"].get("reels", True) and archivo:
        try:
            if not trailer:  # mismas comprobaciones (cine, entrega correcta, Steam y luego Xbox)
                ficha = _ficha_steam(config, juego, noticia)
                trailer = ficha if ficha and ficha.get("url") else None
            if trailer:
                print(f"[info] Tráiler oficial: {trailer['juego']} — {trailer['trailer']}")
                capa = imagen.crear_capa_reel(post["titular"], post.get("etiqueta", "TRÁILER"),
                                              post.get("destacar"), datos_dir / "capa_reel.png")
                reel = montaje.reel_desde_trailer(trailer["url"], capa, datos_dir / "ultima_reel.mp4",
                                                  max_segundos=config["publicacion"].get("segundos_trailer", 45))
                tipo_reel = "tráiler oficial"
                print(f"[info] Reel creado ({tipo_reel}): {reel}")
            else:
                # Nunca un Reel hecho con la imagen del post (parece una historia y no retiene):
                # sin vídeo ni fotos suficientes, se publica como post con imagen.
                print("[info] Sin tráiler ni fotos suficientes para un Reel de calidad: se publica con imagen.")
        except Exception as exc:
            print(f"[aviso] No se pudo crear el Reel ({exc}); se publica con imagen.")
            reel = None

    if solo_reel and not reel:
        print("[aviso] Modo solo reel: esta noticia no tiene material para un Reel de calidad (sin voz, sin "
              "tráiler o con menos de 3 imágenes distintas). Se prueba con otra noticia.")
        _SIN_REEL.add(noticia.url)
        return SIN_REEL

    if (hacer_post and not reel and imagen.ULTIMA_CON_FONDO_MARCA
            and not config["publicacion"].get("posts_sin_foto", False)):
        # Decisión del usuario (15/12/2026): sin foto real el post del muro era solo el fondo con el logo
        # de Radar Gamer. Ya no se publica (mejor no publicar noticia en esa franja). Reels igual.
        print("[info] Sin foto real de la noticia: no se publica (solo saldría el logo de Radar Gamer).")
        if todo:
            _TODO_SIN_REEL.append(True)  # modo Todo: el reel de respaldo sigue saliendo
        return 0

    # Iba a ser reel pero no salió: sin fotos en el muro de Facebook, se queda en la historia
    if hacer_post and not reel and not todo and not facebook.permite("foto", config):
        print("[info] Sin reel y sin fotos en el muro de Facebook: solo va la historia.")
        hacer_post = False

    # 2) Historia: vídeo vertical con música (si falla el vídeo, historia con foto)
    historia_img, historia_mp4 = None, None
    if (archivo and hacer_historia and imagen.ULTIMA_CON_FONDO_MARCA
            and not config["publicacion"].get("historias_sin_foto", False)):
        # Decisión del usuario (15/12/2026): sin foto real la historia era solo el logo de Radar Gamer
        # y se veía fea. Esas historias ya no se publican (el post y el reel siguen igual).
        print("[info] Sin foto real de la noticia: no se hace historia (solo saldría el logo de Radar Gamer).")
        hacer_historia = False
        if not hacer_post:
            return 0  # solo iba la historia: no queda nada que publicar (no es un error)
    if archivo and hacer_historia:
        if not hacer_post:
            aviso = "SÍGUENOS PARA MÁS NOTICIAS"
        elif reel:
            aviso = "MIRA EL TRÁILER EN NUESTRA PÁGINA" if "tráiler" in tipo_reel else "MIRA EL VÍDEO EN NUESTRA PÁGINA"
        else:
            aviso = "NOTICIA COMPLETA EN NUESTRA PÁGINA"
        try:
            historia_img = imagen.crear_historia(Path(archivo), aviso=aviso)
            print(f"[info] Historia creada: {historia_img}")
            historia_mp4 = montaje.reel_desde_imagen(historia_img, datos_dir / "ultima_historia.mp4", musica,
                                                     segundos=10)
            print(f"[info] Historia en vídeo{' con música' if musica else ''}: {historia_mp4}")
        except Exception as exc:
            print(f"[aviso] Problema creando la historia ({exc}).")

    # Estilo Dexerto: si el artículo trae más fotos reales y limpias, post con varias imágenes
    galeria = []
    if todo and not reel:
        print("[aviso] Modo TODO: esta noticia no tiene material para un reel de calidad; se publican el post "
              "y la historia, y después un reel de respaldo (los reels nunca se quedan sin salir).")
        _TODO_SIN_REEL.append(True)
    if hacer_post and (not reel or todo):
        try:
            galeria = _galeria(post, foto, config, datos_dir)
        except Exception as exc:
            print(f"[aviso] No se pudo preparar la galería ({exc}).")

    contenido = {
        "noticia": {"id": noticia.id, "url": noticia.url, "fuente": noticia.fuente, "titulo": noticia.titulo},
        "titular": post["titular"], "mensaje": post["mensaje"],
        "categoria": post.get("categoria", "gaming"), "nota_visual": post.get("nota_visual"),
        "tema": _tema(f"{noticia.titulo} {post['titular']}", config),
        "hacer_post": hacer_post, "tipo_reel": tipo_reel, "todo": todo,
        "guion": post.get("guion", ""),  # para poder rehacer el mismo reel si hiciera falta
        "gancho_tipo": post.get("gancho_tipo"),  # pregunta / dato / visual (prueba de retención)
        "archivo": archivo, "reel": str(reel) if reel else None, "galeria": galeria,
        "historia_img": str(historia_img) if historia_img else None,
        "historia_mp4": str(historia_mp4) if historia_mp4 else None,
    }
    if prueba:
        borrador.guardar(contenido, datos_dir)
        print("[prueba] Modo prueba: no se ha publicado nada. Lo generado está en 'Artifacts' (abajo del todo "
              "en el resumen de la ejecución). Si te gusta, publícalo tal cual con el botón "
              "'Publicar borrador' (Actions → Publicar borrador → Run workflow).")
        return 0
    return publicar_contenido(config, estado, contenido)


def publicar_contenido(config: dict, estado: dict, c: dict) -> int:
    """Publica en Facebook e Instagram lo ya generado (una ejecución normal o un borrador de prueba)."""
    from types import SimpleNamespace

    noticia = SimpleNamespace(**c["noticia"])
    post = {"titular": c["titular"], "mensaje": c["mensaje"], "categoria": c.get("categoria", "gaming")}
    archivo, reel, galeria = c["archivo"], c.get("reel"), list(c.get("galeria") or [])
    historia_img, historia_mp4 = c.get("historia_img"), c.get("historia_mp4")
    tipo_reel = c.get("tipo_reel") or ""

    def subir_historia() -> str:
        if historia_mp4:
            try:
                return facebook.publicar_historia_video(str(historia_mp4))
            except Exception as exc:
                print(f"[aviso] La historia en vídeo falló ({exc}); se sube con foto.")
        return facebook.publicar_historia(str(historia_img))

    foto_ok = facebook.permite("foto", config)
    hacer_post = c.get("hacer_post", True)
    if hacer_post and not reel and not foto_ok:  # p. ej. un borrador con foto guardado antes del cambio
        print("[info] Facebook: solo reels en el muro (config facebook_formatos); no se publica la foto.")
        hacer_post = False
        if not historia_img:
            return 0

    if not hacer_post:
        # Solo historia: aquí la historia es lo principal, así que si falla sí es un error
        if not historia_img:
            print("[error] No se pudo crear la historia de esta noticia.")
            return 1
        story_id = subir_historia()
        state.registrar(estado, noticia, post["titular"], f"historia:{story_id}")
        state.guardar(estado)
        print(f"[ok] Historia publicada (sin post en el muro): {story_id}")
        publicar_en_instagram(config, post, None, archivo, historia_img, historia_mp4, solo_historia=True)
        return 0

    fb_id = None
    if reel:
        try:
            fb_id = facebook.publicar_reel(str(reel), post["mensaje"])
            print(f"[ok] Reel publicado ({tipo_reel}): {fb_id}")
        except Exception as exc:
            if not foto_ok:  # sin foto de repuesto: es un error y la franja se reintenta
                print(f"[error] No se pudo publicar el Reel ({exc}).")
                return 1
            print(f"[aviso] No se pudo publicar el Reel ({exc}); se publica con imagen.")
            reel = None
    if fb_id and c.get("todo") and foto_ok:
        # Modo TODO: el reel queda registrado aparte (para medirlo y contestar sus comentarios) y
        # además se publica el post con imagen de la misma noticia
        state.registrar(estado, noticia, post["titular"], fb_id, tema=c.get("tema"), formato=tipo_reel,
                        categoria=post["categoria"], nota_visual=c.get("nota_visual"),
                        gancho_tipo=c.get("gancho_tipo"))
        state.guardar(estado)
        ig_reel = publicar_en_instagram(config, post, reel, archivo, None, None, solo_historia=False)
        if ig_reel:
            estado["publicadas"][-1]["instagram_id"] = ig_reel
            state.guardar(estado)
        fb_id, reel = None, None
    if fb_id is None:
        if galeria:
            enlace = "" if "news.google.com" in noticia.url else f"\n\n🔗 Artículo original: {noticia.url}"
            fb_id = facebook.publicar_carrusel([archivo] + galeria, f"{post['mensaje']}{enlace}")
            tipo_reel = "galería"
            print(f"[ok] Publicado en Facebook con {len(galeria) + 1} imágenes: {fb_id}")
        else:
            fb_id = facebook.publicar(post["mensaje"], noticia.url, archivo)
            tipo_reel = ""
            print(f"[ok] Publicado en Facebook: {fb_id}")
    state.registrar(estado, noticia, post["titular"], fb_id, tema=c.get("tema"),
                    formato=tipo_reel or "imagen", categoria=post["categoria"],
                    nota_visual=c.get("nota_visual"), gancho_tipo=c.get("gancho_tipo") if tipo_reel else None)
    state.guardar(estado)

    # La historia es un extra: si falla, el post ya está publicado y no se marca error
    if historia_img:
        try:
            print(f"[ok] Historia publicada: {subir_historia()}")
        except Exception as exc:
            print(f"[aviso] No se pudo publicar la historia ({exc}). El post sí se publicó.")

    ig_id = publicar_en_instagram(config, post, reel, archivo, historia_img, historia_mp4, solo_historia=False,
                                  galeria=galeria)
    if ig_id:  # para poder contestar también los comentarios de Instagram
        estado["publicadas"][-1]["instagram_id"] = ig_id
        state.guardar(estado)
    return 0


def _galeria(post: dict, foto, config: dict, carpeta: Path) -> list[str]:
    """Hasta `galeria_max` fotos REALES extra del artículo (distintas, sin marcas de agua), en 4:5."""
    maximo = int(config["publicacion"].get("galeria_max", 3))
    if not config["publicacion"].get("galeria", True) or maximo <= 0 or foto is None:
        return []
    fotos = reel_voz.fotos_del_articulo(post["noticia"].url, foto, maximo=1 + maximo + 2)[1:]
    rutas = []
    noticia = f"{post.get('titular', '')} ({post['noticia'].titulo})"
    for img in fotos:
        if len(rutas) >= maximo:
            break
        if not revisor.foto_valida(config, img, noticia):
            continue
        ruta = carpeta / f"ultima_galeria_{len(rutas)}.jpg"
        imagen.lienzo_galeria(img).save(ruta, "JPEG", quality=92)
        rutas.append(str(ruta))
    if rutas:
        print(f"[info] Galería estilo Dexerto: portada + {len(rutas)} foto(s) reales del artículo.")
    return rutas


def publicar_en_instagram(config: dict, post: dict, reel, archivo, historia_img, historia_mp4,
                          solo_historia: bool, galeria: list[str] | None = None) -> str | None:
    """Repite en Instagram lo publicado en Facebook. Es un extra: si falla, Facebook ya está hecho.
    Devuelve el id del post de Instagram (o None)."""
    if not config["publicacion"].get("instagram", True):
        return None
    try:
        if not instagram.cuenta():
            print("[info] La página no tiene Instagram vinculado; se omite Instagram.")
            return None
    except Exception as exc:
        print(f"[aviso] No se pudo comprobar la cuenta de Instagram ({exc}).")
        return None
    ig_post = None
    if not solo_historia:
        try:
            if reel:
                ig_post = instagram.publicar_reel(str(reel), post['mensaje'])
                print(f"[ok] Reel publicado en Instagram: {ig_post}")
            elif galeria and instagram.permite("carrusel"):
                ig_post = instagram.publicar_carrusel([archivo] + galeria, post['mensaje'])
                print(f"[ok] Carrusel en Instagram: {ig_post}")
            elif "imagen" in config["publicacion"].get("instagram_formatos", ["reel", "carrusel", "imagen"]):
                ig_post = instagram.publicar_foto(archivo, post['mensaje'])
                print(f"[ok] Post publicado en Instagram: {ig_post}")
            else:
                # Consejo del 06/12/2026: en Instagram la imagen sola tenía 0 vistas y ensucia el perfil.
                # Solo reels y carruseles (la historia sí se sube).
                print("[info] Instagram: en el perfil solo van reels (config instagram_formatos); va la historia.")
        except Exception as exc:
            print(f"[aviso] No se pudo publicar en Instagram ({exc}).")
    if historia_img or historia_mp4:
        try:
            ig_id = instagram.publicar_historia(str(historia_mp4) if historia_mp4 else None,
                                                str(historia_img) if historia_img else None)
            print(f"[ok] Historia publicada en Instagram: {ig_id}")
        except Exception as exc:
            print(f"[aviso] No se pudo publicar la historia en Instagram ({exc}).")
    return ig_post


def _ultima_publicada(estado: dict) -> tuple | None:
    """Identidad de lo último publicado. Para saber si una franja publicó algo se compara esto y NO el largo de
    la lista: al llegar al tope (state.MAX_REGISTROS, el 25/12/2026) el largo ya no crece, la franja quedaba como
    "sin publicar" y la siguiente ejecución la publicaba otra vez."""
    lista = estado.get("publicadas") or []
    return (lista[-1].get("ts"), lista[-1].get("id"), lista[-1].get("facebook_id")) if lista else None


def _franja_automatica():
    """Ejecuciones programadas (AUTO=true): qué franja toca. Devuelve (clave, última_publicada_antes) o sale
    sin hacer nada si la franja de ahora ya está hecha (así una ejecución repetida nunca duplica)."""
    from . import franjas
    config, estado = pagina.cargar_config(), state.cargar()
    franja = franjas.pendiente(config, estado)
    if franja is None:
        print("[info] Horario: no hay ninguna publicación ni reel pendiente ahora (ya hecho o fuera de "
              "horario). No se hace nada.")
        sys.exit(0)
    k, tipo = franja
    if tipo == "reel":
        # Consejo 08/12: dos reels seguidos se quitan las vistas (4 reels en 15 min = 0-1 vistas cada uno).
        # Si ya salió un reel hace poco (vigía, botón a mano…), ese reel OCUPA esta franja: no se suma otro.
        hueco = int((config.get("reels") or {}).get("separacion_min", 45)) * 60
        recientes = [p for p in estado.get("publicadas", []) if "reel" in str(p.get("formato") or "")
                     and time.time() - int(p.get("ts") or 0) < hueco]
        if recientes:
            hace = int((time.time() - int(recientes[-1].get("ts") or 0)) / 60)
            franjas.marcar(estado, k, True, f"sustituida por un reel de hace {hace} min")
            state.guardar(estado)
            print(f"[info] Horario: la franja {k} ya la cubre un reel publicado hace {hace} min "
                  f"(«{str(recientes[-1].get('titular') or '')[:60]}»). No se suma otro reel.")
            sys.exit(0)
    os.environ["QUE_PUBLICAR"] = "Solo reel" if tipo == "reel" else "Noticia + historia"
    if tipo == "reel" and k[11:16] in ((config.get("horario") or {}).get("reels_solo_grandes") or []):
        os.environ["REEL_SOLO_GRANDES"] = "1"
    # Franjas de conversación (consejo 07/12/2026): ofertas, debate o nostalgia en vez de una noticia
    formato = ((config.get("horario") or {}).get("conversacion") or {}).get(k[11:16])
    if tipo == "post" and formato and not facebook.permite("foto", config):
        # Ofertas, debate y nostalgia son fotos: con Facebook solo en reels, la franja se da por cubierta
        franjas.marcar(estado, k, True, f"{formato}: sin fotos en Facebook")
        state.guardar(estado)
        print(f"[info] Horario: la franja {k} ({formato}) era una foto y Facebook va solo con reels. No se publica.")
        sys.exit(0)
    if tipo == "post" and formato:
        os.environ["QUE_PUBLICAR"] = f"Conversación: {formato}"
    print(f"[info] Horario: toca la franja {k} → {os.environ['QUE_PUBLICAR']}.")
    return k, _ultima_publicada(estado)


if __name__ == "__main__":
    franja = None
    if os.environ.get("AUTO", "").lower() == "true" and os.environ.get("MODO_PRUEBA", "").lower() != "true":
        franja = _franja_automatica()
    if os.environ.get("QUE_PUBLICAR", "").lower().startswith("solo comentarios"):
        # Botón "Solo comentarios: contestar TODO": puesta al día del community manager, sin publicar nada
        prueba_env = os.environ.get("MODO_PRUEBA", "").lower() in ("1", "true", "si", "sí")
        _estado = state.cargar()
        comunidad.contestar_todo(pagina.cargar_config(), _estado, prueba=prueba_env)
        if not prueba_env:
            state.guardar(_estado)
        sys.exit(0)
    if os.environ.get("QUE_PUBLICAR", "").lower().startswith("reel de respaldo"):
        # Botón "Reel de respaldo": directamente un clip de streamer o el juego del momento
        from . import reel_respaldo
        prueba_env = os.environ.get("MODO_PRUEBA", "").lower() in ("1", "true", "si", "sí")
        sys.exit(0 if reel_respaldo.publicar(prueba_env) else 1)
    def _ejecutar() -> int:
        """Una publicación según QUE_PUBLICAR; si es un reel, con toda la cadena de respaldo."""
        codigo = main()
        intentos = 1   # contador propio: con "Tema exacto" puede volver la MISMA noticia y el set no crece
        while codigo == SIN_REEL and intentos < INTENTOS_REEL:
            intentos += 1
            print(f"\n[info] Reintento de Reel {intentos}/{INTENTOS_REEL} con otra noticia.\n")
            codigo = main()
        prueba_env = os.environ.get("MODO_PRUEBA", "").lower() in ("1", "true", "si", "sí") or "--prueba" in sys.argv
        if codigo == SIN_REEL or (_TODO_SIN_REEL and codigo == 0):
            # Los reels son la prioridad nº 1: clip de Twitch → juego del momento en Steam
            from . import reel_respaldo, videos_drive
            # El clip de Drive probado en los intentos fallidos NO se usó: no se apunta como usado
            # (08/12: el tráiler de Spider-Verse quedó "gastado" 24 h por el reel de respaldo de otro juego)
            videos_drive.ULTIMO = None
            print("\n[info] Reel de respaldo (clip de streamer / juego del momento).\n")
            if reel_respaldo.publicar(prueba_env):
                codigo = 0
        if codigo == SIN_REEL and not pagina.cargar_config().get("reels", {}).get("solo_video"):
            # Último recurso: la noticia más relevante aunque no pase el filtro de calidad (2 fotos bastan).
            # Con reels.solo_video no existe: un reel de fotos no es contenido de calidad.
            print("\n[info] Último recurso: reel con la noticia más relevante disponible.\n")
            os.environ["REEL_ULTIMO_RECURSO"] = "1"
            _SIN_REEL.clear()
            codigo = main()
            os.environ.pop("REEL_ULTIMO_RECURSO", None)
        if codigo == SIN_REEL:
            print("[aviso] Ni con todos los respaldos salió un Reel: no se publica nada esta vez.")
            codigo = 0
        return codigo

    try:
        _qp = os.environ.get("QUE_PUBLICAR", "")
        if _qp.lower().startswith(("conversación", "conversacion")):
            from . import conversacion
            _prueba = os.environ.get("MODO_PRUEBA", "").lower() in ("1", "true", "si", "sí") or "--prueba" in sys.argv
            _formato = _qp.split(":", 1)[1].strip() if ":" in _qp else "auto"
            if not facebook.permite("foto"):
                print("[info] Conversación (ofertas, debate, nostalgia) son fotos y Facebook va solo con reels "
                      "(config facebook_formatos): no se publica nada.")
                codigo = 0
            elif conversacion.publicar(_formato, _prueba):
                codigo = 0
            else:
                print("\n[info] Conversación sin material hoy: en esta franja va una noticia normal.\n")
                os.environ["QUE_PUBLICAR"] = "Noticia + historia"
                codigo = _ejecutar()
        elif os.environ.get("QUE_PUBLICAR", "").lower().startswith("todo"):
            # Modo Todo: post + historia con la mejor NOTICIA, y aparte el mejor REEL (pueden ser de temas
            # distintos: así el reel no depende de que esa noticia tenga vídeo)
            print("[info] Modo TODO: primero post + historia, después un reel (cada uno con su mejor material).")
            os.environ["QUE_PUBLICAR"] = "Noticia + historia"
            os.environ["SOLO_IMAGEN"] = "1"
            codigo_post = _ejecutar()
            os.environ.pop("SOLO_IMAGEN", None)
            os.environ["QUE_PUBLICAR"] = "Solo reel"
            _SIN_REEL.clear()
            codigo = _ejecutar() or codigo_post
        else:
            codigo = _ejecutar()
    except facebook.FacebookError as exc:
        print(f"[error] {exc}")
        codigo = 1
    if franja:
        from . import franjas
        estado = state.cargar()
        ok = _ultima_publicada(estado) != franja[1]
        franjas.marcar(estado, franja[0], ok, "" if ok else f"sin publicar (código {codigo})")
        state.guardar(estado)
        print(f"[info] Horario: franja {franja[0]} {'HECHA' if ok else 'sin publicar (se reintenta si hay tiempo)'}.")
    sys.exit(codigo)
