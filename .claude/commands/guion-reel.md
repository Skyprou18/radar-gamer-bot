---
description: Guion de Reel con 3 hooks, hashtags y semáforo de coste
argument-hint: <tema o enlace de la noticia>
---
Escribe un guion de Reel de Radar Gamer sobre: $ARGUMENTS

Reglas (español neutro, voz de la página en `config.yaml → pagina.tono`):
1. **Semáforo antes de escribir:** 🟢 imágenes rotadas / clips ya en Drive · 🟡 voz clonada o
   extracción de YouTube · 🔴 avatar con rostro. Elige el más barato que funcione y dilo.
2. **3 hooks para los primeros 3 segundos** (el resto del guion vale para los tres):
   A) pregunta directa · B) dato o afirmación fuerte (con la cifra real) · C) corte visual rápido
   (qué se ve en pantalla + texto de 3-5 palabras).
3. Cuerpo: 15-20 s hablados (~45-55 palabras), un dato por frase, cifras reales de la noticia,
   última frase = pregunta para comentarios. Aporte propio (contexto, opinión, comparación): Meta
   penaliza narrar lo que ya se ve en pantalla.
4. **Vídeo, en este orden:** clip del usuario en Drive `Reels para Facebook/<Juego>/<Saga>` →
   `<Juego> General` → otra saga del mismo juego → tráiler oficial (Steam/canal oficial) → gameplay de
   entregas anteriores → material temático → IA solo como último recurso. No descargues vídeos para
   las carpetas: solo se usan los que el usuario metió.
5. Plano a plano (cada ~1,6 s) con la imagen o clip de cada uno, sin repetir imágenes de reels de las
   últimas 24 h (`estado.json → huellas_imagenes`).
6. Hashtags: Facebook 5-8 específicos (juego, saga, estudio, plataforma, nicho) + #gaming #videojuegos;
   Instagram máx. 5 (límite desde dic-2025), los más específicos primero.
7. Guarda en `outputs/scripts/AAAA-MM-DD_<juego>.md`.
