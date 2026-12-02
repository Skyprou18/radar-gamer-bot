"""Agente REVISOR VISUAL: mira las imágenes con una IA con visión (gratis en Groq, misma GROQ_API_KEY).

1. revisar_foto(): ANTES de usar una foto, detecta marcas de agua o logos de OTRAS páginas/medios
   (ej. "TIERRA GAMER", "IGN", direcciones web) → esa foto no se usa.
2. puntuar_post(): DESPUÉS de crear el post, le pone nota del 1 al 10 (recortes, legibilidad, estética,
   coherencia con el titular) y explica el fallo principal. Si suspende, el bot prueba otra foto.

No gasta el plan de Claude. Si la IA con visión no está disponible, no bloquea nada (devuelve None).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time

import requests
from PIL import Image

URL = "https://api.groq.com/openai/v1"
# Modelos con visión de Groq, del preferido al de reserva (Groq los cambia a menudo: se elige el primero
# que exista en la cuenta; también se puede fijar uno en config.yaml → revisor.modelo)
PREFERIDOS = ("qwen3.8-27b", "qwen3.6-27b", "muse-spark", "llama-4-scout", "llama-4-maverick", "vision", "llava")
_modelo_cache: list[str | None] = []


def _clave() -> str | None:
    return os.environ.get("GROQ_API_KEY", "").strip() or None


def _modelo(config: dict) -> str | None:
    """Modelo con visión de Groq: el de config.yaml o el primero disponible de la lista de preferidos."""
    elegido = ((config or {}).get("revisor") or {}).get("modelo")
    if elegido:
        return elegido
    if _modelo_cache:
        return _modelo_cache[0]
    modelo = None
    try:
        r = requests.get(f"{URL}/models", headers={"Authorization": f"Bearer {_clave()}"}, timeout=20)
        ids = [m["id"] for m in r.json().get("data", [])]
        for p in PREFERIDOS:
            modelo = next((i for i in ids if p in i.lower()), None)
            if modelo:
                break
        if not modelo:
            print("[aviso] Revisor visual DESACTIVADO: Groq no ofrece ahora ningún modelo con visión conocido. "
                  f"Modelos disponibles: {', '.join(ids[:30])}. Pon uno con visión en config.yaml → revisor.modelo.")
    except Exception as exc:
        print(f"[aviso] Revisor: no se pudo consultar los modelos de Groq ({exc}).")
    _modelo_cache.append(modelo)
    if modelo:
        print(f"[info] Revisor visual con el modelo: {modelo}")
    return modelo


def _b64(img: Image.Image | str, ancho: int = 768) -> str:
    if isinstance(img, str):
        img = Image.open(img)
    img = img.convert("RGB")
    if img.width > ancho:
        img = img.resize((ancho, int(img.height * ancho / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


def _preguntar(config: dict, imagen, instrucciones: str) -> dict | None:
    """Pregunta a una IA gratis con visión. Si Groq está en su límite, no espera: prueba Gemini
    (si hay GEMINI_API_KEY) y otros modelos con visión de la cadena gratis (bot/ia_gratis.py)."""
    elegido = ((config or {}).get("revisor") or {}).get("modelo")
    if not elegido:
        from . import ia_gratis
        if not ia_gratis.cadena(config, vision=True):
            return None
        if not _modelo_cache:
            _modelo_cache.append(None)
            print("[info] Revisor visual con la cadena gratis de modelos con visión.")
        texto = ia_gratis.chat([{"role": "user", "content": [
            {"type": "text", "text": instrucciones},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_b64(imagen)}"}},
        ]}], config, json_mode=True, max_tokens=1200, temperature=0, vision=True, etiqueta="Revisor",
                               max_espera=45)
        m = re.search(r"\{.*\}", texto or "", re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except ValueError:
            return None
    if not _clave():
        return None
    modelo = _modelo(config)
    if not modelo:
        return None
    cuerpo = {
        "model": modelo, "temperature": 0, "max_tokens": 1200,  # margen por si el modelo "piensa" antes
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": instrucciones},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_b64(imagen)}"}},
        ]}],
    }
    try:
        for intento in range(3):
            r = requests.post(f"{URL}/chat/completions", headers={"Authorization": f"Bearer {_clave()}"},
                              json=cuerpo, timeout=60)
            if r.status_code != 429 or intento == 2:
                break
            # Límite gratis de Groq (≈3 imágenes por minuto): esperamos lo que pida y reintentamos
            m = re.search(r"try again in ([\d.]+)s", r.text)
            espera = min(40.0, float(m.group(1)) + 1) if m else 20.0
            print(f"[info] Revisor: Groq pide esperar {espera:.0f} s (límite gratis); reintentando…")
            time.sleep(espera)
        if r.status_code >= 400:
            print(f"[aviso] Revisor: Groq respondió {r.status_code}: {r.text[:200]}")
            return None
        texto = r.json()["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", texto, re.S)
        return json.loads(m.group(0)) if m else None
    except Exception as exc:
        print(f"[aviso] Revisor visual no disponible ({exc}).")
        return None


def revisar_foto(config: dict, foto: Image.Image, noticia: str | None = None) -> dict | None:
    """{'marca_agua': bool, 'relacionada': bool, 'detalle': str}: logos/marcas de agua de OTRO medio o
    página en la foto y, si se da `noticia`, si la foto corresponde a esa noticia."""
    tematica = (config.get("pagina") or {}).get("tematica", "noticias de videojuegos")
    pregunta = (
        f"Eres el revisor de imágenes de una página de {tematica}. Mira esta foto. ¿Lleva una "
        "MARCA DE AGUA o el LOGO de otra página web, medio o creador (por ejemplo 'TIERRA GAMER', 'IGN', "
        "'3DJuegos', 'Dexerto', 'Getty Images', una dirección web, un @usuario o el logo de un canal) añadido "
        "encima de la imagen? NO cuentan: los logotipos oficiales del propio protagonista (un juego, la "
        "compañía que lo hace, una marca o un evento) ni el texto que forma parte del arte oficial. ")
    if noticia:
        pregunta += ("Además, la noticia es: '" + noticia + "'. ¿La foto muestra algo de ESA noticia (su juego, "
                     "sus personajes, su producto o las personas de la historia)? Una foto de OTRO juego o tema "
                     "no está relacionada. ")
    pregunta += ('Responde SOLO con JSON: {"marca_agua": true o false, "relacionada": true o false, '
                 '"detalle": "qué marca y dónde, o qué muestra la foto si no está relacionada"}')
    res = _preguntar(config, foto, pregunta)
    if res is not None:
        res["marca_agua"] = bool(res.get("marca_agua"))
        res["relacionada"] = bool(res.get("relacionada", True))
    return res


def foto_valida(config: dict, foto: Image.Image, noticia: str | None = None) -> bool:
    """True si la foto se puede usar (o si el revisor no está disponible)."""
    res = revisar_foto(config, foto, noticia)
    if res is None:
        return True
    if res["marca_agua"]:
        print(f"[info] Revisor visual: foto descartada por marca de agua ({res.get('detalle') or 'otra página'}).")
        return False
    if noticia and not res["relacionada"]:
        print(f"[info] Revisor visual: foto descartada, no corresponde a la noticia ({res.get('detalle') or ''}).")
        return False
    return True


def puntuar_post(config: dict, archivo: str, titular: str) -> dict | None:
    """{'nota': 1-10, 'marca_agua': bool, 'recortado': bool, 'fallo': str} del post ya terminado."""
    tematica = (config.get("pagina") or {}).get("tematica", "noticias de videojuegos")
    res = _preguntar(config, archivo, (
        f"Eres el director de arte de una página de {tematica} en Facebook e Instagram. "
        "Evalúa este post terminado (formato vertical). Elementos PROPIOS de la página que están bien y "
        "no debes penalizar: el sello redondo de la página arriba a la derecha, la etiqueta entre dos líneas "
        "de color, el titular grande abajo (con alguna palabra en color) y, cuando la foto es ancha, un FONDO hecho con la "
        "misma foto ampliada, desenfocada y oscurecida detrás de la foto nítida (es intencionado: no es una "
        "repetición ni un error). El titular es: '" + titular + "'.\n"
        "Puntúa del 1 al 10 cómo de atractivo y profesional se ve para hacer parar el scroll. Penaliza "
        "fuerte: marcas de agua o logos de OTROS medios o páginas; texto o personajes de la foto cortados "
        "por los bordes; imagen borrosa o pixelada; foto que no tiene nada que ver con el titular; texto "
        "que no se lee. Responde SOLO con JSON: "
        '{"nota": número, "marca_agua": true/false, "recortado": true/false, '
        '"fallo": "el problema principal en una frase, o vacío"}'))
    if res is None:
        return None
    try:
        res["nota"] = max(1, min(10, int(float(res.get("nota", 0)))))
    except (TypeError, ValueError):
        return None
    res["marca_agua"] = bool(res.get("marca_agua"))
    res["recortado"] = bool(res.get("recortado"))
    return res


def aprobado(config: dict, res: dict | None) -> bool:
    """Sin revisión disponible = aprobado (no bloquea). Con revisión: sin marcas ajenas y nota mínima."""
    if res is None:
        return True
    minimo = int(((config or {}).get("revisor") or {}).get("nota_minima", 6))
    return not res.get("marca_agua") and res.get("nota", 10) >= minimo
