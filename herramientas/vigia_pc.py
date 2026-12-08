"""Vigía de tráilers — parte del PC (consejo 08/12/2026). La lanza Windows cada 10 min (tarea
"Radar Gamer - vigia de trailers"). Si el vigía de GitHub abrió un aviso "🚨 Tráiler nuevo":
  1. baja el tráiler OFICIAL (solo de ese canal oficial) a 720p y sin sonido;
  2. lo deja en Drive: Reels para Facebook/<Franquicia>/<título del vídeo>/oficial_vigia__<franquicia>__<id>.mp4
     (la carpeta con el título entero hace que el bot use ESTE vídeo para ESTA noticia y no otro);
  3. espera a que Drive lo suba y lanza "Solo reel" con tema yt:<vídeo>:<canal>;
  4. comenta y cierra el aviso. Los clips del vigía se borran pasadas 24 h (Drive con poco espacio).
Se apaga con vigia.bajar_video: false en config.yaml. Registro: C:\\Radar Gamer\\vigia_pc.log
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = "Skyprou18/radar-gamer-bot"
RAIZ = Path(__file__).resolve().parent.parent
DRIVE = Path(r"G:\Mi unidad\Reels para Facebook")
GH = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "gh" / "bin" / "gh.exe"
LOG = Path(r"C:\Radar Gamer\vigia_pc.log")
ESPERA_DRIVE = 240  # segundos para que Google Drive para escritorio suba el vídeo


def log(msg: str) -> None:
    linea = f"{time.strftime('%Y-%m-%d %H:%M')} {msg}"
    print(linea)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(linea + "\n")


def gh(*args: str, entrada: str | None = None) -> str:
    r = subprocess.run([str(GH), *args], capture_output=True, text=True, encoding="utf-8", input=entrada,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout


def _config() -> dict:
    import yaml
    return yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))


def _nombre_carpeta(t: str) -> str:
    t = re.sub(r'[<>:"/\\|?*#]+', " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 90:
        t = t[:90].rsplit(" ", 1)[0]  # nunca cortar una palabra a medias (el bot compara palabras enteras)
    return t.strip(" .-")


def _slug(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def bajar(video_id: str, destino: Path) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "-q", "--no-warnings", "-f",
                            "bv*[height<=720][ext=mp4]/bv*[height<=720]", "-o", f"{tmp}/crudo.%(ext)s",
                            f"https://www.youtube.com/watch?v={video_id}"],
                           capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        crudos = list(Path(tmp).glob("crudo.*"))
        if r.returncode or not crudos:
            log(f"[aviso] yt-dlp no pudo bajar {video_id}: {r.stderr.strip()[:200]}")
            return False
        destino.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(crudos[0]), "-t", "180", "-an",
                            "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "29", "-preset", "medium",
                            "-movflags", "+faststart", str(destino)],
                           capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0 and destino.exists()


def limpiar() -> None:
    """Borra los clips del vigía de más de 24 h y su carpeta (solo carpetas que contienen únicamente eso)."""
    if not DRIVE.exists():
        return
    for f in DRIVE.glob("*/*/oficial_vigia__*.mp4"):
        if time.time() - f.stat().st_mtime > 86400:
            carpeta = f.parent
            f.unlink(missing_ok=True)
            if not any(carpeta.iterdir()):
                carpeta.rmdir()
            log(f"[info] Clip del vigía borrado (más de 24 h): {f.name}")


def main() -> int:
    try:
        config = _config()
    except Exception as exc:
        log(f"[aviso] No se pudo leer config.yaml: {exc}")
        return 1
    v = config.get("vigia") or {}
    limpiar()
    if not v.get("activo") or not v.get("bajar_video", True):
        return 0
    try:
        avisos = json.loads(gh("issue", "list", "-R", REPO, "--state", "open", "--limit", "20",
                               "--json", "number,title,body"))
    except Exception as exc:
        log(f"[aviso] GitHub no responde: {exc}")
        return 1
    for a in avisos:
        if not a["title"].startswith("🚨 Tráiler nuevo"):
            continue
        m = re.search(r"vigia: (\S+) (\S+) (\S+)", a.get("body") or "")
        fq = re.search(r"franquicia: (.+)", a.get("body") or "")
        if not m or not fq:
            continue
        vid, canal_id = m.group(1), m.group(2)
        franquicia = fq.group(1).strip()
        titulo = a["title"].split(": ", 1)[-1]
        if not DRIVE.exists():
            log("[aviso] No está Google Drive (G:). El reel tendrá que lanzarse a mano.")
            return 1
        destino = DRIVE / _nombre_carpeta(franquicia) / _nombre_carpeta(titulo) / \
            f"oficial_vigia__{_slug(franquicia)}__{vid}.mp4"
        log(f"[info] Tráiler nuevo: {titulo} → bajando…")
        if not destino.exists() and not bajar(vid, destino):
            gh("issue", "comment", str(a["number"]), "-R", REPO, "-b",
               "⚠️ El PC no pudo bajar el tráiler. Hay post ÚLTIMA HORA, pero el reel no salió.")
            gh("issue", "close", str(a["number"]), "-R", REPO)
            continue
        log(f"[info] En Drive: {destino}. Espero {ESPERA_DRIVE} s a que se suba.")
        time.sleep(ESPERA_DRIVE)
        gh("workflow", "run", "publicar.yml", "-R", REPO, "-f", "que_publicar=Solo reel",
           "-f", f"tema=yt:{vid}:{canal_id}")
        gh("issue", "comment", str(a["number"]), "-R", REPO, "-b",
           "🎬 El PC bajó el tráiler oficial y lanzó el reel. En unos 10-15 min sale en Facebook e Instagram.")
        gh("issue", "close", str(a["number"]), "-R", REPO)
        log(f"[ok] Reel lanzado: {titulo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
