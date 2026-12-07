# Consejo — Panorama completo del bot, nuevas páginas y monetización (07/12/2026)

## 1. Estado de los errores (revisado hoy)

| Fallo | Estado | Qué se hizo |
|---|---|---|
| **Token de Facebook caducado** (todo falla desde las 09:00 UTC de hoy, y antes de 00:00 a 07:30) | ⚠️ **Necesita 5 min tuyos** | El token que pusimos ayer NO era permanente: venía de una sesión corta y caducó a la hora y media. Nuevo programa `Renovar token de Facebook.bat`: saca el token PERMANENTE (sin pegarlo en ningún chat) y lo guarda solo en GitHub. |
| Nadie se enteraba cuando el token caía (7 h + 8 h sin publicar) | ✅ Arreglado y subido | `bot/vigilar_token.py`: primer paso de publicar, memes y series. Si el token no sirve → abre un **aviso en GitHub (Issue)** que te llega por correo/app, y corta **antes** de gastar IA. Si caduca en < 10 días también avisa. Se cierra solo al arreglarse. |
| La memoria no se guardaba si algo fallaba después de publicar (causa de repetidos) | ✅ Arreglado y subido | "Guardar memoria" ahora corre siempre (con comprobación de que el archivo no está dañado). |
| Push fallaba ("unstaged changes") | ✅ (ayer) | `--autostash` en los 5 workflows. |
| Reel de RE Code Veronica con vídeo de RE9 (carpeta "General") | ⏳ Pendiente | Propuesta: la carpeta "General" solo si la noticia habla de la saga en general; si es un juego concreto sin vídeo propio → fotogramas/fotos del artículo. |
| IA justa: solo hay claves de Groq y Gemini; Gemini da 503 y "límite del día" | ⏳ Tuyo (gratis) | Añadir claves gratis de **Cerebras, OpenRouter y Mistral**. Con 2-3 páginas es OBLIGATORIO: comparten las mismas cuotas. |
| Cada hora llegan **2 llamadas** de cron-job.org + la de GitHub | ⚠️ Revisar | No duplica (las franjas lo impiden), pero hay un trabajo de más en cron-job.org. Revisar que solo quede uno para "publicar". |
| 29 fotos sueltas en Instagram | ⏳ | Botón "Limpiar Instagram → borrar_imagenes" **después** de renovar el token. |

**Conclusión de errores:** el bot en sí funciona (hoy redactó bien Spider-Man, GTA 6 con 9/10…), pero el
**único punto que lo tumba todo es el token**. Con el token permanente + el vigilante, ese riesgo queda
cubierto. Siguiente nivel de blindaje (opcional): token de **"usuario del sistema"** de Meta Business, que
no depende de tu sesión ni de tu contraseña.

## 2. Lo que dicen los foros y los creadores (no solo guías oficiales)

1. **La monetización de contenido sigue siendo solo por invitación** y Meta no publica cifras. Esperas
   reportadas por creadores: de **6 semanas a 4-8 meses**. Hay quien recibió invitación con 400 seguidores y
   quien con 10.000 sigue esperando: **los seguidores no deciden**.
2. **Tienes razón en lo de la interacción.** Creadores y guías coinciden: pesan más **compartidos
   (sobre todo por Messenger/DM) > comentarios > me gusta** que las vistas sueltas. Y desde marzo 2026 Meta paga
   por **"vistas cualificadas"**: en Reels, **≥ 3 segundos**. Nuestra retención media es **3,8 s**: estamos
   justo en el borde → muchos de nuestros reels apenas cuentan.
3. **Pedir interacción está castigado** ("comenta amén", "comparte si…", "etiqueta a…"): baja el alcance de
   toda la página. La interacción tiene que salir de **preguntas sinceras, debate y contenido útil**.
4. **Contenido no original:** desde julio 2025 (endurecido en marzo 2026) Meta quita la monetización
   **90 días** a cuentas que resuben contenido ajeno o lo editan poco (bordes, subtítulos, velocidad). Marcas
   de agua de otras apps también. Nuestro aporte propio (voz, guion, montaje) es lo que nos protege.
5. **El dinero en Latinoamérica es poco:** los creadores reportan **0,02–0,20 USD por 1.000 vistas** fuera de
   EE. UU. Para ganar 100 USD/mes hacen falta **del orden de 1 millón de vistas al mes**. Monetizar "rápido"
   = crecer mucho en volumen y compartidos, no solo recibir la invitación.
6. **Páginas religiosas cristianas** han sido históricamente de lo **más compartido de todo Facebook** (en 2020
   los 4 enlaces más compartidos de EE. UU. fueron contenido cristiano). Encaja exactamente con lo que
   buscas: compartidos y comentarios naturales.

## 3. Las cinco miradas

### Contraria — qué va a fallar
Abrir 2 páginas más ahora triplica los puntos de fallo sobre un bot que hoy pasó **15 horas sin publicar**
por un token. Las tres páginas comparten la cuota gratis de Groq/Gemini, que ya se agota hoy con una sola.
"Escupe el Té" es la más arriesgada: chismes = fotos de agencias con copyright, riesgo de difamación y un
nicho saturadísimo en México por páginas con equipos humanos. Una reclamación de copyright o de "no original"
en esa página puede arrastrar tu cuenta de Meta entera. Y Radar Gamer sigue con 23 seguidores y 0 compartidos:
multiplicar páginas no arregla que el formato todavía no engancha.

### Primeros principios — qué problema estamos resolviendo
Meta paga por **atención retenida que la gente reparte**. Las noticias gaming informan, pero casi nadie
comparte una noticia: la comparte el que **quiere decir algo a un amigo** ("mira, lo que te dije", "¿te
acuerdas de esto?", "está gratis, bájalo"). Entonces la pregunta no es "qué nicho" sino **"qué contenido
le mandaría alguien a otra persona"**. En gaming: juegos gratis/ofertas, nostalgia y debates. En fe: el
evangelio y la oración del día (un ritual diario que se reenvía a la familia). En chismes: el debate. De los
tres, el que más se **reenvía por WhatsApp/Messenger** de forma natural es el contenido de fe.

### Expansiva — qué oportunidad se está dejando pasar
- **Página católica** = el nicho con más compartidos naturales de Facebook, audiencia enorme en México, el
  texto bíblico es de dominio público (100 % original al narrarlo con voz propia) y el bot ya tiene todo
  preparado (`paginas/catolica.yaml`, fuentes probadas, community manager con tono).
- **Nostalgia gamer** ("¿quién jugó esto de niño?", PS2, Nintendo 64, juegos de cyber) dentro de Radar
  Gamer: es el contenido gamer que más comentarios y etiquetas genera en Latinoamérica, y no depende de
  noticias del día. Si funciona, puede ser la 3ª página en vez del chisme.
- **YouTube Shorts:** los mismos reels (son nuestros) subidos a YouTube. Allí los requisitos SÍ son públicos
  y la API gratis permite unas 6 subidas al día. Segunda vía de ingresos con el mismo trabajo.
- **Juegos gratis y ofertas cada día** (no solo la serie semanal de Epic): contenido útil = compartido.

### Forastera — qué ve un seguidor nuevo
Una página con 14 piezas al día de noticias que ya vio en otros sitios, con la misma plantilla. No tiene un
motivo para volver mañana a **esta** página. Le faltan **citas fijas**: "la oferta del día", "el debate del
viernes", "¿te acuerdas?". En la católica sí hay cita fija natural: el **Evangelio de cada mañana**. Un
seguidor nuevo entiende en un segundo por qué seguirla.

### Ejecutora — qué se hace mañana, gratis
1. Tú: doble clic en `Renovar token de Facebook.bat` (5 min).
2. Tú: crear las claves gratis de Cerebras, OpenRouter y Mistral (5 min cada una, te guío).
3. Yo: preparar la página católica en el repo público en **modo prueba** (redacta y deja las imágenes/reels
   en Artifacts, no publica) para revisarla 3-4 días mientras Radar Gamer completa su semana estable.
4. Yo: en Radar Gamer, cambiar 2 de los 6 posts de noticias por formatos de conversación (debate/nostalgia) y
   añadir "juego gratis/oferta del día". Medir comentarios y compartidos por pieza en 7 días.

## 4. Veredicto

- **Coinciden:** el cuello de botella es **compartidos y retención**, no la cantidad de páginas. Ninguna
  página nueva antes de que el bot aguante 7 días sin caerse. La página católica es la mejor candidata.
- **Chocan:** la expansiva quiere abrir ya (la católica casi no cuesta nada); la contraria pide esperar a
  que Radar Gamer demuestre estabilidad. Se resuelve con **modo prueba**: se prepara ya, se publica después.
- **Punto ciego:** la **cuota de IA compartida**. Con 3 páginas, sin más claves gratis, las tres se caen a la
  vez en horas pico. Y el **riesgo de cuenta** de Escupe el Té (copyright de fotos de famosos).
- **Recomendación:**
  1. **Página 2 = católica ("Fe y Esperanza")**: preparar ya en prueba; publicar de verdad el **13/12** si el
     informe sale limpio. Empezar suave: Evangelio diario a las 6:00 México + 2 publicaciones + 2 reels.
  2. **Escupe el Té: en pausa.** Antes de abrirla haría falta una forma legal de conseguir imágenes/vídeo de
     famosos. Alternativa que propone el consejo: **"Nostalgia gamer"** como 3ª página, probándola antes como
     sección dentro de Radar Gamer.
  3. **Radar Gamer**: menos noticia pura y más **conversación** (debate, nostalgia, "¿cuál prefieres?") y
     **utilidad** (gratis/ofertas). Preguntas sinceras, nunca "comenta si…".
  4. **YouTube Shorts** con los mismos reels, cuando las 2 páginas de Facebook estén estables.
- **Primer paso medible:** token permanente hoy → **7 días sin un solo aviso del vigilante** → abrir la
  católica. Medir en 7 días: compartidos por pieza y retención media de reels (objetivo: > 5 s).

## 5. Plan técnico para las páginas en el repo público

1. Mover `paginas/catolica.yaml` al repo público (no tiene secretos) y quitar el bloqueo de `paginas/` en
   `subir_a_github.ps1` **solo para esa página**.
2. Nuevo `publicar_catolica.yml` en el público, con todo lo de hoy: vigilante del token, memoria siempre
   guardada, `--autostash`, su propia cola (`concurrency: catolica`) para no frenar a Radar Gamer.
3. Datos separados: `data/catolica/estado.json`. Secretos propios: `FB_PAGE_ID_CATOLICA`,
   `FB_PAGE_TOKEN_CATOLICA`, `IG_USER_ID_CATOLICA` (el `.bat` del token se amplía con una línea).
4. Horario propio (fe = mañana temprano y noche): Evangelio 6:00, reflexión/reel 13:00, oración 21:00 México.
5. Despertador en cron-job.org para esa página (como en Radar Gamer).
6. Informe semanal por página.

## Fuentes consultadas
- Creator Studies (hilos de Reddit sobre tiempos de invitación): https://creatorstudies.com/how-long-facebook-content-monetization/
- FameViso (interacciones vs. vistas): https://fameviso.com/blog/facebook-performance-bonus-meaningful-interactions/
- StreamClipping (vistas cualificadas, requisitos 2026): https://streamclipping.ai/blog/facebook-reels-monetization
- ALM Corp (reglas de contenido original 2026): https://almcorp.com/blog/meta-original-content-rules-2026-facebook-instagram-creators/
- AwareXone (penalización de 90 días): https://www.awarexone.com/research/facebook-limited-originality-violation-90-day-demonetization-appeal
- Post-bridge (pago real por 1.000 vistas): https://www.post-bridge.com/blog/how-much-does-facebook-reels-pay-per-1000-views
- Meta (engagement bait): https://about.fb.com/news/2017/12/news-feed-fyi-fighting-engagement-bait-on-facebook/
- Scripps/NewsNational (fe = lo más compartido): https://www.scrippsnews.com/science-and-tech/social-media/facebook-driving-engagement-through-faith-groups
- Forobeta (experiencias de invitación en español): https://forobeta.com/temas/monetizacion-con-estrellas-permitida-en-venezuela.895813/
- Aprendiendo WP (invitación con 400 seguidores): https://aprendiendo-wp.com/como-monetizar-reels-en-facebook/
