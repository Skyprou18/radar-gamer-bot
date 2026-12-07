"""Vigilante del token de Facebook (primer paso de cada workflow que publica).

- Token caducado o roto → abre un aviso (Issue de GitHub, que llega por correo y a la app del móvil)
  y corta la ejecución ANTES de gastar IA redactando algo que no se va a poder publicar.
- Token que caduca en menos de 10 días → abre el aviso, pero deja publicar.
- Token sano → si había un aviso abierto, lo cierra solo.

Uso: python -m bot.vigilar_token   (necesita FB_PAGE_ID, FB_PAGE_TOKEN; GITHUB_TOKEN y GITHUB_REPOSITORY
para el aviso, que en GitHub Actions ya existen).
"""
from __future__ import annotations

import os
import sys
import time

import requests

from .facebook import BASE

TITULO = "🔴 Token de Facebook: hay que renovarlo"
DIAS_AVISO = 10


def estado_token() -> tuple[bool, str, int | None]:
    """(válido, explicación, segundos hasta que caduca; None = nunca caduca o no se sabe)."""
    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    token = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not page_id or not token:
        return False, "Faltan los secretos FB_PAGE_ID o FB_PAGE_TOKEN.", None
    try:
        r = requests.get(f"{BASE}/{page_id}", params={"fields": "name", "access_token": token}, timeout=30).json()
    except requests.RequestException as exc:  # sin red: no bloqueamos la publicación por esto
        return True, f"no se pudo comprobar ({exc})", None
    if "error" in r:
        return False, r["error"].get("message", str(r["error"])), None
    nombre = r.get("name", "?")
    restante = None
    try:
        d = requests.get(f"{BASE}/debug_token", params={"input_token": token, "access_token": token},
                         timeout=30).json().get("data", {})
        # expires_at = el token en sí; data_access_expires_at = el permiso de datos (90 días). Vale el más cercano.
        limites = [int(d.get(k) or 0) for k in ("expires_at", "data_access_expires_at")]
        limites = [x for x in limites if x > 0]
        if limites:
            restante = min(limites) - int(time.time())
    except (requests.RequestException, ValueError):
        pass
    if restante is None:
        return True, f"Token correcto para «{nombre}» y no caduca.", None
    return True, f"Token correcto para «{nombre}», pero caduca en {restante / 86400:.1f} días.", restante


def _github(metodo: str, ruta: str, **kw):
    gh_token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not gh_token or not repo:
        return None
    try:
        return requests.request(metodo, f"https://api.github.com/repos/{repo}/{ruta}", timeout=30,
                                headers={"Authorization": f"Bearer {gh_token}",
                                         "Accept": "application/vnd.github+json"}, **kw)
    except requests.RequestException:
        return None


def _aviso_abierto() -> int | None:
    r = _github("GET", "issues", params={"state": "open", "per_page": 50})
    if r is None or not r.ok:
        return None
    for issue in r.json():
        if issue.get("title") == TITULO:
            return issue["number"]
    return None


INSTRUCCIONES = (
    "**Qué hacer (5 minutos, desde tu PC):**\n"
    "1. Doble clic en `C:\\Radar Gamer\\Renovar token de Facebook.bat`.\n"
    "2. Sigue lo que te pide la ventana (te abre el Explorador de la Graph API de Meta).\n"
    "3. El programa saca el token PERMANENTE de la página y lo guarda solo en los secretos de GitHub.\n\n"
    "Mientras tanto el bot no publica nada (corta antes de gastar IA). Este aviso se cierra solo "
    "en cuanto el token vuelva a funcionar."
)


def avisar(texto: str) -> None:
    numero = _aviso_abierto()
    cuerpo = f"{texto}\n\n{INSTRUCCIONES}"
    if numero:
        _github("POST", f"issues/{numero}/comments", json={"body": f"Sigue igual: {texto}"})
    else:
        _github("POST", "issues", json={"title": TITULO, "body": cuerpo})


def cerrar_aviso(texto: str) -> None:
    numero = _aviso_abierto()
    if numero:
        _github("POST", f"issues/{numero}/comments", json={"body": f"✅ Arreglado: {texto}"})
        _github("PATCH", f"issues/{numero}", json={"state": "closed"})


def main() -> int:
    valido, texto, restante = estado_token()
    if not valido:
        print(f"[error] El token de Facebook NO funciona: {texto}")
        print("[error] Se corta aquí para no gastar IA. Renueva el token con 'Renovar token de Facebook.bat'.")
        avisar(f"El token de Facebook no funciona: {texto}")
        return 1
    print(f"[ok] {texto}")
    if restante is not None and restante < DIAS_AVISO * 86400:
        avisar(f"El token de Facebook caduca pronto ({restante / 86400:.1f} días). Renuévalo ya.")
    else:
        cerrar_aviso(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
