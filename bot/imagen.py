"""Crea la imagen de cada publicación: foto de la noticia + marca Radar Gamer + titular.

Formato 1080x1350 (4:5), el que más espacio ocupa en el muro de Facebook en el móvil.
Si la noticia no trae foto (o no se puede descargar), usa un fondo propio de Radar Gamer.
"""
from __future__ import annotations

import io
import math
import re
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

RAIZ = Path(__file__).resolve().parent.parent
FUENTES = RAIZ / "assets" / "fonts"
W, H = 1080, 1350
MARGEN = 64

FONDO_ARRIBA = (6, 10, 20)
FONDO_ABAJO = (10, 28, 42)
VERDE = (57, 255, 136)
CIAN = (34, 211, 238)
ROSA = (255, 46, 136)
BLANCO = (245, 250, 255)

# True si la última imagen creada con crear_imagen() no tenía foto real y usa el fondo de la marca
# (main.py no hace historia con esas: se ven como solo el logo de Radar Gamer)
ULTIMA_CON_FONDO_MARCA = False

USER_AGENT = "Mozilla/5.0 (compatible; GamingNewsBot/1.0)"
MAX_BYTES = 12 * 1024 * 1024
_OG_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)(?::src)?["\'][^>]*content=["\']([^"\']+)'
    r'|<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\'](?:og:image|twitter:image)["\']',
    re.I,
)


def _fuente(nombre: str, tam: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FUENTES / nombre), tam)


def _descargar(url: str, max_bytes: int = MAX_BYTES) -> bytes | None:
    try:
        with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20, stream=True) as r:
            if r.status_code != 200:
                return None
            datos = b""
            for trozo in r.iter_content(64 * 1024):
                datos += trozo
                if len(datos) > max_bytes:
                    return None
            return datos
    except requests.RequestException:
        return None


_GENERICA_RE = re.compile(r"logo|placeholder|default|avatar|favicon|sprite|blank|no-?image", re.I)


def _imagen_generica(url: str) -> bool:
    """Imágenes que NO son de la noticia (logo del medio, imagen por defecto…)."""
    return bool(_GENERICA_RE.search(url.rsplit("/", 1)[-1]))


def _imagen_plana(img: Image.Image) -> bool:
    """Gráficos planos con muy pocos colores (logos, banners): no representan la noticia."""
    muestra = img.convert("RGB").resize((64, 64), Image.NEAREST).quantize(colors=64)
    cuentas = sorted((n for n, _ in (muestra.getcolors(64) or [])), reverse=True)
    if sum(cuentas[:4]) / (64 * 64) > 0.8:  # 4 colores cubren más del 80 %: es un gráfico plano
        return True
    # Banner de marcas: fondo claro y casi sin color (blanco/gris) en más de la mitad de la imagen
    hsv = img.convert("RGB").resize((128, 72)).convert("HSV")
    claros = sum(1 for _, s, v in hsv.getdata() if v > 200 and s < 40)
    return claros / (128 * 72) > 0.5


def _foto_de_la_noticia(imagen_rss: str | None, url_noticia: str) -> Image.Image | None:
    """Foto de ESA noticia, para que imagen y noticia sean coherentes.
    Primero la portada que el medio eligió para el artículo (og:image); si no, la del RSS.
    Descarta logos, imágenes por defecto y gráficos planos; si no queda ninguna válida,
    se usa el fondo propio de Radar Gamer (nunca una foto de otra noticia)."""
    candidatas = []
    html = _descargar(url_noticia, max_bytes=2 * 1024 * 1024)
    if html:
        m = _OG_RE.search(html.decode("utf-8", "ignore"))
        if m:
            candidatas.append((m.group(1) or m.group(2)).replace("&amp;", "&"))
    if imagen_rss and imagen_rss not in candidatas:
        candidatas.append(imagen_rss)
    for url in candidatas:
        if _imagen_generica(url):
            print(f"[info] Imagen descartada por genérica: {url}")
            continue
        datos = _descargar(url)
        if not datos:
            continue
        try:
            img = Image.open(io.BytesIO(datos))
            img.load()
            if img.width < 400 or img.height < 250:  # miniaturas diminutas
                continue
            img = ImageOps.exif_transpose(img).convert("RGB")
            if _imagen_plana(img):
                print(f"[info] Imagen descartada por ser un gráfico plano (logo/banner): {url}")
                continue
            return img
        except Exception:  # imagen dañada o formato raro: probamos la siguiente
            continue
    return None


def obtener_foto(imagen_rss: str | None, url_noticia: str) -> Image.Image | None:
    """Foto válida de la noticia o None si no tiene (para poder saltar esa noticia)."""
    return _foto_de_la_noticia(imagen_rss, url_noticia)


def _fondo_marca() -> Image.Image:
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(FONDO_ARRIBA[i] + (FONDO_ABAJO[i] - FONDO_ARRIBA[i]) * t) for i in range(3)))
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dc = ImageDraw.Draw(capa)
    for x in range(0, W, 90):
        dc.line([(x, 0), (x, H)], fill=CIAN + (16,), width=2)
    for y in range(0, H, 90):
        dc.line([(0, y), (W, y)], fill=CIAN + (16,), width=2)
    cx, cy, r = W // 2, int(H * 0.36), 380
    for k in range(1, 5):
        rr = r * k / 4
        dc.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=VERDE + (40 + 25 * k,), width=4)
    dc.line([(cx - r, cy), (cx + r, cy)], fill=VERDE + (50,), width=2)
    dc.line([(cx, cy - r), (cx, cy + r)], fill=VERDE + (50,), width=2)
    for i in range(70):
        a = int(110 * (i / 70) ** 2)
        dc.pieslice([cx - r, cy - r, cx + r, cy + r], -160 + i, -159 + i, fill=VERDE + (a,))
    brillo = capa.filter(ImageFilter.GaussianBlur(8))
    return Image.alpha_composite(Image.alpha_composite(img.convert("RGBA"), brillo), capa).convert("RGB")


def _recortar_llenando(img: Image.Image) -> Image.Image:
    escala = max(W / img.width, H / img.height)
    img = img.resize((math.ceil(img.width * escala), math.ceil(img.height * escala)), Image.LANCZOS)
    x = (img.width - W) // 2
    y = max(0, int((img.height - H) * 0.3))  # algo más arriba del centro: suelen estar las caras
    return img.crop((x, y, x + W, y + H))


def _encuadrar(img: Image.Image, centro_y: float = 0.32) -> Image.Image:
    """Encaja la foto en el formato vertical SIN recortes extremos.
    - Fotos verticales o casi cuadradas: llenan todo el fondo (como siempre).
    - Fotos anchas (16:9…): se ven casi enteras en la parte de arriba, sobre un fondo hecho con la
      misma foto desenfocada y oscurecida. Así nunca queda un trozo irreconocible (una aleta, medio logo)."""
    proporcion = img.width / img.height
    if proporcion <= 1.15:
        return _recortar_llenando(img)
    fondo = ImageEnhance.Brightness(_recortar_llenando(img).filter(ImageFilter.GaussianBlur(45))).enhance(0.45)
    if proporcion > 1.95:  # solo las ultrapanorámicas pierden un poco de los lados; las 16:9 se ven enteras
        ancho = int(img.height * 1.95)
        x = (img.width - ancho) // 2
        img = img.crop((x, 0, x + ancho, img.height))
    alto = round(W * img.height / img.width)
    foto = img.resize((W, alto), Image.LANCZOS)
    y = max(0, int(H * centro_y - alto / 2))
    fondo.paste(foto, (0, y))
    return fondo


def lienzo_galeria(img: Image.Image) -> Image.Image:
    """Foto real extra de la galería en 4:5 (1080x1350): entera, sin texto encima, con fondo desenfocado
    si no llena el formato (Instagram recorta todo el carrusel a la proporción de la primera imagen)."""
    return ImageEnhance.Color(_encuadrar(img.convert("RGB"), centro_y=0.5)).enhance(1.08).convert("RGB")


# ------------------------------------------------------------------ diseño

GRIS = (190, 200, 212)
X_TEXTO = MARGEN + 32      # el titular empieza tras la barra verde
Y_SEPARADOR = H - 134      # línea fina sobre el pie
Y_PIE = H - 87             # centro vertical del texto del pie


def _avivar(img: Image.Image) -> Image.Image:
    """Colores un poco más vivos y nítidos, sin cambiar el aspecto de la foto."""
    img = ImageEnhance.Color(img).enhance(1.18)
    img = ImageEnhance.Contrast(img).enhance(1.06)
    return img.filter(ImageFilter.UnsharpMask(radius=2, percent=40, threshold=3))


def _degradado_inferior(y_inicio: int) -> Image.Image:
    """Oscurece suavemente desde y_inicio hasta abajo (donde va el texto) y un poco arriba (logo)."""
    col = Image.new("L", (1, H))
    for y in range(H):
        arriba = 120 * max(0.0, 1 - y / 220)
        if y < y_inicio:
            abajo = 0.0
        else:
            t = min(1.0, (y - y_inicio) / max(1, (H - 150) - y_inicio))
            abajo = 245 * t ** 1.3
        col.putpixel((0, y), int(max(arriba, abajo)))
    capa = Image.new("RGBA", (W, H), FONDO_ARRIBA + (255,))
    capa.putalpha(col.resize((W, H)))
    return capa


SELLO = RAIZ / "assets" / "sello_rg.png"
PIXEL = "PressStart2P-Regular.ttf"

# Marca de la página (Radar Gamer por defecto; las otras páginas la cambian en su paginas/<nombre>.yaml)
MARCA = {"palabra1": "RADAR", "palabra2": "GAMER", "pie": "NOTICIAS AL MINUTO", "fuente": PIXEL,
         "iniciales": "RG"}


def aplicar_marca(config: dict) -> None:
    """Pone el color, el nombre y el sello de la página elegida en todas las imágenes y vídeos."""
    global VERDE, SELLO
    m = config.get("marca") or {}
    for k in ("palabra1", "palabra2", "pie", "fuente", "iniciales"):
        if m.get(k) is not None:
            MARCA[k] = str(m[k])
    if m.get("color"):
        VERDE = tuple(int(x) for x in m["color"])
    if "sello" in m:
        SELLO = RAIZ / m["sello"] if m["sello"] else RAIZ / "assets" / "_sin_sello_"


def ruta_datos(nombre: str) -> Path:
    from . import pagina
    return pagina.datos_dir() / nombre


def sello(capa: Image.Image, cx: float, cy: float, r: float) -> None:
    """Pega el sello oficial (el logo: radar + RG pixel 3D) centrado en (cx, cy) con radio r.
    Si falta el archivo, dibuja el círculo sencillo de antes."""
    if SELLO.exists():
        s = Image.open(SELLO).convert("RGBA").resize((int(2 * r), int(2 * r)), Image.LANCZOS)
        sombra = Image.new("RGBA", capa.size, (0, 0, 0, 0))
        ImageDraw.Draw(sombra).ellipse([cx - r, cy - r + 6, cx + r, cy + r + 6], fill=(0, 0, 0, 150))
        capa.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(r * 0.15)))
        capa.alpha_composite(s, (int(cx - r), int(cy - r)))
        return
    d = ImageDraw.Draw(capa)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=FONDO_ARRIBA + (235,), outline=VERDE, width=max(3, int(r / 10)))
    d.text((cx, cy + 2), MARCA["iniciales"], font=_fuente("Anton-Regular.ttf", int(r * 0.9)), fill=BLANCO,
           anchor="mm")


def nombre_marca(d: ImageDraw.ImageDraw, x: float, cy: float, tam: int) -> None:
    """Nombre de la página (ej. 'RADAR GAMER') con la letra del logo: blanco + color, contorno negro."""
    try:
        f = _fuente(MARCA["fuente"], tam)
    except OSError:
        f = _fuente("Anton-Regular.ttf", int(tam * 1.5))
    p1, p2 = MARCA["palabra1"], MARCA["palabra2"]
    ancho_radar = f.getlength(p1 + " ")
    for palabra, xx, color in ((p1, x, BLANCO), (p2, x + ancho_radar, VERDE)):
        off = max(2, tam // 8)
        d.text((xx + off, cy + off), palabra, font=f, fill=(0, 0, 0), anchor="lm", stroke_width=max(2, tam // 6),
               stroke_fill=(0, 0, 0))
        d.text((xx, cy), palabra, font=f, fill=color, anchor="lm", stroke_width=max(2, tam // 6), stroke_fill=(0, 0, 0))


def _logo(d: ImageDraw.ImageDraw, capa: Image.Image | None = None) -> None:
    cx, cy, r = 110, 110, 50
    if capa is not None:
        sello(capa, cx, cy, r)
    nombre_marca(d, cx + r + 22, cy + 2, 30)


def _etiqueta(d: ImageDraw.ImageDraw, texto: str, y: int) -> None:
    """Pastilla rosa redondeada con punto blanco (ej. OFICIAL)."""
    f = _fuente("BarlowCondensed-SemiBold.ttf", 38)
    texto = texto.upper()
    alto = 62
    ancho = int(f.getlength(texto)) + 74
    d.rounded_rectangle([MARGEN, y, MARGEN + ancho, y + alto], radius=alto // 2, fill=ROSA)
    d.ellipse([MARGEN + 24, y + alto // 2 - 9, MARGEN + 42, y + alto // 2 + 9], fill=BLANCO)
    d.text((MARGEN + 54, y + alto // 2 + 1), texto, font=f, fill=BLANCO, anchor="lm")


def _normalizar(palabra: str) -> str:
    return re.sub(r"[^\wÁÉÍÓÚÜÑ]", "", palabra.upper())


def _verdes(palabras: list[str], destacar: list[str] | None) -> list[bool]:
    """Marca en verde, como mucho, la primera frase de `destacar` (máx. 3 palabras seguidas)."""
    marcas = [False] * len(palabras)
    norm = [_normalizar(p) for p in palabras]
    for frase in destacar or []:
        objetivo = [n for n in (_normalizar(p) for p in str(frase).split()) if n][:3]
        k = len(objetivo)
        for i in range(len(norm) - k + 1):
            if k and norm[i:i + k] == objetivo:
                marcas[i:i + k] = [True] * k
                return marcas
    return marcas


def _medidas(f: ImageFont.FreeTypeFont) -> tuple[int, int]:
    alto_mayus = -f.getbbox("HÁ", anchor="ls")[1]
    return alto_mayus, int(alto_mayus * 1.38)


def _maquetar(palabras: list[str], f: ImageFont.FreeTypeFont, ancho: float) -> list[list[int]]:
    """Reparte las palabras (por índice) en líneas que caben en `ancho`."""
    espacio = f.getlength(" ")
    lineas, actual, usado = [], [], 0.0
    for i, p in enumerate(palabras):
        w = f.getlength(p)
        nuevo = w if not actual else usado + espacio + w
        if actual and nuevo > ancho:
            lineas.append(actual)
            actual, usado = [i], w
        else:
            actual.append(i)
            usado = nuevo
    if actual:
        lineas.append(actual)
    return lineas


def _ajustar_titular(palabras: list[str], ancho: int, alto_max: int):
    """Letra lo más grande posible (máx. 5 líneas) sin salirse del hueco del titular."""
    for tam in range(112, 56, -4):
        f = _fuente("Anton-Regular.ttf", tam)
        alto_mayus, inter = _medidas(f)
        if any(f.getlength(p) > ancho for p in palabras):
            continue
        lineas = _maquetar(palabras, f, ancho)
        if len(lineas) <= 5 and alto_mayus + (len(lineas) - 1) * inter <= alto_max:
            return f, lineas, alto_mayus, inter
    # Último recurso (titular larguísimo): letra mínima y recorte con "…"
    f = _fuente("Anton-Regular.ttf", 56)
    alto_mayus, inter = _medidas(f)
    lineas = _maquetar(palabras, f, ancho - f.getlength("…"))
    max_lineas = max(1, (alto_max - alto_mayus) // inter + 1)
    if len(lineas) > max_lineas:
        lineas = lineas[:max_lineas]
        ultimo = lineas[-1][-1]
        palabras[ultimo] = palabras[ultimo].rstrip("¡!¿?:,.;") + "…"
    return f, lineas, alto_mayus, inter


def _texto_espaciado(d: ImageDraw.ImageDraw, centro_x: int, y: int, texto: str,
                     f: ImageFont.FreeTypeFont, color, espacio: int) -> None:
    """Texto con letras separadas (ej. N O T I C I A S), centrado en `centro_x`."""
    ancho = sum(f.getlength(c) for c in texto) + espacio * (len(texto) - 1)
    x = centro_x - ancho / 2
    for c in texto:
        d.text((x, y), c, font=f, fill=color, anchor="ls")
        x += f.getlength(c) + espacio


def _crear_foto_protagonista(foto: Image.Image | None, titular: str, etiqueta: str,
                             destacar: list[str] | None) -> Image.Image:
    """Estilo de las páginas gaming que más enganchan: la FOTO es la protagonista,
    un sello pequeño de la marca en la esquina y el titular centrado abajo (máx. 3 líneas)."""
    if foto is not None:
        base = ImageEnhance.Color(_encuadrar(foto)).enhance(1.12).convert("RGBA")
    else:
        base = _fondo_marca().convert("RGBA")

    palabras = [p.upper() for p in titular.split()]
    verdes = _verdes(palabras, destacar)
    ancho = W - 2 * 56
    elegido = None
    for tam in range(104, 50, -3):
        f = _fuente("Anton-Regular.ttf", tam)
        if any(f.getlength(p) > ancho for p in palabras):
            continue
        lineas = _maquetar(palabras, f, ancho)
        if len(lineas) <= 3:
            elegido = (f, lineas)
            break
    if elegido is None:  # titular larguísimo: 3 líneas y recorte con "…"
        f = _fuente("Anton-Regular.ttf", 52)
        lineas = _maquetar(palabras, f, ancho - f.getlength("…"))[:3]
        palabras[lineas[-1][-1]] = palabras[lineas[-1][-1]].rstrip("¡!¿?:,.;") + "…"
        elegido = (f, lineas)
    f, lineas = elegido
    alto_mayus = -f.getbbox("HÁ", anchor="ls")[1]
    inter = int(alto_mayus * 1.18)
    base_ultima = H - 78
    base_primera = base_ultima - (len(lineas) - 1) * inter
    y_kicker = base_primera - alto_mayus - 34

    # Sombra solo en la parte de abajo, para que la foto se vea entera
    inicio = max(int(H * 0.45), y_kicker - 260)
    col = Image.new("L", (1, H))
    for y in range(H):
        t = 0.0 if y < inicio else (y - inicio) / (H - inicio)
        col.putpixel((0, y), int(235 * min(1.0, t * 1.15) ** 1.4))
    sombra_fondo = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    sombra_fondo.putalpha(col.resize((W, H)))
    base = Image.alpha_composite(base, sombra_fondo)

    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sombra)

    # Sello de Radar Gamer: el mismo círculo de la foto de perfil, arriba a la derecha
    cx, cy, r = W - 40 - 66, 40 + 66, 66
    sello(capa, cx, cy, r)

    # Etiqueta entre dos líneas verdes (— ÚLTIMA HORA —), encima del titular
    texto_etq = (etiqueta or "NOTICIAS").upper()
    f_etq = _fuente("BarlowCondensed-SemiBold.ttf", 36)
    ancho_etq = sum(f_etq.getlength(c) for c in texto_etq) + 7 * (len(texto_etq) - 1)
    y_linea = y_kicker - 12
    for signo in (-1, 1):
        x0 = W / 2 + signo * (ancho_etq / 2 + 18)
        d.line([(x0, y_linea), (x0 + signo * 70, y_linea)], fill=VERDE, width=4)
    _texto_espaciado(d, W // 2, y_kicker, texto_etq, f_etq, VERDE, 7)

    espacio = f.getlength(" ")
    for n, linea in enumerate(lineas):
        ancho_linea = sum(f.getlength(palabras[i]) for i in linea) + espacio * (len(linea) - 1)
        x, yb = (W - ancho_linea) / 2, base_primera + n * inter
        for i in linea:
            ds.text((x + 3, yb + 5), palabras[i], font=f, fill=(0, 0, 0, 230), anchor="ls")
            d.text((x, yb), palabras[i], font=f, fill=VERDE if verdes[i] else BLANCO, anchor="ls",
                   stroke_width=2, stroke_fill=(0, 0, 0))
            x += f.getlength(palabras[i]) + espacio

    base = Image.alpha_composite(base, sombra.filter(ImageFilter.GaussianBlur(6)))
    return Image.alpha_composite(base, capa)


def crear_imagen(titular: str, fuente_noticia: str, url_noticia: str, imagen_rss: str | None,
                 etiqueta: str = "ÚLTIMA HORA", destino: Path | None = None,
                 destacar: list[str] | None = None, estilo: str = "foto",
                 foto: Image.Image | None = None, sin_foto: bool = False) -> Path:
    """Genera la imagen del post y devuelve la ruta del archivo JPG.
    estilo="foto": foto protagonista (por defecto). estilo="clasico": diseño anterior con barra verde.
    `foto`: si ya se descargó con obtener_foto(), se pasa aquí para no descargarla dos veces."""
    if foto is None and not sin_foto:  # sin_foto: la foto de la noticia ya se rechazó (marca de agua…)
        foto = _foto_de_la_noticia(imagen_rss, url_noticia)
    global ULTIMA_CON_FONDO_MARCA
    ULTIMA_CON_FONDO_MARCA = foto is None
    if foto is None:
        print("[info] La noticia no trae imagen utilizable: uso el fondo de Radar Gamer.")
    if estilo != "clasico":
        destino = destino or ruta_datos("ultima_imagen.jpg")
        destino.parent.mkdir(parents=True, exist_ok=True)
        _crear_foto_protagonista(foto, titular, etiqueta, destacar).convert("RGB").save(
            destino, "JPEG", quality=92, optimize=True)
        return destino
    if foto is not None:
        base = _avivar(_recortar_llenando(foto)).convert("RGBA")
    else:
        print("[info] La noticia no trae imagen utilizable: uso el fondo de Radar Gamer.")
        base = _fondo_marca().convert("RGBA")

    # Titular: se coloca de abajo hacia arriba, terminando sobre la línea separadora
    # Si el titular empieza repitiendo la etiqueta ("OFICIAL: ..."), quitamos la repetición
    m = re.match(r"\s*([^:]{2,25}):\s*(.+)", titular)
    if etiqueta and m and _normalizar(m.group(1).replace(" ", "")) == _normalizar(etiqueta.replace(" ", "")):
        titular = m.group(2)
    palabras = [p.upper() for p in titular.split()]
    verdes = _verdes(palabras, destacar)
    ancho_txt = W - X_TEXTO - MARGEN
    f, lineas, alto_mayus, inter = _ajustar_titular(palabras, ancho_txt, alto_max=int(H * 0.36))
    base_ultima = Y_SEPARADOR - 36
    base_primera = base_ultima - (len(lineas) - 1) * inter
    y_top = base_primera - alto_mayus
    y_etiqueta = y_top - 24 - 40 - 62

    base = Image.alpha_composite(base, _degradado_inferior(max(int(H * 0.3), y_etiqueta - 160)))

    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    _logo(d, capa)
    if etiqueta:
        _etiqueta(d, etiqueta, y_etiqueta)

    # Barra vertical verde a la izquierda del titular
    d.rectangle([MARGEN, y_top - 24, MARGEN + 8, base_ultima + 6], fill=VERDE)

    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sombra)
    espacio = f.getlength(" ")
    for n, linea in enumerate(lineas):
        x, yb = X_TEXTO, base_primera + n * inter
        for i in linea:
            ds.text((x + 3, yb + 4), palabras[i], font=f, fill=(0, 0, 0, 200), anchor="ls")
            d.text((x, yb), palabras[i], font=f, fill=VERDE if verdes[i] else BLANCO, anchor="ls")
            x += f.getlength(palabras[i]) + espacio

    # Línea fina separadora + pie
    d.line([(MARGEN, Y_SEPARADOR), (W - MARGEN, Y_SEPARADOR)], fill=(255, 255, 255, 50), width=2)
    fp = _fuente("BarlowCondensed-SemiBold.ttf", 38)
    d.text((MARGEN, Y_PIE), f"FUENTE: {fuente_noticia.upper()}", font=fp, fill=CIAN, anchor="lm")
    d.text((W - MARGEN, Y_PIE), f"{MARCA['palabra1']} {MARCA['palabra2']} • {MARCA['pie']}".strip(),
           font=fp, fill=GRIS, anchor="rm")

    base = Image.alpha_composite(base, sombra.filter(ImageFilter.GaussianBlur(4)))
    base = Image.alpha_composite(base, capa)

    final = base.convert("RGB")
    destino = destino or ruta_datos("ultima_imagen.jpg")
    destino.parent.mkdir(parents=True, exist_ok=True)
    final.save(destino, "JPEG", quality=92, optimize=True)
    return destino


# ------------------------------------------------------------------ historias (9:16)

HW, HH = 1080, 1920


def crear_historia(imagen_post: Path, destino: Path | None = None,
                   aviso: str = "NOTICIA COMPLETA EN NUESTRA PÁGINA") -> Path:
    """Historia vertical 1080x1920 a partir de la imagen del post: fondo con la misma foto
    desenfocada y oscura, la tarjeta del post en el centro y un aviso para ir a la página."""
    post = Image.open(imagen_post).convert("RGB")

    # Fondo: la imagen del post ampliada para cubrir 9:16, desenfocada y oscurecida
    escala = max(HW / post.width, HH / post.height)
    fondo = post.resize((math.ceil(post.width * escala), math.ceil(post.height * escala)), Image.LANCZOS)
    x0, y0 = (fondo.width - HW) // 2, (fondo.height - HH) // 2
    fondo = fondo.crop((x0, y0, x0 + HW, y0 + HH)).filter(ImageFilter.GaussianBlur(40))
    fondo = ImageEnhance.Brightness(fondo).enhance(0.45).convert("RGBA")

    # Tarjeta del post con esquinas redondeadas y sombra
    ancho = 960
    tarjeta = post.resize((ancho, int(post.height * ancho / post.width)), Image.LANCZOS)
    mascara = Image.new("L", tarjeta.size, 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, tarjeta.width, tarjeta.height], radius=36, fill=255)
    x, y = (HW - tarjeta.width) // 2, (HH - tarjeta.height) // 2 - 40
    sombra = Image.new("RGBA", (HW, HH), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([x + 6, y + 16, x + tarjeta.width + 6, y + tarjeta.height + 16],
                                             radius=36, fill=(0, 0, 0, 170))
    fondo = Image.alpha_composite(fondo, sombra.filter(ImageFilter.GaussianBlur(24)))
    fondo.paste(tarjeta, (x, y), mascara)

    d = ImageDraw.Draw(fondo)
    # Arriba: marca
    f_marca = _fuente("Anton-Regular.ttf", 56)
    p1, p2 = MARCA["palabra1"], MARCA["palabra2"]
    ancho_marca = f_marca.getlength(f"{p1} {p2}")
    xm = (HW - ancho_marca) / 2
    d.text((xm, y - 70), p1, font=f_marca, fill=BLANCO, anchor="ls")
    d.text((xm + f_marca.getlength(p1 + " "), y - 70), p2, font=f_marca, fill=VERDE, anchor="ls")
    # Abajo: llamada a la acción en una pastilla verde
    f_cta = _fuente("BarlowCondensed-SemiBold.ttf", 46)
    texto = aviso.upper()
    ancho_cta = f_cta.getlength(texto) + 80
    yc = y + tarjeta.height + 110
    d.rounded_rectangle([(HW - ancho_cta) / 2, yc - 44, (HW + ancho_cta) / 2, yc + 44], radius=44, fill=VERDE)
    d.text((HW / 2, yc + 2), texto, font=f_cta, fill=(8, 10, 14), anchor="mm")

    destino = destino or ruta_datos("ultima_historia.jpg")
    destino.parent.mkdir(parents=True, exist_ok=True)
    fondo.convert("RGB").save(destino, "JPEG", quality=92, optimize=True)
    return destino


def crear_capa_reel(titular: str, etiqueta: str, destacar: list[str] | None, destino: Path,
                    pie: str = "TRÁILER OFICIAL") -> Path:
    """Capa transparente 1080x1920 que va encima del tráiler: marca + etiqueta + titular arriba
    (sobre el fondo desenfocado) y una pastilla abajo. El tráiler queda libre en el centro."""
    capa = Image.new("RGBA", (HW, HH), (0, 0, 0, 0))
    # Degradados oscuros arriba y abajo para que el texto se lea
    col = Image.new("L", (1, HH))
    for y in range(HH):
        arriba = 210 * max(0.0, 1 - y / 700)
        # Abajo, sombra suave: lo justo para leer los subtítulos sin tapar el vídeo (antes llegaba a casi negro)
        abajo = 120 * max(0.0, (y - 1500) / 420) if not pie else 200 * max(0.0, (y - 1380) / 540)
        col.putpixel((0, y), int(max(arriba, abajo)))
    sombra = Image.new("RGBA", (HW, HH), (0, 0, 0, 255))
    sombra.putalpha(col.resize((HW, HH)))
    capa = Image.alpha_composite(capa, sombra)
    d = ImageDraw.Draw(capa)

    # Marca arriba
    cx, cy, r = 110, 130, 58
    sello(capa, cx, cy, r)
    nombre_marca(d, cx + r + 22, cy + 3, 34)

    # Titular (máx. 3 líneas) entre la marca y el tráiler
    palabras = [p.upper() for p in titular.split()]
    verdes = _verdes(palabras, destacar)
    ancho = HW - 2 * 56
    f, lineas = _fuente("Anton-Regular.ttf", 50), None
    for tam in range(92, 48, -3):
        f = _fuente("Anton-Regular.ttf", tam)
        if any(f.getlength(p) > ancho for p in palabras):
            continue
        lineas = _maquetar(palabras, f, ancho)
        if len(lineas) <= 3:
            break
    lineas = (lineas or _maquetar(palabras, f, ancho))[:3]
    alto_mayus = -f.getbbox("HÁ", anchor="ls")[1]
    inter = int(alto_mayus * 1.2)
    base_ultima = 640
    base_primera = base_ultima - (len(lineas) - 1) * inter
    # Etiqueta entre líneas verdes, encima del titular
    texto_etq = (etiqueta or "NOTICIAS").upper()
    f_etq = _fuente("BarlowCondensed-SemiBold.ttf", 36)
    ancho_etq = sum(f_etq.getlength(c) for c in texto_etq) + 7 * (len(texto_etq) - 1)
    y_etq = base_primera - alto_mayus - 34
    for signo in (-1, 1):
        x0 = HW / 2 + signo * (ancho_etq / 2 + 18)
        d.line([(x0, y_etq - 12), (x0 + signo * 70, y_etq - 12)], fill=VERDE, width=4)
    _texto_espaciado(d, HW // 2, y_etq, texto_etq, f_etq, VERDE, 7)
    espacio = f.getlength(" ")
    for n, linea in enumerate(lineas):
        ancho_linea = sum(f.getlength(palabras[i]) for i in linea) + espacio * (len(linea) - 1)
        x, yb = (HW - ancho_linea) / 2, base_primera + n * inter
        for i in linea:
            d.text((x, yb), palabras[i], font=f, fill=VERDE if verdes[i] else BLANCO, anchor="ls",
                   stroke_width=3, stroke_fill=(0, 0, 0))
            x += f.getlength(palabras[i]) + espacio

    if not pie:  # reel con voz: abajo van los subtítulos animados
        destino.parent.mkdir(parents=True, exist_ok=True)
        capa.save(destino)
        return destino

    # Pastilla inferior
    f_pie = _fuente("Anton-Regular.ttf", 46)
    ancho_pie = f_pie.getlength(pie) + 80
    yc = 1560
    d.rounded_rectangle([(HW - ancho_pie) / 2, yc - 44, (HW + ancho_pie) / 2, yc + 44], radius=44, fill=VERDE)
    d.text((HW / 2, yc + 3), pie, font=f_pie, fill=(8, 10, 14), anchor="mm")

    destino.parent.mkdir(parents=True, exist_ok=True)
    capa.save(destino)
    return destino
