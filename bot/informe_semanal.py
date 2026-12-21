"""Informe semanal de la página (Facebook + Instagram): seguidores, crecimiento, vistas de Reels,
alcance y las publicaciones que mejor funcionaron. Sirve para saber si la página va camino de la
invitación de monetización de Meta y qué Reel conviene promocionar.

Se ejecuta los lunes (.github/workflows/informe.yml) o con el botón "Informe semanal".
El informe se ve en el resumen de la ejecución de GitHub y se guarda en data/informe_semanal.md.
El historial de seguidores (para calcular el crecimiento) va en data/historial.json.

Meta cambia a menudo los nombres de las métricas: cada una se pide por separado y la que no exista
se salta sin romper el informe (en el registro sale cuál falló).
"""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from . import facebook, pagina, state

DIAS = 7
_fallos: set[str] = set()


def _get(ruta: str, **params) -> dict:
    _, token = facebook._credenciales()
    r = requests.get(f"{facebook.BASE}/{ruta}", params={**params, "access_token": token}, timeout=30)
    datos = r.json() if r.content else {}
    if "error" in datos:
        raise RuntimeError(datos["error"].get("message", "error")[:120])
    return datos


def _metrica(ruta: str, nombres: list[str], **params) -> int | None:
    """Primer nombre de métrica que Meta acepte, sumando sus valores. None si ninguno funciona."""
    for nombre in nombres:
        try:
            d = _get(ruta, metric=nombre, **params)
        except Exception as exc:
            _fallos.add(f"{ruta.split('/')[-1]}:{nombre} ({exc})")
            continue
        total = 0
        for serie in d.get("data", []):
            if "total_value" in serie:
                total += int(serie["total_value"].get("value") or 0)
            for v in serie.get("values", []):
                val = v.get("value")
                if isinstance(val, (int, float)):
                    total += int(val)
                elif isinstance(val, dict):
                    total += int(sum(x for x in val.values() if isinstance(x, (int, float))))
        if d.get("data"):
            return total
    return None


# ---------------------------------------------------------------- Facebook
def _facebook(desde: int, hasta: int, titulares: dict) -> dict:
    page_id, _ = facebook._credenciales()
    res = {"reels": []}
    try:
        p = _get(page_id, fields="followers_count,fan_count,name")
        res["seguidores"] = p.get("followers_count") or p.get("fan_count")
    except Exception as exc:
        print(f"[aviso] No se pudieron leer los seguidores de Facebook: {exc}")
    rango = {"period": "day", "since": desde, "until": hasta}
    res["alcance"] = _metrica(f"{page_id}/insights", ["page_impressions_unique", "page_total_media_view_unique"], **rango)
    res["vistas"] = _metrica(f"{page_id}/insights", ["page_media_view", "page_impressions"], **rango)
    res["vistas_video"] = _metrica(f"{page_id}/insights", ["page_video_views"], **rango)
    res["interacciones"] = _metrica(f"{page_id}/insights", ["page_post_engagements"], **rango)
    res["nuevos_seguidores"] = _metrica(f"{page_id}/insights", ["page_daily_follows_unique", "page_follows"], **rango)

    try:
        reels = _get(f"{page_id}/video_reels", fields="id,post_id,description,created_time,permalink_url",
                     limit=100).get("data", [])
    except Exception as exc:
        print(f"[aviso] No se pudo leer la lista de Reels: {exc}")
        reels = []
    recientes = [r for r in reels
                 if time.mktime(time.strptime(r["created_time"][:19], "%Y-%m-%dT%H:%M:%S")) >= desde]

    def medir(r):
        vid = r["id"]
        m = {"vistas": _metrica(f"{vid}/video_insights", ["blue_reels_play_count", "fb_reels_total_plays",
                                                             "post_video_views"], period="lifetime"),
             "alcance": _metrica(f"{vid}/video_insights", ["post_impressions_unique"], period="lifetime"),
             "segundos_medios": _metrica(f"{vid}/video_insights", ["post_video_avg_time_watched"],
                                         period="lifetime")}
        post = str(r.get("post_id") or "")
        for obj in ([post if "_" in post else f"{page_id}_{post}"] if post else []) + [vid]:
            try:
                s = _get(obj, fields="shares,comments.summary(true).limit(0),reactions.summary(true).limit(0)")
            except Exception:
                try:  # el vídeo no tiene "shares" ni "reactions"
                    s = _get(obj, fields="comments.summary(true).limit(0),likes.summary(true).limit(0)")
                    s["reactions"] = s.get("likes", {})
                except Exception as exc:
                    _fallos.add(f"interacciones de {obj} ({exc})")
                    continue
            m["compartidos"] = (s.get("shares") or {}).get("count", 0)
            m["comentarios"] = s.get("comments", {}).get("summary", {}).get("total_count", 0)
            m["reacciones"] = s.get("reactions", {}).get("summary", {}).get("total_count", 0)
            break
        if m["segundos_medios"]:
            m["segundos_medios"] = round(m["segundos_medios"] / 1000, 1)  # Meta lo da en milisegundos
        clave = str(r.get("post_id") or "").split("_")[-1]
        titulo = titulares.get(clave) or titulares.get(vid) or (r.get("description") or "").split("\n")[0]
        url = r.get("permalink_url", "")
        if url.startswith("/"):
            url = "https://www.facebook.com" + url
        return {"titulo": titulo[:80], "url": url, "clave": clave, "vid": vid, **m}

    with ThreadPoolExecutor(max_workers=6) as pool:
        res["reels"] = list(pool.map(medir, recientes))
    return res


# ---------------------------------------------------------------- Instagram
def _instagram(desde: int, hasta: int) -> dict:
    page_id, _ = facebook._credenciales()
    try:
        ig = (_get(page_id, fields="instagram_business_account").get("instagram_business_account") or {}).get("id")
    except Exception:
        ig = None
    if not ig:
        return {}
    res = {"publicaciones": []}
    try:
        d = _get(ig, fields="username,followers_count,media_count")
        res.update(usuario=d.get("username"), seguidores=d.get("followers_count"), total_posts=d.get("media_count"))
    except Exception as exc:
        print(f"[aviso] No se pudo leer la cuenta de Instagram: {exc}")
    rango = {"period": "day", "since": desde, "until": hasta, "metric_type": "total_value"}
    res["alcance"] = _metrica(f"{ig}/insights", ["reach"], **rango)
    res["vistas"] = _metrica(f"{ig}/insights", ["views"], **rango)
    res["visitas_perfil"] = _metrica(f"{ig}/insights", ["profile_views"], **rango)
    res["interacciones"] = _metrica(f"{ig}/insights", ["total_interactions"], **rango)
    try:
        media = _get(f"{ig}/media", fields="id,caption,media_product_type,timestamp,permalink,like_count,"
                                           "comments_count", limit=60).get("data", [])
    except Exception as exc:
        print(f"[aviso] No se pudieron leer las publicaciones de Instagram: {exc}")
        media = []
    recientes = [m for m in media
                 if time.mktime(time.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) >= desde]

    def medir(m):
        mid = m["id"]
        return {"titulo": (m.get("caption") or "").split("\n")[0][:80], "url": m.get("permalink", ""),
                "tipo": "reel" if m.get("media_product_type") == "REELS" else "post",
                "vistas": _metrica(f"{mid}/insights", ["views", "plays"]),
                "alcance": _metrica(f"{mid}/insights", ["reach"]),
                "compartidos": _metrica(f"{mid}/insights", ["shares"]),
                "guardados": _metrica(f"{mid}/insights", ["saved"]),
                "segundos_medios": (_metrica(f"{mid}/insights", ["ig_reels_avg_watch_time"])
                                    if m.get("media_product_type") == "REELS" else None),
                "reacciones": m.get("like_count", 0), "comentarios": m.get("comments_count", 0)}

    with ThreadPoolExecutor(max_workers=6) as pool:
        res["publicaciones"] = list(pool.map(medir, recientes))
    for m in res["publicaciones"]:
        if m.get("segundos_medios"):
            m["segundos_medios"] = round(m["segundos_medios"] / 1000, 1)  # Meta lo da en milisegundos
    return res


# ---------------------------------------------------------------- informe
def _n(x) -> str:
    return "—" if x is None else f"{x:,}".replace(",", ".")


def _cambio(ahora, antes) -> str:
    if ahora is None or antes is None:
        return ""
    dif = ahora - antes
    pct = f" ({dif / antes * 100:+.1f} %)" if antes else ""
    return f" · {'+' if dif >= 0 else ''}{_n(dif)} en la semana{pct}"


def _resumen_red(seguidores, alcance, vistas, reels: list[dict]) -> dict:
    """Cifras de una red para la tabla Facebook vs Instagram (y para comparar con la semana anterior)."""
    segs = [r["segundos_medios"] for r in reels if r.get("segundos_medios")]
    vistas_reels = sum(r.get("vistas") or 0 for r in reels)
    return {"seguidores": seguidores, "alcance": alcance, "vistas": vistas, "reels": len(reels),
            "vistas_por_reel": vistas_reels // len(reels) if reels else None,
            "segundos": round(sum(segs) / len(segs), 1) if segs else None,
            "reacciones": sum(r.get("reacciones") or 0 for r in reels) if reels else None,
            "comentarios": sum(r.get("comentarios") or 0 for r in reels) if reels else None,
            "compartidos": sum(r.get("compartidos") or 0 for r in reels) if reels else None}


_FILAS_RED = [("Seguidores", "seguidores"), ("Personas alcanzadas", "alcance"), ("Visualizaciones", "vistas"),
              ("Reels publicados", "reels"), ("Vistas por Reel", "vistas_por_reel"),
              ("Segundos vistos por Reel", "segundos"), ("Reacciones en Reels", "reacciones"),
              ("Comentarios en Reels", "comentarios"), ("Compartidos de Reels", "compartidos")]


def _celda(ahora, antes) -> str:
    if ahora is None:
        return "—"
    txt = f"{ahora:.1f} s".replace(".", ",") if isinstance(ahora, float) else _n(ahora)
    if antes is None:
        return txt
    if ahora > antes:
        return f"{txt} ⬆️"
    return f"{txt} ⬇️" if ahora < antes else f"{txt} ="


def _tabla_redes(res: dict, previo: dict) -> list[str]:
    """Decisión del usuario (21/12/2026): Facebook e Instagram siempre por separado, con la semana anterior."""
    fb, ig = res.get("facebook") or {}, res.get("instagram") or {}
    pfb, pig = (previo or {}).get("facebook") or {}, (previo or {}).get("instagram") or {}
    L = ["## ⚖️ Facebook e Instagram por separado (esta semana · semana anterior)", "",
         "| | Facebook | FB sem. anterior | Instagram | IG sem. anterior |", "|---|---:|---:|---:|---:|"]
    for nombre, k in _FILAS_RED:
        def ant(d):
            v = d.get(k)
            return "—" if v is None else (f"{v:.1f} s".replace(".", ",") if isinstance(v, float) else _n(v))
        L.append(f"| {nombre} | {_celda(fb.get(k), pfb.get(k))} | {ant(pfb)} | "
                 f"{_celda(ig.get(k), pig.get(k))} | {ant(pig)} |")
    L += ["", "⬆️ sube · ⬇️ baja · = igual, contra la semana anterior. Las cifras de cada Reel suman todo lo que "
          "lleva desde que salió.", ""]
    return L


def _historial(ruta: Path) -> list[dict]:
    try:
        return json.loads(ruta.read_text(encoding="utf-8-sig"))
    except Exception:
        return []


def _conversacion_vs_noticias(estado: dict, desde: int) -> list[str]:
    """Media por post de comentarios, compartidos y reacciones: cada formato de conversación frente a las
    noticias con imagen (los reels se miden aparte). Medida del consejo del 07/12/2026: objetivo ≥ 2x."""
    page_id, _ = facebook._credenciales()
    posts = [p for p in estado.get("publicadas", []) if (p.get("ts") or 0) >= desde and p.get("facebook_id")
             and not str(p["facebook_id"]).startswith("historia:") and "reel" not in str(p.get("formato") or "").lower()]
    if not any(str(p.get("formato") or "").startswith("conversacion") for p in posts):
        return []

    def medir(p):
        fid = str(p["facebook_id"])
        try:
            s = _get(fid if "_" in fid else f"{page_id}_{fid}",
                     fields="shares,comments.summary(true).limit(0),reactions.summary(true).limit(0)")
        except Exception:
            return None
        f = str(p.get("formato") or "")
        grupo = f.split(":", 1)[1] if f.startswith("conversacion:") else "noticia"
        return grupo, ((s.get("comments") or {}).get("summary", {}).get("total_count", 0),
                       (s.get("shares") or {}).get("count", 0),
                       (s.get("reactions") or {}).get("summary", {}).get("total_count", 0))

    with ThreadPoolExecutor(max_workers=6) as pool:
        datos = [x for x in pool.map(medir, posts[-60:]) if x]
    grupos: dict[str, list] = {}
    for g, m in datos:
        grupos.setdefault(g, []).append(m)
    L = ["## 🗣️ Conversación vs noticias (media por post)", "",
         "| Formato | Posts | 💬 Comentarios | 🔁 Compartidos | ❤️ Reacciones |", "|---|---:|---:|---:|---:|"]
    for g in ["noticia"] + sorted(k for k in grupos if k != "noticia"):
        ms = grupos.get(g)
        if ms:
            n = len(ms)
            L.append(f"| {g} | {n} | {sum(m[0] for m in ms) / n:.1f} | {sum(m[1] for m in ms) / n:.1f} | "
                     f"{sum(m[2] for m in ms) / n:.1f} |")
    L += ["", "Objetivo del consejo: que cada formato de conversación saque **el doble** de comentarios + "
          "compartidos por post que una noticia. El que no llegue en 2 semanas, se cambia.", ""]
    return L


def generar() -> str:
    hasta = int(time.time())
    desde = hasta - DIAS * 86400
    estado = state.cargar()
    titulares, ganchos = {}, {}
    for p in estado.get("publicadas", []):
        fid = str(p.get("facebook_id") or "")
        if fid and not fid.startswith("historia:"):
            titulares[fid.split("_")[-1]] = p.get("titular", "")
            if p.get("gancho_tipo"):
                ganchos[fid.split("_")[-1]] = p["gancho_tipo"]

    fb = _facebook(desde, hasta, titulares)
    ig = _instagram(desde, hasta)

    ruta_hist = pagina.datos_dir() / "historial.json"
    hist = _historial(ruta_hist)
    anterior = next((h for h in reversed(hist) if h["ts"] <= hasta - 6 * 86400), hist[0] if hist else {})
    ig_reels = [m for m in ig.get("publicaciones", []) if m.get("tipo") == "reel"]
    redes = {"facebook": _resumen_red(fb.get("seguidores"), fb.get("alcance"), fb.get("vistas"), fb["reels"]),
             "instagram": _resumen_red(ig.get("seguidores"), ig.get("alcance"), ig.get("vistas"), ig_reels)}
    hist.append({"ts": hasta, "fecha": time.strftime("%Y-%m-%d", time.gmtime(hasta)),
                 "facebook": fb.get("seguidores"), "instagram": ig.get("seguidores"), "redes": redes})
    ruta_hist.write_text(json.dumps(hist[-104:], ensure_ascii=False, indent=1), encoding="utf-8")

    reels = fb["reels"]
    vistas_reels = sum(r["vistas"] or 0 for r in reels)
    compartidos = sum(r.get("compartidos") or 0 for r in reels)
    L = [f"# 📈 Informe semanal — {time.strftime('%d/%m/%Y', time.gmtime(hasta))}",
         f"Últimos {DIAS} días ({time.strftime('%d/%m', time.gmtime(desde))} → "
         f"{time.strftime('%d/%m', time.gmtime(hasta))}).", "",
         "## 👥 Seguidores",
         f"- **Facebook:** {_n(fb.get('seguidores'))}{_cambio(fb.get('seguidores'), anterior.get('facebook'))}",
         f"- **Instagram{' @' + ig['usuario'] if ig.get('usuario') else ''}:** "
         f"{_n(ig.get('seguidores'))}{_cambio(ig.get('seguidores'), anterior.get('instagram'))}", ""]
    L += _tabla_redes(redes, anterior.get("redes") or {})
    L += ["## 📊 Facebook esta semana",
         f"- Personas alcanzadas: **{_n(fb.get('alcance'))}**",
         f"- Visualizaciones del contenido: **{_n(fb.get('vistas'))}**",
         f"- Interacciones: **{_n(fb.get('interacciones'))}**",
         f"- Reels publicados: **{len(reels)}** · vistas de esos Reels: **{_n(vistas_reels)}**"
         f" · media por Reel: **{_n(vistas_reels // len(reels) if reels else None)}**",
         f"- Compartidos de Reels: **{_n(compartidos)}** (la señal que más valora Facebook)"]
    segs = [r["segundos_medios"] for r in reels if r.get("segundos_medios")]
    if segs:
        L.append(f"- Segundos que se ve cada Reel de media: **{sum(segs) / len(segs):.1f} s** de unos 20 s "
                 "(retención: cuanto más cerca del final, más lo reparte Facebook)")
    L.append("")
    # Las dos cifras con las que Meta compara la página (Panel → Monetización → lista de espera, dic. 2026):
    # creadores parecidos que ya monetizan = 15,2 s de reproducción media y 2.900 visualizaciones en 28 días
    media_seg = sum(segs) / len(segs) if segs else None
    vistas_sem = fb.get("vistas") or vistas_reels
    L += ["## 🎯 Metas de Meta para monetizar (creadores parecidos que ya cobran)",
          f"- Reproducción media de los reels: **{media_seg:.1f} s** de **15,2 s** "
          f"{'✅' if media_seg >= 15.2 else '⏳'}" if media_seg is not None else
          "- Reproducción media de los reels: sin datos esta semana (meta: **15,2 s**)",
          f"- Visualizaciones: **{_n(vistas_sem)}** esta semana → unas **{_n((vistas_sem or 0) * 4)}** al mes "
          f"de **2.900** {'✅' if (vistas_sem or 0) * 4 >= 2900 else '⏳'}", ""]
    if ig:
        L += ["## 📸 Instagram esta semana",
              f"- Cuentas alcanzadas: **{_n(ig.get('alcance'))}** · visualizaciones: **{_n(ig.get('vistas'))}**",
              f"- Visitas al perfil: **{_n(ig.get('visitas_perfil'))}** · interacciones: **{_n(ig.get('interacciones'))}**",
              f"- Publicaciones de la semana: **{len(ig.get('publicaciones', []))}**"]
        if ig.get("alcance") is None and ig.get("vistas") is None:
            L.append("- ⚠️ Las estadísticas de Instagram necesitan el permiso **instagram_manage_insights** en el "
                     "token de la página (FB_PAGE_TOKEN). Sin él solo se ven seguidores y publicaciones.")
        L.append("")

    # Prueba de los 3 ganchos (desde el 06/12/2026): qué tipo de primera frase retiene más
    por_gancho: dict[str, list] = {}
    for r in reels:
        tipo = ganchos.get(r.get("clave")) or ganchos.get(r.get("vid"))
        if tipo:
            por_gancho.setdefault(tipo, []).append(r)
    if por_gancho:
        L += ["## 🪝 Prueba de ganchos (primeros 3 segundos)", "",
              "| Gancho | Reels | Seg. vistos (media) | Vistas (media) | 🔁 |", "|---|---:|---:|---:|---:|"]
        for tipo, rs in sorted(por_gancho.items()):
            sg = [x["segundos_medios"] for x in rs if x.get("segundos_medios")]
            vs = [x["vistas"] or 0 for x in rs]
            L.append(f"| {tipo} | {len(rs)} | {sum(sg) / len(sg):.1f} s | {_n(sum(vs) // len(vs))} | "
                     f"{_n(sum(x.get('compartidos') or 0 for x in rs))} |" if sg else
                     f"| {tipo} | {len(rs)} | — | {_n(sum(vs) // len(vs))} | {_n(sum(x.get('compartidos') or 0 for x in rs))} |")
        L += ["", "Con 5 reels o más de cada tipo ya se puede elegir el ganador (el de más segundos vistos) y usarlo siempre.", ""]

    # Formatos de conversación (consejo 07/12/2026): ¿traen más comentarios y compartidos POR POST que las noticias?
    L += _conversacion_vs_noticias(estado, desde)

    if reels:
        L += ["## 🏆 Mejores Reels de Facebook (por vistas)", "",
              "| Vistas | Seg. vistos | 🔁 | 💬 | ❤️ | Reel |", "|---:|---:|---:|---:|---:|---|"]
        for r in sorted(reels, key=lambda r: (r["vistas"] or 0, r.get("compartidos") or 0), reverse=True)[:8]:
            L.append(f"| {_n(r['vistas'])} | {r.get('segundos_medios') or '—'} | {_n(r.get('compartidos'))} | "
                     f"{_n(r.get('comentarios'))} | {_n(r.get('reacciones'))} | [{r['titulo'] or 'Reel'}]({r['url']}) |")
        L.append("")
        media = vistas_reels / len(reels)
        mejor = max(reels, key=lambda r: (r["vistas"] or 0) + 20 * (r.get("compartidos") or 0))
        if (mejor["vistas"] or 0) >= max(2 * media, 100):
            L += ["## 💡 Candidato para promocionar",
                  f"[{mejor['titulo']}]({mejor['url']}) tuvo {_n(mejor['vistas'])} vistas, más del doble de la "
                  f"media ({_n(int(media))}). Si se quiere probar publicidad, es el que ya demostró que gusta.", ""]
        else:
            L += ["## 💡 Candidato para promocionar",
                  "Ningún Reel destacó claramente sobre la media esta semana: todavía no compensa pagar publicidad.", ""]

    ig_pubs = ig.get("publicaciones", []) if ig else []
    if ig_pubs and any(m["vistas"] is not None or m["alcance"] is not None for m in ig_pubs):
        L += ["## 🏆 Mejores de Instagram", "", "| Vistas | Alcance | 🔁 | 💾 | Tipo | Publicación |",
              "|---:|---:|---:|---:|---|---|"]
        for m in sorted(ig_pubs, key=lambda m: m["vistas"] or m["alcance"] or 0, reverse=True)[:5]:
            L.append(f"| {_n(m['vistas'])} | {_n(m['alcance'])} | {_n(m['compartidos'])} | {_n(m['guardados'])} | "
                     f"{m['tipo']} | [{m['titulo'] or 'Publicación'}]({m['url']}) |")
        L.append("")

    try:
        from . import franjas
        filas = franjas.resumen(pagina.cargar_config(), estado, DIAS)
        if any(f["post"][0] or f["reel"][0] for f in filas):
            L += ["## ⏰ Programado vs publicado", "", "| Día (UTC) | Publicaciones | Reels |", "|---|---:|---:|"]
            tp = tr = pp = pr = 0
            for f in filas:
                (hp, np_), (hr, nr) = f["post"], f["reel"]
                tp, pp, tr, pr = tp + np_, pp + hp, tr + nr, pr + hr
                L.append(f"| {f['dia']} | {hp}/{np_} | {hr}/{nr} |")
            L += ["", f"Total: **{pp}/{tp} publicaciones** y **{pr}/{tr} reels**. Lo que falta son ejecuciones "
                      "que GitHub no lanzó a tiempo o franjas sin noticias con material.", ""]
    except Exception as exc:
        print(f"[aviso] No se pudo calcular el contador de franjas: {exc}")

    L += ["## 🎯 Camino a la invitación de monetización",
          "Meta no publica cifras: invita a las páginas con **crecimiento constante**, **vistas en Reels que "
          "suben semana a semana**, contenido con aporte propio y la cuenta sin avisos. Lo que hay que vigilar aquí:",
          "- que los seguidores y la media de vistas por Reel **suban cada semana**;",
          "- que haya **compartidos** (es lo que más empuja el alcance);",
          "- en la app de Facebook: Panel profesional → **Estado de la cuenta** sin avisos, y el formulario de "
          "interés de **Monetización** rellenado.", ""]
    if _fallos:
        print("[info] Métricas que Meta no dio (se omiten):\n  " + "\n  ".join(sorted(_fallos)))
    return "\n".join(L)


def main() -> int:
    texto = generar()
    (pagina.datos_dir() / "informe_semanal.md").write_text(texto, encoding="utf-8")
    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        with open(resumen, "a", encoding="utf-8") as fh:
            fh.write(texto + "\n")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
