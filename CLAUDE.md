# Gaming news bot (Facebook)

Bot en Python que publica noticias de videojuegos en una página de Facebook, en español neutro, ~6 veces al día vía GitHub Actions.

- Flujo: `bot/sources.py` (RSS) → `bot/writer.py` (Claude elige y redacta, salida JSON estructurada) → `bot/facebook.py` (Graph API `/{page}/feed`) → `bot/state.py` (`data/estado.json`, commiteado por el workflow).
- Configuración editable por el usuario: `config.yaml`. Horarios: `.github/workflows/publicar.yml`.
- Probar sin publicar: `python -m bot.main --prueba`. Verificar token: `python -m bot.main --comprobar`.
- IA: el usuario quiere coste cero. Por defecto Groq gratis (`GROQ_API_KEY`); alternativas Gemini (`GEMINI_API_KEY`) o Claude (`ANTHROPIC_API_KEY`). `ia.proveedor: auto` elige por la clave presente. GitHub Models se retiró en julio 2026: no usarlo.
- Límites de Groq (429): `bot/ia_gratis.py` rota al momento entre modelos de Groq (cada uno tiene su propio límite) y luego Gemini / Cerebras (`CEREBRAS_API_KEY`) / OpenRouter `:free` (`OPENROUTER_API_KEY`) si hay clave. Lo usan el redactor, la comunidad y el revisor visual. Nunca cae a Claude de pago.
- Noticia completa: tras elegir la noticia definitiva, `writer.completar` lee el artículo entero (`bot/articulo.py`) y la reescribe con todos los datos (x10, fechas, precios); si falta un multiplicador/porcentaje/precio del artículo, se pide de nuevo. El usuario quiere que el post cuente toda la noticia sin depender del enlace.
- Botón de publicar: opción "Todo (noticia + reel + historia)" (misma noticia, reel y post con imagen por separado) y campo "Tema exacto" (`TEMA`: filtra las fuentes; si no hay, busca en Google Noticias con `sources.buscar_tema`; se saltan los filtros de tema repetido).
- Meme del día: `bot/memes.py` + `.github/workflows/memes.yml` (01:00 UTC). Editor elige noticia → guionista (con `bot/memes_guia.md`, la guía de humor, y el artículo completo) escribe 6 → juez puntúa; solo se publica si llega a 7/10. Gemini primero para el humor.
- Community manager: no contesta todo a propósito (`comunidad.prob_*` en config), sarcasmo solo si el comentario ya va en broma, `cercanos` = se contesta siempre (Facebook solo da el nombre del autor si tiene rol en la app de Meta).
- Horarios: GitHub se salta muchas ejecuciones programadas (el 1-2 dic solo lanzó 5-6 de 22 al día). Las programadas llevan `AUTO=true` y el bot (`bot/franjas.py`) hace la franja más antigua pendiente de `config.yaml → horario` (UTC, ventana 100 min), apuntándola en `estado.json["franjas"]`: nunca duplica. Crons en :07/:37. Si ninguna noticia pasa los filtros, último recurso: la mejor sin foto (fondo de marca) o con tema ya tocado. Reels: hasta 5 noticias probadas.
- Despertador: el usuario eligió (2-dic-2026) repo privado + cron-job.org, que llama a `POST /repos/Skyprou18/gaming-news-bot/actions/workflows/publicar.yml/dispatches` con `{"ref":"main","inputs":{"auto":"true"}}` a las horas de las franjas (token fine-grained del usuario, solo Actions RW). Los cron de GitHub quedan de respaldo. 10 publicaciones + 10 reels al día.
- Minutos: el repo es PRIVADO (2.000 min/mes gratis). 22 ejecuciones/día × ~3 min ≈ 2.000/mes: no añadir ejecuciones extra sin hablarlo con el usuario.
- Secretos (nunca en el repo): `GROQ_API_KEY`, `FB_PAGE_ID`, `FB_PAGE_TOKEN`.
- Repo del usuario: github.com/Skyprou18/gaming-news-bot (privado). La subida web ignora carpetas con punto: `.github/` hay que crearlo con "new file".
- El usuario habla español y no es programador: explicaciones paso a paso y en español.
