# 🎮 Bot de noticias gaming para Facebook

Publica automáticamente **6 noticias de videojuegos al día** en tu página de Facebook, en español neutro.
Funciona gratis en la nube con **GitHub Actions** (tu PC puede estar apagado).

## Cómo funciona

1. Lee 14 medios de videojuegos (Eurogamer, Vandal, 3DJuegos, Hobby Consolas, IGN, GameSpot, PlayStation Blog, Xbox Wire…).
2. Se queda con las noticias de las últimas 12 horas y descarta ofertas, guías y las ya publicadas.
3. Una IA gratuita (Groq) elige la más interesante, evita repetir temas ya publicados y redacta el post **con sus propias palabras**: gancho, resumen, pregunta a la comunidad, fuente y hashtags.
4. Lo publica en tu página con el enlace a la noticia original.
5. Guarda lo publicado en `data/estado.json` para no repetir nunca.

---

## Puesta en marcha (una sola vez, ~30 minutos)

### Paso 1 — Crear la página de Facebook
1. Entra en <https://www.facebook.com/pages/create> con tu cuenta personal.
2. Ponle nombre, categoría **"Sitio web de videojuegos"** o **"Medio de comunicación/noticias"**, foto de perfil y portada.
3. Cambia `nombre:` en [config.yaml](config.yaml) por el nombre real de la página.

### Paso 2 — Conseguir el token de Facebook (permiso para publicar)
1. Ve a <https://developers.facebook.com>, inicia sesión y pulsa **Mis apps → Crear app**.
2. Elige el caso de uso **"Administrar todo en tu página"** y termina el asistente.
3. Abre el **Explorador de la API Graph**: <https://developers.facebook.com/tools/explorer>
   - Arriba a la derecha selecciona tu app.
   - En *Permisos* añade: `pages_manage_posts`, `pages_read_engagement`, `pages_show_list`.
   - Pulsa **Generate Access Token** y acepta, marcando tu página.
4. Copia ese token y pégalo en el **Depurador de tokens**: <https://developers.facebook.com/tools/debug/accesstoken>
   → pulsa **"Ampliar token de acceso"** (Extend Access Token) y copia el token largo nuevo.
5. Vuelve al Explorador, pega el token largo en el campo de token y consulta: `me/accounts`
   - En la respuesta verás tu página con su `id` → este es tu **FB_PAGE_ID**.
   - Y su `access_token` → este es tu **FB_PAGE_TOKEN**.
6. Comprueba el FB_PAGE_TOKEN en el Depurador: debe decir **Caduca: Nunca**. ✅

> ⚠️ Trata el token como una contraseña: no lo compartas ni lo pegues en ningún sitio salvo en los secretos de GitHub.

### Paso 3 — Clave de la IA (gratis, sin tarjeta)
1. Entra en <https://console.groq.com> e inicia sesión (puedes usar tu cuenta de Google).
2. Menú **API Keys → Create API Key** → nombre `radar-gamer-bot` → copia la clave (empieza por `gsk_`).
   Esta es tu **GROQ_API_KEY**. Solo se muestra una vez.

El plan gratis de Groq permite cientos de peticiones al día; el bot usa 6.

*Alternativas:* `GEMINI_API_KEY` (gratis, <https://aistudio.google.com/apikey>) o `ANTHROPIC_API_KEY`
(Claude, de pago, mejor redacción). El bot usa automáticamente la que encuentre.

### Paso 4 — Subir el proyecto a GitHub
1. Crea una cuenta en <https://github.com> si no tienes.
2. **New repository** → nombre `gaming-news-bot` → márcalo **Private** → *Create repository*.
3. En el repositorio vacío pulsa **"uploading an existing file"** y arrastra **todo el contenido** de esta carpeta
   (incluida la carpeta `.github`). Pulsa *Commit changes*.

### Paso 5 — Guardar los secretos
En tu repositorio: **Settings → Secrets and variables → Actions → New repository secret**. Crea estos 3:

| Nombre | Valor |
|---|---|
| `GROQ_API_KEY` | tu clave de Groq (paso 3) |
| `FB_PAGE_ID` | el id de tu página (paso 2.5) |
| `FB_PAGE_TOKEN` | el token de la página que nunca caduca (paso 2.5) |

### Paso 6 — Probar y activar
1. Pestaña **Actions** → si lo pide, pulsa *"I understand… enable them"*.
2. Elige **"Publicar noticia gaming"** → **Run workflow** → marca **Modo prueba** → *Run*.
3. Abre la ejecución y mira el log: verás el post redactado **sin publicarse**.
4. Si te gusta, vuelve a lanzarlo **sin** marcar el modo prueba: se publicará en tu página. 🎉

A partir de ahí se publica solo 6 veces al día. No tienes que hacer nada más.

---

## Personalizar

Todo se cambia en [config.yaml](config.yaml), sin tocar código:
- **Tono** de la página, **hashtags fijos**, **palabras a excluir**, **fuentes RSS**.
- `modo: "photo"` para subir la imagen del artículo en vez de publicar el enlace
  (ojo: el modo `link` es el recomendado porque usa la vista previa oficial de la fuente y evita problemas de derechos de imagen).

**Horarios**: en [.github/workflows/publicar.yml](.github/workflows/publicar.yml), las líneas `cron` (en hora UTC).
Añade o quita líneas para más o menos publicaciones. GitHub puede retrasarlas unos minutos; es normal.

## Probar en tu PC (opcional)

```powershell
pip install -r requirements.txt
```

```powershell
$env:ANTHROPIC_API_KEY="tu-clave"; python -m bot.main --prueba
```

```powershell
$env:FB_PAGE_ID="tu-id"; $env:FB_PAGE_TOKEN="tu-token"; python -m bot.main --comprobar
```

## Problemas frecuentes

| Mensaje en el log | Solución |
|---|---|
| `Faltan FB_PAGE_ID o FB_PAGE_TOKEN` | Revisa el paso 5: nombres exactos de los secretos. |
| `Facebook respondió 400 … (code=190)` | Token caducado o inválido: repite el paso 2. |
| `Facebook respondió 403 … (code=200)` | Al token le faltan permisos: repite el paso 2.3 marcando los 3 permisos. |
| `No hay ninguna clave de IA` | Falta el secreto `GROQ_API_KEY` (paso 3 y 5). |
| `clave rechazada (401)` | La clave de Groq está mal copiada: créala de nuevo y actualiza el secreto. |
| `respondió 429` | Límite gratis alcanzado: se reintenta solo; si sigue, publicará en la siguiente ejecución. |
| `AuthenticationError` | Solo si usas Claude: clave incorrecta o sin crédito. |
| `No hay noticias nuevas` | Normal de madrugada; publicará en la siguiente ejecución. |

## Buenas prácticas para crecer
- Responde a los comentarios de vez en cuando: Facebook premia la conversación.
- Mezcla de vez en cuando contenido propio (encuestas, memes, opiniones) con las noticias automáticas.
- Revisa cada semana las estadísticas de la página y ajusta horarios y tono en `config.yaml`.
