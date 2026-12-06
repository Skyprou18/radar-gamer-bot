# Horarios y cadencia de Radar Gamer — análisis inicial (06/12/2026)

## 1. Lo que dicen TUS datos (semana 28/11 → 05/12)
- Facebook: 18 seguidores, 2.892 personas alcanzadas, 4.903 visualizaciones, 189 interacciones.
- **54 Reels → 2.603 vistas = 48 de media por Reel.** Los mejores rondan 200-270 vistas.
- **Retención: 4,3 s vistos de media** de unos 20 s. **Compartidos: 0.** Estos son los dos cuellos de
  botella, por encima de la hora de publicación.
- Interacciones por hora de México (45 posts medidos; muestra pequeña, solo orientativa):
  mejor a las **17 h** (8 interacciones en 5 posts) y **20 h** (5 en 4); bien 9 h, 15-16 h y 22 h;
  flojas 7 h, 12 h, 14 h y 21 h.
- Horario actual: posts y Reels de **7 a 23 h México**, nada de 0 a 6 h. Ya no es "24 h".

## 2. Lo que dice el exterior (estudios 2025-2026, datos globales)
- Sprout Social 2026 (2.000 M de interacciones): mejores martes-miércoles de 12 a 20 h; evitar la madrugada;
  el domingo es el peor día. https://sproutsocial.com/insights/best-times-to-post-on-facebook/
- Buffer 2026 (14 M de posts): miércoles-jueves por la mañana; el domingo, un 15 % menos de interacción.
  https://buffer.com/resources/best-time-to-post-on-facebook/
- Iconosquare 2026 y Dash Social 2025: en Facebook, "cuanto más tarde, mejor" (pico sobre las 21 h).
- Frecuencia: Hootsuite 2025 recomienda 1-2 posts al día; SocialPilot, 2-4. No hay datos públicos sólidos
  sobre una "separación mínima" ni pruebas de que publicar mucho reste alcance en Facebook.
  https://blog.hootsuite.com/how-often-to-post/
- **Meta (julio 2025 y marzo 2026):** el contenido "no original" pierde distribución en TODA la cuenta.
  Bordes, subtítulos, cambios de velocidad o narrar lo que ya se ve en pantalla no cuentan como aporte.
  https://creators.facebook.com/blog/combating-unoriginal-content
- **Instagram (dic-2025): máximo 5 hashtags por post/Reel.** Sirven para indicar el tema, no para dar alcance.

## 3. Mini-consejo (skill `consejo`, versión barata)
- **Contraria:** 20 piezas al día con 18 seguidores y 48 vistas de media: estás enseñando a Facebook que tus
  Reels se abandonan a los 4 s. Más volumen de lo mismo multiplica esa señal negativa.
- **Primeros principios:** el problema no es la hora, es la retención (4,3 s) y los 0 compartidos. La hora
  mueve un 10-20 %; un buen gancho en los 3 primeros segundos puede multiplicar por 2-3.
- **Expansiva:** las noticias de gaming se publican en EE. UU./Europa de madrugada en México. Ser el primero
  en español a las 6-7 h con la gran noticia de la noche (State of Play, Nintendo Direct) es una ventaja real.
- **Forastera:** un seguidor nuevo que ve 3 Reels seguidos de la página con la misma plantilla deja de verlos.
- **Ejecutora:** no tocar todavía la madrugada. Mover peso a 13-23 h, separar las piezas ≥45 min,
  medir 7 días con el informe semanal.

## 4. Recomendación
1. **No pasar a 24 h.** La audiencia (México, UTC-6) duerme de 1 a 6 h y ningún estudio recomienda esa franja.
   Excepción: un despertador a las **6:30 h México** solo si hubo un evento grande por la noche (Direct, State of Play).
2. **Concentrar en tarde-noche:** ~70 % de las piezas entre **13 y 23 h México**, con dos picos:
   **13-15 h** y **19-22 h**. Por la mañana, 2 piezas (9 h y 11 h).
3. **Frecuencia:** con la retención actual conviene **menos y mejores Reels**. Propuesta para probar 7 días:
   **8 Reels + 6 posts + memes** (en vez de 10 + 10). El objetivo es subir de 4,3 s a más de 8 s y conseguir
   los primeros compartidos. Si la media de vistas por Reel sube, se vuelve a aumentar.
   *Ojo: esto choca con tu prioridad "10 reels al día". No lo he cambiado: decides tú.*
4. **Separación:** al menos **45 min entre dos piezas cualesquiera** y **90 min entre dos Reels**. Que no
   coincidan dos piezas de la misma franquicia en menos de 6 h.
5. **Si un día eliges 24 h (gratis y sin gastar IA):** de 0 a 6 h solo piezas 🟢 hechas de antemano:
   reciclar el mejor Reel de hace más de 7 días (con portada y gancho nuevos, para que no cuente como duplicado),
   recopilaciones "lo más visto de la semana" y memes. Se programan con los crons de GitHub Actions + cron-job.org
   que ya usas.

### Horario propuesto (UTC, para `config.yaml → horario`) — NO aplicado
Una pieza cada hora de 8:37 a 22:37 (hora de México), alternando Reel y post; Reels separados ≥90 min:
- reels: `["14:37", "16:37", "18:37", "20:37", "22:37", "00:07", "02:37", "04:37"]`
  (México: 8:37, 10:37, 12:37, 14:37, 16:37, 18:07, 20:37, 22:37)
- publicaciones: `["15:37", "17:37", "19:37", "21:37", "01:37", "03:37"]`
  (México: 9:37, 11:37, 13:37, 15:37, 19:37, 21:37)
- Los memes (hoy 10 al día a las :22, de 13:22 a 22:22) quedan a 15 min de los Reels: propuesta de bajarlos
  a 5 (14:07, 17:22, 19:07, 21:07, 23:07 México: ≥30 min de cualquier otra pieza) para no pisarse.
- Los crons de `.github/workflows/publicar.yml` y las alarmas de cron-job.org tendrían que coincidir.

Se revisa con `/reporte` dentro de 7 días, cuando haya un informe semanal nuevo.

## 5. Añadido: el día de hoy (06/12/2026, informe lanzado a las 15:2x México)
Comparando el informe de hoy (ventana 29/11→06/12) con el de ayer (28/11→05/12):
- **Seguidores:** Facebook 18 → **23** (+5 en un día, el mejor día hasta ahora); Instagram 6 → **8**.
- **Alcance:** 2.892 → **4.289** personas; visualizaciones 4.903 → **7.106**.
- **Reels:** 54 → 87 en la ventana, pero la **media por Reel no sube (48 → 47)** y la **retención baja
  (4,3 s → 3,8 s)**. Compartidos: siguen en **0**. Ningún Reel de hoy entra en el top 8.
- **Posts con imagen de hoy (7:08, 9:08, 12:07, 14:08): 0 reacciones, 0 comentarios y 0 compartidos.**
- Hoy hubo piezas a solo **33-35 min** unas de otras (7:08 post → 7:41 reel; 9:08 → 9:43): justo lo que
  la separación ≥45 min quiere evitar.

**Conclusión:** hoy confirma la propuesta. Más volumen trae más alcance total y seguidores, pero cada Reel
rinde igual o peor, y la retención cae. El cuello de botella sigue siendo el gancho de los primeros 3 s,
no la cantidad. **Horario nuevo aplicado el 06/12/2026** (8 reels + 6 posts + 5 memes).