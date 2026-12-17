# Changelog — CreatorTube (antes CreationTube)

## 5.2.0 — Fase 1 Foundation and Production Core (candidata, NO publicada)
Nombre comercial definitivo: **CreatorTube**. El repositorio sigue siendo
`freddybbg/creationtube`; datos, canales y ajustes no cambian.

### Nuevo
- **Centro de actualizaciones + sistema seguro**: revisión al arrancar y
  periódica configurable, botón manual, versión instalada vs disponible,
  notas de la versión, historial, descargar e instalar en un clic con
  barra de progreso, integridad sha256, respaldo previo, protección de
  proyectos/canales/base de datos/ajustes/claves, verificación posterior
  y **reversión automática** si algo falla. Canales Stable/Beta (Beta
  apagado por defecto). Auto-instalación opcional, apagada por defecto.
- **Interfaz nueva completa** (web/): sidebar por módulos, Dashboard con
  datos reales, Video Studio en 7 pasos con estado guardado, Estudio de
  Shorts, Mis canales con CRUD completo, 22 estilos de video (20
  funcionales, 2 pendientes con motivo), editor de escenas, Thumbnail y
  SEO Studio, investigación de nichos real, Cola de render, Monitor de
  costos, Gestor de modelos IA, Salud del sistema, notificaciones,
  ES/EN, tema oscuro futurista (claro opcional). Módulos de fases
  futuras visibles como **Pendiente** con su fase, sin simulaciones.
- **Guardas de producción**: en modo Producción se bloquean imágenes de
  relleno, tonos de prueba, JSON/prompts en narración o subtítulos,
  archivos corruptos y videos incompletos marcados como listos. Ante un
  fallo el trabajo se pausa, guarda lo válido y se reanuda generando
  solo lo que falta. Modo Diagnóstico explícito y etiquetado.
- **Persistencia real** (SQLite): proyectos, escenas, assets con
  procedencia, cola de trabajos con prioridad/cancelar/reintentar,
  checkpoints y eventos (notificaciones).
- **System Health** con estados reales (conectado/disponible/falta/
  incompatible/requiere configuración/no verificado/error) y exportación
  sin secretos. **AI Model Manager** con tarjetas y pruebas reales.
- **ComfyUI** cliente completo: detección de modelos/nodos, workflows
  importables y validados, sustitución JSON segura, trabajos con
  monitoreo y reintentos, ejecución secuencial cuidando la VRAM.
  Generación FLUX real pendiente de verificación en la PC de Freddy.
- **Ollama**: detección, selección de modelo instalado, guion
  estructurado validado (narración y prompt visual separados).
- **Voz**: interfaz de motores (edge-tts, Piper, Windows, ElevenLabs
  desactivado por defecto), validación de audio (corrupto/silencio),
  regeneración por escena.
- **Render**: perfiles de calidad, detección NVENC honesta (encode de
  prueba real), progreso, cancelación, un trabajo pesado a la vez.
- **QC automatizado** con FFprobe y reporte por proyecto.
- **Diagnóstico para tu PC**: `3-DIAGNOSTICO.bat` genera
  `reporte-diagnostico.txt` sin secretos para enviárselo a Milo.
- **Suite de pruebas** automatizadas (`tests/`) mapeando las 25 pruebas
  pedidas; resultados reales en TEST_RESULTS.md.
- APIs pagadas con interruptor maestro `apis.enabled` (apagado por
  defecto): ninguna se dispara sin autorización, aunque haya clave.

### Conservado
Packs por escenas, canales sembrados (The Paper Dollar, Finvora Money,
canal en español), investigación de outliers con yt-dlp, formatos
16:9/9:16/1:1, subtítulos SRT + quemados, miniatura + publicar.txt,
actualizaciones en un clic, lanzadores .bat con `py`, errores en español.

## 5.1.2 — arranque y render robustos (preparada, no publicada)
Lanzador `py` de Windows, voz con respaldo, archivos de escenas dañados
se rehacen solos, errores en español claro con la solución.

## 5.1.1 — publicada 16 dic 2026
Corrección: `channels.py` incluido en el manifiesto de actualización
(perfiles de canal en SQLite). Verificada en vivo en GitHub.

## 5.1.0 — interfaz futurista + actualizaciones en un clic
Sidebar, diseño navy/cian/violeta, botón de actualización con respaldo,
repo `freddybbg/creationtube` conectado.

## 5.0 / v4.1 / v4 / v3 / v2 / v1
Historial en el informe de auditoría (16 dic 2026). v4.1 falló en la PC
de Freddy (JSON crudo + placeholders); de ahí nacen las guardas de
producción y la regla de probar cada fase en su máquina.
