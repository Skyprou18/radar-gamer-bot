"""Reels de calidad para Radar Gamer (1080x1920), gratis y sin gastar tokens extra.

Lo que hacen las páginas de noticias que más retienen en Reels, montado con piezas gratuitas:
- VOZ humana desde el primer segundo: voz neuronal de Microsoft Edge (edge-tts, gratis, sin clave).
  El guion lo escribe la IA en la MISMA llamada en la que redacta la noticia (campo "guion").
- SUBTÍTULOS grandes palabra a palabra, con la palabra que suena en verde (para verlo sin sonido).
- IMAGEN EN MOVIMIENTO: el tráiler oficial de Steam si existe; si no, las fotos del artículo con zoom y
  desplazamiento lentos, cortes cada ~3 s y transiciones suaves (nunca una imagen plana quieta).
- Marca + titular arriba, barra de progreso y música de fondo baja.
RETENCIÓN (lo que más pesa en el alcance de un Reel es que se vea entero y se repita):
- Cortos: 20-30 s. Primer plano con "golpe" de zoom para frenar el scroll en el primer segundo.
- Cortes rápidos (~1,9 s por plano) con un "whoosh" suave en cada corte: el ojo no se aburre.
- Sin tarjeta final de "Síguenos" (es donde la gente desliza): el vídeo acaba justo tras la voz y
  vuelve a empezar solo, así cuenta como repetición (más del 100 % de retención).
Si algo falla (sin voz, sin fotos…), devuelve None y el bot usa el sistema anterior.
"""
from __future__ import annotations

import asyncio
import io
import time
import math
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from . import imagen

W, H = 1080, 1920
FPS = 30
VENTANA = (700, 1340)           # zona vertical donde va la foto / el tráiler
Y_SUBTITULOS = 1690   # tercio inferior: los subtítulos no tapan la acción del vídeo
Y_BARRA = 1910   # barra de progreso pegada al borde de abajo (a media altura cruzaba el vídeo)
Y_TRAILER = 680                # el tráiler va de aquí hasta abajo (antes: franja de 608 px en el centro)
VOZ = "es-MX-JorgeNeural"
VELOCIDAD = "+18%"
SEG_CORTE = 1.9                 # segundos por plano en los reels con fotos (cortes rápidos = más retención)
FUENTES = imagen.FUENTES

_IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
_ATTR_RE = re.compile(r'(data-src|data-lazy-src|data-original|src|srcset|data-srcset)=["\']([^"\']+)["\']', re.I)


# ------------------------------------------------------------------ utilidades
def _ffmpeg(*args: str, cwd: Path | None = None, timeout: int = 600) -> None:
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {r.stderr.strip()[-600:]}")


# ------------------------------------------------------------------ voz
def narrar(texto: str, destino: Path, voz: str = VOZ, velocidad: str = VELOCIDAD):
    """MP3 con la voz + lista de palabras [(inicio_s, fin_s, palabra)]. None si el servicio falla."""
    try:
        import edge_tts
    except ImportError:
        print("[aviso] Falta el paquete edge-tts: reel sin voz.")
        return None

    async def _run():
        com = edge_tts.Communicate(texto, voz, rate=velocidad, boundary="WordBoundary")
        palabras = []
        with open(destino, "wb") as f:
            async for c in com.stream():
                if c["type"] == "audio":
                    f.write(c["data"])
                elif c["type"] == "WordBoundary":
                    ini = c["offset"] / 1e7
                    palabras.append((ini, ini + c["duration"] / 1e7, c["text"]))
        return palabras

    try:
        palabras = asyncio.run(_run())
    except Exception as exc:  # servicio caído, sin red…
        print(f"[aviso] La voz no está disponible ({exc}).")
        return None
    if not palabras or destino.stat().st_size < 10_000:
        return None
    return destino, palabras


# ------------------------------------------------------------------ fotos del artículo
def _huella(img: Image.Image) -> int:
    """Hash de media de 8x8 para no repetir la misma foto en distinto tamaño."""
    g = img.convert("L").resize((8, 8))
    px = list(g.getdata())
    media = sum(px) / 64
    return sum(1 << i for i, p in enumerate(px) if p > media)


def _parecidas(a: int, b: int) -> bool:
    return bin(a ^ b).count("1") <= 10


def _anadir(fotos: list, huellas: list, img: Image.Image | None) -> bool:
    """Añade la foto si es válida y distinta de las que ya hay."""
    if img is None or img.width < 700 or not 0.55 <= img.width / img.height <= 2.4 or imagen._imagen_plana(img):
        return False
    h = _huella(img)
    if any(_parecidas(h, o) for o in huellas):
        return False
    fotos.append(img)
    huellas.append(h)
    return True


def _abrir(url: str) -> Image.Image | None:
    datos = imagen._descargar(url)
    if not datos:
        return None
    try:
        img = Image.open(io.BytesIO(datos))
        img.load()
        return ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        return None


# Rotación anti-repetición ENTRE reels: huellas de las fotos usadas en las últimas 24 h (estado.json →
# "huellas_imagenes"). Una foto ya usada no se descarta (a veces no hay otra), pero va al final de la cola.
ULTIMAS_HUELLAS: list[int] = []
_RECIENTES: set[int] | None = None


def _huellas_recientes() -> set[int]:
    global _RECIENTES
    if _RECIENTES is None:
        _RECIENTES = set()
        try:
            from . import state
            limite = time.time() - 86400
            for x in state.cargar().get("huellas_imagenes", []):
                if x.get("ts", 0) >= limite:
                    _RECIENTES.update(int(h) for h in x.get("h", []))
        except Exception:
            pass
    return _RECIENTES


def _ya_usada(img: Image.Image) -> bool:
    h = _huella(img)
    return any(_parecidas(h, o) for o in _huellas_recientes())


def reunir_fotos(principal: Image.Image | None, url_articulo: str, capturas: list[str] | None = None,
                 relacionadas: list | None = None, maximo: int = 6) -> list[Image.Image]:
    fotos = _reunir_fotos(principal, url_articulo, capturas, relacionadas, maximo)
    if len(fotos) > 2:  # la portada sigue primero; las fotos ya usadas en otro reel de hoy, al final
        resto = fotos[1:]
        fotos = [fotos[0]] + [f for f in resto if not _ya_usada(f)] + [f for f in resto if _ya_usada(f)]
    ULTIMAS_HUELLAS[:] = [_huella(f) for f in fotos]
    return fotos


def _reunir_fotos(principal: Image.Image | None, url_articulo: str, capturas: list[str] | None = None,
                  relacionadas: list | None = None, maximo: int = 6) -> list[Image.Image]:
    """Fotos DISTINTAS para el Reel: la de la noticia, las del artículo, otros medios que cuentan
    lo mismo y capturas oficiales de Steam. Así nunca es una sola imagen fija."""
    fotos, huellas = [], []
    _anadir(fotos, huellas, principal)
    for img in fotos_del_articulo(url_articulo, None, maximo=3):
        if len(fotos) >= maximo:
            break
        _anadir(fotos, huellas, img)
    for n in (relacionadas or [])[:4]:
        if len(fotos) >= maximo:
            break
        _anadir(fotos, huellas, imagen.obtener_foto(n.imagen, n.url))
    for url in (capturas or [])[:6]:
        if len(fotos) >= maximo:
            break
        _anadir(fotos, huellas, _abrir(url))
    return fotos


class _LectorCuerpo(HTMLParser):
    """Recoge las <img> del CUERPO del artículo: dentro de <article> (o <main> si no hay article) y
    nunca dentro de enlaces (tarjetas de otros artículos), barras laterales, menús, cabeceras o pies."""
    EXCLUIR = {"a", "aside", "nav", "footer", "header", "form"}
    CONTENEDOR = ("article", "main")

    def __init__(self, contenedor: str):
        super().__init__(convert_charrefs=True)
        self.contenedor, self.dentro, self.excluido, self.imgs = contenedor, 0, 0, []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        clase = (a.get("class", "") + " " + a.get("id", "")).lower()
        if tag == self.contenedor:
            self.dentro += 1
        if tag in self.EXCLUIR or (tag in ("div", "section", "ul") and
                                   re.search(r"related|recommend|sidebar|trending|more-stories|newsletter|promo",
                                             clase)):
            self.excluido += 1
            self._pila.append(tag)
        elif tag in ("div", "section", "ul"):
            self._pila.append("")
        if tag == "img" and self.dentro and not self.excluido:
            self.imgs.append(a)

    def handle_endtag(self, tag):
        if tag == self.contenedor and self.dentro:
            self.dentro -= 1
        if tag in self.EXCLUIR and self.excluido and tag in self._pila:
            self._cerrar(tag)
        elif tag in ("div", "section", "ul") and self._pila:
            ultimo = self._pila.pop()
            if ultimo:
                self.excluido = max(0, self.excluido - 1)

    def _cerrar(self, tag):
        while self._pila:
            ultimo = self._pila.pop()
            if ultimo:
                self.excluido = max(0, self.excluido - 1)
            if ultimo == tag:
                break

    _pila: list = []

    def reset(self):
        super().reset()
        self._pila = []


def _imagenes_del_cuerpo(html: str) -> list[dict]:
    contenedor = next((c for c in _LectorCuerpo.CONTENEDOR if f"<{c}" in html.lower()), None)
    if not contenedor:
        return []  # sin <article>/<main> no sabemos qué es cuerpo: mejor ninguna foto extra
    lector = _LectorCuerpo(contenedor)
    try:
        lector.feed(html)
    except Exception:
        return []
    return lector.imgs


def fotos_del_articulo(url: str, principal: Image.Image | None, maximo: int = 4) -> list[Image.Image]:
    """La foto principal + otras fotos grandes del propio artículo (capturas, arte oficial…)."""
    fotos = [principal] if principal is not None else []
    huellas = [_huella(principal)] if principal is not None else []
    html = imagen._descargar(url, max_bytes=3 * 1024 * 1024)
    if not html:
        return fotos
    candidatas = []
    for attrs in _imagenes_del_cuerpo(html.decode("utf-8", "ignore")):
        src = attrs.get("data-src") or attrs.get("data-lazy-src") or attrs.get("data-original") or attrs.get("src")
        juego = attrs.get("srcset") or attrs.get("data-srcset")
        if juego:  # la versión más grande del srcset
            opciones = [p.strip().split(" ") for p in juego.split(",") if p.strip()]
            opciones = [o for o in opciones if o and o[0]]
            if opciones:
                src = max(opciones, key=lambda o: int(re.sub(r"\D", "", o[1]) or 0) if len(o) > 1 else 0)[0]
        if not src or src.startswith("data:") or re.search(r"\.(svg|gif)(\?|$)", src, re.I):
            continue
        src = urljoin(url, src.replace("&amp;", "&"))
        if imagen._imagen_generica(src) or src in candidatas:
            continue
        candidatas.append(src)
    # Descarga de todas las candidatas a la vez; luego se revisan EN ORDEN (mismo resultado que antes)
    with ThreadPoolExecutor(max_workers=8) as pool:
        descargas = list(pool.map(imagen._descargar, candidatas[:14]))
    for datos in descargas:
        if len(fotos) >= maximo:
            break
        if not datos:
            continue
        try:
            img = Image.open(io.BytesIO(datos))
            img.load()
            img = ImageOps.exif_transpose(img).convert("RGB")
        except Exception:
            continue
        if img.width < 700 or not 0.55 <= img.width / img.height <= 2.4 or imagen._imagen_plana(img):
            continue
        h = _huella(img)
        if any(_parecidas(h, o) for o in huellas):
            continue
        fotos.append(img)
        huellas.append(h)
    return fotos


# ------------------------------------------------------------------ fotogramas
def _fondo_desenfocado(img: Image.Image) -> Image.Image:
    escala = max(W / img.width, H / img.height)
    f = img.resize((math.ceil(img.width * escala), math.ceil(img.height * escala)))
    x, y = (f.width - W) // 2, (f.height - H) // 2
    f = f.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(38))
    return ImageEnhance.Brightness(f).enhance(0.38)


Y_FOTO_CENTRO = (Y_TRAILER + Y_SUBTITULOS - 90) // 2   # la foto entera queda entre el titular y los subtítulos


def _fotograma(img: Image.Image, detalle: bool = False, lado: int = 1) -> Image.Image:
    """La foto ENTERA (sin recortar ni ampliar de más), a todo lo ancho, con la misma foto difuminada de
    fondo. Antes se recortaba para llenar la zona vertical y se veía solo un trozo ampliado y borroso.
    `detalle` y `lado` se ignoran (se mantienen para no romper llamadas antiguas)."""
    lienzo = _fondo_desenfocado(img)
    hueco_alto = H - Y_TRAILER - 40  # espacio bajo el titular
    escala = min(W / img.width, hueco_alto / img.height)
    fw, fh = max(1, round(img.width * escala)), max(1, round(img.height * escala))
    foto = ImageEnhance.Color(img.convert("RGB").resize((fw, fh), Image.LANCZOS)).enhance(1.08)
    y = Y_FOTO_CENTRO - fh // 2
    y = max(Y_TRAILER + 10, min(y, H - fh - 20))
    x = (W - fw) // 2
    sombra = Image.new("RGBA", (fw + 40, fh + 40), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rectangle((20, 20, fw + 20, fh + 20), fill=(0, 0, 0, 150))
    sombra = sombra.filter(ImageFilter.GaussianBlur(14))
    lienzo = lienzo.convert("RGBA")
    lienzo.alpha_composite(sombra, (max(0, x - 20), max(0, y - 14)))
    lienzo = lienzo.convert("RGB")
    lienzo.paste(foto, (x, y))
    return lienzo


def _plano_fotos(fotos: list[Image.Image], duracion: float, carpeta: Path,
                 seg_corte: float = SEG_CORTE) -> tuple[Path, list[float]]:
    """Vídeo de fondo hecho con las fotos: zoom/desplazamiento y cortes rápidos (~2 s).
    Devuelve el vídeo y los segundos en que hay un corte (para el sonido de transición)."""
    n = max(2, math.ceil(duracion / seg_corte))
    planos = []
    for i in range(n):
        foto = fotos[i % len(fotos)]
        vuelta = i // len(fotos)
        detalle = vuelta % 2 == 1  # segunda vuelta a las fotos: planos de detalle
        lado = (1, 0, 2)[vuelta % 3]  # cada vuelta enseña otra parte de la foto (centro, izquierda, derecha)
        ruta = carpeta / f"plano_{i}.jpg"
        _fotograma(foto, detalle, lado).save(ruta, quality=92)
        planos.append(ruta)
    fundido = 0.18
    seg = (duracion + fundido * (n - 1)) / n
    frames = math.ceil(seg * FPS) + 2
    entradas, filtros = [], []
    for i, ruta in enumerate(planos):
        entradas += ["-loop", "1", "-t", f"{seg:.3f}", "-i", str(ruta)]
        # Movimiento SUAVE (máx. 6 %): acercar / alejar alternando, siempre centrado. El "golpe" de zoom
        # del primer segundo ya lo pone el montaje final (crear), no hace falta repetirlo aquí.
        z = f"1+0.06*on/{frames}" if i % 2 == 0 else f"1.06-0.06*on/{frames}"
        px = "iw/2-(iw/zoom/2)"
        filtros.append(f"[{i}:v]scale=1350:2400,zoompan=z='{z}':x='{px}':y='ih/2-(ih/zoom/2)'"
                       f":d={frames}:s={W}x{H}:fps={FPS},trim=duration={seg:.3f},setpts=PTS-STARTPTS[p{i}]")
    actual, t = "[p0]", seg
    cortes = []
    transiciones = ("smoothleft", "zoomin", "smoothright", "fade", "slideup")  # sin fundidos a negro
    for i in range(1, n):
        salida = f"[x{i}]"
        filtros.append(f"{actual}[p{i}]xfade=transition={transiciones[i % len(transiciones)]}"
                       f":duration={fundido}:offset={t - fundido:.3f}{salida}")
        cortes.append(t - fundido)
        actual, t = salida, t + seg - fundido
    destino = carpeta / "fondo.mp4"
    _ffmpeg(*entradas, "-filter_complex", ";".join(filtros), "-map", actual, "-t", f"{duracion:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(destino))
    return destino, cortes


def _whoosh(carpeta: Path) -> Path:
    """Sonido corto de transición ("whoosh") hecho con ruido filtrado: gratis y sin derechos de autor."""
    destino = carpeta / "whoosh.wav"
    _ffmpeg("-f", "lavfi", "-i", "anoisesrc=d=0.35:c=pink:a=0.9",
            "-af", "highpass=f=400,lowpass=f=5000,afade=t=in:d=0.12,afade=t=out:st=0.14:d=0.21,volume=0.9",
            "-ar", "44100", "-ac", "2", str(destino))
    return destino


def mejor_variante(url: str) -> str:
    """Si el tráiler es una lista HLS con varias calidades, la URL de la MEJOR (hasta 1080p).
    Sin esto ffmpeg puede coger la primera de la lista, que en Xbox es 320x180."""
    if ".m3u8" not in url and "/store_trailers/" not in url:
        return url
    try:
        import requests
        texto = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"}).text
    except Exception:
        return url
    if "#EXT-X-STREAM-INF" not in texto:
        return url
    opciones, lineas = [], texto.splitlines()
    for i, linea in enumerate(lineas):
        if linea.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lineas):
            alto = re.search(r"RESOLUTION=\d+x(\d+)", linea)
            ancho_banda = re.search(r"BANDWIDTH=(\d+)", linea)
            destino = lineas[i + 1].strip()
            if destino and not destino.startswith("#"):
                opciones.append((int(alto.group(1)) if alto else 0,
                                 int(ancho_banda.group(1)) if ancho_banda else 0, urljoin(url, destino)))
    buenas = [o for o in opciones if o[0] <= 1080] or opciones
    if not buenas:
        return url
    return max(buenas)[2]  # la variante de vídeo sola basta: el audio del tráiler no se usa


def _duracion_video(url: str) -> float | None:
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", url], capture_output=True,
                       text=True, timeout=60)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def _hay_negro(url: str, desde: float, segundos: float = 4.0) -> bool:
    """True si en ese tramo hay pantalla negra o casi vacía (fundidos, textos sobre negro)."""
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-ss", f"{desde:.2f}", "-t", f"{segundos}",
                        "-i", url, "-vf", "scale=160:-2,blackdetect=d=0.4:pix_th=0.12:pic_th=0.90",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=120)
    return "black_start" in r.stderr


def _brillo_trailer(url: str) -> list[tuple[float, float]]:
    """Brillo medio (0-255) de los fotogramas clave del tráiler: [(segundo, brillo)].
    Solo decodifica los fotogramas clave, así que es rápido aunque el tráiler sea largo."""
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-skip_frame", "nokey", "-i", url,
                        "-vf", "scale=96:-2,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    muestras, t = [], None
    for linea in r.stderr.splitlines():
        m = re.search(r"pts_time:([\d.]+)", linea)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"YAVG=([\d.]+)", linea)
        if m and t is not None:
            muestras.append((t, float(m.group(1))))
            t = None
    return muestras


OSCURO = 45          # brillo medio por debajo del cual un fotograma cuenta como "pantalla negra"
NEGRO_REAL = 20      # el negro de vídeo es ~16: por debajo de esto es pantalla negra siempre


def _umbral_oscuro(muestras: list[tuple[float, float]]) -> float:
    """Umbral de "negro" según el propio tráiler: en uno de terror (RE, Silent Hill) TODO es oscuro y con
    45 fijo se tiraba entero. Se rebaja hasta la mitad de su brillo típico, sin bajar del negro real."""
    brillos = sorted(y for _, y in muestras)
    if not brillos:
        return OSCURO
    mediana = brillos[len(brillos) // 2]
    return max(NEGRO_REAL, min(OSCURO, mediana * 0.7))
MIN_LUZ = 0.65       # el tramo elegido debe tener al menos este % de fotogramas con imagen


def _mejor_tramo(muestras: list[tuple[float, float]], dur: float, necesita: float) -> float | None:
    """Inicio del tramo de `necesita` segundos con MÁS imagen y menos negro, lejos de la intro (logos,
    calificación de edad) y del final (fecha, plataformas). None si todo el tráiler es oscuro."""
    desde = max(6.0, dur * 0.12)
    hasta = dur - necesita - min(8.0, dur * 0.06)
    if hasta < desde:  # tráiler corto: lo que quepa
        desde, hasta = 2.0, max(2.0, dur - necesita)
    umbral = _umbral_oscuro(muestras)
    mejor, nota_mejor, luz_mejor = None, -1.0, 0.0
    inicio = desde
    while inicio <= hasta + 0.01:
        tramo = [y for t, y in muestras if inicio <= t <= inicio + necesita]
        if len(tramo) >= 3:
            luz = sum(y >= umbral for y in tramo) / len(tramo)
            # Desempate: preferir el primer tercio del tráiler (suele ser lo más espectacular)
            nota = luz - 0.08 * abs(inicio - dur * 0.25) / dur
            if nota > nota_mejor:
                mejor, nota_mejor, luz_mejor = inicio, nota, luz
        inicio += 1.0
    if mejor is None:
        return None
    if luz_mejor < MIN_LUZ:
        raise RuntimeError(f"tráiler casi todo en negro ({luz_mejor:.0%} de imagen en el mejor tramo)")
    return round(mejor, 2)


def inicio_trailer(url: str, necesita: float) -> float:
    """Segundo del tráiler desde el que empezar: se salta la intro (logos de la compañía, calificación de
    edad, "A long time ago…" sobre negro) para que el Reel arranque con imágenes del juego.
    Si el tráiler es casi todo negro, lanza RuntimeError y el Reel se hace con fotos."""
    try:
        dur = _duracion_video(url)
    except Exception:
        dur = None
    if not dur:
        return 8.0
    try:
        muestras = _brillo_trailer(url)
    except subprocess.TimeoutExpired:
        muestras = []
    if len(muestras) >= 6:
        mejor = _mejor_tramo(muestras, dur, necesita)  # RuntimeError si es casi todo negro
        if mejor is not None:
            return mejor
    inicio = min(max(dur * 0.15, 6.0), 25.0)
    if dur - inicio < necesita:  # tráiler corto: empezar lo más tarde posible sin quedarse sin vídeo
        inicio = max(2.0, dur - necesita)
    try:
        for _ in range(3):  # si ahí hay negro, avanzar un poco
            if inicio + necesita + 4 > dur or not _hay_negro(url, inicio):
                break
            inicio += 4
    except Exception:
        pass
    return round(inicio, 2)


BLANCO = 205       # brillo medio por encima del cual es un destello / pantalla en blanco
SEG_TRAILER = 2.0  # segundos de cada momento del tráiler (antes 3,2): un cambio de plano cada 2 s retiene más


def _tramos_cortos(muestras: list[tuple[float, float]], dur: float, necesita: float,
                   seg: float = SEG_TRAILER) -> list[float]:
    """Inicios de varios MOMENTOS distintos del tráiler (todos con imagen, sin negro), para montar el Reel
    con cortes rápidos en vez de un solo trozo seguido. El más luminoso va primero (gancho del segundo 1);
    el resto, en el orden del tráiler. Lista vacía si no hay suficientes momentos buenos.
    `seg`: segundos por momento (estilo A 3,2 s; estilo B 2 s, más ritmo)."""
    n = max(3, min(12, round(necesita / seg)))
    largo = necesita / n
    desde = max(6.0, dur * 0.10)
    hasta = dur - largo - min(8.0, dur * 0.06)
    umbral = _umbral_oscuro(muestras)
    candidatos = []
    s = desde
    while s <= hasta:
        tramo = [y for t, y in muestras if s - 0.5 <= t <= s + largo + 0.5]
        if tramo:
            # Ni pantallas negras ni destellos en blanco: solo imagen "normal"
            luz = sum(umbral <= y <= BLANCO for y in tramo) / len(tramo)
            if luz >= 0.99:
                candidatos.append((min(sum(tramo) / len(tramo), 150), s))
        s += 1.0
    elegidos: list[tuple[float, float]] = []
    for brillo, s in sorted(candidatos, reverse=True):  # los más vivos primero, sin solaparse
        if all(abs(s - o) >= largo + 0.5 for _, o in elegidos):
            elegidos.append((brillo, s))
        if len(elegidos) == n:
            break
    if len(elegidos) < 3:  # con 3 momentos ya hay cortes (tráilers cortos): cada uno dura un poco más
        return []
    primero = elegidos[0][1]
    return [primero] + sorted(s for _, s in elegidos[1:])


def _franjas(url: str, desde: float) -> str | None:
    """Recorte para quitar las franjas negras de cine (arriba/abajo) si el tráiler las trae."""
    try:
        r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-ss", f"{desde:.2f}", "-t", "3",
                            "-i", url, "-vf", "cropdetect=limit=24:round=2:reset=0", "-an", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=90)
        m = re.findall(r"w:(\d+) h:(\d+) x:(\d+) y:(\d+)", r.stderr)
        alto = re.search(r"Stream .*Video: .*?, (\d+)x(\d+)", r.stderr)
        if not m or not alto:
            return None
        w, h, x, y = map(int, m[-1])
        ancho_o, alto_o = int(alto.group(1)), int(alto.group(2))
        if h < alto_o * 0.92 and w > ancho_o * 0.8 and h > alto_o * 0.4:  # hay franjas de verdad
            return f"crop={w}:{h}:{x}:{y},"
    except Exception:
        pass
    return None


# REGLA DE ORO del usuario (06/12/2026): el vídeo se ve ENTERO y panorámico, nunca ampliado ni con los
# lados recortados. Igual que las fotos: a todo lo ancho, entre el titular y los subtítulos, sobre el
# mismo vídeo difuminado. (Solo se quitan las franjas negras de cine, que no son imagen.)
_ALTO_MAX_VIDEO = Y_SUBTITULOS - 90 - Y_TRAILER
_ENCAJE_VIDEO = f"scale=w={W}:h={_ALTO_MAX_VIDEO}:force_original_aspect_ratio=decrease"
_OVERLAY_VIDEO = f"overlay=x=(main_w-overlay_w)/2:y={Y_FOTO_CENTRO}-overlay_h/2"


def _plano_trailer(url: str, duracion: float, carpeta: Path, seg: float = SEG_TRAILER) -> tuple[Path, list[float]]:
    """Tráiler oficial ENTERO y a todo lo ancho (sin zoom ni recortar los lados) sobre el mismo tráiler
    difuminado, sin franjas negras de cine y montado con CORTES RÁPIDOS entre varios momentos.
    Devuelve el vídeo y los segundos de cada corte (para el "whoosh")."""
    url = mejor_variante(url)
    try:
        dur = _duracion_video(url)
        muestras = _brillo_trailer(url) if dur else []
    except Exception:
        dur, muestras = None, []
    inicios = _tramos_cortos(muestras, dur, duracion, seg) if dur and len(muestras) >= 6 else []
    if inicios:
        largo = duracion / len(inicios)
        print(f"[info] Tráiler: {len(inicios)} momentos de {largo:.1f} s con cortes rápidos "
              f"(segundos {', '.join(f'{s:.0f}' for s in inicios)}).")
    else:
        inicios, largo = [inicio_trailer(url, duracion)], duracion  # RuntimeError si es casi todo negro
        print(f"[info] Tráiler: se empieza en el segundo {inicios[0]:.0f} (sin logos ni pantallas negras).")
    recorte = _franjas(url, inicios[0] + 1) or ""
    if recorte:
        print("[info] Tráiler con franjas negras de cine: se recortan.")
    entradas, filtros = [], []
    for i, s in enumerate(inicios):
        entradas += ["-ss", f"{s:.2f}", "-t", f"{largo + 0.1:.3f}", "-i", url]
        filtros.append(f"[{i}:v]{recorte}fps={FPS},setpts=PTS-STARTPTS,trim=duration={largo:.3f},"
                       f"setsar=1,split[a{i}][b{i}];"
                       f"[a{i}]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=8:2,"
                       f"scale={W}:{H},eq=brightness=-0.28[f{i}];"
                       f"[b{i}]{_ENCAJE_VIDEO},eq=saturation=1.12[v{i}];"
                       f"[f{i}][v{i}]{_OVERLAY_VIDEO},setsar=1[p{i}]")
    union = "".join(f"[p{i}]" for i in range(len(inicios)))
    filtros.append(f"{union}concat=n={len(inicios)}:v=1:a=0,"
                   f"tpad=stop_mode=clone:stop_duration={duracion:.2f},format=yuv420p[v]")
    destino = carpeta / "fondo.mp4"
    _ffmpeg(*entradas, "-filter_complex", ";".join(filtros), "-map", "[v]", "-an", "-t", f"{duracion:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(destino))
    cortes = [largo * i for i in range(1, len(inicios))]
    return destino, cortes


# ------------------------------------------------------------------ subtítulos
def _ass_color(rgb) -> str:
    r, g, b = rgb
    return f"&H00{b:02X}{g:02X}{r:02X}"


def _limpiar(p: str) -> str:
    # Se respetan los espacios y los dos puntos de las horas ("las 11:20 a.m." no debe salir "LAS1120AM")
    p = re.sub(r"\b([ap])\.\s?m\.", r"\1m", p, flags=re.I)
    p = re.sub(r"[^\wÁÉÍÓÚÜÑáéíóúüñ¿?¡!%$€'\-: ]", "", p)
    return " ".join(p.split()).strip(":").upper()


Y_GANCHO = 1600  # centro del gancho: en la parte baja del vídeo (antes 1180, en medio, tapaba la acción)


def estilo_reel(config: dict | None = None) -> str:
    """'B' (nuevo, más retención) o 'A' (clásico). El botón (ESTILO_REEL) manda sobre config.yaml."""
    elegido = os.environ.get("ESTILO_REEL", "") or str(((config or {}).get("reels") or {}).get("estilo", "B"))
    return "A" if elegido.strip().upper().startswith("A") else "B"


def _fin_gancho(palabras, guion: str) -> int:
    """Cuántas palabras forman la primera frase del guion (el gancho), como mucho 10. La voz no da los
    signos de puntuación, así que se cuentan las palabras de la primera frase del texto."""
    frase = re.split(r"(?<=[.!?…:])\s", guion.strip(), maxsplit=1)[0]
    n = len([p for p in frase.split() if re.search(r"\w", p)])
    return max(1, min(n if n >= 3 else 7, 10, len(palabras)))


_CIFRAS = {"UNO": "1", "DOS": "2", "TRES": "3", "CUATRO": "4", "CINCO": "5", "SEIS": "6", "SIETE": "7",
           "OCHO": "8", "NUEVE": "9", "DIEZ": "10", "ONCE": "11", "DOCE": "12"}


def _en_pantalla(textos: list[str], destacar: list[str] | None) -> list[str]:
    """La voz necesita "GTA seis"; en pantalla se lee mejor "GTA 6": número en cifra cuando va justo
    después del nombre del juego destacado (o de GTA)."""
    claves = {_limpiar(p) for d in (destacar or []) for p in str(d).split()} | {"GTA"}
    return [_CIFRAS[t] if t in _CIFRAS and i and textos[i - 1] in claves else t for i, t in enumerate(textos)]


def _lineas_gancho(gancho, destacar: list[str] | None, ts) -> list[str]:
    """La primera frase, GRANDE en el centro del vídeo desde el fotograma 0 (se lee sin sonido, que es como
    se ve casi todo en Facebook): entra con un "pop" y cada palabra se ilumina en verde al decirla."""
    verde, blanco = _ass_color(imagen.VERDE), _ass_color(imagen.BLANCO)
    claves = {_limpiar(p) for d in (destacar or []) for p in str(d).split()}
    textos = _en_pantalla([_limpiar(t) for _a, _b, t in gancho], destacar)
    fin = gancho[-1][1] + 0.2
    lineas = []
    for i in range(len(gancho)):
        desde = 0.0 if i == 0 else gancho[i][0]
        hasta = gancho[i + 1][0] if i + 1 < len(gancho) else fin
        partes = []
        for j, t in enumerate(textos):
            if not t:
                continue
            if j == i or (j < i and t in claves):
                partes.append(f"{{\\c{verde}}}{t}{{\\c{blanco}}}")
            else:
                partes.append(t)
        pop = "{\\fscx135\\fscy135\\t(0,160,\\fscx100\\fscy100)}" if i == 0 else ""
        lineas.append(f"Dialogue: 1,{ts(desde)},{ts(hasta)},Gancho,,0,0,0,,"
                      f"{{\\an5\\pos({W // 2},{Y_GANCHO})}}{pop}{' '.join(partes)}")
    return lineas


def _subtitulos(palabras, destino: Path, gancho=None, destacar: list[str] | None = None) -> Path:
    """Subtítulos .ass: bloques de 1-3 palabras; la palabra que suena, en verde. Si hay `gancho` (las
    palabras de la primera frase), esa frase va aparte, en grande (ver _lineas_gancho)."""
    bloques, actual = [], []
    visibles = _en_pantalla([_limpiar(t) for _a, _b, t in palabras], destacar)
    for (ini, fin, txt), t in zip(palabras, visibles):
        if not t:
            continue
        actual.append((ini, fin, t))
        corta_frase = bool(re.search(r"[.,;:!?…]$", txt))
        if len(actual) == 3 or sum(len(x[2]) for x in actual) >= 13 or corta_frase:
            bloques.append(actual)
            actual = []
    if actual:
        bloques.append(actual)

    def ts(s: float) -> str:
        s = max(0.0, s)
        return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"

    verde, blanco = _ass_color(imagen.VERDE), _ass_color(imagen.BLANCO)
    amarillo = _ass_color((255, 214, 64))
    # Las palabras CLAVE (cifras y el nombre del juego/protagonista) en amarillo todo el bloque: el ojo
    # las capta aunque el vídeo se vea sin sonido
    claves = {_limpiar(p) for d in (destacar or []) for p in str(d).split()}

    def es_clave(palabra: str) -> bool:
        return palabra in claves or any(ch.isdigit() for ch in palabra) or palabra in _CIFRAS
    lineas = []
    for k, bloque in enumerate(bloques):
        fin_bloque = bloque[-1][1] + 0.25
        if k + 1 < len(bloques):
            fin_bloque = min(fin_bloque, bloques[k + 1][0][0])
        for i, (ini, _fin, _t) in enumerate(bloque):
            hasta = bloque[i + 1][0] if i + 1 < len(bloque) else fin_bloque
            partes = []
            for j, (_a, _b, palabra) in enumerate(bloque):
                if es_clave(palabra):
                    partes.append(f"{{\\c{amarillo}}}{palabra}{{\\c{blanco}}}")
                elif j == i:
                    # Solo color (sin agrandar): así la caja de fondo queda del mismo alto en toda la línea
                    partes.append(f"{{\\c{verde}}}{palabra}{{\\c{blanco}}}")
                else:
                    partes.append(palabra)
            pop = "{\\fscx125\\fscy125\\t(0,90,\\fscx100\\fscy100)}" if i == 0 else ""
            lineas.append(f"Dialogue: 0,{ts(ini)},{ts(hasta)},Sub,,0,0,0,,"
                          f"{{\\pos({W // 2},{Y_SUBTITULOS})}}{pop}{' '.join(partes)}")
    if gancho:
        lineas = _lineas_gancho(gancho, destacar, ts) + lineas
    cabecera = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Anton,84,{blanco},{blanco},&H60000000,&H00000000,0,0,0,0,100,100,1,0,3,10,0,5,60,60,0,1
Style: Gancho,Anton,100,{blanco},{blanco},&H00000000,&H90000000,0,0,0,0,100,100,1,0,1,7,4,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    destino.write_text(cabecera + "\n".join(lineas) + "\n", encoding="utf-8")
    return destino


# ------------------------------------------------------------------ cierre
def _cierre(destino: Path) -> Path:
    """Tarjeta final transparente: SÍGUENOS + marca (aparece en el último segundo y medio)."""
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    velo = Image.new("RGBA", (W, H), (0, 0, 0, 150))
    capa = Image.alpha_composite(capa, velo)
    d = ImageDraw.Draw(capa)
    cx, cy, r = W // 2, 840, 170
    imagen.sello(capa, cx, cy, r)
    f = imagen._fuente("Anton-Regular.ttf", 92)
    d.text((cx, 1100), "SÍGUENOS", font=f, fill=imagen.BLANCO, anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
    d.text((cx, 1210), "PARA MÁS NOTICIAS", font=imagen._fuente("Anton-Regular.ttf", 64),
           fill=imagen.VERDE, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))
    capa.save(destino)
    return destino


# ------------------------------------------------------------------ montaje final
def crear(post: dict, foto: Image.Image | None, destino: Path, musica: Path | None = None,
          trailer_url: str | None = None, config: dict | None = None, capturas: list[str] | None = None,
          relacionadas: list | None = None) -> Path | None:
    """Monta el Reel completo. Devuelve la ruta del MP4 o None si no se puede hacer con calidad
    (sin guion, sin voz, o sin tráiler y con menos de `min_fotos` imágenes distintas)."""
    opciones = dict((config or {}).get("reels", {}) or {})
    # Estilo B (por defecto): ~18 s, cortes cada 2 s, voz +18 %. Estilo A (clásico): ~25 s, cortes cada
    # 3,2 s, voz +15 %. Se elige en el botón ("Estilo de reel") o en config.yaml → reels.estilo.
    estilo = estilo_reel(config)
    seg_trailer = SEG_TRAILER
    if estilo == "A":
        opciones["velocidad"], opciones["segundos_plano"], seg_trailer = "+15%", 1.9, 3.2
    post["estilo_reel"] = estilo
    from .writer import sin_promesa_vacia
    guion = sin_promesa_vacia((post.get("guion") or "").strip())
    # 18/12/2026 (decisión del usuario): la voz cierra pidiendo que comenten y sigan la página
    cta = str(opciones.get("cta_voz") or "").strip()
    if cta and guion and cta.lower() not in guion.lower():
        guion = f"{guion} {cta}"
    post["guion"] = guion
    if len(guion.split()) < 16:  # 14/12/2026: reels de ~10 s (22-26 palabras; con el gancho visual, ~18)
        print("[info] La IA no dio guion suficiente para el Reel con voz.")
        return None
    fotos = []
    if not trailer_url:
        fotos = reunir_fotos(foto, post["noticia"].url, capturas, relacionadas)
        if config is not None and len(fotos) > 1:  # revisor visual: fuera marcas de agua y fotos de otro tema
            from . import revisor
            tema = f"{post.get('titular', '')} ({post['noticia'].titulo})"
            fotos = [fotos[0]] + [f for f in fotos[1:] if revisor.foto_valida(config, f, tema)]
        minimo = int(opciones.get("min_fotos", 3))
        if len(fotos) < minimo:
            print(f"[info] Solo hay {len(fotos)} imagen(es) distinta(s) y ningún tráiler: no se hace Reel "
                  f"(mínimo {minimo}, para que nunca sea una imagen fija).")
            return None
    carpeta = destino.parent / "reel_tmp"
    shutil.rmtree(carpeta, ignore_errors=True)
    (carpeta / "fonts").mkdir(parents=True)
    shutil.copy(FUENTES / "Anton-Regular.ttf", carpeta / "fonts" / "Anton-Regular.ttf")

    voz = narrar(guion, carpeta / "voz.mp3", opciones.get("voz", VOZ), opciones.get("velocidad", VELOCIDAD))
    if not voz:
        return None
    mp3, palabras = voz
    final_voz = palabras[-1][1]
    con_cierre = bool(opciones.get("cierre", False))
    # Sin cierre, el vídeo acaba 0,4 s después de la voz y vuelve a empezar (bucle = repeticiones)
    duracion = min(final_voz + (2.2 if con_cierre else 0.4), 89.0)
    print(f"[info] Duración del reel: {duracion:.1f} s ({len(guion.split())} palabras de voz).")
    cortes: list[float] = []

    if trailer_url:
        try:
            fondo, cortes = _plano_trailer(trailer_url, duracion, carpeta, seg_trailer)
            print(f"[info] Reel con el tráiler oficial de fondo (estilo {estilo}).")
        except Exception as exc:
            print(f"[aviso] No se pudo usar el tráiler ({exc}); se usan las fotos.")
            trailer_url = None
    if not trailer_url and opciones.get("solo_video"):
        # Decisión del usuario (07/12/2026): reels SOLO con vídeo real (Drive, biblioteca oficial, tráiler de
        # tienda o clip de Twitch). Nada de reels hechos con fotos fijas: se prueba otra noticia o el respaldo.
        print("[info] Sin vídeo real para esta noticia: no se hace reel con fotos (config reels.solo_video).")
        return None
    if not trailer_url:
        if not fotos:
            fotos = reunir_fotos(foto, post["noticia"].url, capturas, relacionadas)
            if config is not None and len(fotos) > 1:  # mismo revisor visual que sin tráiler
                from . import revisor
                tema = f"{post.get('titular', '')} ({post['noticia'].titulo})"
                fotos = [fotos[0]] + [f for f in fotos[1:] if revisor.foto_valida(config, f, tema)]
        if len(fotos) < int(opciones.get("min_fotos", 3)):
            print("[info] Sin tráiler y con pocas fotos: no se hace Reel.")
            return None
        print(f"[info] Reel con {len(fotos)} imágenes distintas en movimiento.")
        fondo, cortes = _plano_fotos(fotos, duracion, carpeta, float(opciones.get("segundos_plano", SEG_CORTE)))

    capa = imagen.crear_capa_reel(post["titular"], post.get("etiqueta", "ÚLTIMA HORA"),
                                  post.get("destacar"), carpeta / "capa.png", pie="")
    # Arranque (lo que decide si la gente se queda): la primera frase en GRANDE + zoom + golpe de sonido
    k = _fin_gancho(palabras, guion) if opciones.get("gancho_grande", True) else 0
    _subtitulos(palabras[k:], carpeta / "subs.ass", gancho=palabras[:k], destacar=post.get("destacar"))
    _cierre(carpeta / "cierre.png")

    inicio_cierre = final_voz + 0.5 if con_cierre else duracion + 1  # sin cierre: nunca aparece
    v = imagen.VERDE
    zoom = 0.5  # segundos del "punch-in" inicial (de 115 % a 100 %)
    filtro = (
        f"[0:v]split[z0][z1];"
        f"[z0]trim=0:{zoom},setpts=PTS-STARTPTS,"
        f"zoompan=z='1.15-0.15*min(on/{int(zoom * FPS)},1)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"s={W}x{H}:fps={FPS},setsar=1[z0b];"
        f"[z1]trim=start={zoom},setpts=PTS-STARTPTS,setsar=1[z1b];"
        f"[z0b][z1b]concat=n=2:v=1:a=0[fondo];"
        f"[fondo][1:v]overlay=0:0[a];"
        f"color=c=0x{v[0]:02X}{v[1]:02X}{v[2]:02X}:s={W}x10:r={FPS}[barra];"
        f"[a][barra]overlay=x='-w+w*t/{duracion:.3f}':y={Y_BARRA}:shortest=1[b];"
        f"[b]ass=subs.ass:fontsdir=fonts[c];"
        f"[2:v]format=rgba,fade=t=in:st={inicio_cierre:.2f}:d=0.4:alpha=1[fin];"
        f"[c][fin]overlay=0:0:enable='gte(t,{inicio_cierre:.2f})',format=yuv420p[v];"
        f"[3:a]volume=1.35,apad[voz]"
    )
    entradas = ["-i", "fondo.mp4", "-i", "capa.png", "-loop", "1", "-t", f"{duracion:.3f}", "-i", "cierre.png",
                "-i", "voz.mp3"]
    pistas = ["[voz]"]
    if musica:
        entradas += ["-stream_loop", "-1", "-i", str(Path(musica).resolve())]
        # Sin cierre, la música no se apaga al final: así el bucle no tiene un "bache" de silencio
        apagar = 1.5 if con_cierre else 0.3
        filtro += (f";[4:a]volume={opciones.get('volumen_musica', 0.12)},"
                   f"afade=t=out:st={duracion - apagar:.2f}:d={apagar}[mus]")
        pistas.append("[mus]")
    # "Whoosh" suave en cada corte de plano, y uno al empezar (acompaña al zoom del primer fotograma)
    cortes = [0.0] + list(cortes)
    if cortes and opciones.get("whoosh", True):
        try:
            entradas += ["-i", str(_whoosh(carpeta))]
            k = 5 if musica else 4
            vol = opciones.get("volumen_whoosh", 0.35)
            filtro += f";[{k}:a]volume={vol},asplit={len(cortes)}" + "".join(f"[w{i}]" for i in range(len(cortes)))
            for i, t in enumerate(cortes):
                ms = max(0, int((t - 0.12) * 1000))
                filtro += f";[w{i}]adelay={ms}|{ms}[wd{i}]"
                pistas.append(f"[wd{i}]")
        except Exception as exc:
            print(f"[aviso] Sin sonido de transición ({exc}).")
    if len(pistas) > 1:
        filtro += f";{''.join(pistas)}amix=inputs={len(pistas)}:duration=first:normalize=0[aud]"
    else:
        filtro += ";[voz]anull[aud]"
    _ffmpeg(*entradas, "-filter_complex", filtro, "-map", "[v]", "-map", "[aud]", "-t", f"{duracion:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart", str(destino.resolve()),
            cwd=carpeta)
    return destino
