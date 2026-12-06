# Gaming news bot (Facebook)

Bot en Python que publica noticias de videojuegos en una página de Facebook, en español neutro, ~6 veces al día vía GitHub Actions.

- Flujo: `bot/sources.py` (RSS) → `bot/writer.py` (Claude elige y redacta, salida JSON estructurada) → `bot/facebook.py` (Graph API `/{page}/feed`) → `bot/state.py` (`data/estado.json`, commiteado por el workflow).
- Configuración editable por el usuario: `config.yaml`. Horarios: `.github/workflows/publicar.yml`.
- Probar sin publicar: `python -m bot.main --prueba`. Verificar token: `python -m bot.main --comprobar`.
- IA: el usuario quiere coste cero. Por defecto Groq gratis (`GROQ_API_KEY`); alternativas Gemini (`GEMINI_API_KEY`) o Claude (`ANTHROPIC_API_KEY`). `ia.proveedor: auto` elige por la clave presente. GitHub Models se retiró en julio 2026: no usarlo.
- Límites de Groq (429): `bot/ia_gratis.py` rota al momento entre modelos de Groq (cada uno tiene su propio límite) y luego Gemini / Cerebras (`CEREBRAS_API_KEY`) / OpenRouter `:free` (`OPENROUTER_API_KEY`) si hay clave. Lo usan el redactor, la comunidad y el revisor visual. Nunca cae a Claude de pago.
- Noticia completa: tras elegir la noticia definitiva, `writer.completar` lee el artículo entero (`bot/articulo.py`) y la reescribe con todos los datos (x10, fechas, precios); si falta un multiplicador/porcentaje/precio del artículo, se pide de nuevo. El usuario quiere que el post cuente toda la noticia sin depender del enlace.
- Botón de publicar: opción "Todo (noticia + reel + historia)" = una ejecución de "Noticia + historia" y después otra de "Solo reel" con toda su cadena de respaldo (el usuario prefiere que no tengan que ser del mismo tema) y campo "Tema exacto" (`TEMA`: filtra las fuentes; si no hay, busca en Google Noticias con `sources.buscar_tema`; se saltan los filtros de tema repetido).
- Meme del día: `bot/memes.py` + `.github/workflows/memes.yml` (01:00 UTC). Editor elige noticia → guionista (con `bot/memes_guia.md`, la guía de humor, y el artículo completo) escribe 6 → juez puntúa; solo se publica si llega a 7/10. Gemini primero para el humor.
- Community manager: no contesta todo a propósito (`comunidad.prob_*` en config), sarcasmo solo si el comentario ya va en broma, `cercanos` = se contesta siempre (Facebook solo da el nombre del autor si tiene rol en la app de Meta).
- PRIORIDADES del usuario (2-dic-2026): 1) reels, que deben salir SIEMPRE; 2) publicaciones; 3) historias. Si ninguna noticia da reel de calidad (3 intentos), `bot/reel_respaldo.py`: clip de Twitch (si hay TWITCH_CLIENT_ID/SECRET) → "juego del momento" de Steam (ofertas ≥30 % y lo más vendido, tráiler oficial + voz, datos reales) → último recurso: la noticia más relevante con 2 fotos. Botón: "Reel de respaldo".
- IA gratis extra (opcionales, por clave): MISTRAL_API_KEY, NVIDIA_API_KEY, CLOUDFLARE_API_TOKEN+CLOUDFLARE_ACCOUNT_ID, XAI_API_KEY (Grok exige haber pagado 5 USD).
- DESDE EL 03/12/2026 Radar Gamer vive en el repo PÚBLICO `Skyprou18/radar-gamer-bot` (minutos ilimitados). Subir cambios con `C:\Radar Gamer\subir_a_github.ps1` (por defecto ya va al público; bloquea subir `paginas/`, mp3 y workflows de las otras páginas). El privado `gaming-news-bot` solo conserva las páginas católica y Escupe el té (sus workflows de Radar Gamer están desactivados). En el público: sin música (se baja con `bot/musica.py`, secreto MUSICA_TOKEN), nombres de `cercanos` en el secreto CERCANOS, commits con email noreply. 10 memes/día (cada hora 13:22-22:22 México).
- Horarios: GitHub se salta muchas ejecuciones programadas (el 1-2 dic solo lanzó 5-6 de 22 al día). Las programadas llevan `AUTO=true` y el bot (`bot/franjas.py`) hace la franja más antigua pendiente de `config.yaml → horario` (UTC, ventana 100 min), apuntándola en `estado.json["franjas"]`: nunca duplica. Crons en :07/:37. Si ninguna noticia pasa los filtros, último recurso: la mejor sin foto (fondo de marca) o con tema ya tocado. Reels: hasta 5 noticias probadas.
- Despertador: cron-job.org llama a `POST /repos/Skyprou18/radar-gamer-bot/actions/workflows/publicar.yml/dispatches` con `{"ref":"main","inputs":{"auto":"true"}}` a las horas de las franjas (token fine-grained del usuario, solo Actions RW). Los cron de GitHub quedan de respaldo. 10 publicaciones + 10 reels al día.
- Minutos: el repo público no tiene límite de minutos de Actions.
- Secretos (nunca en el repo): `GROQ_API_KEY`, `FB_PAGE_ID`, `FB_PAGE_TOKEN`.
- Repo del usuario: github.com/Skyprou18/gaming-news-bot (privado). La subida web ignora carpetas con punto: `.github/` hay que crearlo con "new file".
- El usuario habla español y no es programador: explicaciones paso a paso y en español.

## Sistema de contenido (06-dic-2026) — leer solo lo que haga falta
- Ahorro de tokens: tareas rutinarias = scripts deterministas (Python/Actions), sin IA. Leer `estado.json` con scripts que agreguen, nunca entero. Subagentes solo para búsquedas amplias. Skills del repo: `ub-mode` (cambios pequeños, idempotentes, verificables), `consejo` (decisiones con 5 miradas; barata por defecto).
- Comandos: `/reporte`, `/guion-reel`, `/pico-flash`, `/revisar-duplicados` (en `.claude/commands/`).
- Semáforo IA: 🟢 copy/hashtags/imágenes rotadas/clips del usuario · 🟡 voz clonada o YouTube · 🔴 avatar con rostro (solo piezas estrella). Elegir siempre el más barato que funcione.
- Vídeo antes que imagen fija. Fuente de vídeo: clip del usuario en Drive `Reels para Facebook/<Juego>/<Saga>` → `<Juego> General` → otra saga → tráiler oficial → gameplay de entregas anteriores → material temático → IA último recurso.
- Carpetas vacías por juego/saga: `bot/carpetas.py` (en cada ejecución; local `assets/reels_para_facebook/<juego>/<juego>_general` y en Drive si hay `GDRIVE_SA_JSON` + `GDRIVE_CARPETA_REELS`). NUNCA buscar/descargar vídeos para ellas.
- Anti-repetición: las fotos de reels de las últimas 24 h van al final de la cola (`estado.json → huellas_imagenes`). Reel duplicado = igual o ≥90 % parecido; solo se repite pasadas 24 h.
- Hashtags: FB 5-8 específicos + fijos; Instagram máximo 5 (límite de Meta dic-2025, lo recorta `instagram._texto`).
- Cada guion de Reel: 3 hooks para los 3 primeros segundos (pregunta / dato fuerte / corte visual) y aporte propio (Meta penaliza contenido no original desde 2025).
- Horarios: análisis en `data/research/horarios_2026-12.md` (recomienda NO 24 h; concentrar 13-23 h México; separación ≥45 min entre piezas, ≥90 min entre Reels). Cambios de horario = decisión del usuario.
- Identidad IA (voz/cara) y capturas: nunca al repo público (`.gitignore`); van en local o Drive privado.
- Borrado solo en Instagram: botón "Borrar publicación" con Facebook = `-` y el id de Instagram.
