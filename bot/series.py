"""Series fijas de Radar Gamer: contenido ÚTIL que la comunidad espera a la misma hora (como las
páginas de comunidad que más fidelizan). Gratis, sin claves y sin gastar tokens de IA:

- epic:     🎁 Juegos GRATIS de la semana en Epic Games Store (cada jueves, cuando cambian).
- fortnite: 🛒 Tienda de Fortnite de hoy (cada día, justo después del cambio de tienda).

Uso:  python -m bot.series epic        python -m bot.series fortnite        (--prueba: no publica)
"""
from __future__ import annotations

import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from . import facebook, imagen, instagram

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
MEMORIA = DATOS / "series.json"
W, H = 1080, 1350
H_UA = {"User-Agent": "Mozilla/5.0 (compatible; RadarGamerBot/1.0)"}
VERDE, BLANCO, OSCURO = imagen.VERDE, imagen.BLANCO, imagen.FONDO_ARRIBA
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
RAREZAS = {  # colores de fondo de las casillas, como en el juego
    "common": (110, 118, 130), "uncommon": (60, 150, 40), "rare": (40, 110, 210), "epic": (140, 60, 200),
    "legendary": (205, 110, 40), "mythic": (200, 160, 40), "marvel": (190, 40, 40), "dc": (40, 70, 170),
    "icon": (40, 150, 170), "gaminglegends": (70, 50, 160), "starwars": (30, 30, 40), "dark": (150, 30, 140),
    "slurp": (30, 170, 190), "shadow": (60, 60, 70), "frozen": (120, 170, 220), "lava": (200, 70, 50),
}


# ------------------------------------------------------------------ utilidades
def _f(tam: int, negrita: bool = True):
    return imagen._fuente("Anton-Regular.ttf" if negrita else "BarlowCondensed-SemiBold.ttf", tam)


def _bajar(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, headers=H_UA, timeout=30)
        r.raise_for_status()
        return ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGBA")
    except Exception:
        return None


def _fecha(dt: datetime) -> str:
    return f"{dt.day} de {MESES[dt.month - 1]}"


def _memoria() -> dict:
    try:
        return json.loads(MEMORIA.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _guardar(mem: dict) -> None:
    DATOS.mkdir(exist_ok=True)
    MEMORIA.write_text(json.dumps(mem, ensure_ascii=False, indent=1), encoding="utf-8")


def _cubrir(img: Image.Image, w: int, h: int) -> Image.Image:
    escala = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * escala) + 1, int(img.height * escala) + 1), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _degradado(lienzo: Image.Image, desde: float, fuerza: int = 245) -> Image.Image:
    col = Image.new("L", (1, H))
    for y in range(H):
        t = max(0.0, (y / H - desde) / (1 - desde))
        col.putpixel((0, y), int(fuerza * min(1.0, t * 1.3) ** 1.2))
    sombra = Image.new("RGBA", (W, H), OSCURO + (255,))
    sombra.putalpha(col.resize((W, H)))
    return Image.alpha_composite(lienzo, sombra)


def _marca(d: ImageDraw.ImageDraw, y: int = 70) -> None:
    """Sello oficial (logo) + 'RADAR GAMER' en letra pixel, arriba a la izquierda."""
    cx, r = 100, 48
    imagen.sello(d._image, cx, y, r)
    imagen.nombre_marca(d, cx + r + 18, y + 2, 28)


def _pastilla(d, x, y, texto, fondo, color=(10, 12, 16), tam=40, centro=False):
    f = _f(tam)
    ancho = f.getlength(texto) + 56
    alto = tam + 30
    if centro:
        x -= ancho / 2
    d.rounded_rectangle([x, y, x + ancho, y + alto], radius=alto // 2, fill=fondo)
    d.text((x + ancho / 2, y + alto / 2 + 2), texto, font=f, fill=color, anchor="mm")
    return ancho


def _texto_ajustado(d, texto, centro_x, y_base, ancho_max, tam_max, tam_min, color, max_lineas=2):
    """Escribe `texto` en mayúsculas lo más grande posible (máx. 2 líneas) hacia arriba desde y_base."""
    palabras = texto.upper().split()
    for tam in range(tam_max, tam_min - 1, -4):
        f = _f(tam)
        lineas = imagen._maquetar(palabras, f, ancho_max)
        if len(lineas) <= max_lineas and all(f.getlength(p) <= ancho_max for p in palabras):
            break
    alto = int(-f.getbbox("HÁ", anchor="ls")[1] * 1.2)
    y = y_base - (len(lineas) - 1) * alto
    for linea in lineas:
        d.text((centro_x, y), " ".join(palabras[i] for i in linea), font=f, fill=color, anchor="ms",
               stroke_width=4, stroke_fill=(0, 0, 0))
        y += alto
    return y_base - len(lineas) * alto


def _publicar(archivos: list[Path], mensaje: str, prueba: bool) -> None:
    if prueba:
        print(f"[prueba] No se publica. {len(archivos)} imágenes en data/:\n{mensaje}")
        return
    fb = facebook.publicar_carrusel([str(a) for a in archivos], mensaje)
    print(f"[ok] Publicado en Facebook: {fb}")
    try:
        if instagram.cuenta() and instagram.permite("carrusel"):
            print(f"[ok] Carrusel en Instagram: {instagram.publicar_carrusel([str(a) for a in archivos], mensaje)}")
    except Exception as exc:
        print(f"[aviso] Instagram falló ({exc}).")


# ------------------------------------------------------------------ EPIC: juegos gratis
def _juegos_epic() -> tuple[list[dict], list[dict]]:
    r = requests.get("https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions",
                     params={"locale": "es-MX", "country": "MX", "allowCountries": "MX"}, headers=H_UA, timeout=30)
    r.raise_for_status()
    ahora, pronto = [], []
    for e in r.json()["data"]["Catalog"]["searchStore"]["elements"]:
        precio = (e.get("price") or {}).get("totalPrice") or {}
        if not precio.get("originalPrice"):  # free-to-play de siempre: no es noticia
            continue
        promos = e.get("promotions") or {}

        def gratis(lista):
            for bloque in lista or []:
                for p in bloque.get("promotionalOffers") or []:
                    if (p.get("discountSetting") or {}).get("discountPercentage") == 0:
                        return p
            return None

        imgs = {k["type"]: k["url"] for k in e.get("keyImages", [])}
        slug = e.get("productSlug") or ((e.get("catalogNs") or {}).get("mappings") or [{}])[0].get("pageSlug") or ""
        juego = {"id": e["id"], "titulo": e["title"], "alta": imgs.get("OfferImageTall") or imgs.get("Thumbnail"),
                 "ancha": imgs.get("OfferImageWide") or imgs.get("featuredMedia"),
                 "url": f"https://store.epicgames.com/es-MX/p/{slug.split('/')[0]}" if slug else
                 "https://store.epicgames.com/es-MX/free-games"}
        p = gratis(promos.get("promotionalOffers"))
        if p and precio.get("discountPrice") == 0:
            ahora.append({**juego, "hasta": datetime.fromisoformat(p["endDate"].replace("Z", "+00:00"))})
            continue
        p = gratis(promos.get("upcomingPromotionalOffers"))
        if p:
            pronto.append({**juego, "desde": datetime.fromisoformat(p["startDate"].replace("Z", "+00:00"))})
    return ahora, pronto


def _imagen_epic(juego: dict, destino: Path) -> Path:
    arte = _bajar(juego["alta"] or juego["ancha"]) if (juego["alta"] or juego["ancha"]) else None
    lienzo = Image.new("RGBA", (W, H), OSCURO + (255,))
    if arte:
        lienzo = _cubrir(ImageEnhance.Color(arte).enhance(1.1), W, H)
    lienzo = _degradado(lienzo, 0.42)
    d = ImageDraw.Draw(lienzo)
    _marca(d)
    d.text((W // 2, 905), "¡GRATIS!", font=_f(170), fill=VERDE, anchor="ms", stroke_width=6, stroke_fill=(0, 0, 0))
    _texto_ajustado(d, juego["titulo"], W // 2, 1040, W - 120, 92, 56, BLANCO)
    _pastilla(d, W // 2, 1110, f"HASTA EL {_fecha(juego['hasta']).upper()}", VERDE, tam=44, centro=True)
    d.text((W // 2, 1268), "Epic Games Store · Gratis para siempre si lo reclamas a tiempo",
           font=_f(34, False), fill=BLANCO, anchor="ms")
    lienzo.convert("RGB").save(destino, quality=92)
    return destino


def _imagen_epic_pronto(juegos: list[dict], destino: Path) -> Path:
    lienzo = Image.new("RGBA", (W, H), OSCURO + (255,))
    d = ImageDraw.Draw(lienzo)
    _marca(d)
    d.text((W // 2, 250), "LA PRÓXIMA SEMANA", font=_f(96), fill=BLANCO, anchor="ms")
    d.text((W // 2, 330), "TAMBIÉN GRATIS", font=_f(72), fill=VERDE, anchor="ms")
    juegos = juegos[:4]
    cols = 2 if len(juegos) > 1 else 1
    filas = (len(juegos) + cols - 1) // cols
    gap = 30
    cw = (W - 120 - (cols - 1) * gap) // cols if cols > 1 else 560
    ch = min(int(cw * 1.33), (H - 400 - 150 - filas * 70 - (filas - 1) * gap) // filas)
    x_ini = (W - (cols * cw + (cols - 1) * gap)) // 2
    for i, j in enumerate(juegos):
        x = x_ini + (i % cols) * (cw + gap)
        y = 400 + (i // cols) * (ch + 70 + gap)
        arte = _bajar(j["alta"] or j["ancha"]) if (j["alta"] or j["ancha"]) else None
        if arte:
            celda = _cubrir(arte, cw, ch)
            mask = Image.new("L", (cw, ch), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw - 1, ch - 1], radius=22, fill=255)
            lienzo.paste(celda, (x, y), mask)
        f = _f(40)
        nombre = j["titulo"].upper()
        while f.getlength(nombre) > cw and len(nombre) > 4:
            nombre = nombre[:-2].rstrip() + "…" if not nombre.endswith("…") else nombre[:-2] + "…"
        d.text((x + cw // 2, y + ch + 50), nombre, font=f, fill=BLANCO, anchor="ms")
    desde = min(j["desde"] for j in juegos)
    _pastilla(d, W // 2, H - 110, f"DESDE EL {_fecha(desde).upper()}", VERDE, tam=40, centro=True)
    lienzo.convert("RGB").save(destino, quality=92)
    return destino


def serie_epic(prueba: bool = False) -> None:
    ahora, pronto = _juegos_epic()
    if not ahora:
        print("[info] Epic no regala ningún juego ahora mismo.")
        return
    mem = _memoria()
    clave = ",".join(sorted(j["id"] for j in ahora))
    if mem.get("epic") == clave and not prueba:
        print("[info] Estos juegos gratis de Epic ya se publicaron.")
        return
    archivos = [_imagen_epic(j, DATOS / f"serie_epic_{i}.jpg") for i, j in enumerate(ahora[:4])]
    if pronto:
        archivos.append(_imagen_epic_pronto(pronto, DATOS / "serie_epic_pronto.jpg"))
    nombres = " y ".join(j["titulo"] for j in ahora) if len(ahora) <= 2 else \
        ", ".join(j["titulo"] for j in ahora[:-1]) + " y " + ahora[-1]["titulo"]
    lineas = [f"🎁 ¡JUEGOS GRATIS esta semana en Epic Games Store!",
              f"Reclama {nombres} y {'quédatelo' if len(ahora) == 1 else 'quédatelos'} para siempre. Tienes hasta el {_fecha(ahora[0]['hasta'])}."]
    if pronto:
        lineas.append(f"👀 Y la próxima semana: {', '.join(j['titulo'] for j in pronto[:4])}.")
    lineas += ["👉 ¿Cuál vas a reclamar? ¿Ya lo tenías?",
               "📌 Cada jueves te avisamos de los juegos gratis. ¡Síguenos para no perderte ninguno!",
               f"🔗 {ahora[0]['url']}",
               "#JuegosGratis #EpicGames #EpicGamesStore #gaming #videojuegos"]
    _publicar(archivos, "\n\n".join(lineas), prueba)
    if not prueba:
        mem["epic"] = clave
        _guardar(mem)


# ------------------------------------------------------------------ FORTNITE: tienda del día
def _tienda_fortnite() -> tuple[list[dict], str | None, datetime]:
    r = requests.get("https://fortnite-api.com/v2/shop", params={"language": "es-419"}, headers=H_UA, timeout=40)
    r.raise_for_status()
    datos = r.json()["data"]
    fecha = datetime.fromisoformat(datos["date"].replace("Z", "+00:00"))
    hoy = fecha.date().isoformat()
    objetos, vistos = [], set()
    for e in datos.get("entries") or []:
        items = e.get("brItems") or []
        if not items:  # pistas musicales, coches… sin imagen de personaje
            continue
        nda = e.get("newDisplayAsset") or {}
        img = next((m.get("image") for m in nda.get("renderImages") or [] if m.get("image")), None)
        it = items[0]
        img = img or (it.get("images") or {}).get("featured") or (it.get("images") or {}).get("icon")
        nombre = (e.get("bundle") or {}).get("name") or it.get("name")
        if not img or not nombre or nombre in vistos:
            continue
        vistos.add(nombre)
        rareza = ((it.get("series") or {}).get("backendValue") or (it.get("rarity") or {}).get("value") or "")
        rareza = rareza.lower().replace("series", "").replace("efortrarity::", "")
        colores = (it.get("series") or {}).get("colors") or []
        if colores:  # color oficial de la serie (ídolos, leyendas, Marvel…)
            h = colores[0][:6]
            rareza = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        tipo = (it.get("type") or {}).get("value", "")
        nuevo = (e.get("inDate") or "")[:10] == hoy or "nuevo" in str((e.get("banner") or {}).get("value", "")).lower()
        antes, ahora = e.get("regularPrice") or 0, e.get("finalPrice") or 0
        descuento = round(100 * (1 - ahora / antes)) if antes > ahora > 0 else 0
        objetos.append({"nombre": nombre, "precio": ahora, "antes": antes, "descuento": descuento, "img": img,
                        "rareza": rareza, "nuevo": nuevo, "lote": bool(e.get("bundle")), "tipo": tipo,
                        "seccion": (e.get("layout") or {}).get("name", "")})
    # Primero lo nuevo, luego lotes y trajes (lo más vistoso), luego lo más caro
    objetos.sort(key=lambda o: (not o["nuevo"], not o["lote"], o["tipo"] != "outfit", -o["precio"]))
    return objetos, datos.get("vbuckIcon"), fecha


def _casilla(obj: dict, tam: int, icono_pavos: Image.Image | None) -> Image.Image:
    if isinstance(obj["rareza"], tuple):
        color = obj["rareza"]
    else:
        color = next((c for k, c in RAREZAS.items() if k in obj["rareza"]), RAREZAS["rare"])
    color = tuple(int(c * 0.85) for c in color)  # algo más oscuro para que el texto blanco se lea
    casilla = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    fondo = Image.new("RGBA", (tam, tam), color + (255,))
    brillo = Image.new("L", (tam, tam), 0)
    ImageDraw.Draw(brillo).ellipse([-tam * 0.3, -tam * 0.4, tam * 1.3, tam * 0.9], fill=110)
    fondo = Image.composite(Image.new("RGBA", (tam, tam), tuple(min(255, c + 70) for c in color) + (255,)),
                            fondo, brillo.filter(ImageFilter.GaussianBlur(tam // 6)))
    mask = Image.new("L", (tam, tam), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, tam - 1, tam - 1], radius=24, fill=255)
    casilla.paste(fondo, (0, 0), mask)
    arte = _bajar(obj["img"])
    if arte:
        # La skin ENTERA (cabeza y pies) por encima de la banda del nombre: se quita el borde
        # transparente y se encaja (sin recortar) en el hueco libre de la casilla
        arte = arte.convert("RGBA")
        caja = arte.getchannel("A").getbbox()
        if caja:
            arte = arte.crop(caja)
        alto_libre = tam - int(tam * 0.27) - int(tam * 0.03)
        escala = min((tam - 20) / arte.width, alto_libre / arte.height)
        arte = arte.resize((max(1, int(arte.width * escala)), max(1, int(arte.height * escala))), Image.LANCZOS)
        capa = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
        capa.paste(arte, ((tam - arte.width) // 2, int(tam * 0.03) + (alto_libre - arte.height)), arte)
        casilla.paste(capa, (0, 0), Image.composite(capa.getchannel("A"), Image.new("L", (tam, tam), 0), mask))
    d = ImageDraw.Draw(casilla)
    banda = int(tam * 0.3)
    sombra = Image.new("RGBA", (tam, banda), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sombra)
    for y in range(banda):
        ds.line([(0, y), (tam, y)], fill=(0, 0, 0, int(220 * y / banda)))
    casilla.alpha_composite(sombra, (0, tam - banda))
    nombre = obj["nombre"].upper()
    t_nombre = int(tam * 0.11)
    f = _f(t_nombre)
    while f.getlength(nombre) > tam - 24 and t_nombre > int(tam * 0.075):  # antes de cortar, letra más pequeña
        t_nombre -= 2
        f = _f(t_nombre)
    while f.getlength(nombre) > tam - 24 and len(nombre) > 4:
        nombre = nombre[:-2] + "…" if not nombre.endswith("…") else nombre[:-2] + "…"
    d.text((tam // 2, tam - int(tam * 0.13)), nombre, font=f, fill=BLANCO, anchor="ms")
    fp = _f(int(tam * 0.1))
    precio = f"{obj['precio']:,}"
    ancho = fp.getlength(precio) + (int(tam * 0.1) + 8 if icono_pavos else 0)
    x0 = (tam - ancho) / 2
    if icono_pavos:
        ic = icono_pavos.resize((int(tam * 0.1), int(tam * 0.1)))
        casilla.alpha_composite(ic, (int(x0), tam - int(tam * 0.1) - 10))
        x0 += ic.width + 8
    d.text((x0, tam - 12), precio, font=fp, fill=BLANCO, anchor="ls")
    if obj["nuevo"]:
        _pastilla(d, 14, 14, "NUEVO", VERDE, tam=int(tam * 0.08))
    if obj.get("descuento"):  # rebaja (lotes): lo que más se comparte
        texto = f"-{obj['descuento']}%"
        ancho = _f(int(tam * 0.08)).getlength(texto) + 56
        _pastilla(d, tam - 14 - ancho, 14, texto, imagen.ROSA, color=BLANCO, tam=int(tam * 0.08))
    return casilla


def _imagen_tienda(objetos: list[dict], titulo: str, subtitulo: str, icono, destino: Path) -> Path:
    lienzo = Image.new("RGBA", (W, H), OSCURO + (255,))
    fondo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    df = ImageDraw.Draw(fondo)
    for k in range(6):  # brillos de color de fondo
        df.ellipse([-300 + k * 260, 200 + (k % 2) * 500, 300 + k * 260, 800 + (k % 2) * 500],
                   fill=(60, 30 + k * 10, 140, 60))
    lienzo = Image.alpha_composite(lienzo, fondo.filter(ImageFilter.GaussianBlur(120)))
    d = ImageDraw.Draw(lienzo)
    _marca(d)
    d.text((W // 2, 215), titulo, font=_f(86), fill=BLANCO, anchor="ms", stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((W // 2, 275), subtitulo, font=_f(44), fill=VERDE, anchor="ms")
    tam, gap = 312, 24
    x0 = (W - 3 * tam - 2 * gap) // 2
    for i, o in enumerate(objetos[:9]):
        x = x0 + (i % 3) * (tam + gap)
        y = 320 + (i // 3) * (tam + gap)
        lienzo.alpha_composite(_casilla(o, tam, icono), (x, y))
    lienzo.convert("RGB").save(destino, quality=92)
    return destino


def serie_fortnite(prueba: bool = False, paginas: int = 4) -> None:
    objetos, url_icono, fecha = _tienda_fortnite()
    if not objetos:
        print("[info] La tienda de Fortnite vino vacía.")
        return
    mem = _memoria()
    dia = fecha.date().isoformat()
    if mem.get("fortnite") == dia and not prueba:
        print("[info] La tienda de hoy ya se publicó.")
        return
    icono = _bajar(url_icono) if url_icono else None
    nuevos = sum(o["nuevo"] for o in objetos)
    archivos = []
    for p in range(min(paginas, (len(objetos) + 8) // 9)):
        tramo = objetos[p * 9:(p + 1) * 9]
        if p == 0:
            sub = f"{nuevos} NOVEDADES HOY" if nuevos else "LO MÁS DESTACADO"
        else:
            sub = "MÁS NOVEDADES" if any(o["nuevo"] for o in tramo) else "TAMBIÉN EN LA TIENDA"
        archivos.append(_imagen_tienda(tramo, f"TIENDA DE FORTNITE · {fecha.day} {MESES[fecha.month - 1][:3].upper()}",
                                       sub, icono, DATOS / f"serie_fortnite_{p}.jpg"))
    destacados = [o["nombre"] for o in objetos[:4]]
    rebajas = sorted((o for o in objetos if o.get("descuento")), key=lambda o: -o["descuento"])[:3]
    def _pv(n):
        return f"{n:,}"
    lineas = [f"🛒 TIENDA DE FORTNITE de hoy, {_fecha(fecha)}",
              (f"🔥 {nuevos} novedades" if nuevos else "🔥 Lo más destacado") + f": {', '.join(destacados)}… "
              f"Desliza para verla completa 👉"]
    if rebajas:
        lineas.append("💸 Rebajas: " + " · ".join(f"{o['nombre']} a {_pv(o['precio'])} paVos (antes {_pv(o['antes'])})"
                                               for o in rebajas))
    lineas += [
              "👉 ¿Qué te vas a comprar hoy? ¿Algo merece la pena?",
              "📌 Cada día a esta hora, la tienda nueva. ¡Activa las notificaciones!",
              "#Fortnite #TiendaFortnite #FortniteShop #gaming #videojuegos"]
    _publicar(archivos, "\n\n".join(lineas), prueba)
    if not prueba:
        mem["fortnite"] = dia
        _guardar(mem)


def main() -> int:
    args = [a.lower() for a in sys.argv[1:]]
    prueba = "--prueba" in args or os.environ.get("MODO_PRUEBA", "").lower() == "true"
    if not prueba and not facebook.permite("foto"):
        print("[info] Las series son fotos y Facebook va solo con reels (config facebook_formatos): no se publica.")
        return 0
    DATOS.mkdir(exist_ok=True)
    if "epic" in args:
        serie_epic(prueba)
    elif "fortnite" in args:
        serie_fortnite(prueba)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
