"""Varias páginas con el MISMO motor.

Qué página se publica lo dice la variable PAGINA (la pone cada workflow):
- vacía o "radar_gamer": Radar Gamer, con config.yaml y la carpeta data/ de siempre (nada cambia).
- otro nombre, p. ej. "escupe_el_te": usa config.yaml como base y encima paginas/escupe_el_te.yaml
  (solo hace falta escribir lo que cambia), y guarda su memoria en data/escupe_el_te/.
Los tokens de cada página van en sus propios secretos de GitHub; el workflow los pasa como
FB_PAGE_ID / FB_PAGE_TOKEN, así el resto del bot no tiene que saber cuál es.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
PRINCIPAL = "radar_gamer"


def slug() -> str:
    return (os.environ.get("PAGINA") or PRINCIPAL).strip().lower().replace(" ", "_") or PRINCIPAL


def es_principal() -> bool:
    return slug() == PRINCIPAL


def datos_dir() -> Path:
    """Carpeta de memoria y archivos generados de la página."""
    carpeta = RAIZ / "data" if es_principal() else RAIZ / "data" / slug()
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _mezclar(base: dict, encima: dict) -> dict:
    """Mezcla dos configuraciones: lo de `encima` gana; los apartados (diccionarios) se mezclan por dentro."""
    res = dict(base)
    for k, v in (encima or {}).items():
        res[k] = _mezclar(res[k], v) if isinstance(v, dict) and isinstance(res.get(k), dict) else v
    return res


def cargar_config() -> dict:
    config = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))
    if not es_principal():
        ruta = RAIZ / "paginas" / f"{slug()}.yaml"
        if not ruta.exists():
            raise SystemExit(f"[error] No existe la configuración de la página: paginas/{slug()}.yaml")
        config = _mezclar(config, yaml.safe_load(ruta.read_text(encoding="utf-8")) or {})
    config["_slug"] = slug()
    from . import imagen  # colores, nombre y sello de la página en todas las imágenes y vídeos
    imagen.aplicar_marca(config)
    return config
