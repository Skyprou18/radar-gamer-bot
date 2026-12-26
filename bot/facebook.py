"""Publicación en la página de Facebook mediante la Graph API oficial de Meta."""
from __future__ import annotations

import os
import time

import requests

API_VERSION = os.environ.get("FB_API_VERSION", "v23.0")
BASE = f"https://graph.facebook.com/{API_VERSION}"


class FacebookError(RuntimeError):
    pass


def _credenciales() -> tuple[str, str]:
    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    token = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not page_id or not token:
        raise FacebookError("Faltan FB_PAGE_ID o FB_PAGE_TOKEN (configúralos como secretos).")
    return page_id, token


# Fallas pasajeras de Facebook (p. ej. 500 "An unexpected error has occurred", code=2, la noche del
# 13/12/2026): se reintenta tras estas pausas (segundos) antes de rendirse. Errores normales (400,
# token, permisos…) NO se reintentan.
PAUSAS_REINTENTO = (30, 90)


def _es_pasajero(status: int, err: dict) -> bool:
    return status >= 500 or err.get("code") in (1, 2) or bool(err.get("is_transient"))


def _rebobinar(archivos: dict | None) -> None:
    """Vuelve al inicio los archivos abiertos para poder enviarlos otra vez en el reintento."""
    for valor in (archivos or {}).values():
        fh = valor[1] if isinstance(valor, tuple) and len(valor) > 1 else valor
        if hasattr(fh, "seek"):
            fh.seek(0)


def _post(ruta: str, datos: dict, archivos: dict | None = None) -> dict:
    for intento in range(len(PAUSAS_REINTENTO) + 1):
        _rebobinar(archivos)
        resp = requests.post(f"{BASE}/{ruta}", data=datos, files=archivos, timeout=120)
        try:
            cuerpo = resp.json() if resp.content else {}
        except ValueError:
            cuerpo = {}
        if resp.status_code < 400 and "error" not in cuerpo:
            return cuerpo
        err = cuerpo.get("error", {}) if isinstance(cuerpo, dict) else {}
        if intento < len(PAUSAS_REINTENTO) and _es_pasajero(resp.status_code, err):
            pausa = PAUSAS_REINTENTO[intento]
            print(f"[aviso] Facebook respondió {resp.status_code} (code={err.get('code')}): falla pasajera, "
                  f"reintento {intento + 1}/{len(PAUSAS_REINTENTO)} en {pausa} s.", flush=True)
            time.sleep(pausa)
            continue
        raise FacebookError(
            f"Facebook respondió {resp.status_code}: {err.get('message', resp.text)} "
            f"(code={err.get('code')}, subcode={err.get('error_subcode')})"
        )
    raise FacebookError("Facebook no respondió bien tras los reintentos.")


def permite(formato: str, config: dict | None = None) -> bool:
    """¿Se publica este formato ("reel", "foto") en el muro de Facebook? (config: publicacion.facebook_formatos).
    Sin esa opción en la configuración se permite todo. Las historias no dependen de esto."""
    if config is None:
        from . import pagina
        config = pagina.cargar_config()
    return formato in (config.get("publicacion") or {}).get("facebook_formatos", ["reel", "foto"])


def publicar(mensaje: str, enlace: str, archivo_imagen: str) -> str:
    """Publica la imagen propia de Radar Gamer con el texto (el enlace va como texto al final).

    REGLA: nunca se publica un post de "enlace" (tarjeta con la vista previa del medio o de YouTube);
    por eso no existe ningún camino que envíe el parámetro `link` a Facebook.
    """
    page_id, token = _credenciales()
    if not archivo_imagen or not os.path.exists(archivo_imagen):
        raise FacebookError("No hay imagen propia para publicar; se cancela el post (nunca se publica como enlace).")
    # Los enlaces de Google Noticias son largos e ilegibles: entonces basta con la fuente (ya va en el texto)
    caption = mensaje if "news.google.com" in (enlace or "") else f"{mensaje}\n\n🔗 Artículo original: {enlace}"
    with open(archivo_imagen, "rb") as fh:
        r = _post(f"{page_id}/photos", {"caption": caption, "published": "true", "access_token": token},
                  archivos={"source": ("radar_gamer.jpg", fh, "image/jpeg")})
    return r.get("post_id") or r.get("id")


def publicar_carrusel(archivos: list[str], mensaje: str) -> str:
    """Post del muro con VARIAS fotos propias (tienda de Fortnite, juegos gratis…).
    1) se suben las fotos sin publicar, 2) se publica un post con todas adjuntas."""
    import json

    page_id, token = _credenciales()
    datos = {"message": mensaje, "access_token": token}
    for i, archivo in enumerate(archivos):
        with open(archivo, "rb") as fh:
            foto = _post(f"{page_id}/photos", {"published": "false", "access_token": token},
                         archivos={"source": (f"radar_gamer_{i}.jpg", fh, "image/jpeg")})
        datos[f"attached_media[{i}]"] = json.dumps({"media_fbid": foto["id"]})
    r = _post(f"{page_id}/feed", datos)
    return r.get("id")


def publicar_historia(archivo_imagen: str) -> str:
    """Publica una historia (24 h) en la página. Dos pasos, como pide Meta:
    1) subir la foto SIN publicarla en el muro, 2) convertirla en historia (photo_stories)."""
    page_id, token = _credenciales()
    with open(archivo_imagen, "rb") as fh:
        foto = _post(f"{page_id}/photos", {"published": "false", "access_token": token},
                     archivos={"source": ("radar_gamer_historia.jpg", fh, "image/jpeg")})
    r = _post(f"{page_id}/photo_stories", {"photo_id": foto["id"], "access_token": token})
    return r.get("post_id") or r.get("id") or str(r)


def _subir_video(ruta: str, archivo_mp4: str, extra_finish: dict) -> dict:
    """Subida de vídeo en 3 pasos (Reels e historias de vídeo): start → subir bytes → finish."""
    page_id, token = _credenciales()
    inicio = _post(f"{page_id}/{ruta}", {"upload_phase": "start", "access_token": token})
    video_id = inicio["video_id"]
    url = inicio.get("upload_url") or f"https://rupload.facebook.com/video-upload/{API_VERSION}/{video_id}"
    tam = os.path.getsize(archivo_mp4)
    with open(archivo_mp4, "rb") as fh:
        resp = requests.post(url, data=fh, timeout=300,
                             headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(tam)})
    if resp.status_code >= 400:
        raise FacebookError(f"Facebook rechazó la subida del vídeo ({resp.status_code}): {resp.text[:300]}")
    fin = _post(f"{page_id}/{ruta}", {"upload_phase": "finish", "video_id": video_id,
                                      "access_token": token, **extra_finish})
    fin.setdefault("video_id", video_id)
    return fin


def publicar_reel(archivo_mp4: str, descripcion: str) -> str:
    """Publica un Reel en la página (vídeo vertical nativo, sin enlaces externos)."""
    r = _subir_video("video_reels", archivo_mp4, {"video_state": "PUBLISHED", "description": descripcion})
    return r.get("post_id") or r.get("video_id")


def publicar_historia_video(archivo_mp4: str) -> str:
    """Publica una historia de vídeo (24 h)."""
    r = _subir_video("video_stories", archivo_mp4, {})
    return r.get("post_id") or r.get("video_id")


def comprobar() -> None:
    """Verifica que el token funciona y muestra el nombre de la página."""
    page_id, token = _credenciales()
    resp = requests.get(f"{BASE}/{page_id}", params={"fields": "name,followers_count", "access_token": token}, timeout=30)
    cuerpo = resp.json()
    if "error" in cuerpo:
        raise FacebookError(f"Token no válido: {cuerpo['error'].get('message')}")
    print(f"[ok] Conectado a la página: {cuerpo.get('name')} (seguidores: {cuerpo.get('followers_count', '?')})")
