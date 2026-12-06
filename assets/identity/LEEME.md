# Identidad IA (voz y rostro) — SOLO EN LOCAL / DRIVE PRIVADO

Este repo es público: aquí no se sube nada (lo bloquea `.gitignore`).

- `voice/`: 1-3 min de tu voz limpia (WAV/MP3, sin música, una sola persona) para clonar.
- `face/`: 1 vídeo de 30-60 s mirando a cámara, buena luz, fondo liso (para avatar).

Uso previsto (semáforo de coste):
- 🟡 Voz clonada + edición: solo en reels con potencial (tema masivo o tendencia), máx. 1-2 al día.
- 🔴 Avatar con tu cara: solo piezas "estrella" (1-2 por semana), nunca en piezas de relleno.

Pendiente para activarlo: elegir proveedor de voz (opciones gratis: Coqui XTTS-v2 / F5-TTS en local;
de pago: ElevenLabs) y de avatar (HeyGen / Synthesia, de pago). Mientras tanto el bot usa la voz
gratuita edge-tts (`reels.voz` en config.yaml).
