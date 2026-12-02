"""Agente de Crecimiento: detecta lo que está de moda, mide qué funciona en la página y aprende.

1. Tendencias (gratis, sin claves):
   - Google Trends de México, España, Argentina, Colombia y EE. UU.: lo que la gente busca HOY.
   - Cobertura: cuántos medios distintos cuentan la misma noticia (si muchos, está explotando).
2. Resultados propios: lee reacciones, comentarios y compartidos de cada publicación en Facebook
   (y "me gusta"/comentarios en Instagram) y los guarda en data/estado.json.
3. Aprendizaje: calcula qué temas, formatos y horas funcionan mejor y se lo da al ranking y a la IA.
4. Informe: escribe data/ultima_informe.txt (se ve en Artifacts) con seguidores y lo que funciona.
"""
from __future__ import annotations

import re
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import feedparser
import requests

from . import facebook

PAISES_TRENDS = ("MX", "ES", "AR", "CO", "US")
META_ESTRELLAS = 500          # seguidores que pide Facebook para activar Estrellas
VACIAS = set("""de la el los las un una y o en con por para del al que se su sus es lo como mas más
ya ha han the a an of to in on for with and is are at by from it its new nuevo nueva vs""".split())


def normalizar(texto: str) -> str:
    return unicodedata.normalize("NFKD", (texto or "").lower()).encode("ascii", "ignore").decode()


def _tokens(texto: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", normalizar(texto)) if len(t) > 2 and t not in VACIAS}


# ----------------------------------------------------------------- tendencias
def tendencias_google() -> list[str]:
    """Búsquedas en tendencia hoy en los países de la audiencia (normalizadas)."""
    def pais_tendencias(pais):
        try:
            r = requests.get(f"https://trends.google.com/trending/rss?geo={pais}",
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
            return [normalizar(e.title) for e in feedparser.parse(r.content).entries]
        except Exception as exc:
            print(f"[aviso] Google Trends ({pais}) no respondió: {exc}")
            return []

    terminos: list[str] = []
    with ThreadPoolExecutor(max_workers=len(PAISES_TRENDS)) as pool:  # todos los países a la vez
        for lista in pool.map(pais_tendencias, PAISES_TRENDS):
            terminos += lista
    return list(dict.fromkeys(terminos))


def en_tendencia(texto: str, tendencias: list[str]) -> str | None:
    """Devuelve la tendencia que coincide con el texto (frase completa o casi todas sus palabras)."""
    norm, toks = normalizar(texto), _tokens(texto)
    for t in tendencias:
        palabras = _tokens(t)
        if not palabras:
            continue
        frase = re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", norm) is not None
        if frase and len(palabras) == 1:
            # Una sola palabra: solo vale como nombre propio (con mayúscula), no "mundo", "juego"…
            frase = any(normalizar(w) == t and w[:1].isupper() for w in re.findall(r"\w+", texto or ""))
        if (frase and len(t) >= 5) or (len(palabras) >= 2 and len(palabras & toks) >= max(2, len(palabras) - 1)):
            return t
    return None


def cobertura(candidatas: list) -> dict[int, int]:
    """Para cada noticia, cuántas fuentes DISTINTAS publican algo del mismo tema (≥3 palabras en común)."""
    toks = [_tokens(n.titulo) for n in candidatas]
    res = {}
    for i, n in enumerate(candidatas):
        fuentes = {m.fuente for j, m in enumerate(candidatas)
                   if j != i and m.fuente != n.fuente and len(toks[i] & toks[j]) >= 3}
        res[id(n)] = len(fuentes)
    return res


# ----------------------------------------------------------------- medición
def _interacciones_facebook(post_id: str, token: str) -> dict | None:
    campos = "reactions.summary(true).limit(0),comments.summary(true).limit(0),shares"
    r = requests.get(f"{facebook.BASE}/{post_id}", params={"fields": campos, "access_token": token},
                     timeout=30).json()
    if "error" in r:
        # Los Reels se guardan con el id del vídeo: probar sus campos
        r = requests.get(f"{facebook.BASE}/{post_id}",
                         params={"fields": "likes.summary(true).limit(0),comments.summary(true).limit(0)",
                                 "access_token": token}, timeout=30).json()
        if "error" in r:
            return None
        return {"reacciones": r.get("likes", {}).get("summary", {}).get("total_count", 0),
                "comentarios": r.get("comments", {}).get("summary", {}).get("total_count", 0),
                "compartidos": 0}
    return {"reacciones": r.get("reactions", {}).get("summary", {}).get("total_count", 0),
            "comentarios": r.get("comments", {}).get("summary", {}).get("total_count", 0),
            "compartidos": (r.get("shares") or {}).get("count", 0)}


def puntuacion(m: dict) -> int:
    """Compartir vale más que comentar, y comentar más que reaccionar (así lo premia Facebook)."""
    return m.get("reacciones", 0) + 2 * m.get("comentarios", 0) + 3 * m.get("compartidos", 0)


def medir(estado: dict) -> int:
    """Actualiza las métricas de las publicaciones de los últimos 7 días. Devuelve cuántas midió."""
    try:
        _, token = facebook._credenciales()
    except Exception:
        return 0
    ahora = time.time()
    hace_7_dias = ahora - 7 * 86400
    # Cada post se vuelve a medir como mucho cada 3 h (las cifras apenas cambian antes) y todos a la vez
    pendientes = []
    for p in estado["publicadas"][-60:]:
        fb_id = str(p.get("facebook_id") or "")
        if not fb_id or fb_id.startswith("historia:") or p.get("ts", hace_7_dias + 1) < hace_7_dias:
            continue
        if ahora - p.get("medido_ts", 0) < 3 * 3600:
            continue
        pendientes.append((p, fb_id))

    def medir_uno(par):
        try:
            return _interacciones_facebook(par[1], token)
        except Exception:
            return None

    medidas = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for (p, _), m in zip(pendientes, pool.map(medir_uno, pendientes)):
            if m is not None:
                p["metricas"] = m
                p["puntos"] = puntuacion(m)
                p["medido_ts"] = int(ahora)
                medidas += 1
    return medidas


# ----------------------------------------------------------------- aprendizaje
def aprender(estado: dict) -> dict:
    """Promedio de puntos por tema, formato y hora (solo con publicaciones ya medidas)."""
    grupos = {"tema": defaultdict(list), "formato": defaultdict(list), "hora": defaultdict(list)}
    for p in estado["publicadas"]:
        if "puntos" not in p:
            continue
        if p.get("tema"):
            grupos["tema"][p["tema"]].append(p["puntos"])
        grupos["formato"][p.get("formato", "imagen")].append(p["puntos"])
        if p.get("hora_utc") is not None:
            grupos["hora"][p["hora_utc"]].append(p["puntos"])
    resumen = {}
    for clave, g in grupos.items():
        resumen[clave] = sorted(((k, sum(v) / len(v), len(v)) for k, v in g.items()),
                                key=lambda x: x[1], reverse=True)
    return resumen


def temas_ganadores(aprendido: dict, minimo: int = 2) -> list[str]:
    """Los 3 temas con mejor media (con al menos `minimo` publicaciones para no fiarse de la suerte)."""
    return [t for t, media, n in aprendido.get("tema", []) if n >= minimo and media > 0][:3]


def pista_para_ia(aprendido: dict) -> str:
    """Frase para la IA con lo que mejor funciona en la página (vacía si aún no hay datos)."""
    partes = []
    ganadores = temas_ganadores(aprendido)
    if ganadores:
        partes.append("los temas que más interacción consiguen en la página son: " + ", ".join(ganadores))
    formatos = [f for f, media, n in aprendido.get("formato", []) if n >= 2]
    if len(formatos) >= 2:
        partes.append(f"el formato que mejor funciona es: {formatos[0]}")
    return ("DATOS REALES DE LA PÁGINA: " + "; ".join(partes) +
            ". Úsalo como desempate entre noticias igual de buenas, sin descartar sorpresas virales.") if partes else ""


# ----------------------------------------------------------------- informe
def seguidores() -> dict:
    datos = {}
    try:
        page_id, token = facebook._credenciales()
        r = requests.get(f"{facebook.BASE}/{page_id}",
                         params={"fields": "followers_count,fan_count,instagram_business_account{followers_count,username}",
                                 "access_token": token}, timeout=30).json()
        datos["facebook"] = r.get("followers_count") or r.get("fan_count")
        ig = r.get("instagram_business_account") or {}
        if ig:
            datos["instagram"] = ig.get("followers_count")
            datos["instagram_usuario"] = ig.get("username")
    except Exception as exc:
        print(f"[aviso] No se pudieron leer los seguidores: {exc}")
    return datos


def informe(estado: dict, aprendido: dict, tendencias: list[str], destino, nombre: str = "Radar Gamer") -> str:
    seg = seguidores()
    lineas = [f"📈 INFORME DEL AGENTE DE CRECIMIENTO — {nombre}",
              time.strftime("Generado: %Y-%m-%d %H:%M UTC", time.gmtime()), ""]
    fb = seg.get("facebook")
    if fb is not None:
        falta = max(0, META_ESTRELLAS - fb)
        lineas.append(f"👥 Facebook: {fb} seguidores" +
                      (f" — faltan {falta} para la meta de Estrellas ({META_ESTRELLAS})" if falta else
                       " — ¡meta de Estrellas alcanzada! (deben mantenerse 30 días)"))
    if seg.get("instagram") is not None:
        lineas.append(f"📸 Instagram @{seg.get('instagram_usuario')}: {seg['instagram']} seguidores")
    lineas.append("")

    medidas = [p for p in estado["publicadas"] if "puntos" in p][-15:]
    if medidas:
        lineas.append("🏆 Mejores publicaciones recientes (reacciones + 2×comentarios + 3×compartidos):")
        for p in sorted(medidas, key=lambda x: x["puntos"], reverse=True)[:5]:
            m = p["metricas"]
            lineas.append(f"  {p['puntos']:>4} pts | ❤️ {m['reacciones']} 💬 {m['comentarios']} 🔁 {m['compartidos']}"
                          f" | {p.get('formato', 'imagen')} | {p['titular'][:70]}")
        lineas.append("")
    for titulo, clave, sufijo in (("🎮 Temas que mejor funcionan", "tema", ""),
                                  ("🎬 Formatos", "formato", ""),
                                  ("🕐 Horas (UTC) con más interacción", "hora", ":05")):
        filas = aprendido.get(clave, [])
        if filas:
            lineas.append(titulo + ":")
            for k, media, n in filas[:5]:
                lineas.append(f"  {k}{sufijo}: {media:.1f} pts de media ({n} publicaciones)")
            lineas.append("")
    if not medidas:
        lineas += ["ℹ️ Aún no hay suficientes datos: el agente aprende a medida que se publica.", ""]
    if tendencias:
        lineas += ["🔥 Tendencias de búsqueda hoy (Google Trends):", "  " + ", ".join(tendencias[:20]), ""]
    texto = "\n".join(lineas)
    try:
        from pathlib import Path
        Path(destino).write_text(texto, encoding="utf-8")
    except Exception as exc:
        print(f"[aviso] No se pudo guardar el informe: {exc}")
    return texto
