"""Descarga la música de fondo desde el repositorio PRIVADO antes de cada ejecución.

Las canciones (Pixabay) no se pueden redistribuir sueltas, así que no están en el repositorio público:
se guardan en el privado (MUSICA_REPO, por defecto Skyprou18/gaming-news-bot) y se bajan al ejecutar
con la llave del secreto MUSICA_TOKEN (permiso "Contents: Read" sobre ese repositorio).
Sin llave o si falla, el bot sigue funcionando: los reels y las historias salen sin música.

Uso: python -m bot.musica
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

DESTINO = Path(__file__).resolve().parent.parent / "assets" / "musica"


def main() -> int:
    if any(DESTINO.rglob("*.mp3")):  # repositorio privado: la música ya está aquí
        return 0
    token = os.environ.get("MUSICA_TOKEN", "").strip()
    repo = os.environ.get("MUSICA_REPO", "Skyprou18/gaming-news-bot").strip()
    if not token:
        print("[aviso] Falta el secreto MUSICA_TOKEN: reels e historias sin música de fondo.")
        return 0
    cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        arbol = requests.get(f"https://api.github.com/repos/{repo}/git/trees/main?recursive=1",
                             headers=cab, timeout=30).json()
        archivos = [x for x in arbol.get("tree", [])
                    if x["path"].startswith("assets/musica/") and x["path"].endswith(".mp3")]
        bajados = 0
        for x in archivos:
            ruta = DESTINO.parent.parent / x["path"]
            if ruta.exists():
                continue
            r = requests.get(f"https://api.github.com/repos/{repo}/contents/{x['path']}",
                             headers={**cab, "Accept": "application/vnd.github.raw"}, timeout=60)
            if r.ok:
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_bytes(r.content)
                bajados += 1
        print(f"[info] Música: {bajados} canción(es) descargada(s) del repositorio privado.")
    except Exception as exc:
        print(f"[aviso] No se pudo descargar la música ({exc}); se sigue sin música.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
