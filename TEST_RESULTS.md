# CreatorTube — Resultados de pruebas Fase 1

**Fecha:** 16 dic 2026 · **Entorno:** VM Linux de desarrollo (Python 3.12.3,
FFmpeg/ffprobe 8.1.2, Pillow 10.2, sin GPU NVIDIA). Las pruebas de la PC
Windows de Freddy (RTX 3060, ComfyUI/FLUX/Wan, Ollama, NVENC, arranque)
están marcadas **SKIP-NOT-VERIFIED / BLOCKED**: no se declara PASS sin
correrlas allí. La herramienta para correrlas es `3-DIAGNOSTICO.bat`.

## Cómo correr la suite
```
cd CreatorTube
python -m unittest discover tests -v
```
En Windows, tras `1-INSTALAR.bat`, el equivalente es
`py -3 -m unittest discover tests -v`. Duración en la VM: ~4 minutos
(casi todo renders FFmpeg reales a resolución completa, fps=12, preset
fast; los rellenos solo se usan en modo Diagnóstico etiquetado).

## Resultado real
Corrida completa WS-D (16 dic 2026, VM):
```
Ran 65 tests in 232.710s
OK (skipped=10, expected failures=1)
```
54 PASS reales, 10 SKIP NOT VERIFIED (PC de Freddy / red bloqueada),
1 expected failure = bug de producto en `render.srt_time()` (truncaba
milisegundos). **Ese bug ya fue corregido por el coordinador** y el test
`test_15_srt_fractional_seconds_bug` se re-corrió solo: **OK**; el
marcador `expectedFailure` fue retirado. La corrida final de cierre se
registra al final de este archivo.

Evidencia adicional de integración (coordinador, copia desechable):
endpoints `/`, `/app.js`, `/api/dashboard`, `/api/channels`,
`/api/styles`, `/api/health`, `/api/models`, `/api/costs`,
`/api/settings`, `/api/update/status`, `/api/notifications` → 200,
título CreatorTube; build diagnóstico 1920x1080, 18.4 s, audio,
`DIAGNOSTICO.txt` y `qc-report.md`; modo Producción bloqueó tono demo
(`PipelinePaused`, español) y fuga JSON (`ProductionGuardError`).
Actualizador con release simulado local: 16/16 (feliz, hash corrupto
rechazado, código roto revertido, Beta oculto en Stable,
config/DB/output intactos). ComfyUI/Ollama contra mocks: 62 aserciones
WS-B PASS, 0 FAIL (mocks etiquetados como pruebas, no comportamiento
del producto).

## Las 25 pruebas de Freddy
| # | Prueba | Estado | Evidencia / qué falta |
|---|---|---|---|
| 01 | Arranque Windows | SKIP-NOT-VERIFIED (+ parcial PASS) | Los 3 .bat existen y usan lanzador `py` (PASS en repo). Arranque real solo en su PC: doble clic `1-INSTALAR.bat`, `2-ABRIR.bat` o `3-DIAGNOSTICO.bat` y enviar reporte/captura. |
| 02 | Salud del sistema | PASS parcial + SKIP GPU | `health.run_health` estructura/estados/export sin secretos PASS; sin GPU, gpu/vram/nvenc = missing/not_verified honestos. Valores RTX 3060: SKIP hasta `reporte-diagnostico.txt`. |
| 03 | Dependencias | PASS | Detección `dep_*` coincide con import real; Pillow presente; requirements declara las 5. En VM edge-tts/yt-dlp/deep-translator/imageio-ffmpeg = missing honesto con arreglo. |
| 04 | FFmpeg/ffprobe | PASS | Ambos responden `-version` (8.1.2); health los marca available con versión y ruta. |
| 05 | Encoders | PASS detección + SKIP NVENC real | libx264 listado+usable (encode de prueba); h264_nvenc listado pero NO usable sin GPU; preferred=libx264. NVENC real SKIP hasta su PC. |
| 06 | ComfyUI conexión | PASS error+mock, SKIP real | Apagado = missing con error ES sin excepción. Mock: discover conecta, GPU/VRAM/cola leídos. Real SKIP: `reporte-comfyui.txt` con OmniTube abierto. |
| 07 | Modelos FLUX/Wan | PASS mock, SKIP real | Mock: inventario FLUX detectado con estado `not_verified` (detectar ≠ generar), nodos, plantilla REEMPLAZAR rechazada, formato UI rechazado. Real SKIP: nombres reales de sus modelos. |
| 08 | Imagen FLUX | PASS mock, BLOCKED real | Mock: PNG real >1000 B, procedencia comfyui, prompt con comillas/saltos sustituido sin romper JSON, seed/width numéricos. Sin workflow = error `klein_api.json`, ningún archivo fingido. Wan = NotVerifiedError. FLUX real BLOCKED: su PC + OmniTube abierto + `klein_api.json` + 1 imagen en RTX 3060. |
| 09 | Ollama | PASS error+mock, SKIP real | Apagado = missing honesto. Mock: conexión/versión/modelos, `select_model` = primero instalado (nunca inventado), sufijo `:latest` tolerado, modelo inexistente = error. Real SKIP: Ollama+modelo en su PC. |
| 10 | Guion estructurado | PASS lógica+mock, SKIP real | Guards valida/normaliza; rechaza JSON/`[IMG:]` en narración, copia prompt=narración, duración fuera de rango, campos vacíos. Mock: `generate_script` → pack limpio; inválido→reintento OK; siempre inválido → OllamaError. Real SKIP: disciplina JSON de su modelo. |
| 11 | Voz | PASS validación, SKIP edge-tts real | `validate_audio`: válido pasa, silencio y corrupto rechazados. Tono demo bloqueado en Producción, permitido solo Diagnóstico. Sin motor real Producción falla claro (nunca tono). ElevenLabs apagado aunque haya clave+pro. edge-tts real SKIP: red bloqueada por proxy en VM; verificar en su PC. |
| 12 | Escenas CRUD | PASS | Crear/editar/duplicar/borrar/reordenar en store; duplicar tras reordenar OK (regresión UNIQUE corregida); reorden incompleto = ValueError. |
| 13 | Render horizontal 60–90 s | PASS (diagnóstico) | 6 escenas FFmpeg reales → `video-final.mp4` 1920x1080, duración 60–90 s, audio, subtítulos quemados, QC passed, DIAGNOSTICO.txt/miniatura/publicar.txt. |
| 14 | Render vertical 30–60 s | PASS (diagnóstico) | 4 escenas → 1080x1920, 30–60 s, QC passed. |
| 15 | Subtítulos SRT | PASS | Parseo/tiempos crecientes y bloqueo de fugas JSON/`[IMG:]` PASS. Bug de milisegundos corregido y re-probado OK. |
| 16 | Render GPU | SKIP-NOT-VERIFIED | Requiere RTX 3060. Equivalente CPU corre en 13/14; el diagnóstico en su PC prueba el encoder preferido real. |
| 17 | Interrumpir+reanudar | PASS | Proveedor falla en escena 2 → PipelinePaused, proyecto paused, assets válidos guardados, sin video final. Reanudar genera solo imágenes [1,2], hashes escena 0 intactos, termina done, eventos paused+done. |
| 18 | Corrupción | PASS | PNG/WAV/MP4 corruptos: al reanudar solo se regenera la imagen corrupta (calls=[1]), lo válido intacto (hash), QC passed. |
| 19 | Placeholder producción | PASS | Proveedor `placeholder` → pausa + archivo borrado + nunca done. Sin proveedor (None) → pausa con error FLUX claro. Matriz de procedencia completa. |
| 20 | JSON crudo | PASS | Pack con JSON en narración rechazado al crear (también en diagnóstico); `[IMG:]` filtrado y escena >120 palabras rechazados; pack limpio pasa. |
| 21 | Canales+migración | PASS | CRUD+duplicar+activar persiste releyendo DB; semillas 3; DB antigua sin columnas extendidas migra sin perder el canal. |
| 22 | Proyectos | PASS | Proyecto/escenas/job/checkpoint/eventos persisten; `claim_next_job` atómico; `resume_plan` lista faltantes; borrar proyecto borra escenas. |
| 23 | UI/API humo | PASS | `api.handle` directo: dashboard/channels(≥3)/styles(22)/health/settings 200, claves solo `set`/vacía, `apis.enabled=false`. `web/` completo; `node --check app.js+i18n.js` OK. |
| 24 | Seguridad | PASS | Clave de prueba ausente en settings, health export, model_cards y redactores. Traversal `/api/assets/../` y `%2e%2e` bloqueado (403/404). Los 4 proveedores pagados se niegan con `enabled=false` con urlopen rigado para explotar (cero red); activado sin clave también se niega. |
| 25 | Regresión | PASS | `ejemplo-pack.md` parsea y pasa guardas. `build_compat` diagnóstico end-to-end en carpeta histórica. Updater seguro con release local: check detecta 9.9.9 sha256, `config.json` filtrado, apply OK protegiendo config/DB/output + respaldo + historial, hash corrupto rechazado, código roto revertido, Beta oculto en Stable y visible en Beta, rollback manual. |

## Diagnóstico en la PC de Freddy
Doble clic a `3-DIAGNOSTICO.bat` (idealmente con OmniTube abierto).
Tarda ~1–2 min, nunca se cae: cada sección envuelta, fallos como
`[ERROR]`. Escribe `reporte-diagnostico.txt` sin secretos (claves solo
puesta/vacía) y `reporte-comfyui.txt` si ComfyUI responde. Probado en
copia desechable: corrida completa 21 s, mini render diagnóstico
1920x1080 15.2 s h264+aac QC aprobado, estados honestos, guardas 6/6 OK.
**No enviar `config.json`.** Enviar: `reporte-diagnostico.txt` +
`reporte-comfyui.txt` + `klein_api.json` (exportado en formato API;
ver `workflows/README.md`).

## Corrida final de cierre
Tras corregir `srt_time()`, retirar `expectedFailure`, completar la
marca CreatorTube y envolver la generación de imagen suelta en el lock
de trabajo pesado, la suite completa se re-corrió en la VM:
```
Ran 65 tests in 224.692s
OK (skipped=10)
```
**55 PASS reales, 10 SKIP NOT VERIFIED, 0 FAIL.** Los 10 SKIP son las
pruebas que solo pueden pasar en la PC Windows de Freddy o con red
real de voz: arranque Windows, GPU/VRAM/NVENC reales, ComfyUI/FLUX
reales, Ollama real, guion Ollama real, edge-tts real y render GPU.

Verificación de integración adicional del coordinador (copia
 desechable): servidor real con `/`, assets web y endpoints API/legacy
200; título CreatorTube; settings con claves solo `empty`/`set`;
miniatura desde imagen real 1280x720 OK y error honesto 422 sin
proyecto/imagen; fallback puente con solo el set antiguo de archivos
sirve la UI legacy CreatorTube y rutas `/preflight`, `/channels`,
`/log`, `/update-check` 200; marcador compatible en los primeros 2000
bytes de `app.py`.
