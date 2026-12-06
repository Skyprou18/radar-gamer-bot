---
description: Pieza rápida para una hora pico (tendencia + material ya listo, coste bajo)
argument-hint: [tema opcional]
---
Prepara UNA pieza rápida para la próxima hora pico de Radar Gamer. Tema: $ARGUMENTS (si está vacío,
elige la tendencia del momento con `python -m bot.main --prueba` o Google Noticias, sin gastar IA extra).

1. Horas pico vigentes: `data/research/horarios_2026-12.md` (por ahora 13-15 h y 19-22 h México).
   Comprueba en `data/estado.json` que no haya otra pieza en los últimos 45 min (no canibalizar).
2. Solo 🟢 o 🟡: copy + hashtags, imágenes rotadas o clip que el usuario ya puso en Drive.
3. Entrega: texto del post (gancho + 3-4 líneas + pregunta), 3 hooks si es Reel, hashtags (FB 5-8,
   IG 5), y la forma de lanzarlo: GitHub → Actions → "Publicar noticia gaming" → Run workflow →
   campo **Tema exacto** = el tema.
4. No publiques nada tú: deja el borrador en `outputs/scripts/flash_AAAA-MM-DD_HHMM.md`.
