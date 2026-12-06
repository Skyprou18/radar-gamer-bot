"""Borra una publicación de la página (Facebook y, si se da, Instagram). Lo usa el botón
"Borrar publicación" de GitHub Actions (.github/workflows/borrar.yml).

Uso: python -m bot.borrar <id_facebook> [<id_instagram>]
Los ids están en el registro de la ejecución que publicó ("[ok] Reel publicado: 1220…").
"""
from __future__ import annotations

import sys

import requests

from .facebook import BASE, FacebookError, _credenciales


def _borrar(objeto: str, token: str) -> tuple[bool, str]:
    r = requests.delete(f"{BASE}/{objeto}", params={"access_token": token}, timeout=60)
    datos = r.json() if r.content else {}
    if r.ok and "error" not in datos:
        return True, ""
    return False, (datos.get("error") or {}).get("message", r.text[:200])


def borrar_facebook(post_id: str) -> bool:
    page_id, token = _credenciales()
    post_id = post_id.strip().split("_")[-1]
    objetos = [f"{page_id}_{post_id}", post_id]  # los Reels pueden ir con o sin el prefijo de la página
    # Los Reels: Facebook a veces solo deja borrarlos por el id del VÍDEO (o de su post), que se busca
    # en la lista de Reels de la página
    try:
        r = requests.get(f"{BASE}/{page_id}/video_reels", params={"fields": "id,post_id,description",
                                                                  "limit": 100, "access_token": token},
                         timeout=60).json()
        for v in r.get("data", []):
            if post_id in (str(v.get("id")), str(v.get("post_id") or "").split("_")[-1]):
                objetos += [str(v["id"])] + ([str(v["post_id"])] if v.get("post_id") else [])
                print(f"[info] Reel encontrado: vídeo {v['id']} — {(v.get('description') or '')[:60]}")
                break
        else:
            print("[info] Ese id no está en la lista de Reels de la página (puede que ya esté borrado).")
    except Exception as exc:
        print(f"[aviso] No se pudo leer la lista de Reels ({exc}).")
    for objeto in dict.fromkeys(objetos):
        ok, error = _borrar(objeto, token)
        if ok:
            print(f"[ok] Borrado de Facebook: {objeto}")
            return True
        print(f"[info] Facebook no borró {objeto}: {error}")
    return False


def _id_instagram(texto: str, token: str) -> str | None:
    """Acepta el id numérico o el ENLACE de la publicación (https://www.instagram.com/reel/Dgn…/),
    que es lo que el usuario ve en la app. Con el enlace, busca su id en las últimas publicaciones."""
    texto = texto.strip()
    if texto.isdigit():
        return texto
    import re
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([\w-]+)", texto)
    codigo = m.group(1) if m else texto.strip("/").split("/")[-1]
    from . import instagram
    url, params = f"{BASE}/{instagram.cuenta()}/media", {"fields": "id,permalink", "limit": 100,
                                                         "access_token": token}
    for _ in range(5):  # hasta 500 publicaciones
        r = requests.get(url, params=params, timeout=60).json()
        for x in r.get("data", []):
            if f"/{codigo}/" in (x.get("permalink") or "") + "/":
                return str(x["id"])
        url, params = (r.get("paging") or {}).get("next"), None
        if not url:
            break
    print(f"[error] No encontré en Instagram la publicación {codigo}.")
    return None


def borrar_instagram(media_id: str) -> bool:
    _, token = _credenciales()
    media_id = _id_instagram(media_id, token)
    if not media_id:
        return False
    info = requests.get(f"{BASE}/{media_id}", params={"fields": "permalink,caption,timestamp",
                                                      "access_token": token}, timeout=60).json()
    print(f"[info] Se va a borrar de Instagram: {info.get('permalink')} — "
          f"{(info.get('caption') or '').splitlines()[0][:80] if info.get('caption') else ''}")
    ok, error = _borrar(media_id, token)
    if ok:
        print(f"[ok] Borrado de Instagram: {media_id}")
        return True
    print(f"[aviso] Instagram no permitió borrarlo por la API ({error}). Bórralo a mano en la app: "
          "abre la publicación → ⋯ → Eliminar.")
    return False


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("[error] Falta el id de Facebook de la publicación.")
        return 1
    try:
        # Facebook id "-" (o "0") = solo Instagram: sirve para probar el borrado en Instagram con un vídeo
        # de pocas vistas sin tocar el de Facebook
        solo_ig = sys.argv[1].strip() in ("-", "0")
        ok = True if solo_ig else borrar_facebook(sys.argv[1])
        if len(sys.argv) > 2 and sys.argv[2].strip():
            ok = borrar_instagram(sys.argv[2]) and ok
        elif solo_ig:
            print("[error] Con '-' en Facebook hay que poner el id de Instagram.")
            return 1
    except FacebookError as exc:
        print(f"[error] {exc}")
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
