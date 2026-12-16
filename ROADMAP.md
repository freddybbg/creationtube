# CreatorTube — Roadmap consolidado

**CreatorTube** (antes CreationTube; el repositorio sigue siendo
`freddybbg/creationtube` y las actualizaciones en un clic no se rompen).
Plataforma local-first de creación, producción y automatización de canales
faceless para la PC de Freddy: Windows 11 Pro, RTX 3060 12 GB, 64 GB RAM,
ComfyUI + FLUX + Wan + Ollama + FFmpeg locales.

Reglas que no cambian en ninguna fase:
- Nada se marca "listo" sin probarlo de principio a fin; lo no verificado
  se dice como no verificado. Sin datos inventados ni botones decorativos:
  los módulos futuros se marcan **Pendiente** con su fase.
- APIs pagadas desactivadas por defecto; ningún gasto sin autorización de
  Freddy. Claves solo en `config.json` de su PC, nunca en chats ni en el repo.
- Modelar, nunca copiar: estructura ganadora + ángulo cambiado + guion
  original. Sin promesas de vistas, ingresos ni monetización.
- Producción bloquea rellenos: sin placeholders, sin tonos, sin JSON en
  narración/subtítulos. Diagnóstico es el único modo con rellenos, etiquetado.
- Diseño futurista premium (navy, cian/violeta, cristal, redondeado),
  identidad propia; OmniTube solo como referencia de organización.

## Fase 1 — Foundation and Production Core ✅ (esta entrega, candidata 5.2.0)
Estabilidad, arquitectura modular, diseño profesional, diagnóstico,
integración IA local, guardas de producción, render real y pruebas.
- [x] Respaldo completo previo + plan de cambios + inspección total del código
- [x] Guardas de producción (placeholder/tono/JSON/corruptos bloqueados,
      pausa con recuperación y reanudación solo de piezas faltantes)
- [x] System Health con estados reales + exportación sin secretos
- [x] AI Model Manager con estados reales y botones de prueba reales
      (pagadas sin gasto: no se prueban en vivo para no consumir créditos)
- [x] ComfyUI/FLUX: detección, workflows importables/validados, trabajos
      con reintento y ejecución secuencial — **generación real BLOQUEADA**
      hasta el reporte de modelos + `klein_api.json` de la PC de Freddy
- [x] Ollama: detección, selección de modelo, guion estructurado validado
      (verificado con mock; real pendiente en su PC)
- [x] Narración: interfaz de motores (edge-tts/Piper/Windows/ElevenLabs
      desactivado por defecto), validación de audio, regeneración por escena
- [x] FFmpeg: CPU libx264 + detección NVENC honesta, 16:9/9:16/1:1,
      progreso, perfiles de calidad, trabajos pesados secuenciales
- [x] Proyectos/escenas/trabajos persistentes (SQLite), cola de render
      con estados reales, checkpoints y reanudación
- [x] QC automatizado con FFprobe + reporte por proyecto (+ ganchos de
      cumplimiento: fuga JSON/placeholder/tono; revisión profunda Fase 3/5)
- [x] UI/UX SaaS oscura futurista: sidebar por módulos, Dashboard con
      datos reales, Video Studio 7 pasos, 22 estilos (20 funcionales,
      2 pendientes con motivo), Mis canales CRUD, editor de escenas,
      Thumbnail/SEO Studio, investigación real, Cost Monitor, ES/EN
- [x] **Centro de actualizaciones + sistema seguro**: revisión al arrancar
      y periódica configurable, botón manual, versión instalada vs
      disponible, notas, historial, descargar e instalar en un clic con
      progreso, integridad sha256, respaldo previo, protección de datos,
      verificación posterior y reversión automática; canales Stable/Beta
      (Beta apagado por defecto); auto-instalación opcional apagada
- [x] Centro de notificaciones interno (trabajos, errores, actualizaciones)
- [x] Fundamentos Smart Resource Manager: trabajos pesados secuenciales,
      caché de assets/reanudación, chequeo de disco antes de producir
- [x] Suite de pruebas automatizadas (25 pruebas de Freddy mapeadas) +
      herramienta de diagnóstico para su PC (`3-DIAGNOSTICO.bat`)
- [ ] Verificación en la PC de Freddy: arranque Windows, FLUX real,
      Ollama real, NVENC real, voz edge-tts/Windows (ver PHASE_1_REPORT.md)

## Fase 2 — Professional Visual Production
- Clips IA con Wan local (image-to-video/text-to-video) verificados en su PC
- **Long Video to Shorts Engine** (extracción narrativa, hooks propios,
  reencuadre 9:16, subtítulos dinámicos; exportación Shorts/TikTok/IG/FB
  en Fase 5)
- Consistencia de personajes, edición avanzada, transiciones, música/SFX
  con licencias, subtítulos palabra por palabra (faster-whisper)
- Smart Resource Manager completo: VRAM/RAM, descarga de modelos,
  temperatura si hay sensores, modo nocturno, bajo consumo, programación
- Miniaturas x3 conceptos + optimización de empaque

## Fase 3 — Content Intelligence
- **Channel Opportunity Finder** (puntuación de nicho con evidencia;
  por oportunidad: concepto, audiencia, idioma, diferenciación, estilo,
  estrategia, frecuencia, 30 ideas, calendario 30/60/90, costo justificado,
  riesgos)
- **Viral Opportunity Radar** (escaneos periódicos, outliers emergentes,
  alertas, investigación guardada; conceptos originales, nunca copias)
- **AI Channel Launcher** (kit de marca original, logo/banner, descripción,
  voz, calendario editorial, SEO, guiones iniciales, plan de lanzamiento;
  guarda el perfil en Mis canales; pasos manuales de YouTube documentados)
- Investigación de nichos/tendencias/competencia avanzada, storytelling,
  SEO inteligente, verificación de información
- **Monetization & Content Compliance** (revisión previa a publicar:
  originalidad, repetición, calidad narrativa, datos dudosos, assets sin
  licencia, divulgación de contenido sintético; avisa y pide revisión
  humana; nunca garantiza monetización)

## Fase 4 — Automation and Multi-Channel Management
- **Autonomous Content Factory** (producción semanal/mensual configurable,
  flujo completo investigación→producción→análisis, trabajos en segundo
  plano, reanudación tras reinicio; publicar solo con autorización, Fase 5)
- Agentes especializados (investigación, guion, dirección visual, voz,
  edición, miniaturas, SEO, QC) en modos Manual / Semi-automático / Autopilot
- Producción por lotes, calendario de contenido, scheduler, colas
  persistentes multi-canal, Smart Resource Manager programado

## Fase 5 — Publishing and Distribution
- Publicación con APIs oficiales (YouTube, Shorts, TikTok, Instagram,
  Facebook), OAuth con permisos mínimos, privado por defecto, revisión
  humana configurable; cumplimiento y divulgación sintética antes de publicar
- Exportaciones del Long Video to Shorts Engine a cada plataforma

## Fase 6 — Analytics and Growth
- **YouTube Channel Intelligence Center** (APIs oficiales, permisos
  mínimos, métricas reales sin inventar)
- **Content Performance Optimizer** (hooks, temas, duraciones, estilos,
  títulos, retención, horarios; sin causalidad falsa ni promesas virales)
- CTR/retención/ingresos disponibles, pruebas A/B de miniaturas cuando la
  plataforma lo permita, aprendizaje basado en resultados

## Historial de especificaciones integradas
Master prompt 15 dic 2026 (blueprint), master prompt Fase 1 16 dic 2026 y
requisitos adicionales 16 dic 2026 (nombre CreatorTube, Centro de
actualizaciones Fase 1, módulos roadmap asignados arriba). Las
especificaciones "OmniCreator/ViralFlow" quedaron como referencia; el
producto es CreatorTube.
