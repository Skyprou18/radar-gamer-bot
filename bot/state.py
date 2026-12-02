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
