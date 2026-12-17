# CreatorTube Fase 1 — Archivos creados/modificados (candidata 5.2.0 local)

Respaldo previo completo: `~/workspace/creationtube-backups/2026-12-16-1820/`
(fuera del árbol; SHA256SUMS.txt; diff limpio contra el origen 5.1.2).

## Nuevos
- Núcleo: `guards.py`, `store.py`, `voice.py`, `render.py`, `qc.py`, `pipeline.py`
- Integraciones: `health.py`, `comfyui.py`, `ollama.py`
- Interfaz/API: `api.py`, `web/index.html`, `web/app.css`, `web/app.js`, `web/i18n.js`
- Diagnóstico: `diagnostico.py`, `3-DIAGNOSTICO.bat`
- Pruebas: `tests/__init__.py`, `tests/_helpers.py`, `tests/test_01_05_system.py`,
  `tests/test_06_10_integrations.py`, `tests/test_11_15_voice_render.py`,
  `tests/test_17_20_resume_guards.py`, `tests/test_21_25_persistence_api_security.py`
- Workflows: `workflows/flux-klein-template.json` (plantilla NO verificada),
  `workflows/README.md`
- Docs: `README.md`, `CHANGELOG.md`, `PHASE_1_REPORT.md`, `TEST_RESULTS.md`,
  `WINDOWS_SETUP.md`, `SYSTEM_DIAGNOSTICS.md`, `UI_UX_REPORT.md`,
  `KNOWN_ISSUES.md`, `DEMO_PACK.md`, `MODIFIED_FILES.md`,
  `docs/screenshots/*.png` (11 capturas)
- Empaque puente: `bridge-5.1.3-manifest.json` (propuesta local, NO publicada)

## Modificados
- `app.py` (CreatorTube + marcador compatible, defaults Fase 1, monta
  api/web, rutas legacy, pipeline + proveedor ComfyUI, chequeos de
  actualización, demo=diagnóstico)
- `updater.py` (Centro de actualizaciones seguro: sha256, staging,
  respaldo, datos protegidos, reversión automática, Stable/Beta,
  historial, progreso; firmas check/apply conservadas)
- `providers.py` (interruptor maestro `apis.enabled=false`, pagadas sin
  gasto, redacción de secretos, costos)
- `styles.py` (22 estilos, 20 funcionales, 2 pendientes con motivo)
- `channels.py` (CRUD/duplicar, campos extendidos, migración ALTER TABLE)
- `autopilot.py` (Ollama estructurado vía `ollama.py`)
- `research.py`, `ejemplo-pack.md`, `1-INSTALAR.bat` (marca CreatorTube)
- `config.json` plantilla (modo producción, apis apagadas, updates;
  claves vacías)
- `version.json`, `manifest.json` (candidata local 5.2.0; NO publicada)
- `ROADMAP.md` (roadmap consolidado 6 fases), `LEEME-PRIMERO.md`

## No tocados / protegidos por diseño
Repo GitHub `freddybbg/creationtube` (sin publicar nada), base de datos
`creationtube.db`, `output/`, `queue/`, `music/`, `research/`, claves y
configuración real de Freddy. `__pycache__/` no forma parte del release.
