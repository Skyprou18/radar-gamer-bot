"""Carpetas VACÍAS por juego y saga para que el usuario meta sus vídeos a mano.

Por cada noticia publicada se detecta la franquicia (lista `juegos_masivos` de config.yaml) y la entrega
concreta del titular, y se asegura que exista:

    Reels para Facebook/
      Kirby/
        Kirby General/        ← siempre (respaldo si no hay vídeo de la entrega)
        Kirby Air Riders/     ← la entrega de la noticia

- En local: assets/reels_para_facebook/kirby/kirby_general/ … (con un .gitkeep).
- En Google Drive (si hay secreto GDRIVE_SA_JSON = JSON de una cuenta de servicio y GDRIVE_CARPETA_REELS =
  id de la carpeta "Reels para Facebook" compartida con esa cuenta como Editor).

NUNCA busca, descarga ni sube vídeos: solo crea carpetas. Es determinista (sin IA, coste cero) e idempotente:
lo ya creado se apunta en data/drive/carpetas.json y no se vuelve a pedir.

Uso manual: python -m bot.carpetas            (repasa las últimas 60 publicaciones)
            python -m bot.carpetas "Kirby Beyond"
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from pathlib import Path

RAIZ_LOCAL = Path("assets/reels_para_facebook")
REGISTRO = Path("data/drive/carpetas.json")
_PARADA = {"de", "del", "la", "el", "los", "las", "y", "en", "a", "con", "por", "para", "su", "sus", "ya",
           "llega", "llegará", "lanza", "anuncia", "confirma", "tendrá", "recibe", "suma", "añade", "es", "se"}


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def detectar(titular: str, franquicias: list[str]) -> tuple[str, str | None] | None:
    """(Franquicia, Entrega) del titular, p. ej. ("Kirby", "Kirby Air Riders"). Entrega None si no se ve."""
    bajo = _sin_tildes(titular).lower()  # misma longitud que el titular: las posiciones coinciden
    mejor = None
    for f in franquicias:  # la franquicia que aparece ANTES en el titular (a igualdad, la más larga)
        m = re.search(rf"(?<![a-z0-9]){re.escape(_sin_tildes(f).lower())}(?![a-z0-9])", bajo)
        if m and (mejor is None or (m.start(), -len(f)) < (mejor[0].start(), -len(mejor[1]))):
            mejor = (m, f)
    if mejor:
        m, f = mejor
        original = titular[m.start():m.end()]
        nombre = original if any(c.isupper() for c in original) and not original.isupper() else f.title()
        if len(original) <= 4 and original.isupper():  # siglas: GTA, CS2
            nombre = original
        # La entrega: la franquicia + las palabras siguientes en Mayúscula o números ("Kirby Air Riders",
        # "GTA 6", "Call of Duty: Modern Warfare 4")
        resto = re.split(r"\d+(?:[.,]\d+)?\s*%|\$|€", titular[m.end():])[0]  # sin precios ni porcentajes
        extra = []
        for w in re.findall(r"[:\w'’\-]+", resto)[:5]:
            limpio = w.strip(":")
            if not limpio:
                continue
            if limpio.lower() in _PARADA:
                break
            if limpio[0].isdigit() and not limpio.isdigit() and not re.fullmatch(r"\d+[A-Za-z]{0,2}", limpio):
                break
            if limpio[0].isupper() or limpio[0].isdigit() or limpio.lower() in {"of", "the"}:
                extra.append(limpio)
                if limpio[0].isdigit() or len(limpio) <= 2 and limpio.isupper() and limpio in ("II", "IV", "VI"):
                    break  # el número cierra la entrega: "GTA 6", "Modern Warfare 4"
            else:
                break
        while extra and extra[-1].lower() in {"of", "the"}:
            extra.pop()
        entrega = f"{nombre} {' '.join(extra)}".strip() if extra else None
        return nombre, entrega
    return None


def _registro() -> dict:
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"local": [], "drive": {}}


def _guardar(reg: dict) -> None:
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    REGISTRO.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")


def _rutas(franquicia: str, entrega: str | None) -> list[tuple[str, ...]]:
    rutas = [(franquicia,), (franquicia, f"{franquicia} General")]
    if entrega and entrega.lower() != franquicia.lower():
        rutas.append((franquicia, entrega))
    return rutas


def _local(rutas: list[tuple[str, ...]], reg: dict) -> int:
    nuevas = 0
    for r in rutas:
        carpeta = RAIZ_LOCAL.joinpath(*[_slug(x) for x in r])
        clave = str(carpeta)
        if clave in reg["local"] and carpeta.exists():
            continue
        carpeta.mkdir(parents=True, exist_ok=True)
        if len(r) > 1:
            (carpeta / ".gitkeep").touch()
        if clave not in reg["local"]:
            reg["local"].append(clave)
            nuevas += 1
    return nuevas


def _drive_servicio():
    """Cliente de la API de Drive con la cuenta de servicio, o None si no está configurado."""
    datos, raiz = os.environ.get("GDRIVE_SA_JSON", ""), os.environ.get("GDRIVE_CARPETA_REELS", "")
    if not datos or not raiz:
        return None, None
    try:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
    except ImportError:
        print("[aviso] Carpetas: falta 'google-auth' (pip install google-auth) para crear carpetas en Drive.")
        return None, None
    cred = service_account.Credentials.from_service_account_info(
        json.loads(datos), scopes=["https://www.googleapis.com/auth/drive"])
    return AuthorizedSession(cred), raiz


def _drive_carpeta(sesion, padre: str, nombre: str) -> str:
    api = "https://www.googleapis.com/drive/v3/files"
    q = (f"'{padre}' in parents and name = '{nombre.replace(chr(39), chr(92) + chr(39))}' and "
         "mimeType = 'application/vnd.google-apps.folder' and trashed = false")
    r = sesion.get(api, params={"q": q, "fields": "files(id)", "supportsAllDrives": "true",
                                "includeItemsFromAllDrives": "true"}, timeout=30).json()
    if r.get("files"):
        return r["files"][0]["id"]
    r = sesion.post(api, params={"supportsAllDrives": "true"}, timeout=30,
                    json={"name": nombre, "parents": [padre], "mimeType": "application/vnd.google-apps.folder"}).json()
    if "id" not in r:
        raise RuntimeError(str(r)[:200])
    return r["id"]


def _drive(rutas: list[tuple[str, ...]], reg: dict) -> int:
    sesion, raiz = _drive_servicio()
    if not sesion:
        return 0
    nuevas = 0
    for r in rutas:
        clave = "/".join(r)
        if clave in reg["drive"]:
            continue
        padre = reg["drive"].get("/".join(r[:-1]), raiz) if len(r) > 1 else raiz
        reg["drive"][clave] = _drive_carpeta(sesion, padre, r[-1])
        nuevas += 1
    return nuevas


def asegurar(titular: str, franquicias: list[str], reg: dict | None = None) -> int:
    det = detectar(titular, franquicias)
    if not det:
        return 0
    propio = reg is None
    reg = reg if reg is not None else _registro()
    rutas = _rutas(*det)
    n = _local(rutas, reg)
    try:
        n += _drive(rutas, reg)
    except Exception as exc:
        print(f"[aviso] Carpetas en Drive: {str(exc)[:150]}")
    if propio:
        _guardar(reg)
    return n


def sincronizar(config: dict, estado: dict, ultimas: int = 60) -> int:
    """Asegura las carpetas de las últimas publicaciones. Barato: sin IA y sin repetir lo ya creado."""
    franquicias = list(config.get("juegos_masivos", []))
    reg = _registro()
    n = sum(asegurar(p.get("titular", ""), franquicias, reg) for p in estado.get("publicadas", [])[-ultimas:])
    _guardar(reg)
    if n:
        print(f"[info] Carpetas por juego/saga: {n} carpeta(s) nueva(s) listas para tus vídeos.")
    return n


if __name__ == "__main__":
    import yaml

    from . import state

    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    if len(sys.argv) > 1:
        print(asegurar(" ".join(sys.argv[1:]), cfg.get("juegos_masivos", [])), "carpeta(s) nuevas")
    else:
        print(sincronizar(cfg, state.cargar()), "carpeta(s) nuevas")
