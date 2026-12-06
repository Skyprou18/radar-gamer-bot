---
description: Informe de analítica + permisos de Facebook/Instagram + estrategia de horarios (barato en tokens)
---
Genera el informe de Radar Gamer en español, para alguien que no es programador. Ahorra tokens: lee
solo lo indicado y no abras código salvo que haga falta para un diagnóstico.

## 0. Verificación previa (sin esto no hay conclusiones)
1. ¿Hay CSV en `data/analytics/`? (exportados de Meta Business Suite → Estadísticas → Exportar datos).
   Si no hay, dilo y explica: Meta Business Suite → **Estadísticas / Insights** → Contenido →
   **Exportar datos (CSV)** → guardarlo en `data/analytics/`. La cuenta de Instagram debe ser
   **Profesional (Creador o Empresa)**. Si falta acceso de equipo: Configuración del negocio →
   **Usuarios → Personas** → **Invitar a personas / Agregar** → marcar los activos de Facebook e Instagram.
2. Lee `data/informe_semanal.md` (lo genera `informe.yml` cada semana) y `data/estado.json`
   (`publicadas[*].metricas`, `hora_utc`, `formato`). No leas el JSON entero: usa un script de Python
   que agregue por hora de México (UTC-6), formato y tema.
3. Permisos (de los registros de la última ejecución de `publicar.yml` e `informe.yml`, con `gh api`):
   - Comentarios FB: `pages_read_user_content` + `pages_manage_engagement`.
   - Comentarios IG: `instagram_manage_comments`. Estadísticas IG: `instagram_manage_insights`.
   - Borrado IG: botón "Borrar publicación" con Facebook = `-` y el id de Instagram (solo IG).
   Busca en los logs: "falta el permiso", "no tiene permiso", "no hay comentarios nuevos",
   "comentario(s) atendido(s)". No pidas ni muestres tokens.

## 1. Qué rinde mejor
Tabla corta: formato (reel / post / historia / meme), tema (franquicia), hora México → media de vistas,
segundos vistos, compartidos, comentarios. Señales que importan: compartidos y segundos vistos (retención),
no los "me gusta".

## 2. Horarios y cadencia (interno + externo)
Parte de `data/research/horarios_2026-12.md`. Compara con los datos nuevos y responde:
¿mantener 07-23 h México, concentrar tarde/noche o cubrir 24 h? ¿más o menos frecuencia? ¿separación
mínima entre piezas? Si se recomienda madrugada, solo con piezas 🟢 (recicladas, sin IA).

## 3. Acciones
3-5 acciones: duplicar lo que funciona, cortar lo que no, cada una con el cambio exacto en
`config.yaml` y cómo se medirá en 7 días. Guarda el informe en `outputs/calendar/reporte_AAAA-MM-DD.md`.
