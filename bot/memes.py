"""Meme del día de Radar Gamer: un meme ORIGINAL sobre una noticia gaming de hoy.

1. "Guionista": con la guía de humor (bot/memes_guia.md) elige la noticia con más potencial y propone
   varios memes distintos.
2. "Juez de humor": puntúa cada uno (gracia, claridad, que se comparta, seguridad) y se queda con el
   mejor. Si ninguno llega a la nota mínima, ese día NO se publica meme (mejor nada que uno malo).
3. Se monta la imagen (formato "tuit" o "impacto") con la foto de la noticia y se publica en Facebook e
   Instagram. Uso: python -m bot.memes [--prueba]
"""
from __future__ import annotations

import json
import os
import sys
import textwrap
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import facebook, ia_gratis, imagen, pagina, revisor, sources, state

GUIA = Path(__file__).with_name("memes_guia.md")
W, H = 1080, 1350  # 4:5, lo que más ocupa en el muro del móvil
NOTA_MINIMA = 7

_SANS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", r"C:\Windows\Fonts\arial.ttf"]
_SANS_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", r"C:\Windows\Fonts\arialbd.ttf"]


def _fuente_sistema(rutas: list[str], tam: int) -> ImageFont.FreeTypeFont:
    for r in rutas:
        if os.path.exists(r):
            return ImageFont.truetype(r, tam)
    return imagen._fuente("BarlowCondensed-SemiBold.ttf", tam)


# ---------------------------------------------------------------- IA
def _json(texto: str | None) -> dict | None:
    if not texto:
        return None
    try:
        return json.loads(texto[texto.find("{"):texto.rfind("}") + 1])
    except ValueError:
        return None


def _elegir(config: dict, candidatas: list, hechos: list[str]) -> int | None:
    """Paso 1: la noticia de hoy con más potencial de meme para el público masivo."""
    lista = "\n".join(f"[{i}] {n.titulo} — {n.resumen[:200]}" for i, n in enumerate(candidatas))
    sistema = ("Eres el editor de memes de una página gaming latina. Elige la noticia de HOY con más "
               "potencial de meme: un juego, consola o marca que TODO el mundo conoce y una situación con "
               "la que el público se identifica o de la que se puede hacer sátira (precios, retrasos, "
               "tamaños de descarga, ediciones raras, polémicas de la industria, cosas absurdas). Evita "
               "muertes, tragedias, política, despidos y personas reales como blanco del chiste.\n"
               'Responde SOLO con JSON: {"indice": n, "por_que": "..."}')
    usuario = ("Memes ya publicados (no repetir noticia):\n" + ("\n".join(hechos[-15:]) or "(ninguno)")
               + f"\n\nNoticias de hoy:\n{lista}")
    r = _json(ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                             config, json_mode=True, max_tokens=600, temperature=0.3, etiqueta="Memes (editor)"))
    try:
        i = int((r or {}).get("indice", -1))
    except (TypeError, ValueError):
        return None
    return i if 0 <= i < len(candidatas) else None


def _guionista(config: dict, noticia, articulo: str, hechos: list[str]) -> dict | None:
    """Paso 2: 6 memes distintos sobre ESA noticia, con el artículo completo delante (nada inventado)."""
    sistema = GUIA.read_text(encoding="utf-8") + """

TAREA: escribe 6 memes DISTINTOS sobre la noticia de abajo, probando ángulos y formatos diferentes
(relatable, sátira de la industria, escalada, expectativa vs realidad, lectura literal…).
- Los HECHOS que menciones (cifras, cómo se vende, qué incluye, fechas) tienen que ser los del artículo.
  La exageración solo vale si es evidentemente exagerada (y no se confunde con un dato).
- Piensa primero en la experiencia del jugador que provoca la noticia y busca el giro inesperado.
Responde SOLO con JSON:
{"memes": [
  {"formato": "tuit", "texto": "texto de la barra blanca (usa \\n para separar líneas)"},
  {"formato": "impacto", "arriba": "texto de arriba", "abajo": "remate de abajo"}, ...]}"""
    usuario = (f"Chistes ya publicados (no repetir):\n" + ("\n".join(hechos[-15:]) or "(ninguno)")
               + f"\n\nNOTICIA: {noticia.titulo}\n{noticia.resumen[:400]}\n\nARTÍCULO:\n{articulo[:3500]}")
    return _json(ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                                config, json_mode=True, max_tokens=2500, temperature=1.0, etiqueta="Memes (guionista)"))


def _texto_meme(m: dict) -> str:
    if m.get("formato") == "impacto":
        return f"ARRIBA: {m.get('arriba', '')} | ABAJO: {m.get('abajo', '')}"
    return str(m.get("texto", ""))


def _juez(config: dict, noticia, memes: list[dict], articulo: str = "") -> dict | None:
    lista = "\n".join(f"[{i}] ({m.get('formato')}) {_texto_meme(m)}" for i, m in enumerate(memes))
    sistema = """Eres un juez MUY EXIGENTE de humor para una página de memes gamer de Latinoamérica.
Puntúa cada meme de 1 a 10: ¿un gamer latino de 16-30 años se reiría DE VERDAD y lo compartiría o
etiquetaría a un amigo? Escala de referencia:
- 2-3: describe la noticia con un "yo:" sin giro; o el remate es aleatorio y no tiene lógica.
  Ej.: "GTA 6 sin disco / Yo: ¿dónde está la caja?" → 3.
- 4-5: se entiende pero es predecible; o es gracioso pero hay que conocer el artículo para pillarlo.
- 6: correcto, sin más.
- 7-8: giro inesperado, remate claro al final, relatable o sátira certera. Lo publicarías.
  Ej. (noticia: subida de precio de una suscripción): "2019: esto es barato / 2026: me sale más caro
  que la luz" → 7.
- 9-10: lo vas a ver compartido por todas partes.
Pon 1 si: INVENTA o cambia un hecho de la noticia (p. ej. dice que viene en un USB cuando es una
tarjeta de descarga), se burla de una persona real, toca política, tragedias, sexo o insulta a un grupo.
Penaliza también que suene a IA, a anuncio, que haya que explicarlo o que el texto sea largo.
Sé duro: la mayoría de memes son 4-6. Puedes devolver una versión MEJORADA del ganador (mismo formato,
mismos hechos), solo si de verdad la mejora.
Además escribe "post": el texto del post de Facebook (1 frase corta con chispa + una pregunta que invite
a comentar o etiquetar a alguien, sin repetir el texto del meme, máx. 200 caracteres, SIN hashtags) y
2-3 "hashtags" aparte.
Responde SOLO con JSON: {"notas": [n0, n1, ...], "ganador": i, "mejorado": {...o null},
"post": "...", "hashtags": ["#..."], "motivo": "por qué gana"}"""
    usuario = (f"Noticia: {noticia.titulo}\n{noticia.resumen[:400]}\n\nHechos del artículo:\n{articulo[:2000]}"
               f"\n\nMemes:\n{lista}")
    return _json(ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                                config, json_mode=True, max_tokens=1500, temperature=0.2, etiqueta="Memes (juez)"))


# ---------------------------------------------------------------- imagen
def _cubrir(foto: Image.Image, ancho: int, alto: int) -> Image.Image:
    foto = foto.convert("RGB")
    escala = max(ancho / foto.width, alto / foto.height)
    foto = foto.resize((int(foto.width * escala) + 1, int(foto.height * escala) + 1), Image.LANCZOS)
    x, y = (foto.width - ancho) // 2, int((foto.height - alto) * 0.35)
    return foto.crop((x, y, x + ancho, y + alto))


def _marca(lienzo: Image.Image) -> None:
    """Firma discreta abajo a la derecha (que se sepa de quién es si lo comparten)."""
    d = ImageDraw.Draw(lienzo)
    f = imagen._fuente("Anton-Regular.ttf", 30)
    texto = "RADAR GAMER"
    w = d.textlength(texto, font=f)
    d.text((W - w - 28, H - 58), texto, font=f, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))


def _ajustar(d, texto: str, fuente_rutas, tam_max: int, ancho: int, alto_max: int, mayus=False):
    for tam in range(tam_max, 26, -2):
        f = _fuente_sistema(fuente_rutas, tam) if fuente_rutas else imagen._fuente("Anton-Regular.ttf", tam)
        lineas = []
        for parrafo in texto.split("\n"):
            parrafo = parrafo.upper() if mayus else parrafo
            chars = max(8, int(ancho / (tam * 0.52)))
            # Se reparte el párrafo ENTERO otra vez con menos letras por línea hasta que todas caben
            # (antes solo se recortaba una línea y se repetía texto o se perdía el final)
            trozos = textwrap.wrap(parrafo, chars) or [""]
            while chars > 8 and any(d.textlength(l, font=f) > ancho for l in trozos):
                chars -= 1
                trozos = textwrap.wrap(parrafo, chars) or [""]
            lineas.extend(trozos)
        alto = len(lineas) * int(tam * 1.22)
        if alto <= alto_max and all(d.textlength(l, font=f) <= ancho for l in lineas):
            return f, lineas, tam
    return f, lineas, tam


def crear_imagen(meme: dict, foto: Image.Image, destino: Path) -> Path:
    lienzo = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(lienzo)
    if meme.get("formato") == "impacto":
        lienzo.paste(_cubrir(foto, W, H), (0, 0))
        d = ImageDraw.Draw(lienzo)
        for clave, arriba in (("arriba", True), ("abajo", False)):
            texto = str(meme.get(clave) or "").strip()
            if not texto:
                continue
            f, lineas, tam = _ajustar(d, texto, None, 110, W - 90, 330, mayus=True)
            caja = f.getbbox("ÁÉÑY|")  # alto real de una línea de Anton (con tildes): sin solaparse
            paso = int((caja[3] - caja[1]) * 1.12)
            alto = len(lineas) * paso
            y = 40 if arriba else H - alto - 80
            for l in lineas:
                d.text((W // 2, y), l, font=f, fill=(255, 255, 255), anchor="ma",
                       stroke_width=max(4, tam // 14), stroke_fill=(0, 0, 0))
                y += paso
    else:
        texto = str(meme.get("texto") or "").replace("\\n", "\n").strip()
        f, lineas, tam = _ajustar(d, texto, _SANS, 58, W - 100, 520)
        alto_barra = len(lineas) * int(tam * 1.22) + 90
        y = 45
        for l in lineas:
            d.text((50, y), l, font=f, fill=(15, 15, 15))
            y += int(tam * 1.22)
        lienzo.paste(_cubrir(foto, W, H - alto_barra), (0, alto_barra))
    _marca(lienzo)
    lienzo.save(destino, quality=92)
    return destino


# ---------------------------------------------------------------- flujo
def main() -> int:
    prueba = "--prueba" in sys.argv or os.environ.get("MODO_PRUEBA", "").lower() == "true"
    config = pagina.cargar_config()
    if not prueba and not facebook.permite("foto", config):
        print("[info] Los memes son fotos y Facebook va solo con reels (config facebook_formatos): no se publica.")
        return 0
    imagen.aplicar_marca(config)
    estado = state.cargar()
    hechos = [f"{m.get('titulo', '')} → {m.get('texto', '')}" for m in estado.setdefault("memes", [])]
    # Nunca dos memes seguidos (el despertador y el respaldo de GitHub pueden llegar a la vez) y como
    # mucho memes.por_dia en 24 h (cuidan los 2.000 minutos gratis al mes)
    opc = config.get("memes") or {}
    ahora = time.time()
    publicados = [m.get("ts", 0) for m in estado["memes"] if m.get("facebook_id")]
    if not prueba:
        separacion = float(opc.get("separacion_min", 100)) * 60
        if publicados and ahora - max(publicados) < separacion:
            print("[info] Memes: ya se publicó uno hace poco; este turno no hace nada (no se duplica).")
            return 0
        if sum(1 for t in publicados if ahora - t < 86400) >= int(opc.get("por_dia", 5)):
            print("[info] Memes: ya se publicaron los del día; no se hace nada.")
            return 0
    usadas = {m.get("url") for m in estado["memes"]}

    noticias = [n for n in sources.obtener_noticias(config) if n.horas <= 24 and n.url not in usadas]
    candidatas = noticias[:40]
    if not candidatas:
        print("[info] Memes: no hay noticias de hoy.")
        return 0

    from . import articulo as art
    # Para el humor va primero Gemini (más gracia en español que los modelos pequeños de Groq);
    # si no responde, la cadena gratis sigue con Groq / Cerebras / OpenRouter como siempre
    config = {**config, "ia": {**(config.get("ia") or {}), "proveedor": "gemini"}}
    for intento in range(3):
        idx = _elegir(config, candidatas, hechos)
        if idx is None:
            print("[aviso] Memes: el editor no eligió noticia.")
            continue
        noticia = candidatas[idx]
        texto_art = art.texto_completo(noticia.url, max_len=4000) or noticia.resumen
        g = _guionista(config, noticia, texto_art, hechos)
        if not g or not g.get("memes"):
            print("[aviso] Memes: el guionista no dio una respuesta válida.")
            continue
        memes = [m for m in g["memes"] if isinstance(m, dict)][:8]
        j = _juez(config, noticia, memes, texto_art)
        if not j or not isinstance(j.get("notas"), list):
            print("[aviso] Memes: el juez no respondió.")
            continue
        for m, nota in zip(memes, j["notas"]):
            print(f"[info] Meme {nota}/10 ({m.get('formato')}): {_texto_meme(m)}")
        i = int(j.get("ganador", 0)) if str(j.get("ganador", "0")).lstrip("-").isdigit() else 0
        i = i if 0 <= i < len(memes) else 0
        nota = float(j["notas"][i]) if i < len(j["notas"]) else 0
        ganador = j["mejorado"] if isinstance(j.get("mejorado"), dict) and j["mejorado"].get("formato") else memes[i]
        print(f"[info] Noticia: {noticia.titulo}\n[info] Ganador ({nota}/10): {_texto_meme(ganador)} — {j.get('motivo', '')}")
        if nota < NOTA_MINIMA:
            print(f"[info] Memes: ningún meme llega a {NOTA_MINIMA}/10; se prueba otra tanda.")
            candidatas = [n for n in candidatas if n is not noticia] or candidatas
            continue
        foto = imagen.obtener_foto(noticia.imagen, noticia.url)
        if foto is not None:
            res = revisor.revisar_foto(config, foto)
            if res and res.get("marca_agua"):
                foto = None
        if foto is None:
            print("[info] Memes: la noticia no tiene foto limpia; se prueba otra.")
            candidatas = [n for n in candidatas if n is not noticia] or candidatas
            continue

        archivo = crear_imagen(ganador, foto, pagina.datos_dir() / "ultimo_meme.jpg")
        import re as _re
        post = _re.sub(r"\s*#\w+", "", str(j.get("post") or "")).strip()  # los hashtags van aparte, al final
        tags = []
        for h in list(j.get("hashtags") or [])[:3] + ["#MemesGamer"]:
            h = "#" + _re.sub(r"\W", "", str(h))
            if len(h) > 1 and h.lower() not in {t.lower() for t in tags}:
                tags.append(h)
        mensaje = f"{post}\n\n{' '.join(tags)}".strip()
        print("\n" + "=" * 60 + f"\n{mensaje}\n" + "=" * 60)
        if prueba:
            print(f"[prueba] Meme guardado en {archivo} (no se publicó).")
            return 0
        page_id, token = facebook._credenciales()
        with open(archivo, "rb") as fh:
            r = facebook._post(f"{page_id}/photos", {"caption": mensaje, "published": "true", "access_token": token},
                               archivos={"source": ("meme.jpg", fh, "image/jpeg")})
        fb_id = r.get("post_id") or r.get("id")
        print(f"[ok] Meme publicado en Facebook: {fb_id}")
        ig_id = None
        try:
            from . import instagram
            if not instagram.permite("imagen"):
                print("[info] Instagram: el meme no se sube (en el perfil solo van reels).")
            elif instagram.cuenta():
                ig_id = instagram.publicar_foto(str(archivo), mensaje)
                print(f"[ok] Meme publicado en Instagram: {ig_id}")
        except Exception as exc:
            print(f"[aviso] No se pudo publicar el meme en Instagram ({exc}).")
        estado["memes"].append({"ts": int(time.time()), "url": noticia.url, "titulo": noticia.titulo,
                                "texto": _texto_meme(ganador), "nota": nota, "facebook_id": fb_id,
                                "instagram_id": ig_id})
        estado["memes"] = estado["memes"][-60:]
        state.guardar(estado)
        return 0
    print("[info] Memes: hoy no salió ningún meme a la altura; no se publica nada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
