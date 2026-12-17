# CreatorTube — Instalación, actualización y restauración en Windows

CreatorTube (antes CreationTube) corre 100% local en tu PC:
Windows 11, RTX 3060 12 GB, 64 GB RAM, ComfyUI + FLUX + Wan + Ollama.

## Instalación (una sola vez)
1. Descomprime el ZIP en una carpeta tuya, por ejemplo `Documentos\CreatorTube`.
2. Doble clic en **1-INSTALAR.bat** y espera a que termine.
   - Si dice que no encuentra Python: instálalo de python.org marcando
     **"Add Python to PATH"** y vuelve a correr 1-INSTALAR.bat.
   - FFmpeg se instala solo con este paso (imageio-ffmpeg); no busques rutas.
3. Doble clic en **2-ABRIR.bat**. Se abre tu navegador en
   `http://127.0.0.1:8765` con el Centro de mando. Deja la ventana negra
   abierta mientras creas videos.

Requisitos que ya tienes: OmniTube/ComfyUI (FLUX y Wan), Ollama. Ábrelos
antes de detectar modelos o generar imágenes/guiones locales.

## Actualizar (desde la 5.2.0 en adelante: todo desde la app)
Instalas una vez y las demás versiones llegan solas:
1. CreatorTube revisa actualizaciones al arrancar (configurable en
   Sistema → Actualizaciones) y te avisa con la campana 🔔 si hay una.
2. Sistema → **Actualizaciones** → **Revisar actualizaciones** →
   **Descargar e instalar**. Verás la barra de progreso.
3. Antes de instalar: respaldo automático, verificación de integridad
   (sha256) y chequeo de que no haya un render en curso. Tus proyectos,
   videos, canales, base de datos, ajustes y claves **no se tocan**.
4. Si algo falla, se **revierte solo** a tu versión anterior.
5. Al terminar, pulsa **Reiniciar CreatorTube**.

Canal **Stable** por defecto. **Beta** es experimental y viene apagado;
actívalo solo si quieres probar versiones en desarrollo. La instalación
automática también viene apagada: tú decides cada actualización.

### Paso puente desde 5.1.1 (una sola vez, sin ZIP manual)
La versión 5.1.1 que tienes publicada solo conoce la lista antigua de
archivos. La ruta sin ZIP manual es en dos clics:
1. Publicar **5.1.3 puente** (mismos archivos de siempre, con el nuevo
   sistema de actualización dentro) → tú pulsas Actualizar una vez.
2. Publicar **5.2.0** completa → pulsas Actualizar otra vez y ya tienes
   la Fase 1 con verificación sha256.
Nada se publica sin tu "sí". Si prefieres, el ZIP manual sigue existiendo
como alternativa.

## Diagnóstico (cuando algo no funcione)
1. Doble clic en **3-DIAGNOSTICO.bat**.
2. Se genera `reporte-diagnostico.txt` (sin claves ni secretos) y
   `reporte-comfyui.txt` si ComfyUI responde.
3. Envíaselos a Milo con una captura de la ventana negra si hubo error.
Para conectar FLUX además hace falta tu workflow real: en ComfyUI activa
Dev mode y guarda **Save (API Format)** como `klein_api.json` (el mismo
que usa OmniTube), y mándaselo a Milo. Detalle en `workflows/README.md`.

## Restaurar una versión anterior
- Cada actualización guarda el código anterior en `backup-<versión>-<fecha>/`.
- Si la reversión automática no bastara: cierra CreatorTube, copia los
  archivos de esa carpeta de respaldo sobre la carpeta de la app
  (sin tocar `config.json`, `creationtube.db` ni `output/`) y abre de
  nuevo con 2-ABRIR.bat.
- Tus datos viven fuera del código: `config.json` (ajustes y claves),
  `creationtube.db` (canales/proyectos), `output/` (videos),
  `queue/`, `music/`, `research/`. Ninguna actualización los borra.

## Claves API (opcional, apagadas por defecto)
Las APIs pagadas (Claude, ElevenLabs, WaveSpeed, Higgsfield) vienen
**desactivadas**. Solo se activan si tú pones la clave en `config.json`
de tu PC **y** enciendes el interruptor en Sistema → Integraciones API.
Nunca pegues claves en chats. La ruta gratis (edge-tts + FLUX local +
Ollama) cuesta $0 por video.
