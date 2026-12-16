# CreationTube v4.1 — tu herramienta de videos

## Instalar (una sola vez, 5 minutos)
1. Descomprime el ZIP en una carpeta, por ejemplo `Documentos\CreationTube`.
2. Doble clic en **1-INSTALAR.bat** y espera a que termine.
   - Si dice que no encuentra Python: instálalo de python.org marcando
     **"Add Python to PATH"** y vuelve a correr 1-INSTALAR.bat.
   - FFmpeg se instala solo con este paso; no tienes que buscarlo ni
     configurar rutas.
3. Doble clic en **2-ABRIR.bat**. Se abre tu navegador con la herramienta.

## Crear un video (los 3 clics)
1. Pega el pack completo que te da Milo (título + guion con `[IMG: ...]`).
2. Pulsa **Crear mi video**.
3. Cuando diga LISTO, abre la carpeta `output\<titulo-del-video>\`:
   - `video-final.mp4` — el video 1920x1080 con subtítulos
   - `miniatura.jpg` — miniatura 1280x720
   - `publicar.txt` — título, descripción y tags para copiar a YouTube
   - `subtitles.srt` — subtítulos para subir a YouTube

## Cola nocturna
Pon varios packs `.md` en la carpeta `queue\` y corre:
`python app.py queue`
Los hace uno por uno y renombra cada pack a `.hecho` o `.error`.
Si un video se interrumpe, al volver a correrlo sigue donde iba:
las escenas ya hechas no se repiten.

## Voz
Por defecto usa **edge-tts** (gratis, necesita internet, voz masculina en inglés
tipo Michael; en español cambia `"language": "es"` en config.json).
Sin internet usa la voz de Windows. Más adelante se puede conectar Piper
(100% local) poniendo sus rutas en config.json.

## Imágenes
- Sin configurar nada: dibuja escenas stickman de Mr. Taro de respaldo.
- Con tu ComfyUI de OmniTube: exporta tu workflow en formato API, pon
  `{{PROMPT}}` donde va el texto y `{{SEED}}` en la semilla, guárdalo junto
  a la app y escribe su nombre en `"comfyui_workflow"` de config.json.
  Si ComfyUI falla en una escena, usa la imagen de respaldo y sigue.

## Música
Pon un mp3 libre de derechos y escribe su ruta en `"music_file"` de
config.json. Se mezcla bajita (volumen 0.08) bajo la voz.

## Problemas
Mándale a Milo una captura de la ventana negra con el error y el pack que
pegaste. No borres la carpeta `output`: ahí queda el avance por escena.

## Investigar nichos y tendencias (v2)
En la pantalla principal, arriba: escribe un nicho y el idioma destino y
pulsa **Investigar**. Busca videos reales en YouTube, detecta outliers
(canal chico con muchas vistas, como el filtro de Pierre) y modela títulos
en español, inglés o portugués cambiando el ángulo. El reporte queda en
la carpeta `research\`.

Nichos listos: finanzas-personales, historias-dinero, oceano-prehistorico,
evolucion-humana, animales-extremos, que-pasaria-si, historia-oscura,
misterios, tecnologia-ia, salud-longevidad, negocios-empires, espacio.
O escribe cualquier tema libre.

## Piloto automático (v2)
`python autopilot.py oceano-prehistorico --lang es`
Investiga el outlier en inglés, modela el título en español y:
- si Ollama corre en tu PC (gratis, local), escribe el guion original y
  genera el video completo;
- si no, deja un pedido en `queue\` para que Milo entregue el pack.
La herramienta nunca publica en público sola: el video queda para que tú
lo revises y lo subas. Así se evita el rechazo por contenido reutilizado.

## Formatos y estilos (v3, como OmniTube mejorado)
Antes de crear eliges:
- **Formato:** Largo YouTube 16:9, Short vertical 9:16, Cuadrado 1:1.
  La miniatura sale en el tamano correcto de cada formato.
- **Estilo:** Stickman Mr. Taro, Pueblo 3D, Documental, Terror/misterio,
  Explicativo, Infantil, Anime, Realista, Retro/historia, Espacio/ciencia.
  Cada estilo cambia imagen, ritmo de voz, subtitulos y musica.
- **Idioma de la voz:** English o Espanol.

## Diagnostico (para que no falle)
Pulsa **Revisar mi PC antes de crear**. Te dice con ✅/❌/⚠️ si estan
Python, FFmpeg, voz, investigacion, ComfyUI y Ollama, y que hacer si
falta algo. Si algo opcional falta, la herramienta sigue con el respaldo
(imagenes stickman, voz de Windows, packs de Milo) en vez de romperse.

## APIs para mejor calidad gastando poco (v4)
En la pantalla eliges Calidad: **Gratis local ($0)**, **Barato API**
(~$0.66 por video de 10 min) o **Pro API** (~$4.30). El diagnostico
muestra el costo estimado antes de crear y cada gasto queda anotado en
`output\gastos-api.json`.

- **Claude** escribe el guion: Haiku ~$0.002 por guion, Sonnet ~$0.05.
- **ElevenLabs** pone la voz: Flash $0.04/min, v4 $0.08/min aprox.
- **WaveSpeed** hace las imagenes: desde $0.005 a $0.04 por imagen.
- **Higgsfield** hace clips de video para los ganchos: desde ~$0.038/seg.
  Ojo: video en TODAS las escenas sale caro (un video de 10 min serian
  $13+); por eso el modo Pro solo usa 6 clips cortos y el resto imagen
  con zoom, que se ve muy bien y cuesta centavos.

### Poner tus claves (solo en tu PC, nunca en chats)
Abre `config.json` con el Bloc de notas y pega cada clave en su campo
dentro de `"apis"`. Sin clave, esa parte usa la ruta gratis y nada se rompe.
- Claude: console.anthropic.com -> API Keys
- ElevenLabs: elevenlabs.io -> Profile -> API Keys (+ el ID de tu voz)
- WaveSpeed: wavespeed.ai -> API Keys (recarga saldo, sin suscripcion)
- Higgsfield: open.higgsfield.ai -> API Keys (clave formato id:secret,
  recarga minima $5; es saldo aparte de la suscripcion web)

## Mis canales (fase 1, master prompt)
En la barra lateral, **Mis canales**: The Paper Dollar, Finvora Money y el
canal en espanol de evolucion humana, cada uno con su idioma, formato,
estilo, voz, ritmo y reglas guardados en tu PC (creationtube.db). Pulsa
**Usar este canal** y la pantalla de crear se ajusta sola; los videos de
cada canal salen en su propia carpeta dentro de `output`, sin mezclarse.
Las actualizaciones en un clic nunca tocan esa base de datos.
