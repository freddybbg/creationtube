# CreatorTube — Diagnóstico del sistema

## Qué revisa
Sistema → **Salud del sistema** (o `3-DIAGNOSTICO.bat`) comprueba con
estados reales, sin inventar nada:

| Componente | Estados posibles |
|---|---|
| Sistema operativo y Python | disponible / incompatible |
| Dependencias (Pillow, edge-tts, yt-dlp, deep-translator, imageio-ffmpeg) | disponible / falta |
| FFmpeg y FFprobe (ruta y versión) | disponible / falta |
| GPU NVIDIA, controlador, CUDA, VRAM | conectado / falta / no verificado |
| NVENC (encode de prueba real, no solo listado) | disponible / falta |
| RAM y espacio en disco | disponible / aviso si queda poco |
| ComfyUI (servidor, modelos FLUX/Wan, nodos) | conectado / falta / requiere configuración |
| Ollama (servidor y modelos instalados) | conectado / falta |
| Motores de voz (edge-tts, Piper, Windows, ElevenLabs) | disponible / falta / requiere configuración |
| Configuración (workflow, claves presentes sin mostrarlas) | disponible / requiere configuración |

Estados: **conectado · disponible · falta · incompatible · requiere
configuración · no verificado · error**. Cada problema trae la solución
en español claro.

## Exportar sin secretos
El botón **Exportar** y `3-DIAGNOSTICO.bat` generan un reporte de texto
(`reporte-diagnostico.txt`) pensado para enviárselo a Milo: nunca incluye
claves API ni valores de credenciales, solo si están puestas o no.

## Qué significa cada bloqueo frecuente
- **ComfyUI no responde**: abre OmniTube primero (enciende ComfyUI en
  127.0.0.1:8188) y vuelve a detectar modelos.
- **FLUX no verificado**: falta el reporte de modelos y tu
  `klein_api.json` real (ver `workflows/README.md`). Hasta generar una
  imagen real en tu RTX 3060, CreatorTube no declara FLUX integrado.
- **Ollama no responde**: abre Ollama y confirma que tienes al menos un
  modelo instalado (`ollama list`).
- **NVENC no disponible**: el render usa CPU libx264 (funciona igual,
  más lento). NVENC solo se declara si un encode de prueba real pasa.
- **edge-tts falta**: corre 1-INSTALAR.bat; sin voz real, en modo
  Producción la creación se pausa con error claro (nunca un tono).

## Pruebas en tu PC
`3-DIAGNOSTICO.bat` también corre una mini-prueba de render en modo
Diagnóstico (etiquetada) y la auto-verificación de guardas. Las pruebas
que solo pueden pasar en tu máquina (arranque Windows, FLUX real,
Ollama real, NVENC real, voz de Windows) están listadas en
TEST_RESULTS.md como **no verificadas** hasta que envíes el reporte.
