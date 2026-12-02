"""Descarga el TEXTO COMPLETO del artículo de una noticia (el RSS solo trae 2-3 líneas).

Así el redactor tiene todos los datos (cifras, fechas, multiplicadores, precios, cómo conseguir
algo…) y el post puede contar la noticia entera sin obligar a nadie a pinchar el enlace.
Sin librerías nuevas: primero el "articleBody" que muchos medios incluyen en JSON-LD; si no, los
párrafos <p> del cuerpo del artículo.
"""
from __future__ import annotations

import html
import json
import re

import requests

from .sources import USER_AGENT

_NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")
_SCRIPT_LD =re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_BASURA = re.compile(r"<(script|style|noscript|svg|nav|footer|header|aside|form|figure)\b.*?</\1>", re.S | re.I)
_ARTICLE = re.compile(r"<article\b.*?</article>", re.S | re.I)
_PARRAFO = re.compile(r"<(p|li|h2|h3)\b[^>]*>(.*?)</\1>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
# Frases de menú, suscripción, cookies… que no son parte de la noticia
_RUIDO = re.compile(r"(cookie|newsletter|subscribe|suscr[ií]bete|sign up|log in|iniciar sesi[oó]n|"
                    r"all rights reserved|todos los derechos|follow us|s[ií]guenos|advertisement|"
                    r"publicidad|read more|leer m[aá]s|related:|relacionad|click here|affiliate|"
                    r"commission|comisi[oó]n)", re.I)


def _limpiar(texto: str) -> str:
    return _WS.sub(" ", html.unescape(_TAG.sub(" ", texto or ""))).strip()


def _article_body(pagina: str) -> str:
    for bloque in _SCRIPT_LD.findall(pagina):
        try:
            datos = json.loads(bloque.strip())
        except ValueError:
            continue
        pila = [datos]
        while pila:
            d = pila.pop()
            if isinstance(d, list):
                pila.extend(d)
            elif isinstance(d, dict):
                cuerpo = d.get("articleBody")
                if isinstance(cuerpo, str) and len(cuerpo) > 300:
                    return _limpiar(cuerpo)
                pila.extend(v for v in d.values() if isinstance(v, (dict, list)))
    return ""


def _parrafos(pagina: str) -> str:
    pagina = _BASURA.sub(" ", pagina)
    zonas = _ARTICLE.findall(pagina) or [pagina]
    zona = max(zonas, key=len)
    vistos, partes = set(), []
    for _, contenido in _PARRAFO.findall(zona):
        t = _limpiar(contenido)
        if len(t) < 40 or _RUIDO.search(t) or t in vistos:
            continue
        vistos.add(t)
        partes.append(t)
    return "\n".join(partes)


def texto_completo(url: str, max_len: int = 6000) -> str:
    """Texto del artículo (máx. max_len caracteres) o "" si no se pudo leer."""
    pagina = ""
    for ua in (USER_AGENT, _NAVEGADOR):  # algunos medios rechazan (403) a los bots que se identifican
        try:
            r = requests.get(url, headers={"User-Agent": ua, "Accept-Language": "es,en;q=0.8"}, timeout=20)
            r.raise_for_status()
            pagina = r.text
            break
        except Exception as exc:
            error = exc
    if not pagina:
        print(f"[aviso] No se pudo leer el artículo completo ({error}); se redacta con el resumen.")
        return ""
    texto = _article_body(pagina)
    parrafos = _parrafos(pagina)
    if len(parrafos) > len(texto) * 1.3:  # el JSON-LD a veces trae solo la entradilla
        texto = parrafos
    return texto[:max_len]
