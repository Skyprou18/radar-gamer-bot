# Consejo: llegar antes que nadie a las noticias bomba (08/12/2026)

## La pregunta
El tráiler de Spider-Man: Beyond the Spider-Verse salió el 07/12 y lo subimos horas después, a mano:
- bajada manual, Drive y botón;
- el primer intento falló y salió un reel de respaldo.

El usuario quiere llegar el primero a este tipo de noticias. Hoy el bot:
- solo mira las fuentes en las franjas (1 pieza por hora, de 8:37 a 22:37 México);
- lee RSS de medios, que llegan 30-120 min tarde respecto al canal oficial;
- necesita el vídeo ya en Drive para hacer el reel (`reels.solo_video`).

Está en juego que, en una noticia bomba, los compartidos se los lleva quien la publica primero. Y los compartidos son la métrica de monetización.

## Contraria
- **Los crons de GitHub no sirven:** se saltan ejecuciones. Hace falta cron-job.org.
- **Bajar de YouTube desde GitHub no es fiable:** YouTube bloquea a menudo las IP de servidores.
- **Riesgo de derechos de autor:** subir tráileres ajenos de forma automática y a diario es justo lo que hace que Sony o Meta marquen la página. El caso de hoy fue una decisión puntual del usuario, no una regla.
- **Spam:** publicar cada tráiler menor rompe la separación de 45/90 min y satura al seguidor. Tiene que ser solo lo GORDO.

## Primeros principios
- El problema no es redactar; es **enterarse tarde**.
- La fuente más rápida es el **canal oficial** (su RSS público se actualiza en minutos), no el medio que lo cuenta después.
- Llegar primero vale aunque la primera pieza no sea el reel perfecto: un post "ÚLTIMA HORA" a los 10 min y el reel con vídeo después.

## Expansiva
- Ya existe la lista `canales_youtube` (PlayStation, Xbox, Nintendo, Rockstar…). Basta añadir Sony Pictures, Marvel y los estudios de cine geek, y vigilarla cada 10 min.
- La comunidad comparte "¡YA SALIÓ!" mucho más que una noticia de hace 3 horas. Puede ser el formato que más compartidos dé.
- El PC del usuario tiene IP de casa: ahí `yt-dlp` sí funciona. Si está encendido, el reel puede salir solo en unos 20 min.

## Forastera
Un seguidor nuevo ve "ÚLTIMA HORA: ya salió el tráiler de X" a los pocos minutos y piensa que esta página va rápido, así que la sigue.

Si el post llega 4 h tarde, ya lo vio en otras 10 páginas y no lo comparte.

## Ejecutora
1. **`bot/vigia.py` + `vigia.yml`** (sin IA, gratis):
   - Lo lanza cron-job.org cada 10 min, de 8:00 a 23:00 México.
   - Lee el RSS de los canales oficiales y se queda con los vídeos de menos de 40 min cuyo título diga trailer/tráiler/reveal/teaser y nombre una franquicia de la lista `vigia.franquicias` (Spider-Man, GTA, Zelda, Pokémon, CoD…).
   - Lo que encuentra, lo apunta en `estado.json → vigia`, sin duplicados.
2. **Si salta, en ese momento:**
   - publica un **post ÚLTIMA HORA** con la redacción habitual, la imagen del medio o de la tienda y el dato clave;
   - abre el aviso "🚨 Tráiler nuevo" en el móvil.
   - No espera a la franja. Máximo 3 al día, y nunca a menos de 20 min de otra pieza.
3. **Tarea de Windows en el PC, cada 10 min:**
   - si hay un aviso pendiente, baja el tráiler oficial a 720p sin sonido a Drive (`oficial_cine__` o `oficial_youtube__`) y lanza "Solo reel" con ese tema;
   - si el PC está apagado, el reel sale cuando se encienda o lo lanza el usuario con el botón.
4. **Bajar de YouTube solo de canales oficiales y solo para la lista de franquicias.** Es la decisión del usuario del 08/12 ("ambos"), con su riesgo aceptado. Si Meta o Sony reclaman algo, se apaga con `vigia.bajar_video: false`.

## Veredicto
- **Coinciden:** el atasco es enterarse tarde. La solución es vigilar los **canales oficiales cada 10 min, sin IA**, y publicar primero un post rápido.
- **Chocan:** la expansiva quiere el reel automático con vídeo; la contraria teme los derechos de autor. Se resuelve así:
  - el vídeo lo baja **el PC** (IP de casa), solo de canales oficiales y franquicias top;
  - queda un interruptor para apagarlo.
- **Punto ciego:** "primero" no sirve si la noticia es pequeña. La lista de franquicias es la que manda.
- **Primer paso:** el vigía (punto 1) con el post ÚLTIMA HORA (punto 2).
- **Medida a 7 días:**
  - minutos desde que sale el vídeo oficial hasta nuestro post (objetivo: menos de 20);
  - compartidos de las piezas ÚLTIMA HORA frente a la media de noticias.
