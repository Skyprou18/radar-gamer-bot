"""Borradores: lo que genera una ejecución de PRUEBA se guarda tal cual para poder publicarlo después,
sin volver a generar nada (misma noticia, mismo texto, misma imagen, mismo reel, misma historia).

- Modo prueba → guardar(): escribe data/ultima_borrador.json (los archivos ya están en data/ultima_*).
- Botón "Publicar borrador" → python -m bot.borrador <carpeta>: lee ese borrador y lo publica.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

NOMBRE = "ultima_borrador.json"   # empieza por "ultima_" → viaja solo en el Artifact de la prueba
ARCHIVOS = ("archivo", "reel", "historia_img", "historia_mp4")
# Decisión del usuario (07/12/2026): nada generado ANTES de este momento se publica (contenido viejo, de antes
# de la biblioteca de vídeos de Drive). Los borradores sin fecha o anteriores se rechazan.
CORTE = 1796673600   # 2026-12-07 20:00 UTC


def guardar(contenido: dict, carpeta: Path) -> Path:
    """Guarda el borrador con rutas relativas (solo el nombre del archivo) para que viaje en el Artifact."""
    c = dict(contenido)
    for k in ARCHIVOS:
        if c.get(k):
            c[k] = Path(c[k]).name
    c["galeria"] = [Path(g).name for g in c.get("galeria") or []]
    import time
    c["creado"] = int(time.time())
    destino = Path(carpeta) / NOMBRE
    destino.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[prueba] Borrador guardado ({'reel' if c.get('reel') else 'galería' if c['galeria'] else 'imagen'}"
          f"{' + historia' if c.get('historia_img') else ''}): {c['titular']}")
    return destino


def cargar(carpeta: Path) -> dict:
    carpeta = Path(carpeta)
    c = json.loads((carpeta / NOMBRE).read_text(encoding="utf-8"))
    for k in ARCHIVOS:
        if c.get(k):
            ruta = carpeta / c[k]
            c[k] = str(ruta) if ruta.exists() else None
    c["galeria"] = [str(carpeta / g) for g in c.get("galeria") or [] if (carpeta / g).exists()]
    return c


def main() -> int:
    from . import main as bot, state

    carpeta = Path(sys.argv[1] if len(sys.argv) > 1 else "borrador")
    if not (carpeta / NOMBRE).exists():
        print("[error] No se encontró ningún borrador. Lanza antes una ejecución en 'Modo prueba'.")
        return 1
    c = cargar(carpeta)
    if int(c.get("creado") or 0) < CORTE:
        print("[info] Borrador generado antes del 07/12/2026 20:00 UTC: ya no se publica (solo contenido nuevo).")
        return 0
    if not c.get("archivo"):
        print("[error] El borrador no tiene imagen; no se puede publicar.")
        return 1
    estado = state.cargar()
    sustituir = os.environ.get("SUSTITUIR", "").lower() == "true"  # casilla del botón: publicar igualmente
    if not sustituir and (c["noticia"]["id"] in state.ids_vistos(estado)
                          or c["noticia"]["url"] in state.ids_vistos(estado)):
        print(f"[info] Esta noticia ya se publicó antes; no se repite: {c['titular']}")
        return 0
    print(f"[info] Publicando el borrador: {c['titular']}")
    return bot.publicar_contenido(bot.cargar_config(), estado, c)


if __name__ == "__main__":
    raise SystemExit(main())
