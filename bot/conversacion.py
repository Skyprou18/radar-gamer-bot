"""Formatos de CONVERSACIÓN (consejo del 07/12/2026): contenido que la gente comenta y comparte, no solo lee.
Meta valora más compartidos y comentarios que vistas sueltas, y las noticias puras casi no se comparten.

- ofertas:   🔥 Ofertas del día en Steam (precios de México) + juegos gratis de Epic. Útil = se comparte.
             Carrusel, sin IA (datos reales de las tiendas).
- debate:    🗣️ Una pregunta ABIERTA sobre una noticia de las últimas 36 h. Nunca "comenta A o B" ni
             "dale like si…" (Meta lo castiga como engagement bait): se pide opinión y el porqué.
- nostalgia: 🕹️ "¿Te acuerdas?": un clásico que marcó a los gamers latinos, con datos de Wikipedia.

Horario: config.yaml → horario.conversacion (franjas de publicación que pasan a ser conversación).
Si un formato no sale, el bot publica una noticia normal en esa franja (nunca se queda vacía).
Uso manual: python -m bot.conversacion ofertas|debate|nostalgia [--prueba]
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageEnhance

from . import facebook, ia_gratis, imagen, instagram, pagina, state
from .series import (BLANCO, H, OSCURO, VERDE, W, _bajar, _cubrir, _degradado, _fecha, _juegos_epic, _marca,
                     _pastilla, _texto_ajustado)
from .sources import Noticia

# Wikimedia pide un User-Agent que identifique al bot (si no, limita con 429)
H_UA = {"User-Agent": "RadarGamerBot/1.0 (https://github.com/Skyprou18/radar-gamer-bot)"}
SIN_CONTENIDO_ADULTO = {1, 3, 4}
_NO_ES_JUEGO = re.compile(r"\b(soundtrack|expansion|dlc|pack|bundle|demo|season pass|upgrade)\b", re.I)

# Clásicos que marcaron a los gamers latinos (títulos de es.wikipedia). Se salta el que no tenga imagen.
CLASICOS = [
    "Super Mario 64", "The Legend of Zelda: Ocarina of Time", "GoldenEye 007", "Mario Kart 64", "Super Smash Bros.",
    "Pokémon Rojo y Azul", "Pokémon Oro y Plata", "Diddy Kong Racing", "Banjo-Kazooie", "Donkey Kong Country",
    "Super Mario World", "Street Fighter II", "Mortal Kombat II", "Sonic the Hedgehog 2",
    "Grand Theft Auto: San Andreas", "Grand Theft Auto: Vice City", "Shadow of the Colossus", "Kingdom Hearts",
    "Jak and Daxter: The Precursor Legacy", "Ratchet & Clank", "Tony Hawk's Pro Skater 2",
    "Need for Speed: Underground 2", "Burnout 3: Takedown", "Bully", "Halo: Combat Evolved",
    "Age of Empires II: The Age of Kings", "Half-Life", "Warcraft III: Reign of Chaos", "StarCraft", "Digimon World",
    "Twisted Metal 2", "Crash Team Racing", "Crash Bandicoot 3: Warped", "Spyro the Dragon", "Metal Gear Solid",
    "Resident Evil 2", "Final Fantasy VII", "Tekken 3", "Dragon Ball Z: Budokai Tenkaichi 3", "Super Mario Sunshine",
    "Luigi's Mansion", "Super Smash Bros. Melee", "Mario Party 2", "Pokémon Stadium",
    "Castlevania: Symphony of the Night", "Devil May Cry", "Prince of Persia: Las arenas del tiempo",
    "Guitar Hero III: Legends of Rock", "Rayman 2: The Great Escape", "Super Mario Bros. 3",
    "The Legend of Zelda: A Link to the Past", "Mega Man X", "Chrono Trigger", "Halo 2",
    "Call of Duty 4: Modern Warfare", "Plants vs. Zombies", "Silent Hill", "God of War", "Sly Cooper",
    "Medal of Honor: Frontline", "Contra", "Duck Hunt", "Pac-Man", "Tetris", "Counter-Strike",
]


# ---------------------------------------------------------------- utilidades
def _usados(estado: dict, formato: str, dias: int) -> set[str]:
    limite = time.time() - dias * 86400
    return {x["id"] for x in estado.get("conversacion", []) if x.get("formato") == formato and x.get("ts", 0) >= limite}


def _apuntar(estado: dict, formato: str, ids: list[str]) -> None:
    lista = estado.setdefault("conversacion", [])
    lista += [{"formato": formato, "id": str(i), "ts": int(time.time())} for i in ids]
    estado["conversacion"] = lista[-400:]


def _ia_json(config: dict, sistema: str, usuario: str, etiqueta: str) -> dict | None:
    texto = ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                           config, json_mode=True, max_tokens=1200, temperature=0.7, etiqueta=etiqueta)
    if not texto:
        return None
    try:
        return json.loads(texto[texto.find("{"):texto.rfind("}") + 1])
    except ValueError:
        return None


def _hashtags(lista: list, fijos: tuple = ("#gaming", "#videojuegos")) -> str:
    tags: list[str] = []
    for h in list(lista or [])[:4] + list(fijos):
        h = "#" + re.sub(r"\W", "", str(h))
        if len(h) > 1 and h.lower() not in {t.lower() for t in tags}:
            tags.append(h)
    return " ".join(tags)


def _foto_suelta(archivo: Path, mensaje: str) -> str:
    """Post de Facebook con UNA imagen y el texto, sin línea de enlace (no es una noticia)."""
    page_id, token = facebook._credenciales()
    with open(archivo, "rb") as fh:
        r = facebook._post(f"{page_id}/photos", {"caption": mensaje, "published": "true", "access_token": token},
                           archivos={"source": ("radar_gamer.jpg", fh, "image/jpeg")})
    return r.get("post_id") or r.get("id")


def _registrar(estado: dict, formato: str, ident: str, titulo: str, titular: str, url: str, fuente: str,
               fb_id: str | None) -> None:
    n = Noticia(id=f"conversacion:{formato}:{ident}", titulo=titulo, resumen="", url=url, fuente=fuente,
                publicada_ts=time.time(), imagen=None)
    state.registrar(estado, n, titular, fb_id, formato=f"conversacion:{formato}", tema=formato)


# ---------------------------------------------------------------- 1) OFERTAS DEL DÍA
def _ofertas_steam(usados: set[str], n: int = 4) -> list[dict]:
    r = requests.get("https://store.steampowered.com/api/featuredcategories", headers=H_UA, timeout=25,
                     params={"cc": "mx", "l": "spanish"}).json()
    items = sorted(r.get("specials", {}).get("items", []), key=lambda it: -int(it.get("discount_percent") or 0))
    res = []
    for it in items:
        if len(res) >= n:
            break
        appid = str(it.get("id"))
        if appid in usados or int(it.get("discount_percent") or 0) < 30 or _NO_ES_JUEGO.search(it.get("name", "")):
            continue
        try:
            ficha = requests.get("https://store.steampowered.com/api/appdetails", headers=H_UA, timeout=20,
                                 params={"appids": appid, "cc": "mx", "l": "spanish"}).json()[appid].get("data") or {}
        except Exception:
            continue
        if ficha.get("type") != "game" or set((ficha.get("content_descriptors") or {}).get("ids") or []) & SIN_CONTENIDO_ADULTO:
            continue
        precio = ficha.get("price_overview") or {}
        if not precio.get("discount_percent"):
            continue
        res.append({
            "id": appid, "titulo": ficha.get("name") or it.get("name"),
            "dto": int(precio["discount_percent"]), "ahora": precio.get("final_formatted"),
            "antes": precio.get("initial_formatted"),
            "hasta": datetime.fromtimestamp(it["discount_expiration"], timezone.utc) if it.get("discount_expiration") else None,
            # Primero una CAPTURA del juego (sin logos ni letras que choquen con el -%), luego la portada
            "arte": [s.get("path_full") for s in (ficha.get("screenshots") or [])[:1]]
                    + [f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900_2x.jpg",
                       ficha.get("header_image")],
            "url": f"https://store.steampowered.com/app/{appid}/",
        })
    return res


def _imagen_oferta(o: dict, destino: Path) -> Path:
    arte = next((a for a in (_bajar(u) for u in o["arte"] if u) if a and a.width >= 400), None)
    lienzo = Image.new("RGBA", (W, H), OSCURO + (255,))
    if arte:
        lienzo = _cubrir(ImageEnhance.Color(arte).enhance(1.1), W, H)
    lienzo = _degradado(lienzo, 0.40)
    d = ImageDraw.Draw(lienzo)
    _marca(d)
    d.text((W // 2, 880), f"-{o['dto']}%", font=imagen._fuente("Anton-Regular.ttf", 190), fill=VERDE, anchor="ms",
           stroke_width=6, stroke_fill=(0, 0, 0))
    _texto_ajustado(d, o["titulo"], W // 2, 1010, W - 120, 84, 52, BLANCO)
    _pastilla(d, W // 2, 1060, f"{o['ahora']}  ·  ANTES {o['antes']}".upper(), VERDE, tam=42, centro=True)
    pie = "Steam · precio en México" + (f" · hasta el {_fecha(o['hasta'])}" if o.get("hasta") else "")
    d.text((W // 2, 1268), pie, font=imagen._fuente("BarlowCondensed-SemiBold.ttf", 36), fill=BLANCO, anchor="ms")
    lienzo.convert("RGB").save(destino, quality=92)
    return destino


def _imagen_portada_ofertas(n: int, gratis: int, destino: Path) -> Path:
    lienzo = Image.new("RGBA", (W, H), OSCURO + (255,))
    d = ImageDraw.Draw(lienzo)
    _marca(d)
    hoy = datetime.now(timezone.utc)
    d.text((W // 2, 520), "OFERTAS", font=imagen._fuente("Anton-Regular.ttf", 210), fill=BLANCO, anchor="ms")
    d.text((W // 2, 700), "DEL DÍA", font=imagen._fuente("Anton-Regular.ttf", 170), fill=VERDE, anchor="ms")
    extra = " + ".join(x for x in ((f"{gratis} GRATIS" if gratis else ""), (f"{n} REBAJADOS" if n else "")) if x)
    _pastilla(d, W // 2, 790, extra, VERDE, tam=48, centro=True)
    d.text((W // 2, 1000), f"{_fecha(hoy).upper()}", font=imagen._fuente("Anton-Regular.ttf", 64), fill=BLANCO,
           anchor="ms")
    d.text((W // 2, 1250), "DESLIZA PARA VER >>", font=imagen._fuente("BarlowCondensed-SemiBold.ttf", 48), fill=BLANCO,
           anchor="ms")
    lienzo.convert("RGB").save(destino, quality=92)
    return destino


_TIENDAS_SERIAS = ("steam", "epic", "gog", "playstation", "ps4", "ps5", "xbox", "nintendo", "switch", "prime",
                   "ubisoft", "ea app", "battle.net", "android", "ios")


def _gratis_gamerpower(usados: set[str], ya: set[str], n: int = 2) -> list[dict]:
    """Juegos REGALADOS en todas las plataformas (gamerpower.com, gratis y sin clave). Solo tiendas serias y
    juegos que costaban 10 dólares o más: nada de sorteos de relleno."""
    try:
        lista = requests.get("https://www.gamerpower.com/api/giveaways", params={"type": "game", "sort-by": "popularity"},
                             headers=H_UA, timeout=25).json()
    except Exception:
        return []
    res = []
    for g in lista if isinstance(lista, list) else []:
        plataformas = str(g.get("platforms") or "")
        titulo = re.sub(r"\s*\([^)]*\)\s*Giveaway$|\s*Giveaway$", "", str(g.get("title") or "")).strip()
        try:
            valor = float(str(g.get("worth") or "0").replace("$", ""))
        except ValueError:
            valor = 0.0
        if (f"gp:{g.get('id')}" in usados or titulo.lower() in ya or valor < 10 or g.get("status") != "Active"
                or not any(x in plataformas.lower() for x in _TIENDAS_SERIAS)
                or re.search(r"indiegala|itch\.io", plataformas + str(g.get("title")), re.I)):
            continue
        hasta = None
        if g.get("end_date") and g["end_date"] != "N/A":
            try:
                hasta = datetime.fromisoformat(g["end_date"]).replace(tzinfo=timezone.utc)
            except ValueError:
                pass
        res.append({"id": f"gp:{g['id']}", "titulo": titulo, "plataforma": plataformas.replace("PC, ", ""),
                    "valia": g.get("worth"), "hasta": hasta, "imagen": g.get("image") or g.get("thumbnail"),
                    "url": g.get("open_giveaway_url") or g.get("gamerpower_url")})
        if len(res) >= n:
            break
    return res


def ofertas(config: dict, estado: dict, prueba: bool) -> bool:
    datos = pagina.datos_dir()
    usados = _usados(estado, "ofertas", dias=7)
    try:
        lista = _ofertas_steam(usados)
    except Exception as exc:
        print(f"[aviso] Ofertas: Steam no responde ({exc}).")
        lista = []
    gratis = []
    try:
        gratis = [g for g in _juegos_epic()[0] if f"epic:{g['id']}" not in usados][:2]
    except Exception:
        pass
    # Consejo 07/12: lo GRATIS va primero y de TODAS las plataformas (es lo que más se comparte)
    otros = _gratis_gamerpower(usados, {g["titulo"].lower() for g in gratis})
    if len(lista) + len(gratis) + len(otros) < 2:
        print("[info] Ofertas: hoy no hay suficientes ofertas nuevas para un carrusel.")
        return False
    archivos = [_imagen_portada_ofertas(len(lista), len(gratis) + len(otros), datos / "conversacion_0.jpg")]
    from .series import _imagen_epic
    for i, g in enumerate(gratis):
        archivos.append(_imagen_epic(g, datos / f"conversacion_g{i}.jpg"))
    for i, g in enumerate(otros):
        arte = _bajar(g["imagen"]) if g.get("imagen") else None
        if arte:
            pie = f"{g['plataforma']} · antes {g['valia']}" + (f" · hasta el {_fecha(g['hasta'])}" if g.get("hasta") else "")
            archivos.append(_imagen_caja(arte, g["titulo"], datos / f"conversacion_p{i}.jpg", pastilla="¡GRATIS!",
                                         pie=pie))
    for i, o in enumerate(lista):
        archivos.append(_imagen_oferta(o, datos / f"conversacion_{i + 1}.jpg"))
    lineas = ["🎁 GRATIS Y 🔥 OFERTAS DEL DÍA: lo que vale la pena reclamar y comprar hoy"]
    for g in gratis:
        lineas.append(f"🎁 {g['titulo']}: GRATIS en Epic Games Store hasta el {_fecha(g['hasta'])}")
    for g in otros:
        hasta = f" hasta el {_fecha(g['hasta'])}" if g.get("hasta") else ""
        lineas.append(f"🎁 {g['titulo']}: GRATIS en {g['plataforma']} (antes {g['valia']}){hasta}")
    if lista:
        lineas.append("Ofertas de Steam (precios en México):")
    for o in lista:
        hasta = f", hasta el {_fecha(o['hasta'])}" if o.get("hasta") else ""
        lineas.append(f"🎮 {o['titulo']}: -{o['dto']} % → {o['ahora']} (antes {o['antes']}){hasta}")
    lineas += ["👉 ¿Cuál te llevarías tú? Y si ya jugaste alguno, ¿lo recomiendas o es humo?",
               "📌 Lo gratis y las mejores ofertas, todos los días. Guárdalo y pásaselo a quien le sirva 😉",
               _hashtags(["OfertasSteam", "JuegosBaratos", "Steam"])]
    mensaje = "\n\n".join(lineas)
    if prueba:
        print(f"[prueba] Ofertas: {len(archivos)} imágenes en data/ (no se publica)\n{mensaje}")
        return True
    fb = facebook.publicar_carrusel([str(a) for a in archivos], mensaje)
    print(f"[ok] Ofertas del día publicadas en Facebook: {fb}")
    try:
        if instagram.cuenta() and instagram.permite("carrusel"):
            print(f"[ok] Carrusel de ofertas en Instagram: "
                  f"{instagram.publicar_carrusel([str(a) for a in archivos[:10]], mensaje)}")
    except Exception as exc:
        print(f"[aviso] Instagram no aceptó el carrusel ({exc}).")
    estado = state.cargar()
    _apuntar(estado, "ofertas", [o["id"] for o in lista] + [f"epic:{g['id']}" for g in gratis] + [g["id"] for g in otros])
    _registrar(estado, "ofertas", f"{datetime.now(timezone.utc):%Y-%m-%d}", "Ofertas del día",
               "Ofertas del día", "https://store.steampowered.com/specials", "Steam", fb)
    state.guardar(estado)
    return True


# ---------------------------------------------------------------- 2) DEBATE
DEBATE_SISTEMA = """Eres el editor de Radar Gamer, página gaming latina. De estas noticias que ya publicamos,
elige la que MÁS opiniones distintas genera entre gamers (precio, polémica, decisión de una compañía, comparación)
y convierte esa noticia en un debate SANO. Usa SOLO los datos de la noticia: no inventes cifras ni declaraciones.
Claves JSON:
"indice": número de la noticia elegida (empieza en 0).
"pregunta": pregunta ABIERTA, máx. 70 caracteres, sin emoji (ej. "¿Vale la pena pagar 80 dólares por un juego?").
"contexto": 2 frases que expliquen la noticia a alguien que no la vio, con el dato clave.
"postura_a": 1 frase con un argumento a favor (como lo diría un gamer). "postura_b": 1 frase con el argumento contrario.
"hashtags": 2-3.
PROHIBIDO: pedir que comenten una letra, un número o un emoji, pedir likes o compartir, "etiqueta a…": Meta lo
castiga. Se pide la opinión y el porqué.
Responde SOLO JSON."""


def debate(config: dict, estado: dict, prueba: bool) -> bool:
    hace = time.time() - 36 * 3600
    usados = _usados(estado, "debate", dias=30)
    noticias = [p for p in estado.get("publicadas", [])
                if (p.get("ts") or 0) >= hace and not str(p.get("formato", "")).startswith("conversacion")
                and p.get("url") and p.get("url") not in usados][-15:]
    if len(noticias) < 3:
        print("[info] Debate: no hay noticias recientes suficientes.")
        return False
    lista = "\n".join(f"{i}. {p.get('titular')} — {p.get('titulo_original')}" for i, p in enumerate(noticias))
    d = _ia_json(config, DEBATE_SISTEMA, lista, "Debate")
    try:
        p = noticias[int(d["indice"])]
        pregunta = str(d["pregunta"]).strip()
    except (TypeError, KeyError, ValueError, IndexError):
        print("[aviso] Debate: la IA no devolvió un debate válido.")
        return False
    if re.search(r"comenta (un|una|la|el|tu) (letra|n[uú]mero|emoji)|dale like|comparte|etiqueta a", json.dumps(d).lower()):
        print("[aviso] Debate: el texto pedía interacción forzada (engagement bait); no se publica.")
        return False
    foto = imagen.obtener_foto(None, p["url"])
    destino = pagina.datos_dir() / "conversacion_debate.jpg"
    if foto is not None:  # diseño propio de conversación: que no parezca otra noticia en el feed
        archivo = _imagen_caja(foto, pregunta, destino, pastilla="DEBATE")
    elif not config.get("publicacion", {}).get("posts_sin_foto", False):
        # Decisión del usuario (15/12/2026): sin foto el debate era solo el fondo con el logo de Radar Gamer.
        # No se publica; la franja prueba nostalgia y, si tampoco, una noticia normal.
        print("[info] Debate: la noticia no trae foto (solo saldría el logo de Radar Gamer); no se publica.")
        return False
    else:
        archivo = imagen.crear_imagen(pregunta, p.get("fuente") or "", p["url"], None, "DEBATE",
                                      destino=destino, sin_foto=True)
    mensaje = "\n\n".join([
        f"🗣️ DEBATE: {pregunta}", str(d.get("contexto") or "").strip(),
        f"✅ Unos dicen: {str(d.get('postura_a') or '').strip()}",
        f"❌ Otros dicen: {str(d.get('postura_b') or '').strip()}",
        "👉 ¿Y tú qué piensas? Cuéntanos por qué: aquí se vale opinar diferente, con respeto 🤝",
        f"📰 Noticia: {p.get('fuente') or ''}", _hashtags(d.get("hashtags") or [])])
    if prueba:
        print(f"[prueba] Debate en {archivo} (no se publica)\n{mensaje}")
        return True
    fb = _foto_suelta(archivo, mensaje)
    print(f"[ok] Debate publicado en Facebook: {fb}")
    estado = state.cargar()
    _apuntar(estado, "debate", [p["url"]])
    _registrar(estado, "debate", p["url"], p.get("titulo_original") or pregunta, pregunta, p["url"],
               p.get("fuente") or "", fb)
    state.guardar(estado)
    return True


# ---------------------------------------------------------------- 3) NOSTALGIA
NOSTALGIA_SISTEMA = """Eres el editor de Radar Gamer, página gaming latina, y escribes "¿Te acuerdas?": un post de
nostalgia sobre un videojuego clásico. Usa SOLO los datos del resumen de Wikipedia que te paso (año, consola,
compañía, de qué iba). No inventes ventas, récords ni anécdotas.
Claves JSON:
"titular": máx. 55 caracteres, sin emoji, con el nombre del juego (ej. "¿TE ACUERDAS DE SPYRO THE DRAGON?").
"texto": 3 frases cálidas, como un amigo que recuerda: qué era, en qué consola y año, y un detalle del resumen.
"pregunta": abierta y personal (ej. "¿Lo jugaste? ¿En qué consola y con quién?").
"hashtags": 2-3 (el juego y #RetroGaming).
Responde SOLO JSON."""


def _wiki(idioma: str, titulo: str) -> dict:
    time.sleep(0.5)  # sin ráfagas: Wikimedia corta con 429
    try:
        r = requests.get(f"https://{idioma}.wikipedia.org/api/rest_v1/page/summary/"
                         f"{requests.utils.quote(titulo.replace(' ', '_'), safe='')}", headers=H_UA, timeout=20)
        return r.json() if r.ok else {}
    except Exception:
        return {}


EN = {"Pokémon Rojo y Azul": "Pokémon Red and Blue", "Pokémon Oro y Plata": "Pokémon Gold and Silver",
      "Prince of Persia: Las arenas del tiempo": "Prince of Persia: The Sands of Time",
      "God of War": "God of War (2005 video game)", "Silent Hill": "Silent Hill (video game)",
      "Contra": "Contra (video game)", "Bully": "Bully (video game)", "Duck Hunt": "Duck Hunt",
      "Counter-Strike": "Counter-Strike (video game)", "Sly Cooper": "Sly Cooper and the Thievius Raccoonus",
      "Tetris": "Tetris", "Pac-Man": "Pac-Man"}


def _resumen_wiki(titulo: str) -> dict | None:
    """Texto de la Wikipedia en español (o inglés) e IMAGEN de la inglesa: la española no admite portadas."""
    es, en = _wiki("es", titulo), _wiki("en", EN.get(titulo, titulo))
    img = ((en.get("originalimage") or en.get("thumbnail") or es.get("originalimage") or es.get("thumbnail")) or {}
           ).get("source")
    texto = es.get("extract") if es.get("type") == "standard" else en.get("extract")
    if not img or not texto or not re.search(r"videojuego|video game", texto, re.I):
        return None
    pagina_es = (es.get("content_urls") or {}).get("desktop", {}).get("page")
    limpio = re.sub(r"\s*\((videojuego|franquicia|video game|[^)]*\d{4}[^)]*)\)", "", es.get("title") or en.get("title") or titulo)
    return {"titulo": limpio, "extracto": texto, "imagen": img,
            "url": pagina_es or (en.get("content_urls") or {}).get("desktop", {}).get("page") or ""}

def _imagen_caja(portada: Image.Image, titular: str, destino: Path, pastilla: str = "NOSTALGIA",
                 pie: str = "") -> Path:
    """La "caja del juego": la portada (en Wikipedia es pequeña, ~250 px) centrada a un tamaño que no se
    pixela, sobre ella misma difuminada. Nunca estirada a pantalla completa."""
    from PIL import ImageFilter
    portada = portada.convert("RGB")
    fondo = _cubrir(portada, W, H).filter(ImageFilter.GaussianBlur(38))
    fondo = ImageEnhance.Brightness(fondo).enhance(0.55).convert("RGBA")
    escala = min(2.4, 620 / portada.height, 760 / portada.width)
    caja = portada.resize((int(portada.width * escala), int(portada.height * escala)), Image.LANCZOS)
    x, y = (W - caja.width) // 2, 170 + (640 - caja.height) // 2
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([x + 14, y + 18, x + caja.width + 14, y + caja.height + 18],
                                             radius=18, fill=(0, 0, 0, 170))
    fondo = Image.alpha_composite(fondo, sombra.filter(ImageFilter.GaussianBlur(14)))
    mascara = Image.new("L", caja.size, 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, caja.width - 1, caja.height - 1], radius=18, fill=255)
    fondo.paste(caja, (x, y), mascara)
    fondo = _degradado(fondo, 0.55)
    d = ImageDraw.Draw(fondo)
    _marca(d)
    arriba = _texto_ajustado(d, titular, W // 2, 1230, W - 110, 96, 56, BLANCO, max_lineas=3)
    _pastilla(d, W // 2, arriba - 40, pastilla, VERDE, tam=40, centro=True)
    if pie:
        d.text((W // 2, 1300), pie, font=imagen._fuente("BarlowCondensed-SemiBold.ttf", 36), fill=BLANCO, anchor="ms")
    fondo.convert("RGB").save(destino, quality=92)
    return destino


def nostalgia(config: dict, estado: dict, prueba: bool) -> bool:
    usados = _usados(estado, "nostalgia", dias=120)
    candidatos = [c for c in CLASICOS if c not in usados]
    random.shuffle(candidatos)
    for titulo in candidatos[:6]:
        w = _resumen_wiki(titulo)
        if not w:
            continue
        d = _ia_json(config, NOSTALGIA_SISTEMA, f"Juego: {w['titulo']}\nResumen de Wikipedia: {w['extracto'][:1500]}",
                     "Nostalgia")
        if not d or not d.get("titular") or not d.get("texto"):
            continue
        arte = _bajar(w["imagen"])
        if not arte:
            continue
        archivo = _imagen_caja(arte, str(d["titular"]), pagina.datos_dir() / "conversacion_nostalgia.jpg")
        mensaje = "\n\n".join([
            f"🕹️ {str(d['titular']).strip()}", str(d["texto"]).strip(), f"👉 {str(d.get('pregunta') or '').strip()}",
            "📌 Muy pronto, otro clásico que nos marcó.", "📚 Datos: Wikipedia",
            _hashtags(d.get("hashtags") or [], ("#RetroGaming", "#gaming"))])
        if prueba:
            print(f"[prueba] Nostalgia en {archivo} (no se publica)\n{mensaje}")
            return True
        fb = _foto_suelta(archivo, mensaje)
        print(f"[ok] Nostalgia publicada en Facebook: {fb}")
        estado = state.cargar()
        _apuntar(estado, "nostalgia", [titulo])
        _registrar(estado, "nostalgia", titulo, w["titulo"], str(d["titular"]), w["url"], "Wikipedia", fb)
        state.guardar(estado)
        return True
    print("[aviso] Nostalgia: no se pudo preparar ningún clásico.")
    return False


# ---------------------------------------------------------------- entrada
FORMATOS = {"ofertas": ofertas, "debate": debate, "nostalgia": nostalgia}


def publicar(formato: str, prueba: bool = False) -> bool:
    """formato: ofertas | debate | nostalgia | debate_nostalgia (alterna por día; si uno falla, el otro)."""
    config, estado = pagina.cargar_config(), state.cargar()
    imagen.aplicar_marca(config)
    formato = (formato or "").strip().lower()
    if formato in ("debate_nostalgia", "auto", ""):
        orden = ["debate", "nostalgia"] if datetime.now(timezone.utc).toordinal() % 2 else ["nostalgia", "debate"]
    else:
        orden = [formato]
    for f in orden:
        if f not in FORMATOS:
            print(f"[aviso] Formato de conversación desconocido: {f}")
            continue
        print(f"[info] Conversación: formato «{f}».")
        try:
            if FORMATOS[f](config, estado, prueba):
                return True
        except facebook.FacebookError:
            raise
        except Exception as exc:
            print(f"[aviso] Conversación «{f}» falló ({exc}).")
        estado = state.cargar()
    return False


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sys.exit(0 if publicar(args[0] if args else "auto", "--prueba" in sys.argv) else 1)
