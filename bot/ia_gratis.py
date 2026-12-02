"""IA GRATIS con respaldo automático (nunca usa la IA de pago de Claude).

Cuando un modelo responde 429 ("límite alcanzado"), en vez de quedarse esperando se pasa AL MOMENTO al
siguiente de la cadena. En Groq cada modelo tiene su PROPIO límite por minuto y por día, así que con la
misma GROQ_API_KEY hay varios "depósitos" de capacidad gratis. Si se acaban todos, sigue con otros
servicios gratis (sin tarjeta) si su clave está en los secretos de GitHub:

    GROQ_API_KEY        console.groq.com           (ya la tienes)
    GEMINI_API_KEY      aistudio.google.com        (recomendada: además ve imágenes para el revisor)
    CEREBRAS_API_KEY    cloud.cerebras.ai          (opcional)
    MISTRAL_API_KEY     console.mistral.ai         (opcional: plan "Experiment", gratis con teléfono)
    NVIDIA_API_KEY      build.nvidia.com           (opcional: gratis, ~40 peticiones/min)
    CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID   (opcional: Workers AI, 10.000 neuronas/día gratis)
    OPENROUTER_API_KEY  openrouter.ai              (opcional: sus modelos ":free")
    XAI_API_KEY         console.x.ai               (opcional: Grok; sus créditos exigen haber pagado 5 USD)

Los modelos agotados se recuerdan durante toda la ejecución, para no volver a gastar intentos en ellos.
"""
from __future__ import annotations

import os
import re
import time

import requests

PROVEEDORES = {
    "groq": {
        "nombre": "Groq",
        "base": "https://api.groq.com/openai/v1",
        "clave": "GROQ_API_KEY",
        "texto": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b",
                  "qwen/qwen3.8-27b", "meta-llama/llama-4-maverick-17b-128e-instruct",
                  "meta-llama/llama-4-scout-17b-16e-instruct"],
        "ultimos": ["llama-3.1-8b-instant"],          # pequeño: solo si no queda nada mejor
        "vision": ["qwen3.8-27b", "qwen3.6-27b", "llama-4-scout", "llama-4-maverick", "vision"],
        "descubrir": True,
    },
    "gemini": {
        "nombre": "Gemini",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "clave": "GEMINI_API_KEY",
        # Google cambia los nombres a menudo (dic. 2026: gemini-4-hydrogen…): se pregunta cuáles hay
        "texto": ["gemini-flash-latest", "gemini-4-hydrogen", "gemini-2.5-flash", "gemini-flash-lite-latest"],
        "ultimos": [],
        "vision": ["flash", "hydrogen", "lite"],
        "descubrir": True,
    },
    "cerebras": {
        "nombre": "Cerebras",
        "base": "https://api.cerebras.ai/v1",
        "clave": "CEREBRAS_API_KEY",
        "texto": ["gpt-oss-120b", "llama-3.3-70b", "qwen-3-235b-a22b-instruct-2507", "zai-glm-4.6"],
        "ultimos": ["llama3.1-8b"],
        "vision": [],
        "descubrir": True,
    },
    "mistral": {  # console.mistral.ai, plan gratuito "Experiment" (verificación por teléfono, sin tarjeta)
        "nombre": "Mistral",
        "base": "https://api.mistral.ai/v1",
        "clave": "MISTRAL_API_KEY",
        "texto": ["mistral-medium-latest", "mistral-small-latest", "open-mistral-nemo"],
        "ultimos": [],
        "vision": ["pixtral", "mistral-small", "mistral-medium"],
        "descubrir": True,
    },
    "nvidia": {  # build.nvidia.com: clave gratis (~40 peticiones/min), sin tarjeta
        "nombre": "NVIDIA",
        "base": "https://integrate.api.nvidia.com/v1",
        "clave": "NVIDIA_API_KEY",
        "texto": ["openai/gpt-oss-120b", "meta/llama-3.3-70b-instruct", "qwen/qwen3-235b-a22b",
                  "mistralai/mistral-medium-3-instruct"],
        "ultimos": [],
        "vision": [],
        "descubrir": False,  # su lista tiene cientos de modelos: solo los de arriba
    },
    "cloudflare": {  # Workers AI: 10.000 "neuronas" gratis al día; necesita también CLOUDFLARE_ACCOUNT_ID
        "nombre": "Cloudflare",
        "base": "https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/v1",
        "clave": "CLOUDFLARE_API_TOKEN",
        "texto": ["@cf/openai/gpt-oss-120b", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"],
        "ultimos": ["@cf/meta/llama-3.1-8b-instruct"],
        "vision": [],
        "descubrir": False,
    },
    "openrouter": {
        "nombre": "OpenRouter",
        "base": "https://openrouter.ai/api/v1",
        "clave": "OPENROUTER_API_KEY",
        "texto": [],  # se descubren sus modelos gratis (terminan en ":free")
        "ultimos": [],
        "vision": [],
        "descubrir": True,
    },
    "xai": {  # Grok: sus créditos "gratis" exigen haber gastado 5 USD antes; va al final como último respaldo
        "nombre": "Grok (xAI)",
        "base": "https://api.x.ai/v1",
        "clave": "XAI_API_KEY",
        "texto": ["grok-4-fast-non-reasoning", "grok-4-fast", "grok-3-mini"],
        "ultimos": [],
        "vision": ["grok-4", "vision"],
        "descubrir": True,
    },
}


def _base(nombre: str) -> str:
    """URL base del proveedor (Cloudflare lleva el id de la cuenta dentro)."""
    return PROVEEDORES[nombre]["base"].format(**{k: os.environ.get(k, "") for k in ("CLOUDFLARE_ACCOUNT_ID",)})

# Modelos que no sirven para escribir (voz, moderación, embeddings…)
_NO_TEXTO = re.compile(r"whisper|tts|guard|embed|orpheus|playai|compound|prompt-guard|safeguard|transcri|"
                       r"moderation|rerank|image|audio|allam|veo|imagen|live|computer-use|robotics|aqa|lyria", re.I)   # allam: contexto demasiado corto
_PREFERIDOS_OPENROUTER = ("gpt-oss-120b", "llama-3.3-70b", "deepseek", "qwen3", "gemma-3-27b", "mistral")

_agotado: dict[tuple[str, str], float] = {}   # (proveedor, modelo) -> hasta cuándo no usarlo
_descubiertos: dict[str, list[str] | None] = {}
_resumido: set[str] = set()
_caidos: set[str] = set()                      # proveedores con la clave rechazada
MAX_ESPERA_TOTAL = 150.0                       # segundos máximos de espera por llamada si TODO está agotado


def _clave(nombre: str) -> str | None:
    if nombre == "cloudflare" and not os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip():
        return None  # sin el id de la cuenta no hay dirección a la que llamar
    return os.environ.get(PROVEEDORES[nombre]["clave"], "").strip() or None


def _modelos_disponibles(nombre: str) -> list[str] | None:
    """IDs de modelos que ofrece ahora el proveedor (None si no se pudo consultar)."""
    if nombre in _descubiertos:
        return _descubiertos[nombre]
    ids = None
    try:
        r = requests.get(f"{_base(nombre)}/models",
                         headers={"Authorization": f"Bearer {_clave(nombre)}"}, timeout=20)
        if r.ok:  # Gemini devuelve "models/gemini-…": se quita el prefijo
            ids = [m.get("id", "").removeprefix("models/") for m in r.json().get("data", []) if m.get("id")]
    except Exception:
        ids = None
    _descubiertos[nombre] = ids
    return ids


def _cadena_proveedor(nombre: str, vision: bool, preferido: str | None) -> list[str]:
    p = PROVEEDORES[nombre]
    ids = _modelos_disponibles(nombre) if p["descubrir"] else None
    if vision:
        if not p["vision"]:
            return []
        if ids is None:  # sin lista: las claves de visión son trozos de nombre, no IDs completos
            return p["texto"][:2] if nombre == "gemini" else []
        vistos_v: list[str] = []
        return [i for clave in p["vision"] for i in ids if clave in i.lower() and not _NO_TEXTO.search(i)
                and "pro" not in i.lower() and not (i in vistos_v or vistos_v.append(i))][:3]
    if nombre == "openrouter":
        gratis = [i for i in (ids or []) if i.endswith(":free") and not _NO_TEXTO.search(i)]
        gratis.sort(key=lambda i: next((k for k, pref in enumerate(_PREFERIDOS_OPENROUTER) if pref in i), 99))
        return gratis[:4]
    modelos = ([preferido] if preferido else []) + p["texto"]
    if ids is not None:  # solo los que existen hoy, y después cualquier otro modelo de texto que haya
        modelos = [m for m in modelos if m in ids]
        extra = [i for i in ids if i not in modelos and i not in p["ultimos"] and not _NO_TEXTO.search(i)]
        modelos += extra[:4]
        modelos += [m for m in p["ultimos"] if m in ids]
    else:
        modelos += p["ultimos"]
    vistos: list[str] = []
    return [m for m in modelos if not (m in vistos or vistos.append(m))]


def cadena(config: dict | None = None, vision: bool = False) -> list[tuple[str, str]]:
    """Lista ordenada de (proveedor, modelo) gratis con clave, del mejor al de reserva."""
    ia = (config or {}).get("ia") or {}
    primero = ia.get("proveedor", "auto")
    orden = list(PROVEEDORES)
    if primero in orden:
        orden.remove(primero)
        orden.insert(0, primero)
    pares, pequenos = [], []
    for nombre in orden:
        if not _clave(nombre):
            continue
        preferido = ia.get(f"modelo_{nombre}") if not vision else None
        for m in _cadena_proveedor(nombre, vision, preferido):
            # Los modelos pequeños van al final de TODA la cadena (peor redacción)
            (pequenos if m in PROVEEDORES[nombre]["ultimos"] else pares).append((nombre, m))
    resultado = pares + pequenos
    clave_resumen = "vision" if vision else "texto"
    if clave_resumen not in _resumido:  # una vez por ejecución: qué IA gratis hay y con cuántos modelos
        _resumido.add(clave_resumen)
        partes = []
        for nombre in orden:
            if _clave(nombre):
                n = sum(1 for par in resultado if par[0] == nombre)
                partes.append(f"{PROVEEDORES[nombre]['nombre']} {n} modelo(s)"
                              + ("" if n or _descubiertos.get(nombre) is not None else " (¿clave mal?)"))
        if partes:
            print(f"[info] IA gratis disponible ({'visión' if vision else 'texto'}): {', '.join(partes)}.")
    return resultado


def _espera_429(r: requests.Response) -> float:
    if r.headers.get("retry-after", "").replace(".", "", 1).isdigit():
        return float(r.headers["retry-after"]) + 1
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?([\d.]+)s", r.text)   # Groq
    if m:
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + float(m.group(3)) + 1
    m = re.search(r"retry in ([\d.]+)s|\"retryDelay\":\s*\"(\d+)s\"", r.text)  # Gemini
    if m:
        return float(m.group(1) or m.group(2)) + 1
    return 30.0


def chat(mensajes: list[dict], config: dict | None = None, *, json_mode: bool = True, max_tokens: int = 2500,
         temperature: float = 0.7, vision: bool = False, etiqueta: str = "IA",
         max_espera: float = MAX_ESPERA_TOTAL) -> str | None:
    """Texto de la respuesta del primer modelo gratis que pueda responder, o None si ninguno puede."""
    pares = cadena(config, vision)
    if not pares:
        return None
    esperado = 0.0
    usados: set[tuple[str, str]] = set()
    while True:
        ahora = time.time()
        pares = [par for par in pares if par[0] not in _caidos]
        if not pares:
            return None
        libres = [par for par in pares if _agotado.get(par, 0) <= ahora]
        if not libres:
            siguiente = min(_agotado[par] for par in pares) - ahora
            if esperado + siguiente > max_espera:
                print(f"[aviso] {etiqueta}: todos los modelos gratis están en su límite ahora mismo.")
                return None
            print(f"[aviso] {etiqueta}: todos los modelos gratis en su límite; espero {siguiente:.0f} s.")
            time.sleep(max(1.0, siguiente))
            esperado += siguiente
            continue
        nombre, modelo = libres[0]
        if (nombre, modelo) not in usados:
            usados.add((nombre, modelo))
            if len(usados) > 1:
                print(f"[info] {etiqueta}: uso {PROVEEDORES[nombre]['nombre']} · {modelo} (gratis).")
        texto = _una_llamada(nombre, modelo, mensajes, json_mode, max_tokens, temperature, etiqueta)
        if texto is not None:
            return texto
        if _agotado.get((nombre, modelo), 0) <= time.time():
            # Falló por otra cosa (respuesta vacía, error 5xx…): no insistir con este modelo en esta llamada
            _agotado[(nombre, modelo)] = time.time() + 20


def _una_llamada(nombre: str, modelo: str, mensajes: list[dict], json_mode: bool, max_tokens: int,
                 temperature: float, etiqueta: str) -> str | None:
    p = PROVEEDORES[nombre]
    cuerpo = {"model": modelo, "messages": mensajes, "temperature": temperature, "max_tokens": max_tokens}
    if json_mode:
        cuerpo["response_format"] = {"type": "json_object"}
    if "gpt-oss" in modelo or nombre == "gemini":
        # Razonan antes de responder: con esfuerzo bajo no gastan todo el espacio ni tardan tanto
        cuerpo["reasoning_effort"] = "low"
        cuerpo["max_tokens"] = max(max_tokens, 6000 if nombre == "gemini" else max_tokens)
    cabeceras = {"Authorization": f"Bearer {_clave(nombre)}", "Content-Type": "application/json"}
    for _ in range(3):
        try:
            r = requests.post(f"{_base(nombre)}/chat/completions", headers=cabeceras, json=cuerpo,
                              timeout=150 if nombre == "gemini" else 90)
        except requests.RequestException as exc:
            print(f"[aviso] {etiqueta}: sin conexión con {p['nombre']} ({exc.__class__.__name__}).")
            return None
        if r.status_code == 429:
            espera = _espera_429(r)
            diario = re.search(r"per ?day|\bRPD\b|\bTPD\b|daily", r.text, re.I)
            # Límite del día: este modelo no vuelve a usarse en esta ejecución
            _agotado[(nombre, modelo)] = time.time() + (10 ** 6 if diario or espera > 600 else espera)
            print(f"[info] {etiqueta}: {p['nombre']} · {modelo} en su límite gratis"
                  f"{' del día' if diario else ''}; paso al siguiente modelo.")
            return None
        if r.status_code in (401, 403):
            print(f"[aviso] {etiqueta}: {p['nombre']} rechazó la clave {p['clave']} ({r.status_code}).")
            _caidos.add(nombre)
            return None
        if r.status_code in (400, 404) and "reasoning_effort" in r.text and "reasoning_effort" in cuerpo:
            cuerpo.pop("reasoning_effort")
            continue
        if r.status_code == 400 and ("json_validate_failed" in r.text or "response_format" in r.text) \
                and "response_format" in cuerpo:
            cuerpo.pop("response_format")  # el prompt ya pide JSON
            continue
        if r.status_code in (400, 404) and re.search(r"model|not found|does not exist|decommission|"
                                                     r"context_length", r.text, re.I):
            _agotado[(nombre, modelo)] = time.time() + 10 ** 6  # modelo retirado o inexistente
            return None
        if r.status_code >= 400:
            print(f"[aviso] {etiqueta}: {p['nombre']} · {modelo} respondió {r.status_code}: {r.text[:160]}")
            return None
        try:
            eleccion = r.json()["choices"][0]
        except (ValueError, KeyError, IndexError):
            print(f"[aviso] {etiqueta}: {p['nombre']} · {modelo} dio una respuesta rara: {r.text[:160]}")
            return None
        texto = (eleccion.get("message") or {}).get("content") or ""
        if eleccion.get("finish_reason") == "length" or not texto.strip():
            print(f"[aviso] {etiqueta}: {p['nombre']} · {modelo} respuesta vacía o cortada "
                  f"({eleccion.get('finish_reason')}); reintento con más espacio.")
            cuerpo["max_tokens"] = max(cuerpo["max_tokens"] * 2, 4000)
            continue
        return texto
    return None


def hay_alguna() -> bool:
    return any(_clave(n) for n in PROVEEDORES)
