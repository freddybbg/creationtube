"""CreatorTube - Diagnostico para la PC de Freddy (Fase 1).

Uso: doble clic en 3-DIAGNOSTICO.bat (o: py -3 diagnostico.py).
Revisa salud del sistema, ComfyUI/FLUX, Ollama, encoders (NVENC),
las guardas de produccion, hace un mini render de prueba de 3 escenas
en MODO DIAGNOSTICO (etiquetado, no es un video para publicar) y el
estado de actualizaciones. Escribe reporte-diagnostico.txt junto a la
app, SIN claves ni secretos, para enviarselo a Milo.

Nunca se cae: cada seccion va envuelta y un fallo se reporta como
estado, no como crash. No gasta creditos ni llama APIs pagadas.
Opciones: --sin-render (salta el mini render), --salida <ruta>.
"""
import argparse
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REPORT_PATH = ROOT / "reporte-diagnostico.txt"

# Pack corto de prueba (3 escenas). Solo diagnostico: tono + placeholder
# etiquetados prueban el montaje, NO la calidad de produccion.
_PACK_DIAGNOSTICO = """Title: Prueba de diagnostico CreatorTube
Thumbnail text: DIAGNOSTICO
Description: Mini render de prueba, no publicar.
Tags: diagnostico

# Prueba
[IMG: a bright sunrise over a calm city skyline, flat illustration, no text] This is a diagnostic test of the video assembly pipeline today.
[IMG: gold coins stacking into a small tower on a wooden table, no text] The voice here is a test tone and the image is a placeholder.
[IMG: a green check mark made of light over a dark background, no text] If this video exists, the render engine works on this computer.
"""


def _redact(text):
    """Quita claves/rutas privadas usando los redactores del producto."""
    out = str(text)
    for mod_name, fn_name in (("health", "redact_text"),
                              ("providers", "redact_secrets")):
        try:
            mod = __import__(mod_name)
            out = getattr(mod, fn_name)(out)
        except Exception:
            pass
    return out


def _load_cfg():
    cfg = {}
    path = ROOT / "config.json"
    if path.exists():
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    cfg.setdefault("comfyui_url", "http://127.0.0.1:8188")
    cfg.setdefault("ollama_url", "http://127.0.0.1:11434")
    cfg.setdefault("ffmpeg_path", "ffmpeg")
    cfg.setdefault("ffprobe_path", "ffprobe")
    return cfg


def _section(lines, title, fn):
    """Corre una seccion; un fallo queda como estado, nunca crash."""
    lines.append("")
    lines.append("=" * 64)
    lines.append(title)
    lines.append("=" * 64)
    try:
        result = fn()
        if isinstance(result, str):
            lines.append(result)
        elif result:
            lines.extend(str(x) for x in result)
        return result
    except Exception as e:
        lines.append(f"[ERROR EN ESTA SECCION] {type(e).__name__}: {e}")
        lines.append("Detalle tecnico (para Milo):")
        lines.append(traceback.format_exc(limit=3))
        return None


def _version_lines(cfg):
    version = "desconocida"
    try:
        version = json.loads(
            (ROOT / "version.json").read_text(encoding="utf-8"))["version"]
    except Exception:
        pass
    apis = cfg.get("apis") or {}
    keys = {k: ("puesta (oculta)" if apis.get(k) else "vacia")
            for k in ("claude_key", "elevenlabs_key", "wavespeed_key",
                      "higgsfield_key")}
    workflow = cfg.get("comfyui_workflow") or "(sin configurar)"
    return [
        f"CreatorTube version: {version}",
        f"Python: {sys.version.split()[0]} ({sys.executable})",
        f"Carpeta de la app: {ROOT}",
        f"Modo configurado: {cfg.get('mode', 'production')} | "
        f"Calidad: {cfg.get('quality', 'gratis')} | "
        f"Canal: {cfg.get('channel', '(sin canal)')}",
        f"ComfyUI URL: {cfg.get('comfyui_url')} | "
        f"Ollama URL: {cfg.get('ollama_url')}",
        f"Workflow FLUX configurado: {workflow}",
        f"APIs pagadas activadas: {bool(apis.get('enabled'))} "
        "(debe ser False salvo que tu lo actives a proposito)",
        "Claves (nunca se imprimen valores): "
        + ", ".join(f"{k}={v}" for k, v in keys.items()),
    ]


def _health_lines(cfg):
    import health
    report = health.run_health(cfg)
    return health.export_text(report)


def _comfyui_lines(cfg):
    import comfyui
    result = comfyui.discover(cfg, write_report=True)
    lines = [f"Estado: {result['state']} | URL: {result['url']}"]
    if result.get("error_es"):
        lines.append(result["error_es"])
    if result.get("gpu"):
        lines.append(f"GPU: {result['gpu']} | VRAM total: "
                     f"{result.get('vram_total_gb')} GB | libre: "
                     f"{result.get('vram_free_gb')} GB")
    counts = result.get("model_counts") or {}
    if counts:
        lines.append("Modelos por carpeta: " + ", ".join(
            f"{k}={v}" for k, v in counts.items()))
    flux = result.get("flux") or {}
    lines.append(f"FLUX: estado={flux.get('state')} "
                 f"modelos={flux.get('models')}")
    wan = result.get("wan") or {}
    lines.append(f"Wan: estado={wan.get('state')} | "
                 f"{wan.get('assessment_es', '')}")
    nodes = result.get("nodes") or {}
    if nodes.get("checked"):
        lines.append(f"Nodos relevantes presentes: "
                     f"{', '.join(nodes.get('present') or []) or 'ninguno'}")
        lines.append(f"Nodos relevantes ausentes: "
                     f"{', '.join(nodes.get('missing') or []) or 'ninguno'}")
    lines.append(f"Cola: {result.get('queue')}")
    lines.append("Inventario completo en reporte-comfyui.txt "
                 "(misma carpeta que este reporte).")
    return lines


def _ollama_lines(cfg):
    import ollama
    result = ollama.test_connection(cfg)
    lines = [f"Estado: {result['state']} | URL: {result['url']} | "
             f"Version: {result.get('version')}"]
    if result.get("error_es"):
        lines.append(result["error_es"])
    for model in result.get("models") or []:
        size = model.get("size_bytes")
        size_txt = f"{size / 1e9:.1f} GB" if size else "tamano ?"
        lines.append(f"  - {model.get('name')} ({size_txt})")
    if result.get("models"):
        try:
            lines.append(f"Modelo que usaria CreatorTube: "
                         f"{ollama.select_model(cfg)}")
        except Exception as e:
            lines.append(f"Seleccion de modelo: {e}")
    return lines


def _encoder_lines(cfg):
    import render
    enc = render.detect_encoders(cfg)
    lines = []
    for name in ("libx264", "h264_nvenc"):
        info = enc.get(name) or {}
        lines.append(f"{name}: listado={info.get('listed')} "
                     f"usable={info.get('usable')} | {info.get('detail')}")
    lines.append(f"Encoder preferido (auto): {enc.get('preferred')}")
    if enc.get("preferred") == "h264_nvenc":
        lines.append("NVENC funciona: los renders usaran tu GPU.")
    else:
        lines.append("NVENC no usable aqui: los renders usaran CPU "
                     "(libx264), mas lento pero funciona.")
    return lines


def _guards_lines(cfg):
    import guards
    checks = []

    def expect_blocked(label, source, kind):
        err = guards.check_asset_provenance(source, kind, "production")
        checks.append(f"[{'OK' if err else 'FALLO'}] {label}: "
                      f"{'bloqueado en produccion' if err else 'NO bloqueado'}")

    expect_blocked("Imagen placeholder", "placeholder", "image")
    expect_blocked("Voz tono demo", "demo-tone", "voice")
    expect_blocked("Asset sin procedencia", "", "image")
    json_errors = guards.check_narration('{"narration": "hola"}')
    checks.append(f"[{'OK' if json_errors else 'FALLO'}] JSON crudo en "
                  "narracion bloqueado")
    img_errors = guards.check_narration("[IMG: un gato] Hola mundo hoy.")
    checks.append(f"[{'OK' if img_errors else 'FALLO'}] Prompt [IMG:] en "
                  "narracion bloqueado")
    real_ok = guards.check_asset_provenance("comfyui", "image",
                                            "production") is None
    checks.append(f"[{'OK' if real_ok else 'FALLO'}] Imagen ComfyUI real "
                  "permitida en produccion")
    return checks


def _mini_render_lines(cfg):
    import pipeline
    import render
    diag_cfg = dict(cfg)
    diag_cfg.update({
        "mode": "diagnostic",
        "voice_engine": "demo",          # tono etiquetado, solo prueba
        "channel": "Diagnostico",
        "channel_id": "diagnostico",
        "render_profile": "fast",
        "encoder": "auto",
        "fps": min(int(cfg.get("fps") or 24), 24),
        "burn_subtitles": True,
        "music_file": "",
        "apis": {"enabled": False},      # cero gasto en el diagnostico
    })
    base = ROOT / "output" / "diagnostico-prueba"
    base.mkdir(parents=True, exist_ok=True)
    db_path = str(base / "diagnostico.db")
    project = pipeline.create_project_from_pack(
        _PACK_DIAGNOSTICO, cfg=diag_cfg, fmt="long", style="stickman",
        mode="diagnostic", db_path=db_path, root=base)
    result = pipeline.produce_project(
        project["id"], cfg=diag_cfg, log=lambda *a: None, db_path=db_path)
    final = Path(result["final_path"])
    probe = render.probe_media(diag_cfg, final)
    qc_checks = result["qc"]["checks"] if result.get("qc") else []
    failed = [c["name"] for c in qc_checks if c["status"] == "fail"]
    return [
        "MODO DIAGNOSTICO (tono + placeholder etiquetados): prueba el "
        "montaje, NO es un video de produccion ni para publicar.",
        f"Estado: {result['status']} | QC aprobado: "
        f"{result['qc']['passed'] if result.get('qc') else '?'}"
        + (f" | QC fallos: {failed}" if failed else ""),
        f"Video de prueba: {final}",
        f"Resolucion: {probe['width']}x{probe['height']} | "
        f"Duracion: {probe['duration_s']:.1f} s | "
        f"Codec: {probe['video_codec']} | Audio: {probe['has_audio']}",
        "Abre ese video: debes ver 3 escenas con subtitulos y oir un "
        "tono de prueba. Si se ve/oye, el motor de render funciona.",
    ]


def _flux_image_lines(cfg):
    """Genera UNA imagen FLUX real con ComfyUI (prueba de Fase 1)."""
    import comfyui
    out = ROOT / "output" / "diagnostico-prueba" / "flux-prueba.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    info = comfyui.generate_image(
        cfg,
        "cinematic photo of a woolly mammoth walking through a snowy "
        "ice age valley at sunset, dramatic light, ultra detailed",
        out, seed=42, width=1280, height=720, timeout_s=600)
    return [
        "IMAGEN FLUX REAL GENERADA EN TU PC: OK",
        f"Archivo: {out} ({out.stat().st_size} bytes)",
        f"Procedencia: {info}",
        "Abre esa imagen: si ves el mamut en la nieve, FLUX esta "
        "conectado y la Fase 1 queda probada.",
    ]


def _updater_lines(cfg):
    import updater
    status = updater.status(cfg.get("update_manifest_url", ""))
    settings = status.get("settings") or {}
    lines = [
        f"Version instalada: {status.get('installed')}",
        f"Canal de actualizaciones: {settings.get('channel')} | "
        f"Revisar al abrir: {settings.get('check_on_startup')} | "
        f"Descarga automatica: {settings.get('auto_download')} | "
        f"Instalacion automatica: {settings.get('auto_install')}",
        f"Ultima revision: {settings.get('last_check') or '(nunca)'}",
        f"URL de actualizaciones configurada: "
        f"{status.get('manifest_url_set')}",
    ]
    history = status.get("history") or []
    if history:
        last = history[-1]
        lines.append(f"Ultima actualizacion: {last.get('from')} -> "
                     f"{last.get('to')} resultado={last.get('result')} "
                     f"respaldo={last.get('backup')}")
    else:
        lines.append("Historial de actualizaciones: vacio todavia.")
    lines.append("Este diagnostico NO descarga ni instala nada.")
    return lines


_INSTRUCTIONS = [
    "QUE HACER AHORA (enviale esto a Milo):",
    "1. Este archivo: reporte-diagnostico.txt (esta en la misma carpeta",
    "   que CreatorTube, junto a 2-ABRIR.bat).",
    "2. El archivo reporte-comfyui.txt (misma carpeta; se genera al",
    "   detectar modelos con OmniTube/ComfyUI ABIERTO). Si dice que",
    "   ComfyUI no responde, abre OmniTube primero y corre otra vez",
    "   3-DIAGNOSTICO.bat.",
    "3. Tu workflow FLUX exportado en formato API: klein_api.json.",
    "   Como exportarlo: abre OmniTube/ComfyUI, carga tu workflow de",
    "   FLUX Klein, y en el menu de ComfyUI usa 'Save (API Format)'",
    "   (en versiones nuevas: menu -> Workflow -> Export (API)).",
    "   Guardalo como klein_api.json. Pistas de donde puede estar si",
    "   ya lo exportaste: la carpeta de descargas de tu navegador, la",
    "   carpeta de OmniTube, o dentro de ComfyUI en user/default/",
    "   workflows/. Pasos exactos tambien en workflows/README.md.",
    "   Sin ese archivo, CreatorTube no puede generar imagenes FLUX",
    "   reales y se negara a fingirlas con dibujos de respaldo.",
    "4. Si algo salio [ERROR] o FALTA arriba, mandale tambien una",
    "   captura de esta ventana. No mandes tu config.json: ahi van",
    "   tus claves y nunca deben salir de tu PC.",
    "",
    "Este reporte no contiene claves ni contrasenas: es seguro enviarlo.",
]


def run_diagnostico(sin_render=False, salida=None):
    cfg = _load_cfg()
    lines = [
        "CreatorTube - Reporte de diagnostico (Fase 1)",
        "(sin claves ni datos privados: seguro para enviar a Milo)",
    ]
    _section(lines, "1. VERSION Y CONFIGURACION (sin secretos)",
             lambda: _version_lines(cfg))
    _section(lines, "2. SALUD DEL SISTEMA", lambda: _health_lines(cfg))
    _section(lines, "3. COMFYUI / FLUX / WAN (abre OmniTube antes)",
             lambda: _comfyui_lines(cfg))
    _section(lines, "4. OLLAMA (guiones locales)",
             lambda: _ollama_lines(cfg))
    _section(lines, "5. ENCODERS DE VIDEO (NVENC probado de verdad)",
             lambda: _encoder_lines(cfg))
    _section(lines, "6. GUARDAS DE PRODUCCION (autoprueba)",
             lambda: _guards_lines(cfg))
    if sin_render:
        _section(lines, "7. MINI RENDER DE PRUEBA (3 escenas, diagnostico)",
                 lambda: "Saltado por --sin-render.")
    else:
        _section(lines, "7. MINI RENDER DE PRUEBA (3 escenas, diagnostico)",
                 lambda: _mini_render_lines(cfg))
    _section(lines, "7B. IMAGEN FLUX REAL (1 imagen, OmniTube abierto)",
             lambda: _flux_image_lines(cfg))
    _section(lines, "8. ACTUALIZACIONES (solo estado, no instala nada)",
             lambda: _updater_lines(cfg))
    lines.append("")
    lines.append("=" * 64)
    lines.append("9. SIGUIENTES PASOS")
    lines.append("=" * 64)
    lines.extend(_INSTRUCTIONS)

    report = _redact("\n".join(lines)) + "\n"
    out_path = Path(salida) if salida else REPORT_PATH
    try:
        out_path.write_text(report, encoding="utf-8")
        written = str(out_path)
    except Exception as e:
        written = f"(no pude escribir el reporte: {e})"
    return report, written


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Diagnostico de CreatorTube para enviar a Milo.")
    parser.add_argument("--sin-render", action="store_true",
                        help="salta el mini render de prueba")
    parser.add_argument("--salida", default="",
                        help="ruta del reporte (defecto: junto a la app)")
    args = parser.parse_args(argv)
    print("CreatorTube - Diagnostico")
    print("Revisando tu PC... esto puede tardar 1-2 minutos "
          "(incluye un mini video de prueba).")
    print("Consejo: deja OmniTube abierto para detectar tu FLUX/Wan.")
    print()
    try:
        report, written = run_diagnostico(sin_render=args.sin_render,
                                          salida=args.salida or None)
    except Exception as e:  # ultimo recurso: ni asi se cae sin decir nada
        print(f"Algo fallo corriendo el diagnostico: {e}")
        print("Mandale una captura de esta ventana a Milo.")
        return 0
    print(report)
    print("=" * 64)
    print(f"Reporte guardado en: {written}")
    print("Enviale a Milo: reporte-diagnostico.txt + "
          "reporte-comfyui.txt + klein_api.json (ver seccion 9).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
