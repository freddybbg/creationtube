# Workflows de ComfyUI — LEER ANTES DE USAR

## ⚠️ `flux-klein-template.json` es una PLANTILLA NO VERIFICADA

Es un grafo FLUX genérico en formato API con nombres de modelo de ejemplo
(`REEMPLAZAR_...`). **Nunca se ha ejecutado** en la PC de Freddy ni en
ningún ComfyUI real. CreatorTube lo rechaza a propósito mientras los
nombres digan `REEMPLAZAR`, para que nadie lo confunda con FLUX ya
conectado. FLUX **no** está integrado hasta que exista el workflow real
de su PC y una imagen de prueba generada ahí.

Los placeholders que CreatorTube sustituye de forma segura (sobre el
JSON ya parseado, no con reemplazo de texto):

- `{{PROMPT}}` — prompt de la escena (texto)
- `{{NEGATIVE}}` — prompt negativo (texto, puede quedar vacío)
- `{{SEED}}` — semilla (número)
- `{{WIDTH}}` / `{{HEIGHT}}` — tamaño (números)

Si el workflow no trae placeholders, CreatorTube escribe en los campos
conocidos: `CLIPTextEncode.text` (nodo no negativo), `KSampler.seed` y
`Empty*LatentImage.width/height`.

## Lo que Freddy debe enviar: su `klein_api.json` real

El workflow que OmniTube ya usa en su PC con FLUX.2 Klein 4B, exportado
en **formato API**. Pasos exactos:

### Opción A — desde OmniTube (si expone el workflow)
1. Abre OmniTube y genera una imagen FLUX de prueba (para confirmar que
   el modelo carga en su RTX 3060).
2. Si OmniTube guarda el workflow en su carpeta (busca un `.json` con
   "klein" o "flux" en el nombre), copia ese archivo como
   `klein_api.json` a la carpeta `workflows/` de CreatorTube.
3. En `config.json` pon `"comfyui_workflow": "workflows/klein_api.json"`
   (o la ruta completa).
4. Envía ese mismo archivo a Milo para verificarlo nodo por nodo.

### Opción B — desde ComfyUI directamente
1. Abre ComfyUI en el navegador: `http://127.0.0.1:8188`
   (OmniTube lo arranca; déjalo abierto).
2. Carga el workflow FLUX que usa OmniTube, o arma el grafo FLUX Klein
   que ya le funciona.
3. Activa el modo desarrollador: engranaje de ajustes (⚙) →
   **"Enable Dev mode Options"**.
4. Aparece el botón **"Save (API Format)"**. Púlsalo y guarda el archivo
   como `klein_api.json` en la carpeta `workflows/` de CreatorTube.
   ⚠️ El "Save" normal guarda el formato de interfaz (con `nodes` y
   `links`) y CreatorTube lo rechaza con un mensaje claro: tiene que
   ser **API Format**.
5. En el nodo de texto positivo deja `{{PROMPT}}` como texto, o deja el
   texto normal: CreatorTube detecta el `CLIPTextEncode` principal.
   Igual con la semilla (`{{SEED}}` o el número que ya tenga).
6. En `config.json` pon `"comfyui_workflow": "workflows/klein_api.json"`.
7. Envía a Milo: `klein_api.json` + `reporte-comfyui.txt` (botón
   "Detectar mis modelos FLUX/Wan" con OmniTube abierto).

## Wan 2.2 (clips) — pendiente Fase 1

CreatorTube ya **detecta** los modelos Wan en el inventario y evalúa si
caben en 12 GB de VRAM (5B en fp8/gguf debería caber; 14B en fp16/bf16
probablemente no). Pero **generar clips Wan no está verificado**: falta
el workflow Wan exportado en formato API desde su ComfyUI y una prueba
real en su PC. Hasta entonces `generate_clip` responde con un error
honesto de "no verificado" en vez de entregar un clip falso. Cuando
pueda, Freddy exporta el workflow Wan igual que el de FLUX (Opción B) y
lo envía como `wan_api.json`.
