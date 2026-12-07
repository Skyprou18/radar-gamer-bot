# Consejo: los formatos de conversación antes de salir (07/12/2026)

## La pregunta
Hoy se crearon 3 formatos que sustituyen 2 de las 6 noticias diarias:
- **Ofertas del día** (13:37 México): carrusel con las ofertas de Steam en pesos (−40 % o más) y los juegos gratis de Epic. No usa IA.
- **Debate** y **Nostalgia** (21:37 México), un día cada uno. No van a Instagram, porque son una sola imagen.

El primero sale hoy a las 21:37.

Datos de partida:
- **Facebook:** 23 seguidores; los reels tienen 47 vistas de media, 3,8 s de retención y 0 compartidos.
- **Instagram:** 8 seguidores, y además frenado por los 67 borrados de hoy.

Lo que está en juego es la monetización en Facebook, donde los compartidos y los comentarios pesan más que las vistas. Coste cero.

## Contraria
- **Ofertas:** se van a quedar sin material. El listado de ofertas de Steam trae unas 10 y solo 3 llegaban hoy al 40 %. Con la regla de "no repetir en 7 días", al tercer día no hay carrusel y la franja vuelve a ser noticia. Mientras, el texto promete "cada día a esta hora".
- **Ofertas solo de PC:** la mayoría de los gamers latinos juega en consola o móvil y no va a compartir una oferta que no puede usar.
- **Nostalgia:** el texto dice "Cada semana, un clásico", pero sale cada dos días. Un seguidor lo nota.
- **Debate:** usa la misma plantilla que una noticia normal, así que en el feed parece otra noticia y nadie se para.
- **El número de seguidores:** con 23, un formato de conversación saca 0-2 comentarios cualquiera que sea su calidad. En 7 días no se podrá distinguir ruido de resultado.

## Primeros principios
Lo que buscamos es que alguien **mande el post a un amigo**. Lo que más se reenvía en gaming es **lo GRATIS**, y sirve para cualquier plataforma: un "esto está gratis hoy" se comparte solo. Hoy el carrusel pone el regalo de Epic en segundo plano y las ofertas de PC delante; debería ser al revés.

El segundo motor son los comentarios, y un comentario sin respuesta muere. Si la página contesta rápido, con gracia y a todos en estos posts, el hilo crece y Facebook lo empuja. Hoy el community manager contesta al azar (60 %), también en los debates. Justo ahí debería contestar siempre.

## Expansiva
- **GamerPower** (API gratis, sin clave) lista los juegos regalados en Steam, Epic, PlayStation, Xbox, GOG, Prime y móvil. Así "Ofertas del día" pasa a ser "**GRATIS Y OFERTAS DEL DÍA**", útil para todos los jugadores y no solo para los de PC. Además casi nunca se queda sin material.
- El carrusel de ofertas sí puede ir a Instagram (es un carrusel), y es el formato que más se guarda allí.
- **Nostalgia** se presta a una segunda imagen de "elige tu consola" en el futuro. Por ahora basta con la pregunta abierta.

## Forastera
- Alguien que llega nuevo y ve "OFERTAS DEL DÍA · Mex$" entiende al momento que la página le ahorra dinero, y eso es un motivo para seguirla.
- **Debate:** ve una foto con un titular, igual que las noticias. Solo lo distingue el texto.
- **Nostalgia:** se reconoce sola (la caja del juego). Es el que más curiosidad da.
- Lo que sí chirría es la promesa "cada semana" cuando sale cada dos días.

## Ejecutora (mañana, gratis, con lo que ya hay)
1. Juegos **gratis de todas las plataformas** (GamerPower) delante de las ofertas de Steam, con las ofertas a partir del −30 %. Así casi nunca falta carrusel.
2. Corregir los textos: nada de "cada semana"; poner "otro clásico muy pronto" y "las mejores ofertas, todos los días".
3. **Debate y nostalgia: el community manager contesta el 100 %** de sus comentarios (`comunidad.prob_conversacion: 1.0`).
4. **Debate** con su propia etiqueta y pastilla "DEBATE" en la imagen, para que no se confunda con una noticia.
5. **Medir por formato** en el informe semanal: comentarios y compartidos por post en conversación frente a noticia.

## Veredicto
- **Coinciden:** los formatos se quedan. El mejor de los tres es "gratis/ofertas", y sobre todo lo GRATIS. El debate solo funciona si la página responde.
- **Chocan:** la expansiva quiere más volumen (Instagram, más imágenes); la contraria avisa de que con 23 seguidores nada se medirá en 7 días. Se resuelve midiendo **por post** (comentarios y compartidos medios), no en totales.
- **Punto ciego:** la página **no contesta todos los comentarios** de los posts que existen precisamente para conversar.
- **Recomendación:** lanzar hoy con los arreglos de la mirada ejecutora (1 a 5).
- **Primer paso:** `config.yaml → comunidad.prob_conversacion: 1.0` y el carrusel con GamerPower. **Medida a 7 días (13/12):** comentarios y compartidos medios por post de conversación frente a los de noticia. Objetivo: al menos 2 veces los de noticia.
