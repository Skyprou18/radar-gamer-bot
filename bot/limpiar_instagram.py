"""Limpieza del perfil de Instagram (botón "Limpiar Instagram" de GitHub Actions).

Modos:
- listar          → lista TODAS las publicaciones (tipo, fecha, vistas, me gusta, comentarios). No borra nada.
- borrar_no_reels → borra todo lo que NO es un Reel (fotos y carruseles del feed).
- borrar_ids      → borra solo los ids que se le pasen (separados por comas).
El borrado en Instagram es DEFINITIVO (la API no archiva). Todo queda en data/ultima_limpieza_ig.txt.
"""
from __future__ import annotations

import os
import sys

import requests

from .facebook import BASE, FacebookError, _credenciales
from . import instagram, pagina


def _todas(token: str) -> list[dict]:
    url = f"{BASE}/{instagram.cuenta()}/media"
    params = {"fields": "id,media_type,media_product_type,timestamp,permalink,caption,like_count,comments_count",
              "limit": 100, "access_token": token}
    res = []
    for _ in range(20):  # hasta 2000 publicaciones
        r = requests.get(url, params=params, timeout=60).json()
        if "error" in r:
            raise FacebookError(r["error"].get("message", str(r["error"])))
        res += r.get("data", [])
        url, params = (r.get("paging") or {}).get("next"), None
        if not url:
            break
    return res


def _vistas(media_id: str, token: str) -> int | None:
    for metrica in ("views", "plays", "reach"):
        r = requests.get(f"{BASE}/{media_id}/insights", params={"metric": metrica, "access_token": token},
                         timeout=30).json()
        datos = r.get("data") or []
        if datos:
            valores = datos[0].get("values") or [{}]
            v = datos[0].get("total_value", {}).get("value", valores[0].get("value"))
            if isinstance(v, (int, float)):
                return int(v)
    return None


def main() -> int:
    modo = (sys.argv[1] if len(sys.argv) > 1 else "listar").strip().lower()
    ids = [x.strip() for x in (sys.argv[2] if len(sys.argv) > 2 else "").split(",") if x.strip()]
    try:
        _, token = _credenciales()
        todas = _todas(token)
    except FacebookError as exc:
        print(f"[error] {exc}")
        return 1
    lineas = [f"Instagram: {len(todas)} publicaciones (modo {modo})", ""]
    reels = [m for m in todas if m.get("media_product_type") == "REELS"]
    otras = [m for m in todas if m.get("media_product_type") != "REELS"]
    carr = sum(1 for m in otras if m.get("media_type") == "CAROUSEL_ALBUM")
    lineas.append(f"Reels: {len(reels)} · Carruseles: {carr} · Fotos sueltas: {len(otras) - carr}")
    lineas.append("")
    for m in todas:
        es_reel = m.get("media_product_type") == "REELS"
        vistas = _vistas(m["id"], token) if (modo == "listar" and es_reel) else None
        m["_vistas"] = vistas
        texto = (m.get("caption") or "").splitlines()[0][:70] if m.get("caption") else ""
        tipo = "REEL " if es_reel else ("CARR " if m.get("media_type") == "CAROUSEL_ALBUM" else "FOTO ")
        lineas.append(f"{tipo} {m['timestamp'][:16]}  id={m['id']}  "
                      f"vistas={vistas if vistas is not None else '-'}  ♥{m.get('like_count', 0)}  "
                      f"💬{m.get('comments_count', 0)}  {m.get('permalink', '')}  {texto}")

    a_borrar = []
    if modo == "borrar_no_reels":
        a_borrar = otras
    elif modo == "borrar_imagenes":  # consejo 06/12: perfil limpio de imágenes sueltas; reels y carruseles se quedan
        a_borrar = [m for m in otras if m.get("media_type") == "IMAGE"]
    elif modo == "borrar_ids":
        a_borrar = [m for m in todas if m["id"] in ids]
    borrados = 0
    if a_borrar:
        lineas += ["", f"BORRANDO {len(a_borrar)}:"]
    import time
    for m in a_borrar:
        r = requests.delete(f"{BASE}/{m['id']}", params={"access_token": token}, timeout=60)
        datos = r.json() if r.content else {}
        ok = r.ok and "error" not in datos
        if not ok and "too many actions" in str(datos).lower():
            lineas.append("  [aviso] Instagram frenó el borrado por exceso de acciones: se para aquí. "
                          "Vuelve a pulsar el botón en 24 h para seguir. Mensaje de Instagram: "
                          + str((datos.get("error") or {}).get("message", datos))[:200])
            break
        time.sleep(4)  # sin prisa: muchas acciones seguidas hacen que Instagram bloquee un rato
        borrados += ok
        lineas.append(f"  {'[ok] borrado' if ok else '[aviso] NO borrado'} {m['id']} {m.get('permalink', '')}"
                      + ("" if ok else f" — {(datos.get('error') or {}).get('message', r.text[:120])}"))
    if a_borrar:
        lineas.append(f"\nBorrados: {borrados} de {len(a_borrar)}.")
    salida = "\n".join(lineas)
    print(salida)
    try:
        (pagina.datos_dir() / "ultima_limpieza_ig.txt").write_text(salida + "\n", encoding="utf-8")
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
