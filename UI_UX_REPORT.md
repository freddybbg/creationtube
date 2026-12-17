# CreatorTube — Informe UI/UX (Fase 1)

## Estándar de diseño aplicado
El estándar que Freddy aprobó el 15 dic 2026: futurista y moderno, nunca
cuadrado/plano/simple. Navy oscuro profundo, brillo cian/violeta, paneles
de cristal redondeados con profundidad, botones grandes con gradiente,
legible en teléfono, identidad propia (OmniTube solo como referencia de
organización por módulos; ninguna pantalla copiada).

Implementación sin build: HTML/CSS/JS modular en `web/` servido por el
mismo servidor Python local. Sin CDN ni fuentes externas: funciona sin
internet, se actualiza en un clic como el resto de la app y no añade
herramientas de compilación que puedan romperse en su PC. Decisión
documentada en PHASE_1_REPORT.md (React/TS rechazado en Fase 1 por
estabilidad de instalación; revisable si algún día hay instalador).

## Estructura (sidebar colapsable)
- **Espacio de trabajo**: Panel principal, Mis proyectos, Mis canales,
  Estudio de video (7 pasos), Estudio de Shorts (9:16, etiquetado como
  el mismo estudio con formato vertical)
- **Inteligencia de contenido**: Buscador de nichos, Tendencias, Temas,
  Competencia, Estudio de guion, Estudio SEO (datos reales de research.py)
  + Pendiente: Buscador de oportunidades F3, Radar viral F3, Lanzador de
  canales F3, Estrategia F4
- **Estudio creativo**: Generador de imágenes, Estudio de voz, Estilos de
  video (22), Miniaturas, Subtítulos, Música (local), Biblioteca
  + Pendiente: Video IA/Wan F2, Motor de Shorts F2
- **Automatización**: Cola de render + Pendiente: Piloto automático F6,
  Fábrica de contenido F4, Lotes F4, Calendario F4, Publicación F5
- **Rendimiento**: Monitor de costos + Pendiente: Inteligencia de canal
  F6, Optimizador F6, Monetización F6, Cumplimiento F3
- **Sistema**: Gestor de modelos IA, Salud del sistema, Integraciones
  API, Actualizaciones, Notificaciones, Ajustes, Ayuda
  + Pendiente: Gestor de recursos F2

Los módulos Pendiente muestran su fase y qué harán; no tienen datos
falsos ni botones decorativos.

## Pantallas verificadas con captura (docs/screenshots/)
dashboard, projects, studio, channels, styles, models, health, updates,
notifications, queue, costs — capturadas con Chromium headless contra el
servidor real, con datos reales (canales sembrados, proyecto creado por
la API, estados honestos "missing" en la VM sin ComfyUI/Ollama).

- **Panel principal**: solo datos reales (canales, proyectos por estado,
  trabajos corriendo, costo real del libro $0.00, conexiones con estado
  real). Sin estadísticas inventadas.
- **Centro de actualizaciones**: versión instalada, canal, última
  revisión, revisar/descargar-instalar con progreso, notas, historial,
  ajustes (Stable/Beta, al arrancar, intervalo, auto-instalar apagado).
- **Notificaciones**: campana con contador; eventos reales de trabajos y
  actualizaciones; email/Telegram marcados Pendiente y apagados.

## Accesibilidad y uso
- Objetivos táctiles grandes, contraste alto sobre navy, foco visible.
- ES por defecto con toggle ES/EN (detalles menores de formularios
  pueden quedar en ES en modo EN; anotado en KNOWN_ISSUES.md).
- Tema claro opcional; oscuro futurista por defecto.
- Indicador permanente de modo **Producción/Diagnóstico** en la barra
  superior; Diagnóstico avisa que usa rellenos etiquetados.
- Errores en español claro con la solución, nunca códigos crudos solos.
- Responsive: sidebar colapsable; revisable en el teléfono de Freddy
  (verificación visual final pendiente de su aprobación).
