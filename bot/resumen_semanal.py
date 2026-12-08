"""Resumen semanal en lenguaje sencillo (consejo 08/12/2026): la IA gratis (Gemini primero) lee el informe semanal
y deja un aviso (Issue) "📊 Resumen de la semana" que llega al correo y al móvil. Solo LEE: no toca nada del bot.
Lo lanza .github/workflows/informe.yml justo después de generar el informe."""
from __future__ import annotations

import sys
import time

from . import ia_gratis, pagina
from .vigilar_token import _github

PREFIJO = "📊 Resumen de la semana"

SISTEMA = """Eres el analista de Radar Gamer, una página gaming latina de Facebook e Instagram. El dueño NO es
programador y le gusta que le hablen como gamer, en español sencillo. Lee el informe y escribe, en Markdown:

**Cómo fue la semana** (2 frases, con las cifras clave: seguidores, vistas, retención de reels, compartidos).
**Lo mejor** (1-2 puntos con datos).
**Lo que preocupa** (1-2 puntos con datos; si falta algún dato, dilo).
**3 acciones para esta semana**, cada una marcada con quién la hace:
  - 🟢 Gemini CLI (cambios pequeños: textos, listas, horarios),
  - 🔵 Claude (arreglos de código, diseño, cosas nuevas),
  - 🙋 Tú (cosas de la cuenta, el móvil o decisiones).
Regla: usa SOLO los números del informe, no inventes nada. Máximo 180 palabras."""


def main() -> int:
    ruta = pagina.datos_dir() / "informe_semanal.md"
    if not ruta.exists():
        print("[aviso] No hay informe semanal que resumir.")
        return 0
    informe = ruta.read_text(encoding="utf-8")[:9000]
    texto = ia_gratis.chat([{"role": "system", "content": SISTEMA}, {"role": "user", "content": informe}],
                           pagina.cargar_config(), json_mode=False, max_tokens=900, temperature=0.4,
                           etiqueta="Resumen semanal")
    if not texto:
        print("[aviso] La IA gratis no respondió; el informe completo sigue en data/informe_semanal.md.")
        return 0
    titulo = f"{PREFIJO} ({time.strftime('%d/%m')})"
    cuerpo = (f"{texto.strip()}\n\n---\n📄 Informe completo: `data/informe_semanal.md` del repositorio.\n"
              "Para hacer una acción 🟢: abre `Abrir Gemini (tareas rutinarias).bat` y pégale la acción.")
    r = _github("GET", "issues", params={"state": "open", "per_page": 50})
    if r is not None and r.ok:  # el resumen anterior se cierra: solo queda abierto el de esta semana
        for i in r.json():
            if str(i.get("title", "")).startswith(PREFIJO):
                _github("PATCH", f"issues/{i['number']}", json={"state": "closed"})
    _github("POST", "issues", json={"title": titulo, "body": cuerpo})
    print(f"[ok] {titulo} publicado como aviso en GitHub.\n{texto}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
