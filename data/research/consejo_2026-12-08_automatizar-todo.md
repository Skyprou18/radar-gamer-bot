# Consejo: automatizar todo y pasar a Gemini CLI lo que pueda hacer (08/12/2026)

## La pregunta
El usuario quiere que todo funcione solo y que Gemini CLI (gratis) haga el trabajo que pueda.

Lo que hoy se hace a mano o en el chat:
- Revisar si hubo fallos.
- Leer el informe semanal.
- Bajar los vídeos oficiales (`.bat` del domingo, aún sin programar).
- Repetir la limpieza de Instagram.
- Avisar de problemas: hoy solo existe el Issue del token.

Lo que está en juego: menos tokens de Claude, y que nada falle durante horas sin que nadie se entere. Como el 06 y el 07/12, con 15 h sin publicar.

## Contraria
Un agente de IA con permiso para editar y subir código, ejecutándose solo, es la forma más rápida de romper un bot que publica sin supervisión. Gemini CLI en modo automático aceptaría cambios sin que nadie los revise.

Además, la cuota gratis de Gemini puede agotarse, y entonces la "automatización" falla en silencio. **Gemini nunca debe editar ni subir nada sin que el usuario esté delante.**

## Primeros principios
Casi todo lo rutinario **no necesita IA**: contar franjas hechas, detectar ejecuciones fallidas, avisar del token, programar una descarga. Eso es un script fijo, gratis e infalible (regla del proyecto: "tareas rutinarias = scripts deterministas").

La IA solo aporta donde hay que **interpretar**: explicar el informe semanal en lenguaje de gamer, priorizar qué mirar o hacer cambios que pida el usuario.

## Expansiva
- Un **parte de salud diario** en GitHub (sin IA) que abre un aviso solo si algo va mal, con este orden de gravedad:
  1. Franjas perdidas.
  2. Ejecuciones fallidas.
  3. IA agotada.
  4. Instagram frenado.

  Así nadie tiene que mirar nada cada día.
- **Gemini en modo lectura**, cada lunes en el PC: lee el informe semanal y deja un **resumen en español sencillo** con 3 acciones. No toca código.
- Las tareas del PC, programadas en Windows: vídeos oficiales los domingos y la limpieza de Instagram pendiente.

## Forastera
El usuario no es programador. No quiere mirar GitHub ni leer tablas: quiere **un aviso cuando algo va mal** y **un resumen corto los lunes**. Lo demás tiene que ser invisible.

## Ejecutora
1. `bot/salud.py` + `salud.yml` (diario, 23:50 México, sin IA): abre o actualiza el aviso "🟡 Parte del día" solo si hay problemas, y lo cierra cuando todo va bien.
2. Tarea de Windows **los lunes a las 11:00**: baja el informe y Gemini (solo lectura, sin herramientas) escribe `C:\Radar Gamer\Resumen semanal.md`.
3. Tareas de Windows: **vídeos oficiales los domingos a las 04:00** y **limpieza de Instagram una vez** (mañana a las 14:00).
4. Gemini interactivo sigue para lo que pida el usuario, siempre con él delante.

## Veredicto
- **Coinciden:** la vigilancia, los avisos y los programas se automatizan **sin IA**. Gemini se queda con lo que necesita interpretación (resúmenes) y los cambios a petición, **nunca editando solo**.
- **Chocan:** la expansiva quiere que Gemini lo haga todo; la contraria, que nunca trabaje sin supervisión. Se resuelve así: Gemini automático **solo lee**; si edita, el usuario está delante.
- **Punto ciego:** hasta hoy nadie vigilaba las franjas perdidas, solo el token. Ese es el aviso que faltaba.
- **Primer paso:** el parte de salud diario. **Medida a 7 días:** cuántos avisos abrió y si alguno detectó un fallo antes de que el usuario lo viera.
