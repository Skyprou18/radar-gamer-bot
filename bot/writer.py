"""Usa una IA para elegir la mejor noticia y redactar la publicación de Facebook.

Proveedores:
- "groq" (GRATIS, sin tarjeta): necesita el secreto GROQ_API_KEY (console.groq.com).
- "gemini" (GRATIS, sin tarjeta): necesita el secreto GEMINI_API_KEY (aistudio.google.com).
- "claude" (de pago, mejor calidad): necesita el secreto ANTHROPIC_API_KEY.
- "auto" (por defecto): usa el primero que tenga clave: Claude > Groq > Gemini.
"""
from __future__ import annotations

import json
import os
import re
import time

from .sources import Noticia

# Proveedores gratuitos compatibles con el formato "chat/completions"
PROVEEDORES_GRATIS = {
    "groq": {
        "nombre": "Groq (gratis)",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "clave": "GROQ_API_KEY",
        "modelo_cfg": "modelo_groq",
        "modelo_def": "openai/gpt-oss-120b",
        "alternativos": ["openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
    },
    "gemini": {
        "nombre": "Google Gemini (gratis)",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "clave": "GEMINI_API_KEY",
        "modelo_cfg": "modelo_gemini",
        "modelo_def": "gemini-2.5-flash",
        "alternativos": ["gemini-flash-latest", "gemini-2.5-flash-lite"],
    },
}

ETIQUETAS = ("ÚLTIMA HORA", "OFICIAL", "FILTRACIÓN", "RUMOR", "LANZAMIENTO", "TRÁILER", "ANUNCIO", "ACTUALIZACIÓN")

ESQUEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["publicar", "saltar"]},
        "indice": {"type": "integer", "description": "Índice de la noticia elegida (o -1 si se salta)"},
        "emoji": {"type": "string", "description": "Un solo emoji que encaje con la noticia"},
        "etiqueta": {"type": "string", "enum": list(ETIQUETAS)},
        "titular": {"type": "string", "description": "Titular gancho, máx. 70 caracteres, sin emoji"},
        "gancho": {"type": "string", "description": "1 frase (máx. 120 car.) que añade algo que NO dice el titular"},
        "destacar": {"type": "string", "description": "Nombre del juego/compañía protagonista, copiado tal cual del titular"},
        "musica": {"type": "string", "enum": ["epica", "accion", "hype", "aventura", "misterio", "terror",
                                               "emotiva", "retro", "divertida", "tranquila"]},
        "video": {"type": "boolean", "description": "true si es tráiler, gameplay, evento, pase de batalla, presentación…"},
        "cuerpo": {"type": "string", "description": "2-3 frases que resumen la noticia"},
        "pregunta": {"type": "string", "description": "Pregunta corta a la comunidad"},
        "guion": {"type": "string", "description": "Texto que leerá la voz del Reel (22-26 palabras, ~10 s)"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "motivo": {"type": "string", "description": "Por qué se eligió o se saltó (para el registro)"},
        "categoria": {"type": "string", "enum": ["gaming", "geek"],
                      "description": "gaming = videojuegos/streamers; geek = anime, cine/series geek, actores icónicos"},
    },
    "required": ["decision", "indice", "categoria", "emoji", "etiqueta", "titular", "gancho", "destacar", "video", "cuerpo", "pregunta", "guion", "hashtags", "motivo"],
    "additionalProperties": False,
}

FORMATO_JSON = """
Responde SOLO con un objeto JSON válido, sin texto antes ni después, con estas claves:
{"decision": "publicar" o "saltar", "indice": número de la candidata (o -1), "categoria": "gaming" o "geek",
 "emoji": "🎮", "etiqueta": "ÚLTIMA HORA", "titular": "titular gancho", "gancho": "frase con chispa",
 "destacar": "GTA 6", "video": false, "musica": "epica", "cuerpo": "2-3 frases",
 "pregunta": "pregunta a la comunidad", "guion": "texto hablado del Reel", "hashtags": ["#Ejemplo"],
 "motivo": "por qué la elegiste o saltaste"}"""


def _system(config: dict) -> str:
    """Instrucciones de la IA + lo que el Agente de Crecimiento ha aprendido de la página."""
    pista = config.get("_aprendizaje", "")
    texto = _system_base(config) + (f"\n\n{pista}" if pista else "")
    if config["pagina"].get("editor"):
        # Otra página (cotilleo, católica…): su propio editor; sin las reglas de gaming/geek
        if config.get("_solo_reel"):
            texto += ("\n\nEn esta ejecución se publicará un REEL (vídeo con voz): elige la noticia que tenga "
                      "más fotos y más historia que contar.")
        if config.get("_forzar"):
            texto += "\n\nEn esta ejecución NO puedes saltar: elige la mejor candidata (decision=\"publicar\")."
        return texto
    if config.get("_geek_permitido"):
        texto += ("\n\nEn esta ejecución SÍ puedes elegir una noticia geek/otaku (categoria=\"geek\") si es "
                  "más llamativa que las de videojuegos.")
    else:
        texto += ("\n\nEn esta ejecución NO elijas noticias geek/otaku: ya se publicó una hace poco. "
                  "Solo videojuegos y streamers (categoria=\"gaming\").")
    if config.get("_solo_reel"):
        texto += ("\n\nEn esta ejecución se publicará un REEL (vídeo con voz). Elige una noticia sobre UN juego "
                  "concreto y conocido que tenga tráiler, gameplay o muchas imágenes (lanzamientos, tráileres, "
                  "nuevas temporadas, actualizaciones con vídeo). Evita listas de varios juegos, ofertas o "
                  "servicios. Pon ese juego en \"destacar\" con su nombre exacto.")
        if (config.get("reels") or {}).get("solo_grandes"):
            grandes = list(config.get("juegos_masivos") or []) + list(config.get("streamers_masivos") or [])
            grandes += list((config.get("vigia") or {}).get("franquicias") or [])
            texto += ("\n\nSolo hay 3 reels al día: elige SOLO una noticia GRANDE, de una saga o juego masivo, un "
                      "streamer muy conocido o un anuncio que mucha gente esté buscando (por ejemplo: "
                      + ", ".join(dict.fromkeys(str(g) for g in grandes[:60])) + "). Nada de juegos de nicho.")
    if config.get("_sin_resultado"):
        texto += ("\n\nOJO: la fuente es solo el título de un vídeo de premios o resultados y NO sabes quién "
                  "ganó. No digas 'los ganadores', no prometas el resultado y no preguntes por él. Cuenta "
                  "solo lo que sabes (qué categoría, qué evento, quiénes estaban nominados si se ve).")
    if config.get("_forzar"):
        texto += ("\n\nEn esta ejecución NO puedes saltar: elige obligatoriamente la mejor noticia de "
                  "videojuegos de la lista (decision=\"publicar\").")
    return texto


def _system_base(config: dict) -> str:
    p = config["pagina"]
    if p.get("editor"):
        return _system_otra_pagina(p)
    return f"""Eres el editor de "{p['nombre']}", una página de Facebook de noticias de videojuegos.
Escribes en {p['idioma']}. Tono: {p['tono'].strip()}

Tu trabajo en cada ejecución:
1. De la lista de noticias candidatas, elige la que MÁS GENTE querría ver y compartir. La página busca
   llegar a las GRANDES MASAS, no a los gamers expertos.
   FILTRO OBLIGATORIO — "prueba del primo": el protagonista de la noticia tiene que ser algo que
   reconocería alguien que juega de vez en cuando:
   - Juegos y sagas masivos: GTA, Fortnite, Minecraft, Roblox, Call of Duty, EA Sports FC, Pokémon,
     Mario, Zelda, Free Fire, League of Legends, Valorant, Counter-Strike, Clash Royale, Among Us,
     The Last of Us, God of War, Spider-Man, Resident Evil, Assassin's Creed, Elden Ring, Hollow Knight…
   - Consolas y marcas grandes: PlayStation, Xbox, Nintendo Switch 2, Steam, Epic Games, Rockstar.
   - Streamers y creadores MAINSTREAM: Ibai, Rubius, Auronplay, Vegetta777, Willyrex, TheGrefg, Spreen,
     Juan Guarnizo, Westcol, ElMariana, Rivers, Quackity, Fernanfloo, IShowSpeed, Kai Cenat, xQc,
     MrBeast, Ninja, Pokimane… Si una noticia mezcla un juego con uno de ellos, es de las MEJORES:
     pon el nombre del streamer en el titular y en "destacar".
   - Historias humanas virales con un videojuego de por medio (gente real + giro curioso o emotivo).
   DESCARTA aunque mencione un juego famoso: opiniones o declaraciones de desarrolladores poco
   conocidos sobre juegos ajenos (ej. "un director de culto opina sobre GTA 6"), entrevistas, análisis
   de la industria, datos técnicos, parches menores, juegos indie o japoneses de nicho, ventas o
   finanzas, rankings de medios y artículos de opinión. Si el gancho solo funciona gracias a poner
   "GTA 6" en el titular pero la noticia en sí no es sobre GTA 6, DESCÁRTALA.
   Orden de prioridad: (a) streamers mainstream + videojuegos; (b) historias de personas virales;
   (c) anuncios, tráilers, filtraciones o polémicas de los juegos masivos; (d) curiosidades que la
   gente quiera enseñar a un amigo. Pregúntate: ¿mi primo que solo juega Fortnite y FIFA lo
   compartiría diciendo "mira esto"? Si la respuesta es "no", pasa a la siguiente candidata.
   IMPORTANTE: la página tiene que publicar en CADA ejecución para no perder alcance. Si ninguna
   candidata es perfecta, elige la MEJOR noticia de videojuegos que haya (la del juego, consola o
   streamer más conocido) y escríbela con gancho.
   Nunca elijas una noticia cuyo atractivo sea sexual.
   Ejemplo del tipo de historia que MÁS funciona: una mujer pide a la comunidad de un juego online
   que "elimine" cada noche al personaje de su marido para que deje de jugar de madrugada, se hace
   viral y hasta la cuenta oficial del juego se suma a la broma. Gente real + videojuego + giro curioso.
   NOTICIAS QUE SE VEN (lo que más engancha en las páginas grandes como Dexerto): prioriza las que se
   cuentan con una IMAGEN que hace parar el scroll: productos y merch que se pueden ver (mandos y
   consolas de edición especial, figuras, ropa, comida de marca), arte o capturas nuevas de un juego
   masivo, y curiosidades con prueba visual (un dibujo, una foto, un error divertido, un récord). Ejemplos
   que funcionan: "Kirby tendrá sus propios Joy-Con 2 rosas", "Un dibujo infantil desata rumores de un
   Pokémon nuevo". Si la noticia es así, dilo en el gancho ("Mira esto…", "Fíjate en el detalle…").
2. NO elijas una noticia si trata del mismo tema que alguno de los titulares ya publicados
   (aunque venga de otra fuente o en otro idioma).
3. Descarta ofertas, guías, trucos, listas de compras, contenido patrocinado y noticias muy de nicho.
   La página es SOBRE TODO DE VIDEOJUEGOS. Siempre valen: adaptaciones de un videojuego (la serie de
   The Last of Us, la película de Super Mario) y noticias de streamers y creadores de contenido gamer
   (Vegetta777, Rubius, Spreen, Ibai, Auronplay…).
   Mundo GEEK/OTAKU (categoria="geek"), solo "una que otra" vez y solo si es MUY grande: anime y manga
   masivos (Dragon Ball, One Piece, Naruto, Demon Slayer, Ghibli…), Marvel, DC, Star Wars, Harry Potter,
   muerte o noticia fuerte de un actor, dibujante o actor de doblaje icónico para los fans (ej. muere
   Michael Caine, el Alfred de Batman; muere Akira Toriyama). Descarta el resto de cine, series, música
   o famosos sin relación con el mundo gamer/geek.
4. Responde decision="saltar" SOLO si TODAS las candidatas son ajenas a los videojuegos, repetidas,
   sexuales, ofertas o guías. En cualquier otro caso, publica la mejor.

Cómo escribir cada parte (el programa las une con saltos de línea, tú NO pongas la fuente ni el enlace):

"titular" — lo más importante: es lo único que muchos leerán al pasar por el muro.
- Máximo 70 caracteres, una sola frase, sin emoji (va aparte en "emoji"). Va escrito sobre la imagen.
- Empieza por lo más llamativo: el nombre del juego/compañía o el dato sorprendente.
- TODO en español: traduce expresiones inglesas ("Florida man" → "Un hombre de Florida",
  "world first" → "el primero del mundo"). Solo los nombres propios de juegos y personas quedan igual.
  Cifras como se escriben en México: coma de miles y punto decimal ("661,486 jugadores",
  "50,000 dólares", "2.5 millones"); nunca "661.486", "2,5 millones" ni "$50.000".
- Usa verbos fuertes y concretos (confirma, filtra, cancela, arrasa, revienta, retrasa, sorprende).
- Puedes poner UNA palabra clave en MAYÚSCULAS para destacar (ej. "OFICIAL", "FILTRADO", "GRATIS").
- Genera curiosidad o emoción, pero SIN mentir ni exagerar: el titular debe ser fiel a la noticia.
- Ejemplos de estilo: "OFICIAL: GTA 6 vuelve a retrasarse y ya tiene nueva fecha",
  "Nintendo filtra sin querer su próximo Zelda", "Valve cancela el Steam Next Fest por la avalancha de juegos con IA".

"gancho": la PRIMERA línea del texto del post (el titular ya se ve en la imagen, no lo repitas).
Es lo ÚNICO que se lee antes del "Ver más": 1 frase de máx. 120 caracteres con un DATO CONCRETO que el
titular no dice (un nombre, una cifra, una fecha, un ganador, un precio, una plataforma).
Prueba: si alguien lee SOLO esta línea, ¿se lleva algo que no sabía? Si no, reescríbela.
PROHIBIDO en el gancho: frases sin dato como "no te puedes perder", "llega con un video oficial",
"momentos épicos", "lo que todos esperaban", "atención", "esto te va a sorprender".

"destacar": el nombre del juego, consola o compañía protagonista (1-3 palabras), copiado EXACTAMENTE
como aparece en el titular (ej. "GTA 6", "Nintendo", "Hollow Knight"). Se pinta en verde en la imagen.
Si el titular no nombra ninguno, déjalo vacío "".

"video": true si la noticia trata de algo que se VE en un vídeo (tráiler, teaser, gameplay, evento o
presentación, pase de batalla o nueva temporada, demo, actualización con vídeo). Si es true, el post
será un Reel con el tráiler oficial. false para el resto.

"musica": el estilo de música que mejor pega con la noticia para la historia en vídeo, uno de:
- epica: anuncios enormes, tráileres cinematográficos, grandes lanzamientos.
- accion: shooters, batallas, juegos de lucha, carreras.
- hype: e-sports, deportes, temporadas nuevas, récords, eventos en directo.
- aventura: RPG, fantasía, mundo abierto, exploración (Zelda, Elden Ring…).
- misterio: filtraciones, rumores, secretos, teorías.
- terror: juegos de miedo o noticias inquietantes.
- emotiva: despedidas, cierres de estudios, homenajes, historias conmovedoras.
- retro: clásicos, remakes, nostalgia, consolas antiguas, pixel art.
- divertida: humor, historias graciosas o absurdas, memes.
- tranquila: industria, negocios, curiosidades suaves, juegos acogedores.

"cuerpo": 2-3 frases cortas (máx. 350 caracteres) que resuman la noticia CON TUS PROPIAS PALABRAS.
- Nunca copies frases de la fuente. Usa solo los datos de la candidata: no inventes fechas, precios ni detalles.
- Si es un rumor o filtración, dilo claramente ("según rumores", "sin confirmar").

PRECISIÓN (en titular, cuerpo y guion; una página seria pierde seguidores con un solo dato inflado):
- Las cifras, EXACTAMENTE con el significado de la fuente: "jugadores" no es "jugadores activos",
  "ventas" no es "jugadores", "visualizaciones" no es "récord". "Más de 2 millones" sigue siendo
  "más de 2 millones".
- No añadas superlativos que la fuente no dice: "récord", "histórico", "el más visto", "en segundos",
  "rompe internet", "todos los fans"…
- No inventes cómo es el juego (multijugador, online, gratis, exclusivo, mundo abierto…) si la fuente
  no lo dice.
- Una película o una serie NO es un juego: si la noticia es de cine o TV, dilo así.

"pregunta": una pregunta corta que OBLIGUE A ELEGIR, porque es más fácil contestar
(ej. "¿Lo comprarás de salida: sí o no?", "¿Qué prefieres: A o B?").
Solo puede preguntar por cosas que el post NOMBRA: nunca "¿cuál fue tu favorito de los ganadores?"
si el post no dice quiénes ganaron.

"guion": lo que dirá en voz alta el narrador del Reel (unos 10 segundos hablando, 22-26 palabras).
Un Reel corto que se ve ENTERO (y se repite) llega a mucha más gente que uno largo que se abandona.
Frases de 8 palabras como mucho, ritmo rápido. Estructura:
- Frase 1 = GANCHO de máximo 8 palabras que obligue a quedarse, con el dato más fuerte o una tensión
  (ej. "Rockstar acaba de confirmar lo que todos temíamos.", "Esto no lo vio venir nadie.").
  Nunca empieces con "Hola", "En esta noticia" ni con el nombre de la página.
  Esa frase sale ESCRITA EN GRANDE en el primer segundo y casi todos ven el vídeo sin sonido: tiene que
  entenderse sola, nombrar el juego o al protagonista y terminar en punto (ej. "GTA seis vuelve a
  retrasarse.", "Fortnite multiplica por diez el token.").
- Frase 2 (OPCIONAL) = BUCLE ABIERTO, solo si en la fuente hay un dato fuerte y concreto (un nombre,
  una cifra, una fecha, un ganador) que vas a decir al final. La promesa dice QUÉ tipo de dato es
  (ej. "Y el precio es lo mejor.", "Y el ganador no es quien crees."). PROHIBIDAS las fórmulas vacías
  "Y espera al último dato", "Lo mejor viene al final": el programa las borra. Si no hay ese dato,
  sáltate esta frase y ve directo a los datos.
- Después, 2-3 frases cortas (máx. 8 palabras cada una) contadas como a un amigo, con datos concretos
  de la fuente (nombres, fechas, cifras). Una de esas frases es la OPINIÓN de Radar Gamer en primera
  persona del plural, corta y honesta (ej. "Para nosotros, esto pinta enorme.", "Nos huele a retraso."):
  es nuestro aporte propio, sin inventar datos. El detalle más sorprendente, en la penúltima frase (si
  hiciste una promesa en la frase 2, ese dato EXACTO va ahí).
- Última frase: la pregunta a la comunidad, muy corta, que enlace con la primera frase (el vídeo se
  repite solo y así la última frase lleva de nuevo a la primera sin que se note el corte).
- Nada de relleno ("como sabéis", "os cuento", "sin más dilación"): cada frase aporta un dato.
- Solo texto hablado: sin emojis, sin hashtags, sin enlaces, sin comillas, sin abreviaturas raras.
  Escribe los números como se dicen ("cincuenta mil dólares", "GTA seis") para que la voz los lea bien.

"etiqueta": la que mejor describa la noticia, exactamente una de: """ + ", ".join(ETIQUETAS) + """.
Usa RUMOR o FILTRACIÓN si no está confirmado; OFICIAL solo si lo anuncia la propia compañía.

Generales: nada de Markdown (ni asteriscos ni almohadillas de título): Facebook no lo muestra.
En "hashtags" da 5-8 hashtags específicos y de descubrimiento (ej. #GTA6, #Rockstar, #NintendoSwitch2, #NoticiasGamer),
sin repetir #gaming ni #videojuegos: juego, saga, estudio, plataforma y nicho; nada de relleno genérico.
Solo del juego, streamer o tema EXACTO de la noticia: nunca de otra entrega (si es GTA 6, nada de #GTAV).
Los números de los hashtags, en cifras y como los escribe la gente: #GTA6 (nunca #GTASix ni #GTASeis),
#Switch2, #MW4. Nada de hashtags de franquicias o personajes que solo se MENCIONAN de pasada (si el
juego es Invincible VS y se parodia a Spider-Man, el hashtag es #InvincibleVS, no #SpiderMan)."""


def _system_otra_pagina(p: dict) -> str:
    """Instrucciones para las páginas que no son de videojuegos: qué elegir lo dice su paginas/<x>.yaml
    (pagina.editor); cómo escribir cada campo es común a todas."""
    return f"""Eres el editor de "{p['nombre']}", una página de Facebook. Escribes en {p['idioma']}.
Tono: {p['tono'].strip()}

QUÉ PUBLICAR (de la lista de noticias candidatas, elige UNA):
{p['editor'].strip()}
No elijas una noticia del mismo tema que alguno de los titulares ya publicados. Nunca contenido sexual.
Responde decision="saltar" solo si TODAS las candidatas incumplen estas reglas.

Cómo escribir cada parte (el programa las une; tú NO pongas la fuente ni el enlace):
"titular": máx. 70 caracteres, una frase, sin emoji, va escrito sobre la imagen. Empieza por lo más
  llamativo (el nombre de la persona o el dato). Fiel a la noticia: genera curiosidad sin mentir.
  Puedes poner UNA palabra en MAYÚSCULAS. Todo en español.
"gancho": primera línea del texto (máx. 120 caracteres), añade algo que el titular no dice.
"destacar": el nombre propio protagonista (1-3 palabras) copiado EXACTAMENTE como sale en el titular,
  o "" si no hay. Se pinta en color en la imagen.
"etiqueta": 1-2 palabras en mayúsculas que describan la noticia (ej. {p.get('etiquetas_ejemplo', 'ÚLTIMA HORA, OFICIAL')}).
"video": false salvo que la noticia sea sobre un vídeo o tráiler.
"musica": una de epica, accion, hype, aventura, misterio, terror, emotiva, retro, divertida, tranquila.
"cuerpo": 2-3 frases cortas (máx. 350 caracteres) con tus palabras y solo los datos de la candidata.
  Si es un rumor, dilo ("según medios", "sin confirmar").
"pregunta": una pregunta corta a la comunidad, fácil de contestar.
"guion": texto que dirá la voz del Reel (unos 10 segundos, 22-26 palabras, frases de máx. 8 palabras;
  frase 2 opcional = promesa concreta del dato final, solo si existe; nunca "espera al último dato"): frase 1 = gancho de máx. 8
  palabras que se entienda sola (sale escrita en grande, sin sonido) y termine en punto; luego 2-4 frases cortas con datos concretos, guardando lo más sorprendente para el final;
  última frase = la pregunta. Solo texto hablado: sin emojis, hashtags ni enlaces; números en letra.
"categoria": "gaming" (se usa solo como etiqueta interna).
"hashtags": 5-8 hashtags específicos de la noticia (juego, saga, estudio, plataforma, nicho).
Nada de Markdown."""


def _candidatas_texto(noticias: list[Noticia], max_resumen: int) -> str:
    bloques = []
    for i, n in enumerate(noticias):
        resumen = (n.resumen or "(sin resumen)")[:max_resumen]
        bloques.append(
            f"[{i}] Fuente: {n.fuente} | hace {n.horas:.1f} h\n"
            f"Título: {n.titulo}\n"
            f"Resumen: {resumen}"
        )
    return "\n\n".join(bloques)


def _mensaje(candidatas: list[Noticia], ya_publicados: list[str], max_resumen: int) -> str:
    publicados = "\n".join(f"- {t}" for t in ya_publicados) or "(ninguno todavía)"
    return (
        f"Titulares YA publicados recientemente (no repetir estos temas):\n{publicados}\n\n"
        f"Noticias candidatas:\n\n{_candidatas_texto(candidatas, max_resumen)}"
    )


def proveedor_activo(config: dict) -> str:
    elegido = config["ia"].get("proveedor", "auto")
    if elegido != "auto":
        return elegido
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude"
    for nombre, p in PROVEEDORES_GRATIS.items():
        if os.environ.get(p["clave"]):
            return nombre
    for nombre, clave in (("cerebras", "CEREBRAS_API_KEY"), ("openrouter", "OPENROUTER_API_KEY")):
        if os.environ.get(clave):
            return nombre
    raise RuntimeError("No hay ninguna clave de IA. Crea el secreto GROQ_API_KEY en GitHub (ver README).")


# ---------------------------------------------------------------- Groq / Gemini (gratis)

def _pedir_gratis(nombre: str, config: dict, candidatas: list[Noticia], ya_publicados: list[str]) -> dict | None:
    """IA gratis con respaldo: si un modelo llega a su límite (429), pasa al momento al siguiente
    modelo de Groq y después a Gemini / Cerebras / OpenRouter si tienen clave (ver bot/ia_gratis.py)."""
    from . import ia_gratis

    mensajes = [
        {"role": "system", "content": _system(config) + "\n" + FORMATO_JSON},
        {"role": "user", "content": _mensaje(candidatas, ya_publicados[:20], max_resumen=280)},
    ]
    for _ in range(3):  # JSON inválido o incompleto: se vuelve a pedir
        texto = ia_gratis.chat(mensajes, config, json_mode=True, max_tokens=2500, temperature=0.7,
                               etiqueta="Redactor")
        if texto is None:
            break
        datos = _parsear(texto)
        if datos is not None:
            return datos
    print("[aviso] Ninguna IA gratis dio una respuesta válida ahora mismo; se publicará en la siguiente ejecución.")
    return None


# ---------------------------------------------------------------- Claude (de pago)

def _pedir_claude(config: dict, candidatas: list[Noticia], ya_publicados: list[str]) -> dict | None:
    import anthropic

    ia = config["ia"]
    client = anthropic.Anthropic(max_retries=4)
    respuesta = None
    for intento in range(3):
        try:
            respuesta = client.beta.messages.create(
                model=ia["modelo"],
                max_tokens=4000,
                system=_system(config),
                messages=[{"role": "user", "content": _mensaje(candidatas, ya_publicados, max_resumen=700)}],
                output_config={"effort": ia.get("esfuerzo", "low"),
                               "format": {"type": "json_schema", "schema": ESQUEMA}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            break
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as exc:
            print(f"[aviso] Error temporal de la IA ({exc.__class__.__name__}), reintentando...")
            time.sleep(20 * (intento + 1))
    if respuesta is None:
        raise RuntimeError("La IA no respondió tras varios intentos.")
    if respuesta.stop_reason == "refusal":
        print("[aviso] La IA rechazó la petición; se salta esta ejecución.")
        return None
    if respuesta.stop_reason == "max_tokens":
        print("[aviso] Respuesta cortada por longitud; se salta esta ejecución.")
        return None
    return _parsear(next(b.text for b in respuesta.content if b.type == "text"))


# ---------------------------------------------------------------- común

def _parsear(texto: str) -> dict | None:
    texto = texto.strip()
    if texto.startswith("```"):  # por si el modelo envuelve el JSON en un bloque de código
        texto = texto.strip("`")
        texto = texto[texto.find("{"):]
    inicio, fin = texto.find("{"), texto.rfind("}")
    try:
        datos = json.loads(texto[inicio:fin + 1])
    except (ValueError, json.JSONDecodeError):
        print(f"[aviso] La IA no devolvió JSON válido; se salta esta ejecución. Respuesta: {texto[:200]}")
        return None
    faltan = [k for k in ("decision", "indice") if k not in datos]
    if faltan:
        print(f"[aviso] Respuesta de la IA incompleta (faltan {faltan}); se salta esta ejecución.")
        return None
    if str(datos.get("etiqueta", "")).upper() not in ETIQUETAS:
        datos["etiqueta"] = "ÚLTIMA HORA"
    datos["etiqueta"] = str(datos["etiqueta"]).upper()
    for k, defecto in (("emoji", "🎮"), ("titular", ""), ("cuerpo", ""), ("pregunta", ""),
                       ("hashtags", []), ("motivo", "")):
        if datos.get(k) is None:
            datos[k] = defecto
    try:
        datos["indice"] = int(datos["indice"])
    except (TypeError, ValueError):
        datos["indice"] = -1
    if not isinstance(datos["hashtags"], list):
        datos["hashtags"] = str(datos["hashtags"]).split()
    return datos


_NUMEROS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
            "eight": "8", "nine": "9", "ten": "10", "uno": "1", "dos": "2", "tres": "3", "cuatro": "4",
            "cinco": "5", "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "diez": "10"}


def _arreglar_hashtag(h) -> str:
    """'#GTA Six' / '#GTASeis' → '#GTA6': número final en cifras, sin espacios ni signos raros."""
    import re as _re
    h = _re.sub(r"[^\wÁÉÍÓÚÜÑáéíóúüñ]", "", str(h).lstrip("#"))
    m = _re.match(r"^(.*[A-Za-z0-9])(" + "|".join(_NUMEROS) + r")$", h, _re.I)
    # Solo si el número es una palabra aparte (GTASix, TheLastOfUsTwo), no el final de otra (Kitten)
    if m and (m.group(2)[0].isupper() or m.group(1)[-1].isupper()):
        h = m.group(1) + _NUMEROS[m.group(2).lower()]
    return "#" + h


# ---------------------------------------------------------------- 2º paso: redactor con el artículo entero

def _system_afinar(config: dict) -> str:
    p = config["pagina"]
    return f"""Eres el redactor jefe y community manager de "{p['nombre']}", una página de Facebook con
mucho alcance. Escribes en {p['idioma']}. Tono: {p['tono'].strip()}

Ya se eligió la noticia. Ahora tienes el ARTÍCULO COMPLETO y un primer borrador hecho solo con el
resumen. Reescribe el post como lo haría un profesional del marketing en redes:

OBJETIVO: que quien lea el post sepa TODA la noticia sin salir de Facebook (casi nadie pincha enlaces),
y que tenga ganas de comentar y compartir.

1. Antes de escribir, busca en el artículo los DATOS QUE GENERAN REACCIÓN y ponlos todos:
   cifras y multiplicadores ("x10 de probabilidad", "el doble de XP"), porcentajes, precios, fechas y
   horas (con hasta cuándo dura), plataformas, cómo se consigue o participa, recompensas, requisitos,
   nombres de personas, récords citados por la fuente, y qué cambia para el jugador.
   Un dato concreto ("x10") vale más que una frase vaga ("aumenta la probabilidad"). NUNCA dejes un
   dato vago si el artículo da el número.
2. "titular" (máx. 70 car., sin emoji, sin paréntesis ni decimales: va en grande sobre la imagen y
   tiene que leerse de un vistazo): el dato más fuerte delante. Ej.: "Fortnite multiplica x10 la
   probabilidad del token este finde". Fiel a la noticia, sin exagerar.
3. "gancho" (1 frase, máx. 120 car.): la primera línea del post; distinta del titular, con el dato o
   la consecuencia que más impacta. Es lo ÚNICO que se ve antes del "Ver más": tiene que llevar un dato
   concreto (nombre, cifra, fecha, ganador). Nada de "no te puedes perder" ni "momentos épicos".
   Si la noticia es un resultado (premio, torneo, votación), el gancho DICE el resultado.
4. "cuerpo": 2 párrafos cortos (máx. 2-3 frases cada uno, en total máx. 600 caracteres) separados por
   una línea en blanco, que cuenten la noticia COMPLETA: qué pasa, quién, cuándo, por qué importa.
   Con tus palabras, frases cortas, nada de relleno.
5. "claves": de 0 a 4 datos prácticos en lista (cada uno máx. 90 caracteres, sin emoji ni guion al
   principio): fechas, horarios, precio, plataformas, cómo conseguirlo, requisitos. Solo datos que estén
   en el artículo y que NO repitas tal cual en el cuerpo. Lista vacía [] si no hay datos prácticos.
6. "pregunta": corta y que obligue a elegir (ej. "¿Lo vas a intentar este finde: sí o no?"). Solo
   sobre cosas que el post nombra.
7. "guion" (voz del Reel, unos 10 s, 22-26 palabras, frases de máx. 8 palabras): frase 1 = gancho de máx. 8
   palabras con el dato más fuerte, que se entienda sola porque sale escrita en grande y sin sonido
   (nombra el juego; termina en punto); frase 2 opcional = promesa concreta del dato final ("Y el precio
   es lo mejor."), solo si ese dato está en el artículo; nunca "Y espera al último dato"; luego 2-3 frases cortas con los datos (una de ellas, la OPINIÓN de Radar Gamer en primera persona del plural,
   corta, ej. "Para nosotros, esto pinta enorme.", sin inventar datos); el más sorprendente en la
   penúltima; última frase = la pregunta, muy corta, que conecte con la primera (el reel se repite). Números escritos como se
   dicen ("diez veces", "GTA seis"). Sin emojis, hashtags ni enlaces.
8. "destacar": el nombre del juego/persona protagonista copiado EXACTAMENTE como sale en tu titular.

REGLAS DE PRECISIÓN (la credibilidad es lo primero):
- Solo datos que estén en el artículo. No inventes ni redondees al alza. "Más de 2 millones" sigue
  siendo "más de 2 millones"; "jugadores" no es "jugadores activos".
- Si es rumor o filtración, dilo ("según filtraciones", "sin confirmar").
- En el texto del post las cifras van en número: x10, 50 %, 20 dólares, 5 de diciembre.
  Como se escriben en México: coma de miles y punto decimal (661,486; 2.5 millones; 14.99 dólares).
- Un multiplicador NO es un porcentaje: "10x", "x10", "10 times" = "x10" o "diez veces más", NUNCA
  "un 10 % más". Y "de 1/137,500 a 1/13,750" es x10.
- Todo en español, salvo nombres propios. Nada de Markdown, asteriscos ni almohadillas.
- No pongas la fuente, enlaces, hashtags ni frases como "más info en…", "link en…", "mira en nuestra
  página": el post ya lo cuenta todo.

Responde SOLO con un JSON válido:
{{"titular": "...", "gancho": "...", "cuerpo": "párrafo 1\\n\\npárrafo 2", "claves": ["...", "..."],
 "pregunta": "...", "guion": "...", "destacar": "..."}}"""


_DATO_FUERTE = re.compile(
    r"(?:\bx\s?(\d{1,4})\b|\b(\d{1,4})\s?x\b|\b(\d{1,4})\s?(?:times|veces)\b|"
    r"\b(\d{1,3}(?:[.,]\d+)?)\s?(?:%|percent|por ciento)|"
    r"(?:\$|€|£)\s?(\d[\d.,]*)|\b(\d[\d.,]*)\s?(?:dollars|dólares|euros|USD|EUR)\b)", re.I)
_EN_LETRA = {v: k for k, v in _NUMEROS.items() if k in
             ("dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")}


def _datos_fuertes(texto: str) -> set[str]:
    """Multiplicadores, porcentajes y precios que aparecen en un texto (solo el número)."""
    datos = set()
    for m in _DATO_FUERTE.finditer(texto or ""):
        num = next(g for g in m.groups() if g)
        datos.add(num.rstrip(".,").replace(",", "."))
    return datos


def _faltan_datos(fuente: str, post: str) -> list[str]:
    """Datos fuertes de la parte principal del artículo que el post no menciona."""
    post_l = post.lower().replace(",", ".")
    faltan = []
    for n in sorted(_datos_fuertes(fuente)):
        n_puntos = n.replace(".", "")
        if n in post_l or (n_puntos and n_puntos in post_l.replace(".", "")):
            continue
        if _EN_LETRA.get(n, "\0") in post_l:
            continue
        faltan.append(n)
    return faltan


_PALABRA = re.compile(r"[\wÁÉÍÓÚÜÑáéíóúüñ'’]+")
_INICIO_FRASE = re.compile(r"(^|[.!?…]\s+|\n\s*|[¿¡])([a-záéíóúüñ])")


def _poco_mayusculas(texto: str) -> bool:
    letras = [c for c in texto if c.isalpha()]
    return len(letras) > 40 and sum(c.isupper() for c in letras) / len(letras) < 0.015


def _arreglar_mayusculas(texto: str, referencia: str) -> str:
    """Algunos modelos gratis responden todo en minúsculas ('undead labs llega a steam'): se recuperan
    los nombres propios tal como los escribe el artículo y la mayúscula al empezar cada frase."""
    propios = {w.lower(): w for w in (
        "PlayStation", "PS4", "PS5", "Xbox", "Nintendo", "Switch", "Steam", "PC", "Epic", "Games", "Game",
        "Pass", "Fortnite", "Minecraft", "Roblox", "Pokémon", "GTA", "Rockstar", "Twitch", "Kick", "YouTube",
        "TikTok", "Sony", "Microsoft", "Valve", "Ubisoft", "EA", "Activision", "Blizzard", "Marvel", "DC",
        "Netflix", "Discord", "Call", "Duty", "League", "Legends", "Valorant", "Zelda", "Mario")}
    propios.pop("game"); propios.pop("games")  # solo si el artículo los escribe así (Game Pass, Epic Games)
    minusculas ={w for w in _PALABRA.findall(referencia) if w.islower()}
    for m in _PALABRA.finditer(referencia):
        w = m.group()
        antes = referencia[max(0, m.start() - 2):m.start()]
        if w[0].isupper() and w.lower() not in minusculas and not re.search(r"[.!?:\n]\s*$|^$", antes):
            propios.setdefault(w.lower(), w)
    texto = _PALABRA.sub(lambda m: propios.get(m.group(), m.group()) if m.group().islower() else m.group(), texto)
    return _INICIO_FRASE.sub(lambda m: m.group(1) + m.group(2).upper(), texto)


def _multiplicador_como_porcentaje(fuente: str, post: str) -> list[str]:
    """Números que en el artículo son multiplicadores (10x, x10, 10 times, 10 veces) y en el post salen
    como porcentaje ("un 10 % más") sin que el artículo hable de ese porcentaje."""
    for palabra, n in (("tenfold", "10"), ("ten times", "10"), ("twofold", "2"), ("fivefold", "5"),
                       ("diez veces", "10"), ("cinco veces", "5"), ("doble", "2"), ("double", "2")):
        fuente = re.sub(rf"\b{palabra}\b", f"{n}x", fuente, flags=re.I)
    mult =set(re.findall(r"\b(\d{1,4})\s?x\b|\bx\s?(\d{1,4})\b|\b(\d{1,4})\s?(?:times|veces)\b", fuente, re.I))
    numeros = {next(g for g in t if g) for t in mult}
    malos = []
    for n in sorted(numeros):
        en_post = re.search(rf"\b{n}\s?(%|por ciento)", post, re.I)
        en_fuente = re.search(rf"\b{n}\s?(%|percent|por ciento)", fuente, re.I)
        if en_post and not en_fuente:
            malos.append(n)
    return malos


_EJEMPLO_GUION = ("Fortnite multiplica por diez el token. Y la duración es lo más loco. "
                  "Epic sube la probabilidad este sábado. Antes era uno entre ciento treinta y siete mil. "
                  "Ahora es uno entre trece mil setecientos. Dura solo dos horas por la tarde. "
                  "Y el token da veintiocho días de tienda gratis. ¿Lo vas a intentar este sábado?")


def guion_reel(config: dict, titular: str, hechos: str, borrador: str = "", estilo: str = "B") -> str | None:
    """Guion del reel en un paso DEDICADO (los modelos gratis cumplen mejor la longitud si solo hacen esto):
    40-52 palabras (17-21 s de voz), gancho, bucle abierto, datos y pregunta que conecta con el inicio.
    Se cuentan las palabras y se repite hasta 2 veces. None si no sale ninguno válido."""
    from . import ia_gratis
    # Estilo B (nuevo): 32-40 palabras (~18 s). Estilo A (clásico): 58-72 palabras (~25 s).
    lo, hi, tope, centro = (58, 72, 75, 65) if estilo == "A" else (44, 56, 58, 50)
    if estilo != "A":  # consejo 08/12: reels de 12-15 s (con 3,3 s vistos de media, 18 s eran demasiados)
        lo, hi = (config.get("reels") or {}).get("palabras", [lo, hi])
        tope, centro = hi + 2, (lo + hi) // 2
    sistema = f"""Escribes guiones de voz para reels de noticias de videojuegos en español latino neutro.
Reglas OBLIGATORIAS:
- ENTRE {lo} Y {hi} PALABRAS en total (cuenta las palabras). Frases de máximo {8 if estilo != "A" else 10} palabras.
- Frase 1: gancho que se entienda solo y nombre el juego, terminado en punto.
- Frase 2 (opcional): solo si los HECHOS traen un dato fuerte y concreto para el final, promételo
  diciendo QUÉ es ("Y el precio es lo mejor.", "Y el ganador no es quien crees."). Ese dato DEBE llegar
  en la penúltima frase. PROHIBIDO "Y espera al último dato" o "lo mejor viene al final": se borran.
  Si no hay dato así, no prometas nada.
- Luego {'2-3' if hi <= 32 else '3-4'} frases con datos concretos de los HECHOS (nunca inventes nada). El más fuerte, en la penúltima.
- Una de esas frases es la OPINIÓN de Radar Gamer en primera persona del plural, corta y honesta
  (ej. "Para nosotros, esto pinta enorme.", "Nos huele a retraso."), sin inventar datos.
- Última frase: pregunta muy corta a la comunidad que enlace con la primera frase.
- Números escritos con letras ("diez", "GTA seis"). Ortografía perfecta, con todas las tildes.
- Sin emojis, hashtags ni comillas.
Ejemplo de estilo (46 palabras; ajusta la longitud a {lo}-{hi}): "{_EJEMPLO_GUION}"
Responde SOLO con el guion, sin nada más."""
    usuario = f"TITULAR: {titular}\n\nHECHOS:\n{hechos[:2500]}" + (f"\n\nBorrador (demasiado corto o largo):\n{borrador}" if borrador else "")
    mejor = None
    for _ in range(3):
        texto = ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                               config, json_mode=False, max_tokens=400, temperature=0.6, etiqueta="Guion del reel")
        if not texto:
            break
        texto = " ".join(texto.replace("*", "").strip().strip('"“”').split())
        n = len(texto.split())
        if mejor is None or abs(n - centro) < abs(len(mejor.split()) - centro):
            mejor = texto
        texto = sin_promesa_vacia(texto)
        n = len(texto.split())
        if lo <= n <= tope:
            return texto
        usuario += f"\n\nTu guion tenía {n} palabras. Tiene que tener ENTRE {lo} Y {hi}. Escríbelo otra vez."
    return mejor if mejor and len(mejor.split()) >= min(30, lo - 4) else None


# Promesas vacías: el bot las metía en casi todos los reels y muchas veces no llegaba ningún dato
_PROMESA_VACIA = re.compile(
    r"[^.!?¿¡]*\b(espera (al|el|hasta el) (último|final)|(último|ultimo) dato|lo mejor (viene|llega|está) al final|"
    r"quédate hasta el final|no te vayas)\b[^.!?]*[.!?]\s*", re.I)


def sin_promesa_vacia(guion: str) -> str:
    """Quita del guion las frases tipo "Y espera al último dato." (watchbait: Meta reduce el alcance de
    los vídeos que retienen información o prometen algo que no dan)."""
    limpio = " ".join(_PROMESA_VACIA.sub(" ", guion or "").split())
    if limpio != " ".join((guion or "").split()):
        print("[info] Guion: se quita una promesa vacía ('espera al último dato').")
    return limpio


TIPOS_APERTURA = ("pregunta", "dato", "visual")


def aperturas_reel(config: dict, titular: str, hechos: str, guion: str) -> dict[str, str]:
    """Regla de los 3 primeros segundos: 3 variantes de la PRIMERA frase del guion (pregunta directa, dato
    fuerte, frase visual corta). El bot las va turnando y apunta cuál usó, para ver en el informe cuál
    retiene más. {} si la IA no responde (se queda la frase original)."""
    import json as _json

    from . import ia_gratis
    sistema = """Escribes la PRIMERA frase de un reel de noticias de videojuegos (la que decide si la gente se
queda los 3 primeros segundos). Español latino neutro, ortografía perfecta con tildes.
Da 3 variantes, cada una de MÁXIMO 8 palabras, que nombren el juego o protagonista y usen SOLO datos de
los HECHOS (nunca inventes):
- "pregunta": pregunta directa al espectador que pique la curiosidad. Ej.: "¿Sabías que GTA seis esconde a Messi?"
- "dato": la afirmación o cifra más fuerte de la noticia. Ej.: "GTA seis ya vendió más que Zelda."
- "visual": frase muy corta (3-5 palabras), como un corte rápido. Ej.: "Mira esto en GTA seis."
Números escritos con letras (la voz los lee). Sin emojis, comillas ni hashtags.
Responde SOLO un JSON: {"pregunta": "...", "dato": "...", "visual": "..."}"""
    usuario = f"TITULAR: {titular}\n\nHECHOS:\n{hechos[:2000]}\n\nGUION ACTUAL:\n{guion}"
    texto = ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                           config, json_mode=True, max_tokens=300, temperature=0.7, etiqueta="Ganchos del reel")
    try:
        datos = _json.loads(texto[texto.find("{"):texto.rfind("}") + 1]) if texto else {}
    except ValueError:
        return {}
    res = {}
    for tipo in TIPOS_APERTURA:
        frase = " ".join(str(datos.get(tipo) or "").replace('"', "").replace("*", "").split())
        if 2 <= len(frase.split()) <= 9:
            if frase[-1] not in ".?!":
                frase += "."
            if frase.endswith("?") and "¿" not in frase:  # "Sabías que…?" → "¿Sabías que…?"
                frase = "¿" + frase[0].upper() + frase[1:]
            res[tipo] = frase
    return res


def _afinar(config: dict, datos: dict, noticia: Noticia) -> dict:
    """Reescribe el post con el artículo completo. Si algo falla, se queda el borrador."""
    from . import articulo, ia_gratis

    texto = articulo.texto_completo(noticia.url)
    if len(texto) < 400:
        print("[info] Artículo completo no disponible: se queda el texto hecho con el resumen.")
        return datos
    print(f"[info] Artículo completo leído ({len(texto)} caracteres): se redacta la noticia entera.")
    borrador = {k: datos.get(k) for k in ("titular", "gancho", "cuerpo", "pregunta", "guion", "destacar")}
    # Probabilidades "1 in 137,500" → "1 in 13,750": el multiplicador (x10) es EL dato que engancha,
    # pero el artículo no siempre lo escribe: se calcula aquí y se le da hecho a la IA
    pista = ""
    odds = sorted({int(x.replace(",", "").replace(".", "").replace(" ", ""))
                   for x in re.findall(r"\b1\s?(?:in|en|/|de cada|entre)\s?(\d[\d,. ]{0,9}\d)", texto)} - {0})
    habla_de_suerte = re.search(r"\b(odds|drop rate|chance|probabilidad|posibilidad)", texto, re.I)
    if habla_de_suerte and len(odds) == 2 and odds[-1] / odds[0] >= 2:
        factor = odds[-1] / odds[0]
        factor_txt = f"{factor:.0f}" if abs(factor - round(factor)) < 0.05 else f"{factor:.1f}"
        pista = (f"\n\nDATO CLAVE CALCULADO: la probabilidad pasa de 1 entre {odds[-1]:,} a 1 entre "
                 f"{odds[0]:,}: es x{factor_txt} ({factor_txt} veces más). Ponlo en el titular o el gancho "
                 f"como 'x{factor_txt}'.")
        print(f"[info] Multiplicador calculado del artículo: x{factor_txt}.")
    mensajes = [
        {"role": "system", "content": _system_afinar(config)},
        {"role": "user", "content": (
            f"Título original: {noticia.titulo}\nFuente: {noticia.fuente}\n\n"
            f"ARTÍCULO COMPLETO:\n{texto}\n\n"
            f"BORRADOR (hecho solo con el resumen, mejóralo):\n{json.dumps(borrador, ensure_ascii=False)}"
            f"{pista}")},
    ]
    # Datos fuertes de lo principal (título, entradilla y comienzo del artículo, no de la barra lateral)
    principal = f"{noticia.titulo} {noticia.resumen} {texto[:1800]}"
    pedido: set[str] = set()  # cada tipo de corrección se pide como mucho una vez
    for intento in range(4):
        respuesta = ia_gratis.chat(mensajes, config, json_mode=True, max_tokens=2000, temperature=0.5,
                                   etiqueta="Redactor (artículo completo)")
        if respuesta is None:
            return datos
        try:
            r = json.loads(respuesta[respuesta.find("{"):respuesta.rfind("}") + 1])
        except ValueError:
            continue
        if not (str(r.get("titular") or "").strip() and str(r.get("cuerpo") or "").strip()):
            continue
        claves = [c for c in (r.get("claves") or []) if isinstance(c, str) and c.strip()][:4]
        todo = " ".join(str(r.get(k) or "") for k in ("titular", "gancho", "cuerpo")) + " " + " ".join(claves)
        faltan = _faltan_datos(principal, todo)
        n_guion = len(str(r.get("guion") or "").split())
        if False:  # la longitud del guion la garantiza guion_reel() justo antes de montar el reel
            # Un reel de 12 s no puede llegar a los 15 s de reproducción media que pide Meta; uno de 30 se abandona
            print(f"[info] El guion tiene {n_guion} palabras (objetivo 40-52); se pide rehacerlo.")
            mensajes += [{"role": "assistant", "content": respuesta},
                         {"role": "user", "content": (
                             f"El guion tiene {n_guion} palabras y debe tener ENTRE 40 Y 52 (17-21 segundos de voz). "
                             "Reescríbelo con la misma estructura: gancho, bucle abierto que promete un dato concreto, "
                             "2-3 frases con datos (el dato prometido DE VERDAD en la penúltima) y la pregunta final. "
                             "Frases de máx. 8 palabras. Devuelve el JSON completo.")}]
            continue
        mal_pct = _multiplicador_como_porcentaje(f"{principal} {texto}", f"{todo} {r.get('guion') or ''}")
        if mal_pct and "pct" not in pedido:
            pedido.add("pct")
            print(f"[info] El post convirtió un multiplicador en porcentaje ({', '.join(mal_pct)}); se corrige.")
            mensajes += [{"role": "assistant", "content": respuesta},
                         {"role": "user", "content": (
                             "ERROR GRAVE: en el artículo " + ", ".join(f"'x{n}' significa {n} VECES más, no un "
                                                                      f"{n} %" for n in mal_pct)
                             + ". Corrige TODO el texto (titular, gancho, cuerpo, claves y guion) para decir "
                               "'x" + mal_pct[0] + "' o 'diez veces más' según corresponda. Devuelve el JSON completo.")}]
            continue
        if faltan and "faltan" not in pedido:
            pedido.add("faltan")
            print(f"[info] Al post le faltan datos clave del artículo ({', '.join(faltan)}); se pide incluirlos.")
            mensajes += [{"role": "assistant", "content": respuesta},
                         {"role": "user", "content": (
                             f"Te faltan estos datos del artículo: {', '.join(faltan)}. Inclúyelos con su "
                             "significado exacto (en el titular, el gancho, el cuerpo o las claves) si son "
                             "parte de la noticia principal; si son de otra cosa, ignóralos. Devuelve el JSON completo.")}]
            continue
        if _poco_mayusculas(" ".join(str(r.get(k) or "") for k in ("gancho", "cuerpo", "guion"))):
            print("[info] La IA escribió en minúsculas: se corrigen nombres propios e inicios de frase.")
            ref = f"{noticia.titulo}\n{texto}\n{datos.get('titular', '')}"
            for k in ("titular", "gancho", "cuerpo", "pregunta", "guion", "destacar"):
                if isinstance(r.get(k), str):
                    r[k] = _arreglar_mayusculas(r[k], ref)
            claves = [_arreglar_mayusculas(c, ref) for c in claves]
        nuevo = dict(datos)
        for k in ("titular", "gancho", "cuerpo", "pregunta", "guion", "destacar"):
            if str(r.get(k) or "").strip():
                nuevo[k] = r[k]
        nuevo["claves"] = claves
        return nuevo
    return datos


def redactar(config: dict, candidatas: list[Noticia], ya_publicados: list[str]) -> dict | None:
    """Devuelve dict con la noticia elegida y el texto, o None si no hay nada que publicar."""
    proveedor = proveedor_activo(config)
    if proveedor == "claude":
        print("[info] IA usada: Claude (Anthropic)")
        datos = _pedir_claude(config, candidatas, ya_publicados)
    elif proveedor in PROVEEDORES_GRATIS or proveedor in ("cerebras", "openrouter"):
        print("[info] IA usada: gratis (Groq y, si se agota, otros modelos/servicios gratis)")
        datos = _pedir_gratis(proveedor, config, candidatas, ya_publicados)
    else:
        raise RuntimeError(f"Proveedor de IA desconocido en config.yaml: {proveedor!r}")
    if datos is None:
        return None
    print(f"[info] IA: {datos['decision']} — {datos['motivo']}")

    if datos["decision"] != "publicar" or not (0 <= datos["indice"] < len(candidatas)):
        return None
    return _construir(config, datos, candidatas[datos["indice"]])


def completar(config: dict, post: dict) -> dict:
    """2º paso, solo para la noticia DEFINITIVA (ya pasó los filtros de tema repetido, geek y foto):
    se lee el artículo entero y se reescribe el post con la noticia completa y todos sus datos
    (x10, fechas, precios…). Si algo falla, se queda el post tal cual."""
    if not config.get("redaccion", {}).get("articulo_completo", True) or "_datos" not in post:
        return post
    datos = _afinar(config, post["_datos"], post["noticia"])
    if datos is post["_datos"]:
        return post
    return _construir(config, datos, post["noticia"]) or post


_CIFRA = re.compile(r"(?<![\w.,])\d[\d.,]*\d(?![\w])")


def cifras_mx(texto: str) -> str:
    """Cifras al estilo de México: '661.486' → '661,486', '2,5 millones' → '2.5 millones',
    '1.234,56' → '1,234.56'. Lo que no es claramente una cifra (horas 15.30, versiones 1.2.3) no se toca."""
    def _fmt(m):
        t = m.group()
        if t[-1] in ".,":
            return t
        if "." in t and "," in t:
            if t.rfind(",") > t.rfind(".") and re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", t):
                return t.replace(".", "#").replace(",", ".").replace("#", ",")
            return t
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            return t.replace(".", ",")
        if re.fullmatch(r"\d+,\d{1,2}", t):
            return t.replace(",", ".")
        return t
    return _CIFRA.sub(_fmt, texto or "")


def _repite(clave: str, texto: str) -> bool:
    """La clave ya está dicha en el texto (60 % o más de sus palabras aparecen)."""
    palabras = [p for p in re.findall(r"\w+", clave.lower()) if len(p) > 3 or p.isdigit()]
    texto_l = set(re.findall(r"\w+", texto.lower()))
    return bool(palabras) and sum(p in texto_l for p in palabras) / len(palabras) >= 0.6


def _construir(config: dict, datos: dict, noticia: Noticia) -> dict | None:
    # Paréntesis en el titular de la imagen = texto recargado ("(de 0,0007273 % a 0,007273 %)"): fuera
    titular = cifras_mx(_limpiar_linea(re.sub(r"\s*\([^)]*\)", "", str(datos["titular"]))))
    cuerpo = "\n\n".join(" ".join(p.replace("*", "").split())
                         for p in str(datos["cuerpo"]).split("\n") if p.strip())
    if not titular or not cuerpo:
        print("[aviso] La IA devolvió un titular o texto vacío; se salta esta ejecución.")
        return None
    # Candado de rumores (consejo 10/12): el 10/12 salieron "Game Pass recibe el remake de KOTOR" y
    # "Kingdom Hearts 4 revela su tráiler" cuando la fuente hablaba de una FILTRACIÓN. Si la fuente lo
    # marca como no confirmado, la etiqueta y el titular lo dicen sí o sí.
    fuente_txt = f"{noticia.titulo} {noticia.resumen or ''}".lower()
    if _RUMOR_FUENTE.search(fuente_txt) and not _RUMOR_TITULAR.search(titular.lower()):
        filtracion = re.search(r"leak|filtra", fuente_txt)
        datos = dict(datos, etiqueta="FILTRACIÓN" if filtracion else "RUMOR")
        titular = f"{'FILTRACIÓN' if filtracion else 'RUMOR'}: {titular}"
        cuerpo = f"⚠️ Aún no está confirmado oficialmente.\n\n{cuerpo}"
        print(f"[info] Candado de rumores: la fuente no lo confirma → «{titular}»")

    hashtags = []
    for h in list(datos["hashtags"]) + config["publicacion"].get("hashtags_fijos", []):
        h = _arreglar_hashtag(h)
        if len(h) > 1 and h.lower() not in {x.lower() for x in hashtags}:
            hashtags.append(h)

    # Formato fijo del post, con saltos de línea para que se lea bien en el muro
    emoji = str(datos["emoji"]).strip()[:4] or config["pagina"].get("emoji", "🎮")
    # El titular ya va en la imagen: el texto empieza con un gancho distinto (si la IA lo da)
    gancho = _limpiar_linea(datos.get("gancho") or "")
    if not gancho or _limpiar_linea(gancho).lower() == titular.lower():
        gancho = titular
    gancho = gancho[0].upper() + gancho[1:]  # la IA a veces empieza en minúscula
    partes = [f"{emoji} {gancho}", cuerpo]
    claves = [_limpiar_linea(c).lstrip("-•▪️✅ ").strip() for c in datos.get("claves") or []]
    # Fuera las claves sueltas sin frase ("10x") y las que repiten lo que ya dice el texto
    claves = [c for c in claves if len(c.split()) >= 3 and not _repite(c, f"{gancho} {cuerpo}")]
    if claves:
        partes.append("\n".join(f"▪️ {c}" for c in claves))
    pregunta = _limpiar_linea(datos["pregunta"])
    if pregunta:
        partes.append(f"👉 {pregunta}")
    partes.append(f"📰 Fuente: {noticia.fuente}")
    partes.append(" ".join(hashtags))

    return {
        "noticia": noticia,
        "titular": titular,
        "etiqueta": datos["etiqueta"],
        "video": datos.get("video") in (True, "true", "True", 1),
        "musica": str(datos.get("musica") or "").lower(),
        "destacar": [_limpiar_linea(datos.get("destacar") or "")] if (datos.get("destacar") or "").strip() else [],
        "mensaje": cifras_mx("\n\n".join(partes)),
        "categoria": "geek" if str(datos.get("categoria", "")).lower() == "geek" else "gaming",
        "guion": sin_promesa_vacia(str(datos.get("guion") or "").replace("*", "")),
        "_datos": datos,
    }


_RUMOR_FUENTE = re.compile(
    r"\b(leak|leaks|leaked|leaker|reportedly|rumou?r|rumou?rs|rumou?red|allegedly|seemingly|appears to|"
    r"insider|unconfirmed|datamine|dataminer|filtra\w*|rumor\w*|supuestamente|sin confirmar)\b")
_RUMOR_TITULAR = re.compile(r"rumor|filtra|según|sin confirmar|podría|apunta|supuest|¿")


def _limpiar_linea(texto) -> str:
    """Una sola línea, sin Markdown ni comillas sobrantes."""
    texto = " ".join(str(texto).replace("*", "").replace("#", "").split())
    return texto.strip(" \"'“”")
