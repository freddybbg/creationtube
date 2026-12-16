# CreationTube — Roadmap (Master Prompt de Freddy, 15 dic 2026)

Especificación completa: plataforma local-first de automatización YouTube
(Windows 11, RTX 3060 12GB, 64GB RAM), 90-95% del flujo automatizado,
sin promesas de vistas/ingresos, sin APIs pagadas sin autorización,
cada botón con función real, diseño futurista premium (nunca cuadrado).

## Fases y estado honesto
- Fase 1 Arquitectura + interfaz + salud del sistema + actualizaciones 1 clic
  - [x] Motor de render FFmpeg con checkpoints por escena y reanudación
  - [x] Actualizaciones en un clic (botón, respaldo, verificación)
  - [x] Diagnóstico de PC y detección de modelos ComfyUI (FLUX/Wan)
  - [x] Interfaz futurista (navy/cian/violeta, cristal, redondeada)
  - [x] Perfiles de canal (Finvora, Paper Dollar, español) en SQLite
        (`channels.py`, probado 15 dic: siembra, activación, endpoints y
        render corto en `output/<canal>/`; en código, sale en la próxima
        versión estable junto a FLUX — no como zip suelto, para no repetir
        el churn de versiones)
  - [ ] Repo GitHub de Freddy para publicar actualizaciones
- Fase 2 Investigación + guion + voz + imágenes + render
  - [x] Investigación de nichos/outliers con datos reales de YouTube
  - [x] Packs por escenas -> voz -> imagen -> subtítulos -> MP4
  - [ ] Conectar FLUX local (ComfyUI) con nombres exactos de su PC
  - [ ] Guion automático con Ollama local
- Fase 3 Video largo completo: subtítulos, miniaturas x3, SEO, QC
- Fase 4 Shorts Factory + calendario + multi-canal
- Fase 5 Publicación YouTube API (OAuth, privado por defecto) + compliance
- Fase 6 Analytics + monetización + automatización programada
- Fase 7 Pruebas, seguridad, manual ES/EN, instalador Windows

Regla: ninguna función se marca lista sin probarla de principio a fin.
