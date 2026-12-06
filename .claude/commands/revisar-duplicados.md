---
description: Detecta Reels duplicados o ≥90 % parecidos (capturas + estado.json) antes de publicar
argument-hint: [carpeta de capturas, por defecto data/screenshots]
---
Revisa duplicados de Reels de Radar Gamer. Regla: un Reel es duplicado si es literalmente igual o ≥90 %
parecido (mismos clips/imágenes, mismo guion/texto o composición casi idéntica). Solo se permite repetir
si han pasado **al menos 24 h**.

1. **Datos (barato, sin IA):** en `data/estado.json`, compara los Reels de las últimas 48 h:
   - titulares/temas: similitud de texto con `difflib.SequenceMatcher` (≥0,9 = duplicado);
   - imágenes: `huellas_imagenes` (hash 8x8; ≤10 bits de diferencia = misma foto).
   Escribe el script en el scratchpad, no en el repo.
2. **Capturas:** mira las imágenes de `${ARGUMENTS:-data/screenshots}` (todas, no solo dos), agrúpalas
   por parecido y di qué patrón se repite (misma portada, mismo texto, misma plantilla).
3. **En la página (si hay acceso):** compara con los últimos Reels publicados (Graph API
   `/{page}/video_reels?fields=id,description,created_time,thumbnails`) — requiere `FB_PAGE_TOKEN`,
   que solo existe dentro de GitHub Actions; si no está, anótalo como pendiente.
4. Resultado: tabla Reel A · Reel B · % parecido · motivo · horas entre ambos · acción (OK / esperar /
   cambiar imágenes / borrar). Nunca borres nada sin que el usuario lo confirme.
