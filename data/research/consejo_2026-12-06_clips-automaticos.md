# Consejo — clips de vídeo automáticos para las carpetas de Drive (06/12/2026)

## Pregunta
¿Cómo llenar sin trabajo manual las carpetas de Drive (GTA, Fortnite, Pokémon, Nintendo, Marvel, CoD, Red Dead,
Kirby)? Opciones:
- **A)** YouTube con yt-dlp.
- **B)** Biblioteca automática de vídeos oficiales de las tiendas Steam y Xbox.
- **C)** Clips de Twitch por juego, con crédito, filtrados por el revisor visual.
- **D)** Gameplay propio automatizado: Medal o NVIDIA graban → un programa del PC recorta, detecta el juego y
  lo sube a su carpeta.
- **E)** Vídeo hecho con IA.

Datos: coste cero; Meta reduce la distribución de TODA la cuenta por contenido no original; retención de
3,8 s, 0 compartidos; la meta es monetizar en Facebook. El usuario ya tiene **Medal Clipper** (vigila Medal
y exporta momentos buenos). Nintendo no está en Steam ni en Xbox y es muy estricta con los derechos de autor.

## Contraria
**A** es la trampa: descargar de YouTube incumple sus condiciones, YouTube bloquea a los servidores de
GitHub, y el gameplay de otros creadores es justo lo que Meta llama "no original". Además, el Content ID del
editor puede reclamar el reel. Un aviso de derechos de autor hunde la monetización antes de empezar.
**C** también trae riesgo: son clips de otros streamers, con su cara, su voz y su marca. Y **E** cuesta
dinero o da vídeo falso que no muestra el juego real. Lo que falle aquí no lo pagará un reel: lo pagará
la cuenta entera.

## Primeros principios
El problema no es "tener vídeos": es que **los primeros 3 segundos enganchen** y que el vídeo **muestre el
juego de la noticia**. El tráiler oficial ya cumple lo segundo y es legal (es material promocional). Lo
que falta es variedad: el mismo tráiler en todos los reels de GTA cansa. Por eso B resuelve la variedad
legal sin trabajo, y D da lo que nadie más tiene: gameplay propio. No hacen falta cien clips: hacen falta
**5-10 buenos por franquicia**.

## Expansiva
D es mucho más que relleno: el gameplay propio con la voz de la página **es contenido original**, lo que
Meta premia, y abre la puerta a reels "jugamos la novedad" que ninguna página de noticias tiene. Medal
Clipper ya detecta los momentos buenos; solo le falta el último paso: "enviar a Radar Gamer". Además, la
app de Twitch (que ya tienes que crear) también abre la base de datos IGDB, que dice qué juegos salen cada
semana, para crear sus carpetas antes de que lleguen las noticias.

## Forastera
Un seguidor no distingue un tráiler de un gameplay, pero sí nota tres cosas:
- el mismo plano repetido en cinco reels;
- una webcam o un logo de otro canal en la esquina;
- un vídeo que no es del juego de la noticia.

Le da igual de dónde salga el vídeo mientras sea del juego, se vea limpio y no lo haya visto ayer.

## Ejecutora
Con lo que ya existe y gratis:
1. **B ya:** un workflow semanal que baja TODOS los vídeos oficiales (tráileres y gameplay) de Steam y Xbox
   de los juegos de cada carpeta y los guarda en "<Juego>/Oficial" en Drive. El código de las tiendas ya
   está en el bot.
2. **D en una semana:** añadir a Medal Clipper "Enviar a Radar Gamer". Medal ya separa los clips por juego:
   el programa recorta 30-60 s horizontales, comprime y los sube a la carpeta del juego. El usuario solo
   juega.
3. **C solo de respaldo**, como ahora (streamers, con crédito).
4. **A y E: no.**

## Veredicto
- **Coinciden:** el origen debe ser **legal y del juego exacto**. A queda descartada. E solo como último
  recurso, de pago y lejano.
- **Chocan:** la mirada expansiva quiere apostar fuerte por el gameplay propio (D). La contraria avisa de que
  D depende de que el usuario juegue, así que no es 100 % autónomo.
- **Punto ciego:** **Nintendo**. Ni B (no está en Steam/Xbox) ni A (riesgo legal) la cubren bien. Solo D
  (capturas de la Switch) o los tráileres oficiales que el bot encuentre. Hay que asumir que Nintendo tendrá
  menos vídeo.
- **Recomendación:** **B + D**, con C de respaldo.
  - B llena las carpetas sola desde el primer día: autónoma, legal y gratis.
  - D añade el contenido original, que es lo que más vale para Meta.
- **Primer paso:** un workflow `biblioteca.yml` (semanal) que llene "<Juego>/Oficial" con los vídeos de
  Steam y Xbox. Medir en 7 días: cuántos reels usaron vídeo de Drive (registro: "vídeo propio (Drive)") y si
  la retención de esos reels supera los 3,8 s.
