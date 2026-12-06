---
name: consejo
description: >
  Somete una decisión importante de Radar Gamer (horarios, cadencia, frecuencia, formato, gasto de IA)
  a un "consejo" de 5 miradas y da un veredicto. Versión ligera y en español inspirada en el método
  LLM Council (Karpathy / aiwithremy). Úsala con "consejo:", "somételo al consejo", "pressure-test".
  No la uses para preguntas de sí/no o datos concretos.
---

# Consejo (versión ahorro de tokens)

Por defecto se hace TODO en un solo hilo, sin subagentes (≈1 respuesta). Solo si el usuario dice
"consejo completo" se lanzan 5 subagentes en paralelo (uno por mirada) y un juez: cuesta ~10x más.

1. **Contexto (máx. 3 archivos):** `CLAUDE.md`, `config.yaml` y el informe más reciente
   (`data/informe_semanal.md` o `data/research/`). Nada más.
2. **Pregunta neutra:** decisión + datos reales (números) + qué está en juego.
3. **Cinco miradas, 80-120 palabras cada una, sin suavizar:**
   - *Contraria:* qué va a fallar.
   - *Primeros principios:* qué problema estamos resolviendo de verdad.
   - *Expansiva:* qué oportunidad se está dejando pasar.
   - *Forastera:* qué ve alguien sin contexto (un seguidor nuevo).
   - *Ejecutora:* qué se hace mañana, gratis y con lo que ya existe.
4. **Veredicto:** dónde coinciden · dónde chocan · punto ciego · recomendación · primer paso
   (un cambio concreto en `config.yaml` o en un workflow, con su forma de medirlo en 7 días).
5. Guarda el resultado en `data/research/consejo_AAAA-MM-DD_<tema>.md`.
