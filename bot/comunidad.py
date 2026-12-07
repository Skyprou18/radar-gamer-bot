"""Community manager automático: contesta los comentarios como lo haría la persona que lleva la página.

En cada ejecución (antes de publicar) mira los comentarios NUEVOS de los últimos posts en Facebook e
Instagram y, con UNA sola llamada a la IA gratis para todos, decide qué hacer con cada uno:
- "responder": una respuesta corta y natural, con la personalidad de la página (config → comunidad).
- "like": solo un "me gusta" (emojis, "jaja", etiquetas a amigos… no hace falta contestar todo).
- "ocultar": spam, estafas, insultos a otras personas, odio o contenido sexual (se oculta, no se borra).
- "nada": lo deja para ti (propuestas de colaboración, quejas serias, preguntas sobre si es un bot…).
Todo queda apuntado en ultima_comunidad.txt (se ve en "Artifacts" de cada ejecución).
En modo prueba solo enseña lo que haría, sin tocar nada.

Permisos que necesita el token de la página: pages_read_user_content, pages_manage_engagement
(y instagram_manage_comments para Instagram).
"""
from __future__ import annotations

import json
import os
import random
import re
import time

import requests

from . import facebook, pagina

REGLAS = """Eres quien lleva la página de Facebook "{nombre}" y contestas los comentarios de tus seguidores.
Personalidad de la página: {persona}

Cómo suenan tus respuestas (MUY importante: tienen que parecer de una persona real, no de una IA):
- Cortas: casi siempre 1 frase, como mucho 2. Lo normal en un comentario de Facebook: 3-15 palabras.
- Habla como la gente en los comentarios: natural, directo, con chispa. Puedes empezar en minúscula.
- Copia la energía del comentario: si bromea, bromea; si pregunta en serio, contesta en serio.
- Como mucho 1 emoji, y muchas veces ninguno. Nada de hashtags ni de signos de exclamación en cada frase.
- PROHIBIDO sonar a IA o a atención al cliente: nada de "¡Gracias por tu comentario!", "¡Qué buena
  pregunta!", "Entiendo tu punto", "¡Claro que sí!", "Estimado/a", "No dudes en…", "¡Excelente aporte!",
  ni repetir lo que dijo la persona. Nunca expliques que eres una IA ni hables de "como modelo".
- No repitas la misma respuesta ni el mismo arranque en dos comentarios.
- DATOS: solo puedes usar lo que dice el texto del post que aparece junto al comentario. Si preguntan algo
  que el post no explica (por qué pesa tanto, cuándo sale, cuánto cuesta…), NO te lo inventes ni lo
  "deduzcas": di con naturalidad que aún no se sabe / no lo han explicado, o devuelve la pregunta
  ("buena duda, ¿tú qué crees?"). Una respuesta inventada hace perder credibilidad a la página.
- SARCASMO / VACILE: úsalo solo cuando el PROPIO comentario lo pide, porque esa persona ya está en modo
  broma: troleos y piques de consolas ("XboGOD ganando a g4ystation"), "primero", quejas exageradas a
  propósito, comentarios irónicos, preguntas en broma, fanboyismo intenso. Ahí un vacile ingenioso y sin
  insultar funciona (ej. "qué bonito es tener fe 💀"). NUNCA con: preguntas sinceras, gente nueva que
  pregunta algo de verdad, alguien molesto o triste, críticas serias, o si dudas: en esos casos, normal.
  Como mucho 1 de cada 4 respuestas con sarcasmo. Se vacila la situación o el argumento, jamás a la
  persona (nada de su físico, inteligencia, edad, país o forma de escribir).
- Comentarios marcados [CERCANA]: es alguien muy cercano a la página. Contéstale SIEMPRE ("responder"),
  con el mismo estilo que a todos pero un pelín más de cariño y complicidad (una broma amable, un emoji
  de más). Que NO se note ninguna relación personal: nada de "amor", "cariño", "mi vida" ni trato especial
  evidente; para los demás tiene que parecer una seguidora más a la que la página le cae bien.
- No hables como si fueras un jugador con vida propia ("ya me preparo para mi partida"): eres la página.
- Nunca prometas nada (sorteos, regalos, mensajes privados, "te avisamos") ni pidas datos personales.

Qué hacer con cada comentario ("accion"):
- "responder": preguntas, opiniones con algo que contestar, bromas que se prestan a seguir el juego,
  críticas razonables a la página (con calma y sin ponerte a la defensiva).
- "like": comentarios que no necesitan respuesta: solo emojis, "jaja", "amén", etiquetar a un amigo,
  "qué bueno", saludos. No contestes a todo: una página real no lo hace.
- "ocultar": spam, enlaces sospechosos, estafas ("gana dinero", "escríbeme al privado"), insultos o
  acoso a otras personas, odio, contenido sexual. Una crítica a la página NO se oculta.
- "nada": cosas que debe ver un humano: propuestas de colaboración o negocio, quejas serias, temas
  legales, alguien que pregunta si eres un bot o una IA (no lo niegues: déjalo para el humano),
  o comentarios que no entiendes. Explica el motivo en "nota".
- Si alguien parece estar pasando por algo muy duro (duelo, enfermedad, crisis, pensamientos de hacerse
  daño): "responder" con calidez y respeto, sin bromas; si habla de hacerse daño, anímale a buscar ayuda
  ahora mismo (un ser querido o la línea de emergencias de su país) y pon "nota": "URGENTE".
{extra}
Ejemplos del estilo de esta página (comentario → respuesta):
{ejemplos}

Responde SOLO con JSON: {{"acciones": [{{"id": "id del comentario", "accion": "responder|like|ocultar|nada",
"texto": "respuesta (solo si accion=responder)", "nota": "motivo breve (para el registro)"}}]}}
Incluye TODOS los comentarios de la lista, una entrada por id."""


# ------------------------------------------------------------------ leer comentarios
class SinPermiso(RuntimeError):
    pass


def _get(ruta: str, params: dict) -> dict:
    r = requests.get(f"{facebook.BASE}/{ruta}", params=params, timeout=30).json()
    if "error" in r:
        err = r["error"]
        # Solo es "falta permiso" con los códigos de permiso de Facebook (10, 200-299). El código 100
        # ("objeto no existe o no se puede cargar") es de UNA publicación: no debe apagar el community manager.
        codigo = err.get("code")
        if codigo in (3, 10) or (isinstance(codigo, int) and 200 <= codigo <= 299):
            raise SinPermiso(err.get("message", ""))
        raise facebook.FacebookError(err.get("message", str(err)))
    return r


_reels_pagina: dict[str, str] | None = None


def _video_de_reel(post_id: str, page_id: str, token: str) -> str | None:
    """Id del VÍDEO de un Reel a partir del id de post que se guardó al publicarlo (None si no es un Reel)."""
    global _reels_pagina
    if _reels_pagina is None:
        _reels_pagina = {}
        try:
            r = _get(f"{page_id}/video_reels", {"fields": "id,post_id", "limit": 50, "access_token": token})
            for v in r.get("data", []):
                if v.get("post_id"):
                    _reels_pagina[str(v["post_id"]).split("_")[-1]] = str(v["id"])
                _reels_pagina[str(v["id"])] = str(v["id"])
        except Exception as exc:
            print(f"[aviso] Community manager: no se pudo leer la lista de Reels ({str(exc)[:100]}).")
    return _reels_pagina.get(post_id.split("_")[-1])


def _comentarios_facebook(obj_id: str, page_id: str, token: str, desde: float) -> list[dict]:
    campos = "id,message,created_time,from{id,name},parent{id,message,from{id,name}}"
    params = {"fields": campos, "filter": "stream", "order": "reverse_chronological", "limit": 50,
              "access_token": token}
    # Los posts se guardan como "<página>_<post>"; los Reels, con el id suelto, que según el caso Facebook
    # acepta tal cual (vídeo) o solo con el prefijo de la página (post). Se prueban las dos formas.
    opciones = [obj_id] if "_" in obj_id else [obj_id, f"{page_id}_{obj_id}"]
    video = _video_de_reel(obj_id, page_id, token)  # en los Reels, los comentarios cuelgan del VÍDEO
    if video:
        opciones.insert(0, video)
    r, ultimo_error = None, None
    for objeto in opciones:
        try:
            r = _get(f"{objeto}/comments", params)
            break
        except facebook.FacebookError as exc:
            ultimo_error = exc
    if r is None:
        raise ultimo_error
    res = []
    for c in r.get("data", []):
        autor = c.get("from") or {}
        if autor.get("id") == page_id or not (c.get("message") or "").strip():
            continue  # los comentarios de la propia página y las fotos/stickers sin texto no se contestan
        if _ts(c.get("created_time")) < desde:
            continue
        padre = c.get("parent") or {}
        contexto = ""
        if padre:
            quien = "la página" if (padre.get("from") or {}).get("id") == page_id else "otra persona"
            contexto = f"(responde a {quien}: \"{(padre.get('message') or '')[:160]}\")"
        res.append({"id": c["id"], "red": "facebook", "texto": c["message"][:500], "contexto": contexto,
                    "autor": (autor.get("name") or "").split(" ")[0], "nombre": autor.get("name") or ""})
    return res


def _comentarios_instagram(media_id: str, usuario_propio: str, token: str, desde: float) -> list[dict]:
    r = _get(f"{media_id}/comments", {"fields": "id,text,username,timestamp,replies{id,text,username,timestamp}",
                                      "limit": 50, "access_token": token})
    res = []
    for c in r.get("data", []):
        hilo = [(c, "")] + [(h, f"(responde a un comentario: \"{(c.get('text') or '')[:160]}\")")
                            for h in (c.get("replies") or {}).get("data", [])]
        for com, contexto in hilo:
            if com.get("username") == usuario_propio or not (com.get("text") or "").strip():
                continue
            if _ts(com.get("timestamp")) < desde:
                continue
            res.append({"id": com["id"], "red": "instagram", "texto": com["text"][:500], "contexto": contexto,
                        "autor": com.get("username", "")})
    return res


def _ts(fecha: str | None) -> float:
    try:
        return time.mktime(time.strptime((fecha or "")[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except ValueError:
        return 0.0


# ------------------------------------------------------------------ decidir con la IA (1 llamada)
def _pedir_ia(config: dict, sistema: str, usuario: str) -> dict | None:
    """Una llamada a la IA gratis (con respaldo automático si un modelo llega a su límite)."""
    from . import ia_gratis

    texto = ia_gratis.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                           config, json_mode=True, max_tokens=3000, temperature=0.9, etiqueta="Comunidad")
    if not texto:
        return None
    try:
        return json.loads(texto[texto.find("{"): texto.rfind("}") + 1])
    except ValueError:
        return None


def _prompt(config: dict) -> str:
    c = config.get("comunidad") or {}
    ejemplos = "\n".join(f"- \"{e['comentario']}\" → \"{e['respuesta']}\"" for e in c.get("ejemplos", [])
                         if isinstance(e, dict) and e.get("comentario"))
    return REGLAS.format(nombre=config["pagina"]["nombre"], persona=(c.get("persona") or "").strip(),
                         extra=(c.get("reglas_extra") or "").strip(), ejemplos=ejemplos or "(sin ejemplos)")


# ------------------------------------------------------------------ actuar
def _responder(com: dict, texto: str, token: str) -> None:
    if com["red"] == "facebook":
        facebook._post(f"{com['id']}/comments", {"message": texto, "access_token": token})
    else:
        facebook._post(f"{com['id']}/replies", {"message": texto, "access_token": token})


def _like(com: dict, token: str) -> None:
    if com["red"] == "facebook":  # Instagram no permite dar "me gusta" a comentarios por la API
        facebook._post(f"{com['id']}/likes", {"access_token": token})


def _ocultar(com: dict, token: str) -> None:
    clave = "is_hidden" if com["red"] == "facebook" else "hide"
    facebook._post(com["id"], {clave: "true", "access_token": token})


def atender(config: dict, estado: dict, prueba: bool = False) -> int:
    """Atiende los comentarios nuevos. Devuelve cuántos atendió."""
    c = config.get("comunidad") or {}
    if not c.get("activa", False):
        return 0
    try:
        page_id, token = facebook._credenciales()
    except facebook.FacebookError:
        return 0
    dias = float(c.get("dias", 3))
    desde = time.time() - dias * 86400
    vistos = set(estado.setdefault("comentarios_vistos", []))
    posts = [p for p in estado["publicadas"][-int(c.get("posts", 12)):]
             if p.get("ts", 0) >= desde and not str(p.get("facebook_id") or "").startswith("historia:")]
    # También los posts que el administrador publica o comparte a mano (memes, avisos…): no están en
    # estado.json, pero sus comentarios merecen respuesta igual
    if c.get("posts_manuales", True):
        try:
            del_bot = {str(p.get("facebook_id") or "").split("_")[-1] for p in estado["publicadas"]}
            feed = _get(f"{page_id}/posts", {"fields": "id,message,created_time", "since": int(desde),
                                               "limit": 100, "access_token": token}).get("data", [])
            for f in feed:
                if f["id"].split("_")[-1] not in del_bot:
                    texto = " ".join((f.get("message") or "").split())
                    posts.append({"facebook_id": f["id"], "titular": texto[:90] or "publicación compartida",
                                  "manual": True})
        except Exception as exc:
            print(f"[aviso] Community manager: no se pudieron leer los posts manuales ({str(exc)[:100]}).")

    usuario_ig = None
    pendientes, por_post = [], {}
    try:
        for p in posts:
            nuevos = []
            if p.get("facebook_id"):
                try:  # un post problemático no debe dejar sin respuesta a todos los demás
                    nuevos += _comentarios_facebook(str(p["facebook_id"]), page_id, token, desde)
                except facebook.FacebookError as exc:
                    print(f"[aviso] Community manager: no se pudieron leer los comentarios de "
                          f"{p['facebook_id']} ({str(exc)[:120]}).")
            if p.get("instagram_id") and c.get("instagram", True):
                if usuario_ig is None:
                    from . import instagram
                    ig = instagram.cuenta()
                    usuario_ig = _get(ig, {"fields": "username", "access_token": token}).get("username", "") if ig else ""
                try:
                    nuevos += _comentarios_instagram(str(p["instagram_id"]), usuario_ig, token, desde)
                except SinPermiso:
                    print("[aviso] Community manager: falta el permiso instagram_manage_comments; solo Facebook.")
                    c["instagram"] = False
                except facebook.FacebookError as exc:  # p. ej. una publicación borrada a mano
                    print(f"[aviso] Community manager: no se pudieron leer los comentarios de Instagram "
                          f"{p['instagram_id']} ({str(exc)[:100]}).")
            for com in nuevos:
                if com["id"] not in vistos:
                    com["post"] = p.get("titular", "")
                    pendientes.append(com)
                    por_post[com["id"]] = p
    except SinPermiso as exc:
        print("[aviso] Community manager: el token de la página no tiene permiso para leer o contestar "
              "comentarios (hay que añadirle pages_read_user_content y pages_manage_engagement). "
              f"Detalle: {exc}")
        return 0

    if not pendientes:
        print("[info] Community manager: no hay comentarios nuevos.")
        return 0
    maximo = int(c.get("max_por_ejecucion", 15))
    unicos = {}
    for com in pendientes:  # un Reel puede leerse por su id de vídeo y por su id de post
        unicos.setdefault(com["id"], com)
    pendientes = list(unicos.values())[:maximo]
    # El texto COMPLETO del post (no solo el titular): así la IA contesta con los datos reales de la noticia
    # en vez de inventarlos ("¿por qué pesa tanto?" → lo que dice el post, o que no se sabe)
    textos_post: dict[str, str] = {}
    for com in pendientes:
        fid = str(por_post[com["id"]].get("facebook_id") or "")
        if fid and fid not in textos_post:
            try:
                obj = fid if "_" in fid else f"{page_id}_{fid}"
                textos_post[fid] = " ".join((_get(obj, {"fields": "message", "access_token": token})
                                             .get("message") or "").split())
            except Exception:
                textos_post[fid] = ""
        if textos_post.get(fid):
            com["post"] = textos_post[fid][:700]

    # Personas cercanas a la página (config comunidad.cercanos): se les contesta SIEMPRE, con un poco más de
    # cariño. Ojo: Facebook solo da el nombre de quien comenta si esa persona tiene un rol en la app de Meta.
    # Los nombres van en el secreto CERCANOS (separados por comas): así no quedan escritos en el código
    nombres = list(c.get("cercanos", [])) + os.environ.get("CERCANOS", "").split(",")
    cercanos = [" ".join(str(n).lower().split()) for n in nombres if str(n).strip()]
    for com in pendientes:
        nombre = " ".join(str(com.get("nombre") or com.get("autor") or "").lower().split())
        com["cercana"] = bool(nombre) and any(n == nombre or n in nombre or nombre in n for n in cercanos)

    lista = "\n".join(f"- id={x['id']} | post: \"{x['post'][:700]}\" | {x['autor'] or 'alguien'}"
                      f"{' [CERCANA]' if x['cercana'] else ''} dice: \"{x['texto']}\" {x['contexto']}"
                      for x in pendientes)
    datos = _pedir_ia(config, _prompt(config), f"Comentarios nuevos:\n{lista}")
    if not datos:
        print("[aviso] Community manager: la IA no respondió; se intentará en la próxima ejecución.")
        return 0
    decisiones = {str(a.get("id")): a for a in datos.get("acciones", []) if isinstance(a, dict)}

    informe = [f"💬 COMMUNITY MANAGER — {config['pagina']['nombre']} — "
               + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()) + (" (PRUEBA: no se publicó nada)" if prueba else ""), ""]
    hechos = 0
    for com in pendientes:
        d = decisiones.get(com["id"])
        if not d:
            continue
        accion = str(d.get("accion", "nada")).lower()
        texto = " ".join(str(d.get("texto") or "").split())[:300]
        if accion == "responder" and texto:
            # Cifras que no salen ni en el post ni en el comentario = dato inventado: mejor solo "me gusta"
            conocidas = set(re.findall(r"\d+", f"{com['post']} {com['texto']}"))
            inventadas = [n for n in re.findall(r"\d+", texto) if n not in conocidas]
            if inventadas:
                d["nota"] = f"respuesta descartada: cifra que no está en el post ({', '.join(inventadas)})"
                accion, texto = "like", ""
        # Que parezca una persona y no un bot: no se contesta a todo. Las preguntas se contestan casi
        # siempre; las opiniones y bromas, solo a veces; y no todo se lleva "me gusta".
        if com["cercana"]:
            if accion != "responder" or not texto:
                accion = "like"
        elif accion == "responder" and texto:
            prob = float(c.get("prob_respuesta_pregunta", 0.75) if "?" in com["texto"]
                         else c.get("prob_respuesta", 0.35))
            # Posts de conversación (debate, nostalgia, ofertas): existen para conversar → se contesta todo
            # (consejo 07/12/2026: un comentario sin respuesta muere; con respuesta, el hilo crece)
            if str(por_post[com["id"]].get("formato") or "").startswith("conversacion"):
                prob = float(c.get("prob_conversacion", 1.0))
            if random.random() > prob:
                accion, texto = ("like" if random.random() < 0.7 else "nada"), ""
                d["nota"] = "sin respuesta a propósito (para que se vea natural)"
        elif accion == "like" and random.random() < float(c.get("prob_sin_like", 0.25)):
            accion = "nada"
            d["nota"] = "sin me gusta a propósito (para que se vea natural)"
        linea =f"[{com['red']}] {com['autor']}: \"{com['texto'][:120]}\"\n   → {accion.upper()}"
        linea += f": \"{texto}\"" if accion == "responder" and texto else ""
        linea += f"  ({d['nota']})" if d.get("nota") else ""
        informe.append(linea)
        print(f"[info] Comentario {linea}")
        if prueba:
            continue
        try:
            if accion == "responder" and texto:
                _like(com, token)
                _responder(com, texto, token)
            elif accion == "like":
                _like(com, token)
            elif accion == "ocultar":
                _ocultar(com, token)
        except facebook.FacebookError as exc:
            if "permission" in str(exc).lower() or "code=200" in str(exc) or "code=10" in str(exc):
                print("[aviso] Community manager: el token no tiene permiso para contestar "
                      "(falta pages_manage_engagement). No se sigue.")
                break
            print(f"[aviso] No se pudo atender el comentario {com['id']} ({exc}).")
            continue
        estado["comentarios_vistos"].append(com["id"])
        hechos += 1

    try:
        (pagina.datos_dir() / "ultima_comunidad.txt").write_text("\n".join(informe) + "\n", encoding="utf-8")
    except OSError:
        pass
    if hechos and not prueba:  # se guarda ya: así nunca se contesta dos veces el mismo comentario
        from . import state
        state.guardar(estado)
    print(f"[info] Community manager: {hechos} comentario(s) atendido(s)" + (" (prueba)" if prueba else "") + ".")
    return hechos


def contestar_todo(config: dict, estado: dict, prueba: bool = False, dias: int = 14, tandas: int = 15) -> int:
    """Puesta al día de UNA vez (botón "Solo comentarios: contestar TODO"): atiende todos los comentarios
    sin contestar de los últimos `dias` días en Facebook e Instagram, sin dejar ninguno "para que se vea
    natural" (eso es solo para el día a día). Va de 15 en 15 para no saturar a la IA. No cambia config.yaml:
    la siguiente ejecución normal vuelve sola a las probabilidades de siempre."""
    c = dict(config.get("comunidad") or {})
    c.update(activa=True, dias=dias, posts=400, max_por_ejecucion=15,
             prob_respuesta_pregunta=1.0, prob_respuesta=1.0, prob_sin_like=0.0)
    config = {**config, "comunidad": c}
    total = 0
    for i in range(tandas):
        print(f"\n[info] Community manager — puesta al día, tanda {i + 1}:")
        hechos = atender(config, estado, prueba=prueba)
        total += hechos
        if not hechos or prueba:  # en prueba no se marca nada como visto: una tanda basta para ver cómo va
            break
    print(f"\n[info] Puesta al día terminada: {total} comentario(s) atendido(s). "
          "Desde la próxima ejecución, el community manager vuelve a su modo normal.")
    return total
