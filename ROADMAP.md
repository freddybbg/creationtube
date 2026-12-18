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

## Fase 1.5 — Modo Fácil "3 clics" (idea modelada de Tres Clicks, 16 dic 2026)
No toca la Fase 1 ni se construye antes de probarla en la PC de Freddy.
Objetivo medible: de abrir la app a iniciar el render en menos de 2 minutos,
con 3 clics principales y cero términos técnicos. El Modo Pro (7 pasos)
queda intacto detrás de un botón.
- **Inicio con 2 botones grandes:** "Crear video fácil" (por defecto) y
  "Modo Pro". Canal activo ya seleccionado, sin reconfigurar cada vez.
- **Clic 1 — Elegir tema:** tarjetas de temas recomendados hoy para ese
  canal (título modelado, por qué funciona con datos, duración y estilo),
  botón "Dame otros temas" y opción "Tengo mi tema". Nunca página en blanco.
- **Banco de temas vivo por canal:** ~30 temas con estado
  nuevo/usado/descartado, fuente y enlace, ángulo cambiado, puntuación de
  oportunidad y saturación en el idioma destino; no repite temas usados.
  Se siembra a mano al inicio y lo alimenta el Viral Opportunity Radar
  (Fase 3) con el filtro de canal ganador: idioma poco saturado,
  1.000–100.000 subs, ≥3 videos >100.000 vistas, canal <90 días.
- **Recetas por canal:** cada canal guarda su receta completa (idioma, voz,
  personaje, estilo visual, duración, formato, subtítulos, música y reglas
  SEO, p. ej. Finvora sin precios). En Modo Fácil todo viene preseleccionado.
- **Clic 2 — Revisar y aprobar (única revisión):** título editable, muestra
  de voz de 10 segundos, personaje/estilo con vista previa y concepto de
  miniatura, todo ya elegido; botones "Cambiar" solo si Freddy quiere.
  Personaje con muestras: generar 4 opciones, aprobar 1 y guardarla
  (descriptor/semilla/referencia) para reusarla con consistencia.
- **Clic 3 — Crear video:** chequeo invisible previo (ComfyUI/Ollama/voz/
  disco); si falta algo, un solo mensaje en español simple con la acción
  exacta ("Abre OmniTube y vuelve"), nunca códigos de error. Progreso en
  lenguaje simple con % y tiempo estimado según su PC, pausar y continuar
  después reanudando solo las escenas faltantes.
- **Paquete listo al terminar:** ver el video, miniatura en tamaño celular,
  botones para copiar título/descripción/etiquetas/comentario fijado y
  checklist de revisión en una pantalla (título, miniatura, guion, sincronía
  voz-imagen, originalidad). Nada se publica sin su aprobación.
- Después, en su fase: aprobación desde el teléfono en red local y cola
  "hazme 3 videos esta semana" desde el banco de temas (Fase 4); el
  lanzador de canal nuevo pegando el link del canal modelo va en Fase 3.
- Prueba de aceptación en su PC: video corto de 3 escenas y luego uno
  completo, solo con los 3 clics, cerrando y reabriendo a mitad de render.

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

## Fase 5 — Publishing and Distribution (meta final de automatización)
Confirmado por Freddy el 16 dic 2026: la idea principal al final es que
CreatorTube **se conecte a sus canales de YouTube** (The Paper Dollar,
Finvora o cualquier canal suyo) para cerrar la automatización completa:
investigar → crear → subir → programar → medir, sin subir a mano.
- **Conectar canal con la API oficial de YouTube** (OAuth de Google, él
  inicia sesión y autoriza; la herramienta nunca pide ni guarda su
  contraseña de Google). Varios canales conectados a la vez, cada uno con
  su receta, banco de temas y calendario. Permisos mínimos, tokens solo
  en su PC, desconectar en un clic.
- Subida automática del video terminado con título, descripción,
  etiquetas, miniatura, subtítulos y lista de reproducción; programación
  de fecha/hora de publicación (privado hasta la hora elegida).
- **Plantilla de descripción bloqueada por canal:** la IA escribe solo la
  parte del video (resumen/capítulos) y la herramienta agrega siempre, sin
  poder quitarlo ni reescribirlo, el bloque fijo de ese canal. Finvora:
  su bloque de productos digitales (Digistore24 + ebook en Winnerfy +
  creditguidehub.com) con su regla de ningún precio en la descripción.
  The Paper Dollar: plantilla propia en borrador
  (`research/paper-dollar-description-template.md`, pendiente su aprobación;
  historias de dinero, suscripción, aviso educativo; no copiar el bloque de
  crédito de Finvora).
  Igual para etiquetas base, comentario fijado y enlaces por canal.
- **Niveles de automatización por canal, elegidos por Freddy:**
  1) Manual: crea el video y él sube; 2) Semi: sube en privado y él
  aprueba antes de publicar; 3) Autopilot: sube y programa solo, tras
  pasar QC y cumplimiento. El nivel 3 solo se activa por canal cuando
  la calidad ya esté probada en su PC; nada se publica sin esa activación.
- Cumplimiento y divulgación de contenido sintético antes de publicar;
  registro de cada subida (canal, video, hora, enlace) y reintento seguro
  sin duplicar videos si la conexión se corta.
- Exportaciones del Long Video to Shorts Engine a cada plataforma
  (TikTok/Instagram/Facebook con sus APIs oficiales, después de YouTube).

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

## MASTER UPGRADE PLAN (revision externa ChatGPT, 16 dic 2026 noche)
Vision: sistema integral de canales (investigacion -> marca -> guion ->
produccion -> QC -> publicacion -> analitica -> optimizacion), local-first
en RTX 3060 12GB, APIs pagadas opcionales y nunca sin autorizacion.
Tres modos sobre UN backend: Express (3 etapas tipo Tres Clicks),
Professional (control por escena tipo OmniTube) y AI Autopilot.
Modulos futuros por fase (ver plan completo en el reporte general):
- Fase 1 Core Stability: PRUEBA 1 video real 60-90s (8-12 escenas),
  PRUEBA 2 video largo 7-8 min 50+ escenas con metricas e interrupcion/
  reanudacion, PRUEBA 3 personaje consistente en 10 escenas,
  PRUEBA 4 actualizaciones 1 clic sin perdida. <- ESTAMOS AQUI
- Fase 1.5 Express & Characters: modo Express, Character Studio,
  consistencia visual (semilla fija NO basta como evidencia).
- Fase 2 Professional Production: Wan, voz profesional (ElevenLabs),
  edicion, subtitulos dinamicos, miniaturas.
- Fase 3 Content Intelligence: Global Niche Radar, Competitor
  Intelligence, Smart Topic Bank, Content Gap Finder, Hook Doctor,
  AI Channel Launcher.
- Fase 4 AI Director & Automation: director conversacional con
  herramientas reales y confirmaciones, Brand Memory por canal,
  Series Creator, Night Production, colas persistentes, Autopilot.
- Fase 5 Publishing: YouTube OAuth oficial, subida privada por defecto,
  plantillas de descripcion por canal intocables, sin contrasenas.
- Fase 6 Growth Engine: analitica, Channel Health Doctor, experimentos.
Reglas permanentes: solo botones reales; estados IMPLEMENTED AND
VERIFIED / NOT VERIFIED / PARTIAL / PENDING / BLOCKED / FAILED;
actualizaciones GitHub 1 clic con respaldo, integridad y rollback;
nunca claves en el repo publico; modelar no copiar; sin promesas de
vistas/ingresos/monetizacion.

## EXPLAINER STUDIO + WHY UNFOLDED (17 dic 2026)
Nuevo canal Why Unfolded ("Look closer. Learn why.", EN-US, Education,
paleta #101A31/#00DDE0/#FFB000/#F7F8FA, largos 6-10 min, Shorts 40-60s).
Reutilizable hoy: motor por escenas, FLUX local, voz, subtitulos, NVENC,
perfiles de canal, investigacion, QC, actualizaciones 1 clic.
IMPLEMENTED (5.2.3): perfil Why Unfolded + 6 estilos explainer reales
(hybrid-educational-documentary, 3d-educational-explainer,
engineering-explainer, how-things-work, animated-infographics,
cinematic-macro-documentary) que cambian prompt/composicion/ritmo.
PENDING (no simulado): Intelligent Visual Director automatico,
Technical Visualization por codigo (etiquetas/flechas exactas, Manim/
Blender), animacion 3D real vs apariencia 3D, Wan verificado,
Fact-Checking Engine con fuentes, Thumbnail Engine x3, Retention Engine.
Prueba: "Why Do Tires Have Tiny Rubber Hairs?" 60-90s antes del largo.

## INSTALADOR TIPO APP (despues, acordado 17 dic 2026)
CreatorTube-Setup.exe estilo OmniTube: escanea requisitos de la PC
(GPU/VRAM/RAM/Python/ComfyUI/Ollama/FFmpeg), instala lo que falte,
icono en Escritorio, ventana de app propia sin ventana negra.
Mismo motor y actualizaciones GitHub 1 clic. Despues de validar motor.
