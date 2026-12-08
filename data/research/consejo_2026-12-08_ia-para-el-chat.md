# Consejo: ¿usar OpenRouter u otra IA gratis para trabajar en el bot? (08/12/2026)

## La pregunta
El usuario quiere gastar menos de su suscripción de Claude cuando trabaja en el bot. Propone usar OpenRouter en el chat. Pide al consejo que decida sin favorecer a la empresa que creó a este asistente.

Datos de partida:
- La clave gratis de OpenRouter la usa ya el bot. Sin crédito comprado, las cuentas gratis de OpenRouter tienen un tope diario de peticiones a los modelos `:free`. Ese tope es por cuenta, no por clave.
- La app de escritorio de Claude Code solo funciona con modelos de Claude.
- Existen asistentes de programación gratis:
  - **Gemini CLI** (Google): se entra con la cuenta de Google y tiene una cuota diaria gratis propia, aparte de la clave del bot.
  - **Qwen Code**.
  - **aider** u **OpenCode**, conectados a modelos gratis de OpenRouter.
- El Claude Code de terminal también se puede redirigir a OpenRouter (`ANTHROPIC_BASE_URL`), aunque así no deja de usar modelos de pago.

## Contraria
Si el chat usa la cuenta gratis de OpenRouter, se come el tope diario que el bot necesita. El bot se quedaría sin respaldo en las horas pico, que es justo el fallo que se quería evitar.

Además, los modelos gratis se equivocan más con herramientas: editar archivos, ejecutar comandos, ver la pantalla. En un repo público que publica solo, un error que no se nota acaba en Facebook.

## Primeros principios
El problema no es "qué IA", sino **cuánto cuesta cada tarea**. Hoy se gastaron muchos tokens por dos motivos. Uno, una sola conversación gigante que se relee en cada mensaje. Dos, muchas capturas de pantalla. Hay tareas de dos tipos:
- **Rutinarias**: cambiar un texto, un horario o una lista. No necesitan el modelo más caro.
- **Difíciles**: depurar, diseñar, revisar imágenes. Ahí la calidad ahorra repeticiones.

## Expansiva
Un **modelo híbrido** aprovecha lo mejor de cada uno:
- **Gemini CLI**, gratis y con cuota propia de Google, aparte de la del bot, para lo rutinario y pequeño.
- **Claude**, para lo difícil y para lo que publica de verdad.

El `CLAUDE.md` del repo sirve también de guía para Gemini CLI (se copia como `GEMINI.md`).

## Forastera
Alguien de fuera vería que el usuario no es programador. Dos asistentes distintos que tocan el mismo código pueden pisarse: uno cambia algo y el otro no lo sabe. Hace falta una regla simple: **todo cambio pasa por el mismo script de subida, `subir_a_github.ps1`, y se prueba con el botón en modo prueba.**

## Ejecutora (mañana, gratis)
1. **No usar la clave de OpenRouter del bot en el chat.** Es del bot.
2. Instalar **Gemini CLI** (gratis, entrando con la cuenta de Google) y copiar `CLAUDE.md` como `GEMINI.md`. Usarlo para cambios pequeños y preguntas.
3. Aquí, con Claude: **un chat nuevo por tema** y menos capturas. Es el ahorro más grande e inmediato.

## Veredicto
- **Coinciden:** OpenRouter en el chat sale mal, porque compite con el bot por la misma cuota gratis. Lo que más ahorra no es cambiar de IA, sino cortar las conversaciones largas.
- **Chocan:** la expansiva quiere sacar ya el trabajo rutinario a una IA gratis; la forastera avisa del riesgo de que dos asistentes se pisen. Se resuelve con la regla de subir siempre con el mismo script y probar antes con el botón.
- **Punto ciego:** la cuota gratis de OpenRouter es **por cuenta**, no por clave. Crear otra clave no lo arregla.
- **Recomendación:**
  - **Híbrido.** Gemini CLI gratis para lo rutinario; Claude para lo difícil y lo que publica.
  - Chats cortos, uno por tema.
  - OpenRouter, solo para el bot.
- **Primer paso:** instalar Gemini CLI y crear `GEMINI.md`. **Medir en 7 días:** cuántas tareas se hicieron con cada uno y si alguna rompió algo.
