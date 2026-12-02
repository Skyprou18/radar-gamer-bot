"""Franjas horarias: qué publicación o reel tocaba y si ya se hizo.

GitHub no garantiza los horarios programados: algunas ejecuciones se retrasan y otras ni se lanzan.
Por eso cada ejecución automática no publica "lo de su hora", sino la franja MÁS ANTIGUA que esté
pendiente dentro de la ventana de recuperación. Lo hecho se apunta en data/estado.json ("franjas"):
si una ejecución llega y su franja ya está hecha, no hace nada (nunca se duplica).

Las horas están en config.yaml (horario), en UTC. Los "cron" de .github/workflows/publicar.yml solo
son los avisos que despiertan al bot: deben caer en esas horas (o un poco después).
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

POR_DEFECTO = {
    "publicaciones": ["13:07", "15:07", "18:07", "20:07", "23:07", "02:07", "04:07"],
    "reels": ["13:37", "15:37", "16:37", "17:37", "19:37", "20:37", "22:37", "23:37", "01:37", "03:37"],
    "ventana_min": 100,       # una franja perdida se puede recuperar hasta 100 min después
    "max_intentos": 2,        # si una franja falla 2 veces (sin noticias, sin material), se da por perdida
}


def _horario(config: dict) -> dict:
    return {**POR_DEFECTO, **(config.get("horario") or {})}


def _franjas_del_dia(dia: datetime, h: dict) -> list[tuple[datetime, str]]:
    res = []
    for tipo, lista in (("post", h["publicaciones"]), ("reel", h["reels"])):
        for hhmm in lista:
            hh, mm = (int(x) for x in str(hhmm).split(":"))
            res.append((dia.replace(hour=hh, minute=mm, second=0, microsecond=0), tipo))
    return res


def clave(momento: datetime, tipo: str) -> str:
    return f"{momento:%Y-%m-%d %H:%M}|{tipo}"


def pendiente(config: dict, estado: dict, ahora: float | None = None) -> tuple[str, str] | None:
    """(clave, tipo) de la franja más antigua sin hacer dentro de la ventana, o None."""
    h = _horario(config)
    ahora_dt = datetime.fromtimestamp(ahora or time.time(), timezone.utc)
    hechas = estado.get("franjas", {})
    ventana = timedelta(minutes=int(h["ventana_min"]))
    hoy = ahora_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    candidatas = []
    for dia in (hoy - timedelta(days=1), hoy):
        for momento, tipo in _franjas_del_dia(dia, h):
            k = clave(momento, tipo)
            info = hechas.get(k, {})
            if info.get("ok") or info.get("intentos", 0) >= int(h["max_intentos"]):
                continue
            if timedelta(0) <= ahora_dt - momento <= ventana:
                candidatas.append((momento, k, tipo))
    if not candidatas:
        return None
    _, k, tipo = min(candidatas)
    return k, tipo


def marcar(estado: dict, k: str, ok: bool, detalle: str = "") -> None:
    franjas = estado.setdefault("franjas", {})
    info = franjas.setdefault(k, {"intentos": 0})
    info["intentos"] = info.get("intentos", 0) + 1
    info["ok"] = info.get("ok", False) or ok
    info["ts"] = int(time.time())
    if detalle:
        info["detalle"] = detalle[:120]
    # Solo se guardan los últimos 14 días
    limite = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%d")
    for vieja in [x for x in franjas if x[:10] < limite]:
        del franjas[vieja]


def resumen(config: dict, estado: dict, dias: int = 7) -> list[dict]:
    """Por día (UTC): franjas programadas, hechas y perdidas, de publicaciones y de reels."""
    h = _horario(config)
    franjas = estado.get("franjas", {})
    hoy = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    filas = []
    for i in range(dias, 0, -1):  # días completos (sin hoy)
        dia = hoy - timedelta(days=i)
        fila = {"dia": f"{dia:%d/%m}"}
        for tipo in ("post", "reel"):
            lista = [m for m, t in _franjas_del_dia(dia, h) if t == tipo]
            hechas = sum(1 for m in lista if franjas.get(clave(m, tipo), {}).get("ok"))
            fila[tipo] = (hechas, len(lista))
        filas.append(fila)
    return filas
