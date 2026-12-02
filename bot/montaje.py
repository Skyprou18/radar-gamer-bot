"""Monta los vídeos verticales (1080x1920) de Radar Gamer con ffmpeg.

- reel_desde_imagen: vídeo propio animado (zoom lento sobre la historia) + música libre.
- reel_desde_trailer: tráiler OFICIAL del juego (de la tienda de Steam) encuadrado en vertical,
  con fondo desenfocado y la capa de marca + titular encima. Conserva el audio original.
"""
from __future__ import annotations

import random
import subprocess
from pathlib import Path

import imageio_ffmpeg

RAIZ = Path(__file__).resolve().parent.parent
MUSICA = RAIZ / "assets" / "musica"
ESTILOS = ("epica", "accion", "hype", "aventura", "misterio", "terror",
           "emotiva", "retro", "divertida", "tranquila")
# Si un estilo no tiene canciones, se prueba con el más parecido antes de usar cualquiera
PARECIDOS = {
    "epica": ["aventura", "accion"], "accion": ["hype", "epica"], "hype": ["accion", "epica"],
    "aventura": ["epica", "tranquila"], "misterio": ["terror", "tranquila"], "terror": ["misterio"],
    "emotiva": ["tranquila", "aventura"], "retro": ["divertida", "hype"],
    "divertida": ["retro", "hype"], "tranquila": ["emotiva", "aventura"],
}


def _ffmpeg(*args: str, timeout: int = 300) -> None:
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {r.stderr.strip()[-400:]}")


def elegir_musica(estilo: str | None) -> Path | None:
    """Pista al azar de assets/musica/<estilo>/; si está vacía, de un estilo parecido; si no, de cualquiera."""
    estilo = (estilo or "").lower()
    orden = ([estilo] + PARECIDOS.get(estilo, [])) if estilo in ESTILOS else []
    carpetas = [MUSICA / e for e in orden] + [MUSICA / e for e in ESTILOS]
    for c in carpetas:
        pistas = sorted(c.glob("*.mp3")) + sorted(c.glob("*.m4a")) if c.is_dir() else []
        if pistas:
            return random.choice(pistas)
    return None


def reel_desde_imagen(imagen_vertical: Path, destino: Path, musica: Path | None, segundos: int = 12) -> Path:
    """Zoom lento (efecto Ken Burns) sobre la imagen vertical + música con fundido final."""
    fps = 30
    frames = segundos * fps
    filtro_v = (f"[0:v]scale=2160:3840,zoompan=z='min(zoom+0.0007,1.10)':d={frames}"
                f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},format=yuv420p[v]")
    args = ["-loop", "1", "-i", str(imagen_vertical)]
    if musica:
        args += ["-i", str(musica)]
        filtro = filtro_v + f";[1:a]atrim=0:{segundos},afade=t=in:d=0.5,afade=t=out:st={segundos - 1.5}:d=1.5[a]"
        mapas = ["-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    else:
        filtro, mapas = filtro_v, ["-map", "[v]"]
    _ffmpeg(*args, "-filter_complex", filtro, *mapas, "-t", str(segundos),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-movflags", "+faststart", str(destino))
    return destino


def reel_desde_trailer(url_trailer: str, capa_png: Path, destino: Path, max_segundos: int = 45) -> Path:
    """Tráiler horizontal → vertical: fondo desenfocado + tráiler centrado + capa con marca y titular."""
    filtro = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:3,"
        "eq=brightness=-0.12[fondo];"
        "[0:v]scale=1080:-2[video];"
        "[fondo][video]overlay=(W-w)/2:(H-h)/2+40[base];"
        "[base][1:v]overlay=0:0,format=yuv420p[v]"
    )
    from .reel import inicio_trailer, mejor_variante  # saltar logos, calificación de edad y negros
    video = mejor_variante(url_trailer)  # la calidad más alta (si no, ffmpeg puede coger 320x180)
    inicio = inicio_trailer(video, max_segundos)
    _ffmpeg("-ss", str(inicio), "-t", str(max_segundos), "-i", video, "-i", str(capa_png),
            "-ss", str(inicio), "-t", str(max_segundos), "-i", url_trailer,  # el sonido del tráiler
            "-filter_complex", filtro, "-map", "[v]", "-map", "2:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "160k", "-r", "30", "-t", str(max_segundos),
            "-movflags", "+faststart", str(destino), timeout=600)
    return destino
