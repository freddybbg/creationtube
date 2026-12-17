# CreatorTube — Pack demo Fase 1 (bloqueado en VM, listo para la PC)

## Estado honesto
No se entregan videos demo de producción desde la VM de desarrollo:
no hay FLUX conectado y la narración edge-tts está bloqueada por el
proxy de red de la VM. Presentar placeholders/tono como demo de
calidad sería repetir el fallo de v4.1. Los renders de prueba 13/14
(horizontal 60–90 s y vertical 30–60 s) sí pasaron en modo Diagnóstico
etiquetado, con QC aprobado; no son demos de producción.

## Para generar los demos reales en la PC de Freddy
Requisitos: CreatorTube 5.2.0 instalada/actualizada, OmniTube abierto
(ComfyUI encendido), `klein_api.json` real colocado según
`workflows/README.md`, Ollama opcional, internet para edge-tts.

1. Doble clic `3-DIAGNOSTICO.bat` y enviar `reporte-diagnostico.txt` +
   `reporte-comfyui.txt` a Milo. Esto confirma FLUX, Ollama, NVENC y voz.
2. Abrir CreatorTube (`2-ABRIR.bat`) → Estudio de video.
3. Horizontal 60–90 s: formato 16:9, pegar el pack de ejemplo o un pack
   de 6 escenas, modo **Producción**, Producir. Revisar `qc-report.md`.
4. Vertical 30–60 s: Estudio de Shorts (9:16), pack de 4 escenas,
   modo **Producción**, Producir. Revisar `qc-report.md`.
5. Si Producción se pausa, no cambiar a Diagnóstico para “que salga”:
   enviar el error en español + reporte; la pausa es la guarda haciendo
   su trabajo.

## Criterio de demo válida
Imágenes reales FLUX con procedencia registrada, narración real
validada (sin tono), subtítulos sin JSON/prompts, QC passed, miniatura
desde imagen real. Cualquier otra cosa es diagnóstico, no demo.
