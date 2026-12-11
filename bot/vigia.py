"""Vigía de tráilers (consejo 08/12/2026, data/research/consejo_2026-12-08_llegar-primero.md). SIN IA.

Cada 10 min (cron-job.org → .github/workflows/vigia.yml) lee el RSS público de los canales oficiales de YouTube
(config: canales_youtube + vigia.canales). Si hay un vídeo de hace menos de vigia.ventana_min cuyo título es un
tráiler (vigia.palabras) de una franquicia GORDA (vigia.franquicias):
  1. lanza publicar.yml con tema "yt:<vídeo>:<canal>" → post ÚLTIMA HORA (+ historia) al momento;
  2. abre el aviso "🚨 Tráiler nuevo" (correo/móvil). El PC (herramientas/vigia_pc.py) lo lee, baja el tráiler
     a Drive y lanza el reel.
La memoria son esos avisos (no toca estado.json, así no choca con las publicaciones).
Probar sin publicar: python -m bot.vigia --prueba
"""
from __future__ import annotations

import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import calendar
import feedparser
import requests

from . import pagina, state
from .vigilar_token import _github

PREFIJO = "🚨 Tráiler nuevo"
_MEDIOS = {"ign", "gamespot"}   # suben tráileres oficiales, pero el canal oficial va primero
_FUERA = re.compile(r"reaction|reacci[oó]n|reacts|#shorts|\blive\b|en vivo|breakdown|recap|review|análisis|"
                    r"analisis|explained|explicado|parody|fan made|fanmade", re.I)


def evento(config: dict, ahora: float | None = None) -> dict | None:
    """Modo evento (Game Awards 10/12/2026, pedido del usuario: "publicar todas y cada una"): dentro de
    vigia.evento.desde/hasta (UTC) vale cualquier tráiler de los canales oficiales, sin tope de franquicias."""
    e = (config.get("vigia") or {}).get("evento") or {}
    if not e.get("activo"):
        return None
    ahora = ahora or time.time()
    try:
        desde = datetime.fromisoformat(str(e["desde"]).replace("Z", "+00:00")).timestamp()
        hasta = datetime.fromisoformat(str(e["hasta"]).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None
    return e if desde <= ahora <= hasta else None


_RUIDO = re.compile(r"\b(official|oficial|trailer|trailers|teaser|reveal|world|premiere|announcement|announce|"
                    r"anuncio|gameplay|first|look|the|game|awards|tga|2026|2027|launch|release|date|cinematic|4k|"
                    r"story|nuevo|new)\b")


def clave_juego(titulo: str) -> str:
    """Nombre del juego sin el ruido ('X - Official Reveal Trailer | The Game Awards 2026' → 'x'): así el mismo
    anuncio subido por IGN, GameSpot y el canal oficial cuenta UNA vez."""
    base = re.split(r"\s[-–|:]\s|\s\|", titulo or "")[0]
    t = _RUIDO.sub(" ", _norm(base))
    return " ".join(t.split())[:60] or _norm(titulo).strip()[:60]


def _publicar_ocupado() -> bool:
    """Hay una ejecución de publicar esperando turno: lanzar otra la cancelaría (concurrency de GitHub)."""
    r = _github("GET", "actions/workflows/publicar.yml/runs", params={"per_page": 10})
    if r is None or not r.ok:
        return False
    return any(x.get("status") in ("queued", "pending", "waiting", "requested") for x in r.json().get("workflow_runs", []))


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return " " + re.sub(r"[^a-z0-9]+", " ", t).strip() + " "


def _leer(canal: dict) -> list[dict]:
    try:
        r = requests.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": canal["id"]},
                         timeout=20, headers={"User-Agent": "Mozilla/5.0 (compatible; RadarGamerBot/1.0)"})
        feed = feedparser.parse(r.content)
    except Exception as exc:
        print(f"[aviso] {canal['nombre']}: {exc.__class__.__name__}")
        return []
    res = []
    for e in feed.entries:
        fecha = e.get("published_parsed")
        if e.get("yt_videoid") and fecha:
            res.append({"id": e["yt_videoid"], "titulo": e.get("title", ""), "ts": calendar.timegm(fecha),
                        "canal": canal["nombre"], "canal_id": canal["id"], "cine": bool(canal.get("cine")),
                        "corto": "/shorts/" in (e.get("link") or "")})
    return res


def candidatos(config: dict, ahora: float | None = None) -> list[dict]:
    v = config.get("vigia") or {}
    ahora = ahora or time.time()
    ev = evento(config, ahora)
    canales = list(config.get("canales_youtube") or []) + list(v.get("canales") or [])
    if ev:
        canales += list(ev.get("canales") or [])
    palabras = [_norm(p) for p in list(v.get("palabras", [])) + list((ev or {}).get("palabras") or [])]
    franquicias = [(f, _norm(f)) for f in v.get("franquicias", [])]
    with ThreadPoolExecutor(8) as ex:
        videos = [x for lista in ex.map(_leer, canales) for x in lista]
    res = []
    for x in videos:
        ventana = int((ev or {}).get("ventana_min") or v.get("ventana_min", 45))
        if ahora - x["ts"] > ventana * 60 or x["corto"] or _FUERA.search(x["titulo"]):
            continue
        t = _norm(x["titulo"])
        if not any(p in t for p in palabras) or any(_norm(e) in t for e in v.get("excluir", [])):
            continue  # solo lo GORDO: nada de skins, temporadas ni actualizaciones
        franq = next((f for f, nf in sorted(franquicias, key=lambda z: -len(z[1])) if nf in t), None)
        if not franq and ev:
            franq = re.split(r"\s[-–|:]\s|\s\|", x["titulo"])[0].strip()[:60] or None
        if franq:
            res.append(dict(x, franquicia=franq))
    # Canal oficial antes que IGN/GameSpot; dentro de eso, lo más reciente
    res.sort(key=lambda x: (_norm(x["canal"]).strip() in _MEDIOS, -x["ts"]))
    if ev:  # en el evento, por orden de salida (el más antiguo primero) para no perder ninguno
        res.sort(key=lambda x: x["ts"])
    return res


def _avisos_recientes() -> list[dict]:
    desde = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = _github("GET", "issues", params={"state": "all", "since": desde, "per_page": 100})
    if r is None or not r.ok:
        return []
    return [i for i in r.json() if str(i.get("title", "")).startswith(PREFIJO)]


def main() -> int:
    prueba = "--prueba" in sys.argv
    config = pagina.cargar_config()
    v = config.get("vigia") or {}
    if not v.get("activo"):
        print("[info] Vigía apagado (config vigia.activo).")
        return 0
    mx = datetime.now(timezone.utc) - timedelta(hours=6)
    desde_h, hasta_h = (v.get("horas_mexico") or [8, 23])[:2]
    if not prueba and not evento(config) and not desde_h <= mx.hour <= hasta_h:
        print(f"[info] Fuera de horario ({mx:%H:%M} México).")
        return 0
    ev = evento(config)
    if not ev:
        _vuelta(config, v, prueba, None)
        return 0
    # MODO EVENTO: esta ejecución da vueltas cada ~45 s durante evento.bucle_min y lanza un anuncio cada vez
    # que publicar.yml queda libre (si hubiera uno esperando, GitHub cancelaría el anterior).
    fin = time.time() + int(ev.get("bucle_min", 8)) * 60
    while True:
        _vuelta(config, v, prueba, ev)
        if prueba or time.time() + 45 > fin:
            return 0
        time.sleep(45)


def _vuelta(config: dict, v: dict, prueba: bool, ev: dict | None) -> bool:
    lista = candidatos(config)
    print(f"[info] Tráileres nuevos{' (MODO EVENTO: ' + str(ev.get('nombre')) + ')' if ev else ' de franquicias top'}: {len(lista)}")
    for x in lista:
        print(f"   · {x['franquicia']} | {x['canal']} | {x['titulo']} | hace {int((time.time() - x['ts']) / 60)} min")
    if not lista or prueba:
        return False
    avisos = _avisos_recientes()
    cuerpos = " ".join(str(a.get("body") or "") for a in avisos)
    # Tope en 24 h corridas y solo avisos del vigía (antes contaba por día UTC: a las 18:00 México se
    # reiniciaba y el 08/12 salieron 6 ÚLTIMA HORA en 13 h)
    hace24 = time.time() - 86400
    hoy = [a for a in avisos if str(a.get("title", "")).startswith(PREFIJO)
           and datetime.fromisoformat(a["created_at"].replace("Z", "+00:00")).timestamp() >= hace24]
    fecha_mx = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%d")
    tope = int((v.get("max_dia_fechas") or {}).get(fecha_mx, v.get("max_dia", 3)))
    if ev:
        tope = int(ev.get("max", 80))
    if len(hoy) >= tope:
        print(f"[info] Ya van {len(hoy)} ÚLTIMA HORA hoy (máximo {tope}).")
        return False
    if ev:  # en el evento: mismo vídeo o MISMO JUEGO (IGN y el canal oficial suben el mismo tráiler)
        claves = {ln.strip() for a in avisos for ln in str(a.get("body") or "").splitlines()
                  if ln.startswith("clave: ")}
        ya = [x for x in lista if x["id"] in cuerpos or f"clave: {clave_juego(x['titulo'])}" in claves]
    else:
        hace6 = time.time() - 6 * 3600
        ya = [x for x in lista if x["id"] in cuerpos or any(
            f"franquicia: {x['franquicia']}" in str(a.get("body")) and
            datetime.fromisoformat(a["created_at"].replace("Z", "+00:00")).timestamp() >= hace6 for a in avisos)]
    nuevos = [x for x in lista if x not in ya]
    # dentro de la misma vuelta, un solo vídeo por juego
    vistos, unicos = set(), []
    for x in nuevos:
        k = clave_juego(x["titulo"])
        if k not in vistos:
            vistos.add(k)
            unicos.append(x)
    nuevos = unicos
    if not nuevos:
        print("[info] Ya avisado (mismo vídeo o mismo juego).")
        return False
    if ev:
        if _publicar_ocupado():
            print("[info] Hay una publicación esperando turno: el siguiente anuncio sale en la próxima vuelta.")
            return False
    else:
        ultimo = max((p.get("ts") or 0 for p in state.cargar().get("publicadas", [])), default=0)
        if time.time() - ultimo < int(v.get("separacion_min", 20)) * 60:
            print("[info] Hay una pieza muy reciente: se espera al siguiente aviso (el vídeo sigue en la ventana).")
            return False
    x = nuevos[0]
    que = str(ev.get("que_publicar", "Solo noticia")) if ev else "Noticia + historia"
    r = _github("POST", "actions/workflows/publicar.yml/dispatches",
                json={"ref": "main", "inputs": {"que_publicar": que, "tema": f"yt:{x['id']}:{x['canal_id']}"}})
    print(f"[ok] ÚLTIMA HORA lanzada: {x['titulo']} ({r.status_code if r is not None else 'sin token'})")
    cuerpo = (f"**{x['titulo']}** — canal oficial **{x['canal']}**\nhttps://www.youtube.com/watch?v={x['id']}\n\n"
              "Ya se está publicando el post ÚLTIMA HORA. Si tu PC está encendido, en unos minutos baja el tráiler "
              "y lanza el reel él solo; si no, al encenderlo.\n\n"
              f"<!-- vigia: {x['id']} {x['canal_id']} {'cine' if x['cine'] else 'juego'} -->\n"
              f"franquicia: {x['franquicia']}\nclave: {clave_juego(x['titulo'])}")
    _github("POST", "issues", json={"title": f"{PREFIJO}: {x['titulo'][:80]}", "body": cuerpo})
    return True

if __name__ == "__main__":
    sys.exit(main())
