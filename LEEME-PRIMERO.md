# CreatorTube — tu herramienta de videos (antes CreationTube)

Instalas una vez y las actualizaciones llegan desde la propia app.
Corre 100% local en tu PC. Sin publicar nada automáticamente.
APIs pagadas desactivadas por defecto: la ruta gratis cuesta $0.

## Instalar (una sola vez, 5 minutos)
1. Descomprime el ZIP en una carpeta, por ejemplo `Documentos\CreatorTube`.
2. Doble clic en **1-INSTALAR.bat** y espera a que termine.
   - Si dice que no encuentra Python: instálalo de python.org marcando
     **"Add Python to PATH"** y vuelve a correr 1-INSTALAR.bat.
   - FFmpeg se instala solo; no tienes que buscarlo ni configurar rutas.
3. Doble clic en **2-ABRIR.bat**. Se abre tu navegador con el Centro de
   mando. Deja la ventana negra abierta mientras creas videos.

## Crear un video
1. **Estudio de video** → Paso 1: canal, formato, estilo.
2. Paso 2: pega el pack completo de Milo (título + guion con
   `[IMG: ...]` por escena) o genera el guion con Ollama local.
3. Revisa voz (Paso 3), escenas (Paso 5), título/miniatura/SEO (Paso 6).
4. Paso 7: **Producir**. El video sale en `output\<canal>\<titulo>\`:
   - `video-final.mp4` — video con subtítulos
   - `miniatura.jpg` — miniatura
   - `publicar.txt` — título, descripción y tags para YouTube
   - `subtitles.srt` — subtítulos para subir a YouTube
   - `qc-report.md` — control de calidad automático

En modo **Producción** nunca entrega rellenos: si falta FLUX, la voz o
algo falla, se pausa con el error en español y se reanuda donde quedó.

## Conectar tus modelos (FLUX / Wan / Ollama)
Abre OmniTube primero (enciende ComfyUI). Luego en CreatorTube:
Sistema → **Gestor de modelos IA** → **Detectar mis modelos FLUX/Wan**.
Envía `reporte-comfyui.txt` a Milo. Para generar imágenes hace falta tu
workflow real `klein_api.json` (ver `workflows/README.md`).

## Actualizar
Sistema → **Actualizaciones** → Revisar → Descargar e instalar.
Respaldo automático, verificación de integridad y reversión sola si
algo falla. Nunca toca tus proyectos, canales ni ajustes.
Detalle completo en `WINDOWS_SETUP.md`.

## Si algo falla
Doble clic en **3-DIAGNOSTICO.bat** y envía `reporte-diagnostico.txt`
a Milo (no lleva claves). Salud del sistema también te dice qué falta
y cómo arreglarlo en español claro.
