"""Volcado de métricas para análisis (solo lectura, sin IA). Lo lanza metricas.yml a mano.
Deja metricas_detalle.json (artefacto de la ejecución, nunca se commitea):
  - facebook.dias / instagram.dias: métricas de página día a día (hora UTC de Meta);
  - facebook.reels: cada Reel con vistas, alcance, segundos medios, compartidos, comentarios, reacciones;
  - facebook.posts: cada post (no reel) con alcance, compartidos, comentarios, reacciones;
  - instagram.publicaciones: cada publicación con vistas, alcance, compartidos, guardados.
Uso: python -m bot.metricas_detalle [días=14]
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import facebook
from .informe_semanal import _fallos, _get, _metrica


def _todo(ruta: str, **params) -> list[dict]:
    """Recorre todas las páginas de resultados de la Graph API."""
    datos, d = [], _get(ruta, **params)
    while True:
        datos += d.get("data", [])
        sig = (d.get("paging") or {}).get("cursors", {}).get("after")
        if not sig or not (d.get("paging") or {}).get("next") or len(datos) > 600:
            return datos
        d = _get(ruta, after=sig, **params)


def _dias(ruta: str, metricas: list[str], desde: int, hasta: int, **extra) -> dict:
    """{métrica: {fecha: valor}} con period=day."""
    out = {}
    for m in metricas:
        try:
            d = _get(ruta, metric=m, period="day", since=desde, until=hasta, **extra)
        except Exception as exc:
            _fallos.add(f"{m} ({exc})")
            continue
        serie = {}
        for s in d.get("data", []):
            for v in s.get("values", []):
                val = v.get("value")
                if isinstance(val, dict):
                    val = sum(x for x in val.values() if isinstance(x, (int, float)))
                serie[v.get("end_time", "")[:10]] = val
        out[m] = serie
    return out


def _ts(t: str) -> int:
    return int(time.mktime(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S")))


def facebook_(desde: int, hasta: int) -> dict:
    page_id, _ = facebook._credenciales()
    res = {"dias": _dias(f"{page_id}/insights", ["page_impressions_unique", "page_media_view", "page_post_engagements",
                                                  "page_video_views", "page_daily_follows_unique", "page_follows"],
                         desde, hasta)}
    reels = [r for r in _todo(f"{page_id}/video_reels", fields="id,post_id,description,created_time,length",
                              limit=100) if _ts(r["created_time"]) >= desde]

    def interacciones(obj: str) -> dict:
        try:
            s = _get(obj, fields="shares,comments.summary(true).limit(0),reactions.summary(true).limit(0)")
        except Exception:
            return {}
        return {"compartidos": (s.get("shares") or {}).get("count", 0),
                "comentarios": s.get("comments", {}).get("summary", {}).get("total_count", 0),
                "reacciones": s.get("reactions", {}).get("summary", {}).get("total_count", 0)}

    def medir_reel(r):
        vid = r["id"]
        seg = _metrica(f"{vid}/video_insights", ["post_video_avg_time_watched"], period="lifetime")
        post = str(r.get("post_id") or "")
        m = {"id": vid, "post_id": post, "creado": r["created_time"], "duracion": r.get("length"),
             "titulo": (r.get("description") or "").split("\n")[0][:90],
             "vistas": _metrica(f"{vid}/video_insights", ["blue_reels_play_count", "fb_reels_total_plays",
                                                           "post_video_views"], period="lifetime"),
             "alcance": _metrica(f"{vid}/video_insights", ["post_impressions_unique"], period="lifetime"),
             "segundos_medios": round(seg / 1000, 1) if seg else seg}
        if post:
            m.update(interacciones(post if "_" in post else f"{page_id}_{post}"))
        return m

    posts = [p for p in _todo(f"{page_id}/posts", fields="id,created_time,message,attachments{media_type,type}",
                              limit=100) if _ts(p["created_time"]) >= desde]
    ids_reel = {str(r.get("post_id") or "").split("_")[-1] for r in reels}

    def medir_post(p):
        pid = p["id"]
        tipo = ((p.get("attachments") or {}).get("data") or [{}])[0].get("type", "")
        m = {"id": pid, "creado": p["created_time"], "tipo": tipo,
             "titulo": (p.get("message") or "").split("\n")[0][:90],
             "alcance": _metrica(pid + "/insights", ["post_impressions_unique"], period="lifetime")}
        m.update(interacciones(pid))
        return m

    with ThreadPoolExecutor(max_workers=6) as pool:
        res["reels"] = list(pool.map(medir_reel, reels))
        res["posts"] = list(pool.map(medir_post, [p for p in posts if p["id"].split("_")[-1] not in ids_reel]))
    return res


def instagram_(desde: int, hasta: int) -> dict:
    page_id, _ = facebook._credenciales()
    try:
        ig = (_get(page_id, fields="instagram_business_account").get("instagram_business_account") or {}).get("id")
    except Exception:
        ig = None
    if not ig:
        return {}
    res = {"dias": _dias(f"{ig}/insights", ["reach"], desde, hasta)}
    media = [m for m in _todo(f"{ig}/media", fields="id,caption,media_product_type,timestamp,like_count,comments_count",
                              limit=100) if _ts(m["timestamp"]) >= desde]

    def medir(m):
        mid = m["id"]
        return {"id": mid, "creado": m["timestamp"], "tipo": m.get("media_product_type"),
                "titulo": (m.get("caption") or "").split("\n")[0][:90],
                "vistas": _metrica(f"{mid}/insights", ["views", "plays"]),
                "alcance": _metrica(f"{mid}/insights", ["reach"]),
                "compartidos": _metrica(f"{mid}/insights", ["shares"]),
                "guardados": _metrica(f"{mid}/insights", ["saved"]),
                "tiempo_medio_ms": _metrica(f"{mid}/insights", ["ig_reels_avg_watch_time"]),
                "reacciones": m.get("like_count", 0), "comentarios": m.get("comments_count", 0)}

    with ThreadPoolExecutor(max_workers=6) as pool:
        res["publicaciones"] = list(pool.map(medir, media))
    return res


def main() -> int:
    dias = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    hasta = int(time.time())
    desde = hasta - dias * 86400
    salida = {"generado": hasta, "desde": desde, "facebook": facebook_(desde, hasta),
              "instagram": instagram_(desde, hasta), "fallos": sorted(_fallos)[:40]}
    with open("metricas_detalle.json", "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=1)
    fb, ig = salida["facebook"], salida["instagram"]
    print(f"Reels FB: {len(fb.get('reels', []))} · posts FB: {len(fb.get('posts', []))} · "
          f"IG: {len(ig.get('publicaciones', []))} · fallos: {len(salida['fallos'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
