"""Reels de RESPALDO: los reels son la prioridad nº 1 de la página y tienen que salir SIEMPRE.

Si ninguna noticia da para un reel de calidad (bot/main.py lo intenta primero con varias noticias),
se sigue esta cadena hasta que uno salga:
  1. Clip de Twitch (streamers y jugadores): el más visto de las últimas 24 h de los juegos grandes,
     mejor en español, con su audio original y el crédito del canal. Necesita los secretos
     TWITCH_CLIENT_ID y TWITCH_CLIENT_SECRET (app gratuita en dev.twitch.tv); sin ellos se salta.
  2. "Juego del momento" de Steam: un juego de lo más vendido o en gran oferta, con su tráiler
     oficial, voz y datos reales (precio, descuento, reseñas). Steam siempre tiene material.
Después, main.py todavía tiene el último recurso: la noticia más relevante aunque no pase el filtro.

Uso interno: reel_respaldo.publicar(prueba) → True si se publicó (o se guardó, en modo prueba).
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import ia_gratis, imagen, montaje, pagina, state
from . import reel as reel_voz
from .sources import Noticia

H = {"User-Agent": "Mozilla/5.0 (compatible; RadarGamerBot/1.0)"}
SIN_CONTENIDO_ADULTO = {1, 3, 4}  # descriptores de Steam: desnudos / contenido sexual
_NO_ES_JUEGO = re.compile(r"\b(soundtrack|expansion|dlc|pack|edition|bundle|demo|season pass)\b", re.I)


# ---------------------------------------------------------------- utilidades
def _ia_json(config: dict, sistema: str, usuario: str, etiqueta: str) -> dict | None:
    texto = ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                           config, json_mode=True, max_tokens=1500, temperature=0.6, etiqueta=etiqueta)
    if not texto:
        return None
    try:
        return json.loads(texto[texto.find("{"):texto.rfind("}") + 1])
    except ValueError:
        return None


def _usados(estado: dict, clave: str, dias: int = 10) -> set[str]:
    limite = time.time() - dias * 86400
    return {str(x["id"]) for x in estado.get("respaldo", []) if x.get("tipo") == clave and x.get("ts", 0) >= limite}


def _apuntar(estado: dict, clave: str, ident: str) -> None:
    estado.setdefault("respaldo", []).append({"tipo": clave, "id": str(ident), "ts": int(time.time())})
    estado["respaldo"] = estado["respaldo"][-200:]


def _mensaje(d: dict, fuente: str, credito: str = "") -> str:
    from .writer import cifras_mx
    d = {**d, "cuerpo": cifras_mx(str(d.get("cuerpo") or "")), "gancho": cifras_mx(str(d.get("gancho") or ""))}
    partes = [f"{d.get('emoji') or '🎮'} {str(d.get('gancho') or d['titular']).strip()}"]
    if d.get("cuerpo"):
        partes.append(str(d["cuerpo"]).strip())
    if credito:
        partes.append(credito)
    if d.get("pregunta"):
        partes.append(f"👉 {str(d['pregunta']).strip()}")
    partes.append(f"📰 Fuente: {fuente}")
    tags = []
    for h in list(d.get("hashtags") or [])[:4] + ["#gaming", "#videojuegos"]:
        h = "#" + re.sub(r"\W", "", str(h))
        if len(h) > 1 and h.lower() not in {t.lower() for t in tags}:
            tags.append(h)
    partes.append(" ".join(tags))
    return "\n\n".join(partes)


def _publicar_contenido(config: dict, estado: dict, prueba: bool, noticia: Noticia, d: dict,
                        reel: Path, archivo: Path, tipo: str) -> bool:
    from . import borrador
    from . import main as principal
    contenido = {
        "noticia": {"id": noticia.id, "url": noticia.url, "fuente": noticia.fuente, "titulo": noticia.titulo},
        "titular": d["titular"], "mensaje": d["mensaje"], "categoria": "gaming", "nota_visual": None,
        "tema": None, "hacer_post": True, "tipo_reel": tipo, "todo": False, "guion": d.get("guion", ""),
        "archivo": str(archivo), "reel": str(reel), "galeria": [], "historia_img": None, "historia_mp4": None,
    }
    if prueba:
        borrador.guardar(contenido, pagina.datos_dir())
        print(f"[prueba] Reel de respaldo ({tipo}) creado, sin publicar: {reel}")
        return True
    return principal.publicar_contenido(config, estado, contenido) == 0


# ---------------------------------------------------------------- 1) clips de Twitch
# Juegos masivos (ids de Twitch): Fortnite, Minecraft, GTA V, LoL, Valorant, CoD, EA FC, Roblox, Just Chatting no.
JUEGOS_TWITCH = ["33214", "27471", "32982", "21779", "516575", "512710", "1745202732", "23020"]


def _twitch_token() -> str | None:
    cid, secreto = os.environ.get("TWITCH_CLIENT_ID", ""), os.environ.get("TWITCH_CLIENT_SECRET", "")
    if not (cid and secreto):
        return None
    r = requests.post("https://id.twitch.tv/oauth2/token", timeout=20,
                      data={"client_id": cid.strip(), "client_secret": secreto.strip(),
                            "grant_type": "client_credentials"})
    if not r.ok:
        print(f"[aviso] Twitch rechazó las claves (HTTP {r.status_code}: {r.text[:120]}). Revisa "
              "TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET: si pulsaste 'Nuevo secreto' otra vez, el anterior ya no vale.")
        return None
    return r.json().get("access_token")


def _mp4_del_clip(slug: str) -> str | None:
    """Dirección del vídeo del clip (la misma que usa el reproductor web de Twitch)."""
    cuerpo = [{"operationName": "VideoAccessToken_Clip", "variables": {"slug": slug},
               "extensions": {"persistedQuery": {"version": 1, "sha256Hash":
                              "36b89d2507fce29e5ca551df756d27c1cfe079e2609642b4390aa4c35796eb11"}}}]
    r = requests.post("https://gql.twitch.tv/gql", json=cuerpo, timeout=20,
                      headers={"Client-ID": "kimne78kx3ncx6brgo4mv6wki5h1ko"}).json()
    clip = (r[0].get("data") or {}).get("clip") or {}
    calidades = sorted(clip.get("videoQualities") or [], key=lambda q: float(q.get("quality") or 0), reverse=True)
    acceso = clip.get("playbackAccessToken") or {}
    if not calidades or not acceso:
        return None
    from urllib.parse import quote
    return f"{calidades[0]['sourceURL']}?sig={acceso['signature']}&token={quote(acceso['value'])}"


# Nombre del streamer (como sale en config.yaml → streamers_masivos) → su usuario de Twitch
_LOGIN_TWITCH = {"kai cenat": "kaicenat", "juan guarnizo": "juansguarnizo", "grefg": "thegrefg",
                 "rivers": "rivers_gg", "elmariana": "elmariana"}
_NO_SON_STREAMERS = {"twitch", "streamer", "youtuber", "tiktoker"}


def clip_de_streamer(nombre: str) -> dict | None:
    """Vídeo REAL del streamer de la noticia (para que el reel de "Ninja deja los streams" muestre a Ninja,
    no el tráiler de Ninja Gaiden): su clip más visto de Twitch de los últimos 90 días.
    Devuelve {'juego', 'trailer', 'url', 'capturas'} como una ficha de tráiler, o None.
    Necesita TWITCH_CLIENT_ID y TWITCH_CLIENT_SECRET (app gratuita en dev.twitch.tv)."""
    nombre = " ".join((nombre or "").lower().split())
    if not nombre or nombre in _NO_SON_STREAMERS:
        return None
    token = _twitch_token()
    if not token:
        print(f"[info] Sin claves de Twitch: no hay clip real de {nombre}; el reel se hace con fotos.")
        return None
    login = _LOGIN_TWITCH.get(nombre, nombre.replace(" ", ""))
    cab = {"Client-Id": os.environ["TWITCH_CLIENT_ID"], "Authorization": f"Bearer {token}"}
    try:
        usuarios = requests.get("https://api.twitch.tv/helix/users", headers=cab, timeout=20,
                                params={"login": login}).json().get("data", [])
        if not usuarios:
            return None
        desde = datetime.fromtimestamp(time.time() - 90 * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        clips = requests.get("https://api.twitch.tv/helix/clips", headers=cab, timeout=20,
                             params={"broadcaster_id": usuarios[0]["id"], "started_at": desde,
                                     "first": 20}).json().get("data", [])
    except Exception as exc:
        print(f"[aviso] Twitch no respondió ({exc.__class__.__name__}).")
        return None
    for clip in sorted(clips, key=lambda c: c.get("view_count", 0), reverse=True):
        if float(clip.get("duration") or 0) < 8:
            continue
        url = _mp4_del_clip(clip["id"])
        if url:
            print(f"[info] Clip real de {usuarios[0]['display_name']} en Twitch: {clip.get('title', '')[:60]}")
            return {"juego": usuarios[0]["display_name"], "trailer": f"clip de Twitch: {clip.get('title', '')[:60]}",
                    "url": url, "capturas": [], "clip_twitch": True}
    return None


def _reel_de_clip(url_video: str, capa: Path, destino: Path, segundos: float) -> Path:
    """Clip ENTERO y panorámico bajo el titular (regla de oro: sin zoom ni recortar los lados), sobre el
    mismo clip difuminado, con su AUDIO original (la gracia del clip)."""
    W, H_ = reel_voz.W, reel_voz.H
    filtro = (f"[0:v]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=8:2,"
              f"scale={W}:{H_},eq=brightness=-0.28[f];"
              f"[0:v]{reel_voz._ENCAJE_VIDEO}[v];"
              f"[f][v]{reel_voz._OVERLAY_VIDEO}[b];[b][1:v]overlay=0:0,format=yuv420p[out]")
    reel_voz._ffmpeg("-i", url_video, "-i", str(capa), "-filter_complex", filtro, "-map", "[out]", "-map", "0:a?",
                     "-t", f"{segundos:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", "30",
                     "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(destino.resolve()), timeout=600)
    return destino


def clip_de_twitch(config: dict, estado: dict, prueba: bool) -> bool:
    token = _twitch_token()
    if not token:
        print("[info] Respaldo: sin claves de Twitch (TWITCH_CLIENT_ID/SECRET); se salta el clip de streamer.")
        return False
    cab = {"Client-Id": os.environ["TWITCH_CLIENT_ID"], "Authorization": f"Bearer {token}"}
    desde = datetime.fromtimestamp(time.time() - 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    usados = _usados(estado, "twitch", dias=30)
    clips = []
    for juego in JUEGOS_TWITCH:
        try:
            r = requests.get("https://api.twitch.tv/helix/clips", headers=cab, timeout=20,
                             params={"game_id": juego, "started_at": desde, "first": 20}).json()
            clips += r.get("data", [])
        except Exception:
            continue
    clips = [c for c in clips if c["id"] not in usados and 8 <= float(c.get("duration") or 0) <= 60]
    # Consejo 10/12: clips en japonés/ruso salían con títulos inventados ("¡Uchii, owae!"). Solo español
    # o inglés; si no hay, se pasa al juego del momento de Steam (tráiler oficial + datos reales).
    clips = [c for c in clips if str(c.get("language") or "").lower() in ("es", "en")]
    # Solo clips que de verdad gustaron (con 582 vistas salió una streamer mirando el navegador). En español
    # primero, luego los más vistos; si ninguno llega al mínimo, se pasa al juego del momento de Steam.
    minimo = 3000
    clips = [c for c in clips if int(c.get("view_count") or 0) >= minimo]
    if not clips:
        print(f"[info] Respaldo: ningún clip de Twitch de hoy llega a {minimo} vistas; se salta.")
    clips.sort(key=lambda c: (c.get("language") != "es", -int(c.get("view_count") or 0)))
    for c in clips[:5]:
        try:
            video = _mp4_del_clip(c["id"])
        except Exception as exc:
            print(f"[aviso] Respaldo: no se pudo obtener el vídeo del clip ({exc}).")
            video = None
        if not video:
            continue
        datos = {"titulo_clip": c.get("title"), "canal": c.get("broadcaster_name"), "vistas": c.get("view_count"),
                 "idioma": c.get("language")}
        d = _ia_json(config, """Eres el editor de una página gaming latina. Te paso un clip de Twitch (título original
del clip, canal y vistas). Escribe en español latino SOLO con esos datos (no inventes lo que pasa en el clip):
"titular" (máx. 60 car., sin emoji, curioso pero fiel al título del clip, con el nombre del streamer),
"gancho" (1 frase), "pregunta" (corta, que invite a comentar), "hashtags" (2-3, del juego o el streamer),
"emoji" (uno). Si el título del clip es ofensivo, sexual o no se entiende, responde {"saltar": true}.
Responde SOLO JSON.""", json.dumps(datos, ensure_ascii=False), "Respaldo (clip)")
        if not d or d.get("saltar") or not d.get("titular"):
            continue
        canal = c.get("broadcaster_name", "")
        carpeta = pagina.datos_dir()
        capa = imagen.crear_capa_reel(d["titular"], "CLIP", [canal] if canal else None, carpeta / "capa_clip.png", pie="")
        destino = carpeta / "ultima_reel.mp4"
        try:
            _reel_de_clip(video, capa, destino, min(float(c.get("duration") or 30), 59))
        except Exception as exc:
            print(f"[aviso] Respaldo: el clip no se pudo montar ({exc}).")
            continue
        noticia = Noticia(id=f"twitch:{c['id']}", titulo=c.get("title") or d["titular"], resumen="",
                          url=c.get("url", ""), fuente=f"Twitch ({canal})", publicada_ts=time.time(),
                          imagen=c.get("thumbnail_url"))
        d["mensaje"] = _mensaje(d, f"Twitch", credito=f"🎥 Clip de {canal}: twitch.tv/{c.get('broadcaster_name', '').lower()}")
        foto = reel_voz._abrir(c.get("thumbnail_url", "")) if c.get("thumbnail_url") else None
        archivo = imagen.crear_imagen(d["titular"], noticia.fuente, noticia.url, None, "CLIP",
                                      destacar=[canal] if canal else None, foto=foto, sin_foto=foto is None)
        print(f"[info] Respaldo: clip de Twitch de {canal} ({c.get('view_count')} vistas): {c.get('title')}")
        if _publicar_contenido(config, estado, prueba, noticia, d, destino, archivo, "clip de Twitch"):
            if not prueba:
                estado = state.cargar()
                _apuntar(estado, "twitch", c["id"])
                state.guardar(estado)
            return True
    return False


# ---------------------------------------------------------------- 2) juego del momento (Steam)
def _candidatos_steam() -> list[tuple[int, str]]:
    """Primero las ofertas GRANDES (30 % o más, de mayor a menor), luego lo más vendido, luego el resto."""
    r = requests.get("https://store.steampowered.com/api/featuredcategories", headers=H, timeout=20,
                     params={"cc": "us", "l": "spanish"}).json()
    grandes, vendidos, resto, vistos = [], [], [], set()
    for cat in ("specials", "top_sellers"):
        for it in r.get(cat, {}).get("items", []):
            if it["id"] in vistos or _NO_ES_JUEGO.search(it.get("name", "")):
                continue
            vistos.add(it["id"])
            dto = int(it.get("discount_percent") or 0)
            if dto >= 30:
                grandes.append((dto, it["id"]))
            elif cat == "top_sellers":
                vendidos.append(it["id"])
            else:
                resto.append(it["id"])
    return ([(i, "oferta") for _, i in sorted(grandes, reverse=True)] + [(i, "mas_vendido") for i in vendidos]
            + [(i, "oferta") for i in resto])


def _candidatos_grandes(config: dict) -> list[tuple[int, str]]:
    """Los juegos MASIVOS que están entre los 100 más vendidos de Steam, en ese orden (franja solo de juegos
    grandes). La portada de Steam (_candidatos_steam) trae ~20 juegos y casi nunca hay uno masivo."""
    from .main import es_grande
    r = requests.get("https://store.steampowered.com/search/results/", headers=H, timeout=20,
                     params={"filter": "topsellers", "category1": "998", "json": "1", "cc": "us", "l": "spanish",
                             "start": 0, "count": 100}).json()
    res = []
    for it in r.get("items", []):
        nombre, app = it.get("name") or "", re.search(r"/apps/(\d+)/", it.get("logo") or "")
        if app and es_grande(nombre, config) and not _NO_ES_JUEGO.search(nombre):
            res.append((int(app.group(1)), "top_100"))
    print(f"[info] Respaldo: {len(res)} juegos grandes entre los 100 más vendidos de Steam.")
    return res


def juego_del_momento(config: dict, estado: dict, prueba: bool) -> bool:
    solo_grandes = os.environ.get("REEL_SOLO_GRANDES") == "1"
    try:
        candidatos = _candidatos_grandes(config) if solo_grandes else _candidatos_steam()
    except Exception as exc:
        print(f"[aviso] Respaldo: Steam no responde ({exc}).")
        return False
    usados = _usados(estado, "steam", dias=10)
    # Tampoco un juego del que ya habló la página en las últimas 48 h (el 06/12/2026 salió Warhammer 40,000:
    # Dawn of War IV como "lo más vendido" un día después de su reel de lanzamiento)
    from .video import _tokens
    hace = time.time() - 2 * 86400
    recientes = [_tokens(f"{p.get('titulo_original', '')} {p.get('titular', '')}")
                 for p in estado.get("publicadas", []) if (p.get("ts") or 0) >= hace]
    for appid, motivo in candidatos:
        if str(appid) in usados:
            continue
        try:
            ficha = requests.get("https://store.steampowered.com/api/appdetails", headers=H, timeout=20,
                                 params={"appids": appid, "l": "spanish", "cc": "us"}).json()[str(appid)].get("data") or {}
        except Exception:
            continue
        descriptores = set((ficha.get("content_descriptors") or {}).get("ids") or [])
        if ficha.get("type") != "game" or descriptores & SIN_CONTENIDO_ADULTO:
            continue
        if solo_grandes:  # el nombre de la ficha manda
            from .main import es_grande
            if not es_grande(ficha.get("name") or "", config):
                continue
        nombre = {t for t in _tokens(ficha.get("name") or "") if not t.isdigit()}
        if nombre and any(nombre <= r or len(nombre & r) >= 3 for r in recientes):
            print(f"[info] Respaldo: '{ficha.get('name')}' ya salió en las últimas 48 h; se busca otro.")
            continue
        peliculas = sorted(ficha.get("movies") or [], key=lambda m: ("trailer" not in m.get("name", "").lower()))
        trailer = next((m.get("hls_h264") or (m.get("mp4") or {}).get("max") for m in peliculas
                        if m.get("hls_h264") or (m.get("mp4") or {}).get("max")), None)
        if not trailer:
            continue
        precio = ficha.get("price_overview") or {}
        datos = {
            "juego": ficha.get("name"), "motivo": "está en OFERTA en Steam" if motivo != "mas_vendido" and precio.get("discount_percent")
            else "está entre los 100 juegos MÁS VENDIDOS de Steam ahora mismo" if motivo == "top_100"
            else "está entre lo MÁS VENDIDO de Steam ahora mismo",
            "descripcion": re.sub(r"<[^>]+>", " ", ficha.get("short_description") or "")[:400],
            "generos": [g.get("description") for g in ficha.get("genres") or []][:3],
            "precio_final": precio.get("final_formatted"), "precio_antes": precio.get("initial_formatted"),
            "descuento_pct": precio.get("discount_percent"),
            "reseñas_steam": (ficha.get("recommendations") or {}).get("total"),
            "metacritic": (ficha.get("metacritic") or {}).get("score"),
            "lanzamiento": (ficha.get("release_date") or {}).get("date"),
        }
        d = _ia_json(config, """Eres el editor de Radar Gamer, página gaming latina. Escribe un reel corto sobre este
juego usando SOLO los datos que te paso (no inventes nada: ni ventas, ni fechas, ni opiniones de nadie).
Claves JSON:
"titular": máx. 60 car., sin emoji, con el nombre del juego y el dato fuerte (descuento o "lo más vendido").
"etiqueta": "OFERTA" o "LO MÁS VENDIDO".
"gancho": 1 frase con chispa. "cuerpo": 2-3 frases con los datos (precio, descuento, de qué va), con
las cifras EN NÚMERO como se escriben en un post: "-75 %", "14.99 dólares" (nunca en letra en el cuerpo).
Los precios son en dólares estadounidenses.
"pregunta": corta, que obligue a elegir. "hashtags": 2-3. "emoji": uno.
"guion": voz del reel, unos 10 s, 22-26 palabras, frases de máx. 8 palabras: frase 1 de máx. 8 palabras que se
entienda sola sin sonido y nombre el juego, terminada en punto; frase 2 opcional = promesa concreta
("Y el precio es lo mejor.") solo si hay un dato fuerte para el final, nunca "Y espera al último dato"; luego los datos, el más fuerte en la penúltima,
y una frase corta con la OPINIÓN de Radar Gamer en primera persona del plural ("Para nosotros, vale cada peso."), sin inventar datos;
última frase = la pregunta, muy corta, que conecte con la primera (el reel se repite). Números en letra, sin emojis.
Responde SOLO JSON.""", json.dumps(datos, ensure_ascii=False), "Respaldo (Steam)")
        if not d or not d.get("titular") or len(str(d.get("guion", "")).split()) < 16:
            continue
        url = f"https://store.steampowered.com/app/{appid}/"
        noticia = Noticia(id=f"steam:{appid}:{datetime.now(timezone.utc):%Y-%m-%d}", titulo=datos["juego"] or "",
                          resumen=datos["descripcion"], url=url, fuente="Steam", publicada_ts=time.time(),
                          imagen=ficha.get("header_image"))
        capturas = [s.get("path_full") for s in ficha.get("screenshots") or [] if s.get("path_full")]
        post = {"titular": d["titular"], "etiqueta": d.get("etiqueta") or "OFERTA", "destacar": [datos["juego"]],
                "noticia": noticia, "guion": " ".join(str(d["guion"]).split())}
        carpeta = pagina.datos_dir()
        foto = reel_voz._abrir(capturas[0]) if capturas else None
        musica = montaje.elegir_musica("hype")
        try:
            reel = reel_voz.crear(post, foto, carpeta / "ultima_reel.mp4", musica, trailer_url=trailer,
                                  config=config, capturas=capturas)
        except Exception as exc:
            print(f"[aviso] Respaldo: no se pudo montar el reel de {datos['juego']} ({exc}).")
            reel = None
        if not reel:
            continue
        d["mensaje"] = _mensaje(d, "Steam")
        archivo = imagen.crear_imagen(d["titular"], "Steam", url, None, post["etiqueta"],
                                      destacar=[datos["juego"]], foto=foto, sin_foto=foto is None)
        print(f"[info] Respaldo: reel de '{datos['juego']}' ({datos['motivo']}).")
        if _publicar_contenido(config, estado, prueba, noticia, {**d, "guion": post["guion"]}, reel, archivo,
                               "reel con voz + tráiler oficial (juego del momento)"):
            if not prueba:
                estado = state.cargar()
                _apuntar(estado, "steam", appid)
                state.guardar(estado)
            return True
    return False


# ---------------------------------------------------------------- cadena
def publicar(prueba: bool) -> bool:
    config, estado = pagina.cargar_config(), state.cargar()
    imagen.aplicar_marca(config)
    for paso in (clip_de_twitch, juego_del_momento):
        try:
            if paso(config, estado, prueba):
                return True
        except Exception as exc:
            print(f"[aviso] Respaldo: {paso.__name__} falló ({exc}); se sigue con el siguiente.")
        estado = state.cargar()
    return False
