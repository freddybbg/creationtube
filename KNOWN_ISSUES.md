# CreatorTube — Problemas conocidos (Fase 1, candidata 5.2.0)

Honestidad primero: esto es lo que **no** está verificado o está limitado.
Nada de esta lista se presenta en la app como si funcionara.

## Bloqueado en la PC de Freddy (necesita su reporte)
1. **FLUX real sin conectar.** El cliente ComfyUI está construido y
   probado contra un servidor mock, pero ninguna imagen real se ha
   generado con su FLUX.2 Klein. Falta: `reporte-comfyui.txt` (con
   OmniTube abierto) + su `klein_api.json` real. Hasta entonces, en
   modo Producción sin workflow la creación se pausa con error claro.
2. **Arranque en Windows sin confirmar en 5.x.** Freddy reportó "no
   funciona" el 16 dic sin captura; la 5.1.2/5.2.0 no tienen confirmación
   en su máquina. `3-DIAGNOSTICO.bat` + captura de la ventana negra lo
   resuelven.
3. **Ollama real sin probar** (mock sí). Falta confirmar modelo instalado
   y un guion generado en su PC.
4. **NVENC real sin probar** (sin GPU en la VM de desarrollo). La
   detección hace un encode de prueba real; en su RTX 3060 debe pasar,
   pero no se declara hasta verlo.
5. **Voz edge-tts / voz de Windows sin probar en su PC.** En la VM de
   desarrollo edge-tts está bloqueado por el proxy de red; en su PC
   conecta directo. ElevenLabs nunca se ha llamado (sin autorización de
   gasto); su clave va solo en su `config.json`.
6. **Wan (clips IA) pendiente Fase 2** por diseño: interfaz preparada,
   `generate_clip` se niega con error honesto hasta verificar un clip real.

## Limitaciones conocidas
- **Actualización desde 5.1.1**: el actualizador viejo solo conoce la
  lista antigua de archivos. Ruta sin ZIP manual: puente 5.1.3 → 5.2.0
  en dos clics (ver WINDOWS_SETUP.md). Nada publicado sin el "sí" de Freddy.
- **Manifiesto sin firma criptográfica**: integridad por sha256 por
  archivo + origen GitHub del propio Freddy; si el repo se comprometiera,
  un manifiesto falso podría pasar el sha256. Firma del manifiesto queda
  como mejora de seguridad posterior.
- **Claves en texto plano** en `config.json` local (nunca en el repo).
  Cifrado local pendiente; el archivo no sale de su PC.
- **Investigación síncrona**: un escaneo yt-dlp puede tardar ~1 minuto;
  la interfaz lo avisa. Dependencia de yt-dlp ante cambios de YouTube.
- **Logo/banner de canal**: URL o ruta anotada, sin subida de archivos
  en Fase 1 (dicho en la interfaz).
- **Música**: solo archivos locales de `music/` con derechos del usuario;
  sin biblioteca en línea ni gestión de licencias en Fase 1.
- **Subtítulos**: por escena (SRT + quemados). Palabra por palabra y
  dinámicos: Fase 2.
- **Estilos pendientes**: Stick Figure Animation y Motion Graphics
  marcados Pendiente (animación real); su preset de imagen fija sí funciona.
- **i18n**: navegación y pantallas principales ES/EN completas; detalles
  menores de formularios pueden quedar en español en modo EN.
- **Demo de producción**: no hay video demo con imágenes IA porque FLUX
  no está conectado todavía; no se presenta relleno como calidad real.
  El pack de prueba + diagnóstico en su PC es la evidencia válida.

## Riesgos
- Repetir la decepción de v4.1 si se promete de más: por eso cada fase
  se prueba en su máquina antes de declararla lista.
- Costos API si se activan sin control: interruptor maestro apagado por
  defecto, libro de gastos y estimaciones justificadas en Cost Monitor.
