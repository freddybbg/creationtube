# CreatorTube — Informe Fase 1: Foundation and Production Core

**Versión candidata: 5.2.0 (local, NO publicada).** Publicada en GitHub:
5.1.1. La 5.1.2 preparada quedó absorbida en esta candidata. Nada se
publica sin el "sí" explícito de Freddy.

Nombre comercial definitivo: **CreatorTube**. El repositorio sigue siendo
`freddybbg/creationtube` y el sistema de actualización en un clic se
conserva y se perfecciona; la marca dentro de la app es CreatorTube.

## Resumen ejecutivo
La auditoría del 16 dic dio 45/100 técnico y 30/100 funcional: la v4.1
falló en la PC de Freddy entregando JSON crudo y placeholders como si
fuera un video. La Fase 1 ataca exactamente eso: guardas de producción
que bloquean rellenos, persistencia real, diagnóstico honesto, cliente
ComfyUI/Ollama construido y probado con mocks, interfaz SaaS futurista
completa, centro de actualizaciones seguro con reversión automática, y
suite de pruebas. Lo que solo puede probarse en su PC (FLUX real,
Ollama real, NVENC, arranque Windows) queda clasificado **BLOQUEADO /
NO VERIFICADO** con la herramienta de diagnóstico para desbloquearlo —
no se declara integrado sin una generación real.

## Antes / después
| | Antes (5.1.2) | Después (5.2.0 candidata) |
|---|---|---|
| Fallo de proveedor | placeholder/tono silencioso o JSON crudo | pausa con error en español, assets válidos guardados, reanuda solo lo que falta |
| Estado | sin proyectos/trabajos persistentes | SQLite: proyectos, escenas, assets con procedencia, cola, eventos |
| Diagnóstico | preflight básico | System Health con 7 estados reales + exportación sin secretos |
| Modelos IA | detección parcial | AI Model Manager con tarjetas/pruebas reales; pagadas sin gasto |
| ComfyUI | workflow genérico sin validar | detección de modelos/nodos, validación, reintentos, secuencial VRAM |
| Ollama | modelo fijo `llama3.1`, texto libre | modelo instalado real, salida estructurada validada |
| Interfaz | una pantalla | SaaS modular ES/EN, 7 pasos, 22 estilos, canales CRUD, pendientes etiquetados |
| Actualizaciones | botón básico sin integridad | Centro completo: sha256, respaldo, historial, canales, reversión automática |
| QC | ninguno | FFprobe automatizado + reporte por proyecto |
| Pruebas | ninguna automatizada | suite `tests/` + diagnóstico para su PC |

## Arquitectura
Python stdlib (sin framework) + SQLite + frontend modular sin build en
`web/`, servido por el mismo proceso en 127.0.0.1:8765. Módulos:
`guards` (producción), `store` (persistencia), `pipeline` (producción),
`voice`, `render`, `qc`, `health`, `comfyui`, `ollama`, `providers`,
`channels`, `styles`, `research`, `api`, `updater`, `autopilot`,
`diagnostico`. Dependencias pip: Pillow, edge-tts, yt-dlp,
deep-translator, imageio-ffmpeg.

**Decisión de stack:** React/TypeScript/Tailwind + FastAPI se rechazó
para Fase 1. Freddy instala y actualiza con doble clic y descarga de
archivos; una cadena de build Node rompería la instalación/actualización
en un clic ya verificada y añadiría modos de fallo no probables en su
PC. La interfaz modular sin build da el mismo aspecto SaaS futurista con
cero build y actualización archivo a archivo. Revisable si algún día hay
instalador empaquetado y Freddy lo elige.

## Clasificación por función (con evidencia)
### IMPLEMENTADO Y VERIFICADO (probado en la VM de desarrollo)
- Guardas de producción: tono bloqueado (PipelinePaused en español),
  JSON en narración bloqueado (ProductionGuardError), placeholder
  bloqueado — verificado en vivo y en `tests/`.
- Persistencia SQLite (proyectos/escenas/assets/trabajos/eventos),
  checkpoints, reanudación solo de piezas faltantes/inválidas.
- Render FFmpeg CPU: demo diagnóstico 1920x1080, 18.4 s, audio,
  subtítulos, DIAGNOSTICO.txt y qc-report generados.
- QC FFprobe con reporte JSON/MD por proyecto.
- System Health con estados reales y exportación sin secretos.
- AI Model Manager: estados reales; pagadas no se llaman (probado con
  red rigada para explotar: cero llamadas).
- Cliente ComfyUI y Ollama contra servidores mock (62 aserciones WS-B):
  éxito con procedencia, reintentos, rechazo de plantilla, sustitución
  JSON segura, guion estructurado con reintentos y rechazo de fugas.
- Interfaz completa + API (capturas en `docs/screenshots/`; endpoints
  200 verificados; CRUD canales/proyectos/escenas ejercitado).
- Centro de actualizaciones: release simulado local 16/16 — actualiza,
  protege config/DB/output, rechaza hash corrupto, revierte código
  roto, Beta oculto en Stable, historial registrado.
- Notificaciones internas desde eventos reales.
- Miniatura real desde imagen de escena (error honesto sin imagen real).
- Investigación de nichos con datos reales (research.py, verificado en
  trabajos anteriores; escaneo en vivo depende de yt-dlp).

### IMPLEMENTADO PERO NO VERIFICADO (necesita la PC de Freddy)
- Arranque en Windows 11 con los .bat (reportó "no funciona" sin captura).
- Generación FLUX real con su FLUX.2 Klein + `klein_api.json`.
- Guion Ollama real con su modelo instalado.
- NVENC en su RTX 3060 (detección con encode de prueba real).
- Voz edge-tts y voz de Windows en su PC (en la VM edge-tts está
  bloqueado por el proxy; en su PC conecta directo).
- Actualización real desde GitHub (puente 5.1.3 → 5.2.0) y reinicio.
- Aprobación visual de la nueva interfaz en su teléfono/PC.

### PARCIALMENTE IMPLEMENTADO
- Estilos: 20/22 funcionales; Stick Figure Animation y Motion Graphics
  pendientes (animación real), preset de imagen fija funcional.
- Música: archivos locales con volumen; sin biblioteca/licencias.
- Logo/banner de canal: URL/ruta anotada, sin subida en Fase 1.
- Smart Resource Manager: fundamentos (secuencial, caché, disco);
  completo en Fase 2/4.
- Cumplimiento: ganchos QC (fugas/procedencia); revisión profunda F3/5.
- i18n: pantallas principales ES/EN; detalles menores pueden quedar ES.

### NO IMPLEMENTADO (roadmap, etiquetado Pendiente en la UI)
Wan/clips IA (F2), Long Video to Shorts Engine (F2/5), Opportunity
Finder / Viral Radar / Channel Launcher / Cumplimiento (F3), Fábrica
autónoma / lotes / calendario (F4), publicación (F5), Channel
Intelligence / Optimizer / monetización (F6). Ver ROADMAP.md.

### BLOQUEADO
- **Demo con imágenes IA y narración real**: sin FLUX conectado ni voz
  real alcanzable en la VM, no se presenta relleno como demo. Se
  desbloquea con el reporte de su PC + `klein_api.json`; el pack de
  prueba de 3 escenas y `3-DIAGNOSTICO.bat` son el camino.
- **FLUX/Wan/Ollama/NVENC reales**: bloqueados hasta su reporte.

### FALLIDO
- Ninguna función entregada como fallida; los fallos encontrados en
  pruebas (colisión de IDs al reordenar escenas, manifiesto que se
  incluía a sí mismo en el hash, umbral de disco, `srt_time()` que
  truncaba milisegundos) se corrigieron y re-probaron.

## Pruebas
Detalle y resultados reales en TEST_RESULTS.md (25 pruebas de Freddy
mapeadas; las de su PC marcadas NO VERIFICADAS con instrucciones).
Suite WS-D en VM: 65 tests; corrida inicial 54 PASS, 10 SKIP NOT
VERIFIED y 1 expected failure por el bug de milisegundos SRT. Bug
corregido y corrida final de cierre: **55 PASS, 10 SKIP, 0 FAIL**
(224.692 s). Mocks ComfyUI/Ollama: 62 aserciones PASS. Actualizador simulado:
16/16. Diagnóstico en copia desechable: mini render 1920x1080, 15.2 s,
QC aprobado, guardas 6/6.

## Rendimiento medido (VM, CPU)
Demo diagnóstico 3 escenas 1920x1080: render completo en ~43 s en la VM
compartida. En su RTX 3060 con NVENC debe ser mucho más rápido; no se
afirma una cifra sin medirla allí.

## Costos
Ruta local (FLUX + Ollama + edge-tts): **$0 por video**. Pagadas
desactivadas por defecto con interruptor maestro; estimaciones y libro
de gastos en Monitor de costos; ninguna llamada pagada se hizo en Fase 1.

## Preparación para producción
Lista para la **prueba en su PC**, no declarada lista para producción
hasta: arranque confirmado, FLUX generando una imagen real, Ollama
generando un guion válido, NVENC/voz confirmados y aprobación visual.
Esa es la puerta de la Fase 1 que Freddy pidió: poco a poco, probado
en su máquina, o se dice "no pude" y se sigue con OmniTube.

## Riesgos y recomendaciones
1. Publicar por el puente 5.1.3 → 5.2.0 (dos clics, sin ZIP manual)
   solo con su "sí"; alternativa ZIP manual documentada.
2. Firma criptográfica del manifiesto como mejora de seguridad futura.
3. Cifrado local de claves en `config.json` (hoy texto plano local).
4. No avanzar a Fase 2 hasta cerrar la verificación en su PC.
