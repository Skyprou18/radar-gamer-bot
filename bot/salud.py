"""Parte de salud diario (consejo 08/12/2026): vigila el bot SIN IA y solo avisa si algo va mal.

Revisa las últimas 24 h:
- franjas del horario que no se publicaron (publicaciones y reels);
- ejecuciones fallidas de los workflows que publican;
- cuántas piezas salieron de verdad.
Si hay problemas → abre o actualiza el aviso (Issue) "🟡 Parte del día", que llega al correo y al móvil.
Si todo va bien → cierra ese aviso. Lo lanza .github/workflows/salud.yml cada noche.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta, timezone

from . import franjas, pagina, state
from .vigilar_token import _github

TITULO = "🟡 Parte del día: hay cosas que revisar"
WORKFLOWS = ("publicar.yml", "memes.yml", "series.yml")


def _franjas_perdidas(config: dict, estado: dict) -> tuple[int, list[str]]:
    h = franjas._horario(config)
    ahora = datetime.now(timezone.utc)
    limite = ahora - timedelta(minutes=int(h["ventana_min"]))  # las que aún se pueden recuperar no cuentan
    hechas = estado.get("franjas", {})
    total, perdidas = 0, []
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    for dia in (hoy - timedelta(days=1), hoy):
        for momento, tipo in franjas._franjas_del_dia(dia, h):
            if not (ahora - timedelta(hours=24) <= momento <= limite):
                continue
            total += 1
            info = hechas.get(franjas.clave(momento, tipo), {})
            if not info.get("ok"):
                mx = momento - timedelta(hours=6)  # hora de México
                perdidas.append(f"{tipo} de las {mx:%H:%M} (México) — {info.get('detalle') or 'no se lanzó'}")
    return total, perdidas


def _fallos_github() -> list[str]:
    desde = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    res = []
    for wf in WORKFLOWS:
        r = _github("GET", f"actions/workflows/{wf}/runs", params={"created": f">{desde}", "per_page": 100})
        if r is None or not r.ok:
            continue
        for run in r.json().get("workflow_runs", []):
            if run.get("conclusion") in ("failure", "timed_out", "startup_failure"):
                res.append(f"{run.get('name')} · {run.get('created_at', '')[11:16]} UTC · {run.get('html_url')}")
    return res


def main() -> int:
    config, estado = pagina.cargar_config(), state.cargar()
    total, perdidas = _franjas_perdidas(config, estado)
    fallos = _fallos_github()
    hace = time.time() - 86400
    piezas = [p for p in estado.get("publicadas", []) if (p.get("ts") or 0) >= hace]
    reels = sum(1 for p in piezas if "reel" in str(p.get("formato") or "").lower())
    resumen = (f"Últimas 24 h: {len(piezas)} piezas publicadas ({reels} reels). "
               f"Franjas: {total - len(perdidas)} de {total} hechas. Ejecuciones fallidas: {len(fallos)}.")
    print(f"[info] {resumen}")
    problemas = []
    if perdidas:
        problemas.append("**Franjas sin publicar:**\n" + "\n".join(f"- {x}" for x in perdidas))
    if len(fallos) >= 2:  # un fallo suelto se recupera solo en la siguiente franja
        problemas.append("**Ejecuciones fallidas:**\n" + "\n".join(f"- {x}" for x in fallos[:15]))
    if total and len(perdidas) >= max(2, total // 4):
        problemas.append("⚠️ Se perdió una cuarta parte o más de las franjas: revisa el token, las claves de IA o "
                         "el despertador de cron-job.org. Si no sabes qué es, abre un chat con Claude y pega este aviso.")
    abierto = None
    r = _github("GET", "issues", params={"state": "open", "per_page": 50})
    if r is not None and r.ok:
        abierto = next((i["number"] for i in r.json() if i.get("title") == TITULO), None)
    if problemas:
        cuerpo = f"{resumen}\n\n" + "\n\n".join(problemas)
        if abierto:
            _github("POST", f"issues/{abierto}/comments", json={"body": cuerpo})
        else:
            _github("POST", "issues", json={"title": TITULO, "body": cuerpo})
        print("[aviso] Hay problemas: aviso abierto/actualizado en GitHub.")
    elif abierto:
        _github("POST", f"issues/{abierto}/comments", json={"body": f"✅ Todo en orden. {resumen}"})
        _github("PATCH", f"issues/{abierto}", json={"state": "closed"})
        print("[ok] Todo en orden: aviso cerrado.")
    else:
        print("[ok] Todo en orden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
