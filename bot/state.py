"""Memoria del bot: qué se ha publicado ya (para no repetir noticias)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import pagina

MAX_REGISTROS = 500


def ruta() -> Path:
    """data/estado.json en Radar Gamer; data/<página>/estado.json en las demás páginas."""
    return pagina.datos_dir() / "estado.json"


def cargar() -> dict:
    if ruta().exists():
        return json.loads(ruta().read_text(encoding="utf-8"))
    return {"publicadas": []}


def guardar(estado: dict) -> None:
    estado["publicadas"] = estado["publicadas"][-MAX_REGISTROS:]
    for clave in ("comentarios_vistos",):  # memoria de comentarios ya atendidos (sin crecer sin fin)
        if clave in estado:
            estado[clave] = estado[clave][-3000:]
    ruta().parent.mkdir(parents=True, exist_ok=True)
    ruta().write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


def ids_vistos(estado: dict) -> set[str]:
    vistos = set()
    for p in estado["publicadas"]:
        vistos.add(p["id"])
        vistos.add(p["url"])
    return vistos


def titulares_recientes(estado: dict, n: int) -> list[str]:
    return [p["titular"] for p in estado["publicadas"][-n:]]


def registrar(estado: dict, noticia, titular: str, fb_id: str | None, **extra) -> None:
    """Guarda lo publicado. `extra` (tema, formato…) lo usa el Agente de Crecimiento para aprender."""
    estado["publicadas"].append({
        **extra,
        "ts": int(time.time()),
        "hora_utc": time.gmtime().tm_hour,
        "id": noticia.id,
        "url": noticia.url,
        "fuente": noticia.fuente,
        "titulo_original": noticia.titulo,
        "titular": titular,
        "facebook_id": fb_id,
        "fecha": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
    })
    # Vídeo propio de Drive usado en este reel: no se repite en 24 h (bot/videos_drive.py)
    try:
        from . import videos_drive
        if videos_drive.ULTIMO:
            limite = time.time() - 7 * 86400
            lista = [x for x in estado.get("clips_drive", []) if x.get("ts", 0) >= limite]
            lista.append({"id": videos_drive.ULTIMO, "ts": int(time.time())})
            estado["clips_drive"] = lista[-300:]
            videos_drive.ULTIMO = None
    except Exception:
        pass
    # Fotos usadas en este reel: el siguiente reel de las próximas 24 h las deja al final (rotación)
    if "reel" in str(extra.get("formato") or "").lower():
        try:
            from . import reel
            if reel.ULTIMAS_HUELLAS:
                limite = time.time() - 86400
                lista = [x for x in estado.get("huellas_imagenes", []) if x.get("ts", 0) >= limite]
                lista.append({"ts": int(time.time()), "h": [str(h) for h in reel.ULTIMAS_HUELLAS]})
                estado["huellas_imagenes"] = lista[-60:]
                reel.ULTIMAS_HUELLAS.clear()
        except Exception:
            pass
