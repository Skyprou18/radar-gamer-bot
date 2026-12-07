"""Publicación en Instagram (@r4dargamer) con la API oficial de Meta (Instagram API con Facebook Login).

Usa el MISMO token de la página de Facebook (FB_PAGE_TOKEN). La cuenta de Instagram se averigua sola
a partir de la página vinculada; IG_USER_ID es opcional.

Cómo publica Instagram:
- Fotos e historias con foto: Instagram descarga la imagen desde una URL pública. Para tenerla,
  la subimos a Facebook SIN publicarla y usamos su dirección (fbcdn).
- Reels e historias de vídeo: subida directa del archivo (subida "resumable").
- Siempre en 2 pasos: crear el "contenedor" → esperar a que esté listo → publicarlo.
"""
from __future__ import annotations

import os
import time

import requests

from . import facebook
from .facebook import BASE, FacebookError, _credenciales, _post

API_VERSION = facebook.API_VERSION


def cuenta() -> str | None:
    """ID de la cuenta de Instagram vinculada a la página (o None si no hay ninguna)."""
    if os.environ.get("IG_USER_ID", "").strip():
        return os.environ["IG_USER_ID"].strip()
    page_id, token = _credenciales()
    r = requests.get(f"{BASE}/{page_id}", params={"fields": "instagram_business_account",
                                                  "access_token": token}, timeout=30).json()
    return (r.get("instagram_business_account") or {}).get("id")


def _url_publica(archivo_imagen: str) -> str:
    """Sube la imagen a Facebook sin publicarla y devuelve su URL pública para que Instagram la descargue."""
    page_id, token = _credenciales()
    with open(archivo_imagen, "rb") as fh:
        foto = _post(f"{page_id}/photos", {"published": "false", "access_token": token},
                     archivos={"source": ("radar_gamer_ig.jpg", fh, "image/jpeg")})
    r = requests.get(f"{BASE}/{foto['id']}", params={"fields": "images", "access_token": token}, timeout=30).json()
    imagenes = r.get("images") or []
    if not imagenes:
        raise FacebookError(f"No se obtuvo la URL de la imagen para Instagram: {r}")
    return max(imagenes, key=lambda i: i.get("width", 0))["source"]


def _esperar(contenedor: str, token: str, max_segundos: int = 300) -> None:
    """Espera a que Instagram termine de procesar el contenido (sobre todo los vídeos)."""
    fin = time.time() + max_segundos
    while time.time() < fin:
        r = requests.get(f"{BASE}/{contenedor}", params={"fields": "status_code,status",
                                                          "access_token": token}, timeout=30).json()
        estado = r.get("status_code")
        if estado in ("FINISHED", "PUBLISHED"):
            return
        if estado in ("ERROR", "EXPIRED"):
            raise FacebookError(f"Instagram no pudo procesar el contenido: {r.get('status')}")
        time.sleep(5)
    raise FacebookError("Instagram tardó demasiado en procesar el contenido.")


def _publicar_contenedor(ig: str, contenedor: str, token: str) -> str:
    _esperar(contenedor, token)
    r = _post(f"{ig}/media_publish", {"creation_id": contenedor, "access_token": token})
    return r.get("id")


def _contenedor_video(ig: str, token: str, archivo_mp4: str, datos: dict) -> str:
    """Crea un contenedor de vídeo y sube el archivo directamente (subida resumable)."""
    inicio = _post(f"{ig}/media", {**datos, "upload_type": "resumable", "access_token": token})
    contenedor = inicio["id"]
    url = inicio.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{API_VERSION}/{contenedor}"
    tam = os.path.getsize(archivo_mp4)
    with open(archivo_mp4, "rb") as fh:
        resp = requests.post(url, data=fh, timeout=300,
                             headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(tam)})
    if resp.status_code >= 400:
        raise FacebookError(f"Instagram rechazó la subida del vídeo ({resp.status_code}): {resp.text[:300]}")
    return contenedor


def _texto(mensaje: str) -> str:
    """En Instagram los enlaces no se pueden pulsar: se quita la línea del enlace. El post ya cuenta la
    noticia entera, así que no se manda a nadie a otro sitio: se invita a seguir la cuenta (antes de
    los hashtags, que van en la última línea)."""
    lineas = [l for l in mensaje.splitlines() if "http" not in l]
    while lineas and not lineas[-1].strip():
        lineas.pop()
    # Instagram solo admite 5 hashtags por post/Reel desde dic-2025: se quedan los 5 primeros (los más
    # específicos; Facebook conserva todos)
    if lineas and lineas[-1].lstrip().startswith("#"):
        tags = [t for t in lineas[-1].split() if t.startswith("#")]
        lineas[-1] = " ".join(tags[:5])
    invitacion = "🔔 Síguenos para enterarte de todo el gaming cada día"
    if lineas and lineas[-1].lstrip().startswith("#"):
        lineas[-1:-1] = [invitacion, ""]
    else:
        lineas += ["", invitacion]
    return "\n".join(lineas).strip()[:2200]


def publicar_foto(archivo_imagen: str, mensaje: str) -> str:
    ig = cuenta()
    _, token = _credenciales()
    c = _post(f"{ig}/media", {"image_url": _url_publica(archivo_imagen), "caption": _texto(mensaje),
                              "access_token": token})
    return _publicar_contenedor(ig, c["id"], token)


def permite(formato: str) -> bool:
    """¿Se sube este formato al FEED de Instagram? (config → publicacion.instagram_formatos: reel / carrusel /
    imagen). Desde el 07/12/2026 el usuario quiere solo reels en el perfil; las historias no cuentan."""
    from . import pagina
    try:
        formatos = (pagina.cargar_config().get("publicacion") or {}).get("instagram_formatos")
    except Exception:
        formatos = None
    return formato in (formatos or ["reel", "carrusel", "imagen"])


def publicar_carrusel(archivos: list[str], mensaje: str) -> str:
    """Carrusel de 2 a 10 imágenes (Instagram recorta todas a la proporción de la primera)."""
    ig = cuenta()
    _, token = _credenciales()
    hijos = []
    for archivo in archivos[:10]:
        c = _post(f"{ig}/media", {"image_url": _url_publica(archivo), "is_carousel_item": "true",
                                  "access_token": token})
        hijos.append(c["id"])
    if len(hijos) == 1:
        return publicar_foto(archivos[0], mensaje)
    for h in hijos:
        _esperar(h, token)
    c = _post(f"{ig}/media", {"media_type": "CAROUSEL", "children": ",".join(hijos),
                              "caption": _texto(mensaje), "access_token": token})
    return _publicar_contenedor(ig, c["id"], token)


def publicar_reel(archivo_mp4: str, mensaje: str) -> str:
    ig = cuenta()
    _, token = _credenciales()
    c = _contenedor_video(ig, token, archivo_mp4, {"media_type": "REELS", "caption": _texto(mensaje),
                                                    "share_to_feed": "true"})
    return _publicar_contenedor(ig, c, token)


def publicar_historia(archivo_mp4: str | None, archivo_imagen: str | None) -> str:
    """Historia de vídeo con música; si falla, historia con la imagen."""
    ig = cuenta()
    _, token = _credenciales()
    if archivo_mp4:
        try:
            c = _contenedor_video(ig, token, archivo_mp4, {"media_type": "STORIES"})
            return _publicar_contenedor(ig, c, token)
        except Exception as exc:
            print(f"[aviso] Historia de vídeo en Instagram falló ({exc}); se sube con foto.")
    if not archivo_imagen:
        raise FacebookError("No hay historia para Instagram.")
    c = _post(f"{ig}/media", {"media_type": "STORIES", "image_url": _url_publica(archivo_imagen),
                              "access_token": token})
    return _publicar_contenedor(ig, c["id"], token)
