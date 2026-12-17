#!/usr/bin/env python3
"""CreatorTube - System Health (Fase 1, WS-B).

Cada estado sale de una sonda real (archivo, proceso o HTTP local con
timeout corto). Nunca se inventa un "conectado": si la sonda no puede
confirmarlo, el estado es missing / not_verified / configuration_required.

Vocabulario de estados:
  connected | available | missing | incompatible |
  configuration_required | not_verified | error

run_health(cfg) nunca lanza excepcion: cada sonda captura sus errores.
export_text(report) produce un texto plano SIN claves ni rutas con el
nombre de usuario, listo para que Freddy se lo envie a Milo.
"""
import ctypes
import importlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent

STATES = ("connected", "available", "missing", "incompatible",
          "configuration_required", "not_verified", "error")

PROBE_TIMEOUT = 3  # segundos por sonda, maximo

_nvenc_cache = {}


def _comp(cid, label_es, label_en, state, detail="", fix_es=""):
    if state not in STATES:
        state = "error"
    return {"id": cid, "label_es": label_es, "label_en": label_en,
            "state": state, "detail": str(detail), "fix_es": fix_es}


def _run(cmd, timeout=PROBE_TIMEOUT):
    """Corre un comando corto; devuelve (returncode, salida_combinada)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def _http_json(url, timeout=PROBE_TIMEOUT):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _gb(nbytes):
    try:
        return round(float(nbytes) / (1024 ** 3), 1)
    except Exception:
        return None


# ---------------------------------------------------------------- sondas

def _probe_os():
    detail = f"{platform.system()} {platform.release()} ({platform.machine()})"
    if platform.system() == "Windows":
        return _comp("os", "Sistema operativo", "Operating system",
                     "available", detail)
    return _comp("os", "Sistema operativo", "Operating system", "available",
                 detail + " - entorno de desarrollo/pruebas; el destino es Windows 11")


def _probe_python():
    v = sys.version_info
    detail = f"Python {v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) >= (3, 10):
        return _comp("python", "Python", "Python", "available", detail)
    return _comp("python", "Python", "Python", "incompatible", detail,
                 "Instala Python 3.11 o 3.12 desde python.org y corre 1-INSTALAR.bat")


_DEPS = [
    ("pillow", "PIL", "Pillow (imagenes)"),
    ("edge_tts", "edge_tts", "edge-tts (voz gratis)"),
    ("yt_dlp", "yt_dlp", "yt-dlp (investigacion)"),
    ("deep_translator", "deep_translator", "deep-translator (titulos)"),
    ("imageio_ffmpeg", "imageio_ffmpeg", "imageio-ffmpeg (FFmpeg incluido)"),
]


def _probe_deps():
    comps = []
    for cid, mod, label in _DEPS:
        try:
            spec = importlib.util.find_spec(mod)
        except Exception:
            spec = None
        if spec is None:
            comps.append(_comp(f"dep_{cid}", label, label, "missing",
                               "no instalado",
                               "Corre 1-INSTALAR.bat (instala las dependencias)"))
            continue
        version = ""
        try:
            m = importlib.import_module(mod)
            version = getattr(m, "__version__", "") or ""
        except Exception as e:
            comps.append(_comp(f"dep_{cid}", label, label, "error",
                               f"instalado pero no importa: {e}",
                               "Corre 1-INSTALAR.bat; si sigue, manda captura a Milo"))
            continue
        comps.append(_comp(f"dep_{cid}", label, label, "available",
                           f"version {version}" if version else "instalado"))
    return comps


def _resolve_tool(cfg_value, fallback_names):
    """Devuelve la ruta usable de una herramienta o None."""
    candidates = [cfg_value] + list(fallback_names)
    for c in candidates:
        if not c:
            continue
        if Path(str(c)).exists():
            return str(c)
        found = shutil.which(str(c))
        if found:
            return found
    return None


def _ffmpeg_path(cfg):
    p = _resolve_tool(cfg.get("ffmpeg_path", "ffmpeg"), ["ffmpeg"])
    if p:
        return p
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return None


def _probe_ffmpeg(cfg):
    comps = []
    ff = _ffmpeg_path(cfg)
    if not ff:
        comps.append(_comp("ffmpeg", "FFmpeg (montaje de video)", "FFmpeg",
                           "missing", "no encontrado en config, PATH ni imageio-ffmpeg",
                           "Corre 1-INSTALAR.bat (lo instala solo)"))
    else:
        rc, out = _run([ff, "-version"])
        first = out.strip().splitlines()[0] if out.strip() else ""
        if rc == 0 and first:
            comps.append(_comp("ffmpeg", "FFmpeg (montaje de video)", "FFmpeg",
                               "available", f"{first} | ruta: {ff}"))
        else:
            comps.append(_comp("ffmpeg", "FFmpeg (montaje de video)", "FFmpeg",
                               "error", f"{ff} no respondio a -version: {out[:200]}",
                               "Corre 1-INSTALAR.bat; si sigue, manda captura a Milo"))
    fp = _resolve_tool(cfg.get("ffprobe_path", "ffprobe"), ["ffprobe"])
    if not fp and ff:
        sibling = Path(ff).with_name("ffprobe" + Path(ff).suffix)
        if sibling.exists():
            fp = str(sibling)
    if not fp:
        comps.append(_comp("ffprobe", "FFprobe (control de calidad)", "FFprobe",
                           "missing", "no encontrado",
                           "Viene con FFmpeg: corre 1-INSTALAR.bat"))
    else:
        rc, out = _run([fp, "-version"])
        first = out.strip().splitlines()[0] if out.strip() else ""
        state = "available" if rc == 0 and first else "error"
        comps.append(_comp("ffprobe", "FFprobe (control de calidad)", "FFprobe",
                           state, f"{first} | ruta: {fp}" if first else fp,
                           "" if state == "available" else "Corre 1-INSTALAR.bat"))
    return comps, ff


def _probe_nvidia():
    """GPU, driver, CUDA y VRAM via nvidia-smi. Sin GPU -> missing honesto."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        missing = "nvidia-smi no encontrado (sin GPU NVIDIA visible o driver no instalado)"
        fix = ("En tu PC: abre OmniTube/ComfyUI y confirma que usa la RTX 3060; "
               "si el driver NVIDIA no esta, instalalo desde nvidia.com")
        return [
            _comp("gpu", "GPU NVIDIA", "NVIDIA GPU", "missing", missing, fix),
            _comp("gpu_driver", "Driver NVIDIA", "NVIDIA driver", "missing",
                  missing, fix),
            _comp("cuda", "CUDA", "CUDA", "not_verified",
                  "sin nvidia-smi no se puede confirmar CUDA", fix),
            _comp("vram", "VRAM", "VRAM", "not_verified",
                  "sin nvidia-smi ni ComfyUI no se puede medir la VRAM", fix),
        ], None
    rc, out = _run([smi, "--query-gpu=name,driver_version,memory.total,memory.used",
                    "--format=csv,noheader,nounits"])
    if rc != 0 or not out.strip():
        err = out.strip()[:200]
        return [
            _comp("gpu", "GPU NVIDIA", "NVIDIA GPU", "error",
                  f"nvidia-smi fallo: {err}",
                  "Reinicia la PC; si sigue, reinstala el driver NVIDIA"),
            _comp("gpu_driver", "Driver NVIDIA", "NVIDIA driver", "error", err,
                  "Reinstala el driver NVIDIA"),
            _comp("cuda", "CUDA", "CUDA", "not_verified",
                  "nvidia-smi no respondio", ""),
            _comp("vram", "VRAM", "VRAM", "not_verified",
                  "nvidia-smi no respondio", ""),
        ], None
    parts = [p.strip() for p in out.strip().splitlines()[0].split(",")]
    name = parts[0] if len(parts) > 0 else "?"
    driver = parts[1] if len(parts) > 1 else "?"
    vram_total_mb = float(parts[2]) if len(parts) > 2 and parts[2].replace(".", "", 1).isdigit() else None
    vram_used_mb = float(parts[3]) if len(parts) > 3 and parts[3].replace(".", "", 1).isdigit() else None
    # CUDA: la cabecera de nvidia-smi sin argumentos trae "CUDA Version: X.Y"
    cuda = None
    rc2, out2 = _run([smi])
    if rc2 == 0:
        m = re.search(r"CUDA Version:\s*([0-9.]+)", out2)
        if m:
            cuda = m.group(1)
    gpu_info = {"name": name, "driver": driver, "cuda": cuda,
                "vram_total_mb": vram_total_mb, "vram_used_mb": vram_used_mb}
    comps = [
        _comp("gpu", "GPU NVIDIA", "NVIDIA GPU", "available", name),
        _comp("gpu_driver", "Driver NVIDIA", "NVIDIA driver", "available",
              f"driver {driver}"),
        _comp("cuda", "CUDA", "CUDA",
              "available" if cuda else "not_verified",
              f"CUDA {cuda} (segun nvidia-smi)" if cuda
              else "nvidia-smi no reporto version CUDA"),
        _comp("vram", "VRAM", "VRAM",
              "available" if vram_total_mb else "not_verified",
              (f"{round(vram_total_mb/1024,1)} GB total, "
               f"{round((vram_used_mb or 0)/1024,1)} GB en uso")
              if vram_total_mb else "nvidia-smi no reporto VRAM"),
    ]
    return comps, gpu_info


def _probe_nvenc(ff):
    """NVENC usable de verdad: mini encode de prueba (cacheado por ruta)."""
    if not ff:
        return _comp("nvenc", "NVENC (render con GPU)", "NVENC GPU encoding",
                     "missing", "sin FFmpeg no se puede probar NVENC",
                     "Corre 1-INSTALAR.bat")
    if ff in _nvenc_cache:
        return dict(_nvenc_cache[ff])
    rc, out = _run([ff, "-hide_banner", "-encoders"])
    if rc != 0 or "h264_nvenc" not in out:
        comp = _comp("nvenc", "NVENC (render con GPU)", "NVENC GPU encoding",
                     "missing",
                     "este FFmpeg no trae el encoder h264_nvenc; se usa CPU (libx264)",
                     "No es obligatorio: el render por CPU funciona, solo mas lento")
        _nvenc_cache[ff] = comp
        return dict(comp)
    # El encoder existe en la lista, pero solo un encode real prueba que
    # la GPU/driver lo acepta (en una VM sin GPU esto falla, y debe fallar).
    rc, out = _run([ff, "-hide_banner", "-y", "-f", "lavfi",
                    "-i", "color=black:s=256x144:r=10:d=0.3",
                    "-c:v", "h264_nvenc", "-f", "null", "-"])
    if rc == 0:
        comp = _comp("nvenc", "NVENC (render con GPU)", "NVENC GPU encoding",
                     "available", "mini encode h264_nvenc de prueba: OK")
    else:
        tail = " ".join(out.strip().splitlines()[-2:])[:220]
        comp = _comp("nvenc", "NVENC (render con GPU)", "NVENC GPU encoding",
                     "missing",
                     f"h264_nvenc esta listado pero el encode de prueba fallo "
                     f"(sin GPU NVIDIA usable aqui): {tail}",
                     "En tu PC con la RTX 3060 deberia funcionar; si no, "
                     "actualiza el driver NVIDIA. Mientras tanto se usa CPU.")
    _nvenc_cache[ff] = comp
    return dict(comp)


def _ram_bytes():
    """(total, disponible) en bytes, o (None, None)."""
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(st)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullTotalPhys, st.ullAvailPhys
            return None, None
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                info[k.strip()] = int(v.strip().split()[0]) * 1024
        return info.get("MemTotal"), info.get("MemAvailable")
    except Exception:
        return None, None


def _probe_ram_disk():
    comps = []
    total, avail = _ram_bytes()
    if total:
        state = "available" if total >= 8 * 1024 ** 3 else "incompatible"
        comps.append(_comp("ram", "Memoria RAM", "RAM", state,
                           f"{_gb(total)} GB total, {_gb(avail)} GB disponible",
                           "" if state == "available" else
                           "Con menos de 8 GB los videos largos pueden fallar"))
    else:
        comps.append(_comp("ram", "Memoria RAM", "RAM", "not_verified",
                           "no se pudo medir la RAM en este sistema"))
    try:
        usage = shutil.disk_usage(str(ROOT))
        free_gb = _gb(usage.free)
        state = "available" if usage.free >= 5 * 1024 ** 3 else "incompatible"
        comps.append(_comp("disk", "Espacio en disco", "Disk space", state,
                           f"{free_gb} GB libres de {_gb(usage.total)} GB "
                           f"(carpeta de CreatorTube)",
                           "" if state == "available" else
                           "Libera espacio: cada video y modelo ocupa GBs"))
    except Exception as e:
        comps.append(_comp("disk", "Espacio en disco", "Disk space", "error",
                           f"no se pudo medir: {e}"))
    return comps


def _probe_comfyui(cfg):
    base = str(cfg.get("comfyui_url") or "http://127.0.0.1:8188").rstrip("/")
    try:
        stats = _http_json(base + "/system_stats")
    except Exception as e:
        return _comp("comfyui", "ComfyUI (imagenes IA locales)",
                     "ComfyUI (local AI images)", "missing",
                     f"no responde en {base} ({type(e).__name__})",
                     "Abre OmniTube (arranca ComfyUI) y vuelve a revisar. "
                     "Sin ComfyUI no hay imagenes FLUX reales."), None
    dev = (stats.get("devices") or [{}])[0] if isinstance(stats, dict) else {}
    system = stats.get("system", {}) if isinstance(stats, dict) else {}
    detail = (f"conectado en {base} | GPU: {dev.get('name', '?')} | "
              f"VRAM total {_gb(dev.get('vram_total'))} GB, "
              f"libre {_gb(dev.get('vram_free'))} GB | "
              f"ComfyUI {system.get('comfyui_version', '?')}, "
              f"Python {system.get('python_version', '?')}")
    return _comp("comfyui", "ComfyUI (imagenes IA locales)",
                 "ComfyUI (local AI images)", "connected", detail), stats


def _probe_ollama(cfg):
    base = str(cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
    try:
        tags = _http_json(base + "/api/tags")
    except Exception as e:
        return _comp("ollama", "Ollama (guiones locales gratis)",
                     "Ollama (free local scripts)", "missing",
                     f"no responde en {base} ({type(e).__name__})",
                     "Instala Ollama desde ollama.com y descarga un modelo, "
                     "o sigue usando packs de Milo."), []
    models = [m.get("name", "?") for m in tags.get("models", [])]
    if not models:
        return _comp("ollama", "Ollama (guiones locales gratis)",
                     "Ollama (free local scripts)", "configuration_required",
                     f"conectado en {base} pero sin modelos instalados",
                     "Descarga un modelo, por ejemplo: ollama pull llama3.1"), models
    return _comp("ollama", "Ollama (guiones locales gratis)",
                 "Ollama (free local scripts)", "connected",
                 f"conectado en {base} | modelos: {', '.join(models)}"), models


def _probe_tts(cfg):
    engines = []
    if importlib.util.find_spec("edge_tts") or shutil.which("edge-tts"):
        engines.append("edge-tts (gratis, necesita internet)")
    piper_exe, piper_model = cfg.get("piper_exe", ""), cfg.get("piper_model", "")
    if piper_exe and piper_model and Path(str(piper_exe)).exists() \
            and Path(str(piper_model)).exists():
        engines.append("Piper (local, configurado)")
    if os.name == "nt":
        engines.append("voz de Windows (respaldo, no probada aqui)")
    apis = cfg.get("apis", {}) if isinstance(cfg.get("apis"), dict) else {}
    if apis.get("elevenlabs_key"):
        engines.append("ElevenLabs (clave puesta; "
                       + ("activado" if apis.get("enabled") else
                          "APIs de pago DESACTIVADAS, no se usara")
                       + "; no probado para no gastar creditos)")
    if engines:
        return _comp("tts", "Motores de voz (TTS)", "TTS engines", "available",
                     "; ".join(engines))
    return _comp("tts", "Motores de voz (TTS)", "TTS engines", "missing",
                 "ningun motor de voz real disponible (el tono demo NO es voz)",
                 "Corre 1-INSTALAR.bat para instalar edge-tts")


def _probe_config(cfg, ollama_models):
    """Ajustes incompatibles entre si, detectados sin tocar nada."""
    issues = []
    w, h, fps = cfg.get("width"), cfg.get("height"), cfg.get("fps")
    for name, val in (("width", w), ("height", h)):
        if not isinstance(val, (int, float)) or val <= 0:
            issues.append(f"{name} invalido: {val!r}")
        elif int(val) % 2:
            issues.append(f"{name}={int(val)} es impar; H.264 exige medidas pares")
    if not isinstance(fps, (int, float)) or not (1 <= fps <= 120):
        issues.append(f"fps fuera de rango: {fps!r}")
    quality = cfg.get("quality", "gratis")
    apis = cfg.get("apis", {}) if isinstance(cfg.get("apis"), dict) else {}
    if quality in ("barato", "pro") and not apis.get("enabled"):
        issues.append(f"quality='{quality}' pide APIs de pago pero "
                      "apis.enabled=false: se usara la ruta gratis local")
    if apis.get("enabled") and not any(
            apis.get(k) for k in ("claude_key", "elevenlabs_key",
                                  "wavespeed_key", "higgsfield_key")):
        issues.append("apis.enabled=true pero no hay ninguna clave puesta")
    wf = cfg.get("comfyui_workflow", "")
    if wf and not Path(str(wf)).exists():
        issues.append(f"comfyui_workflow apunta a un archivo que no existe: {wf}")
    if not wf and not (Path(__file__).parent / "workflows" /
                       "klein_api.json").exists():
        issues.append("comfyui_workflow vacio: sin workflow FLUX exportado "
                      "(klein_api.json) no hay imagenes IA reales")
    if bool(cfg.get("piper_exe")) != bool(cfg.get("piper_model")):
        issues.append("Piper a medias: hacen falta piper_exe Y piper_model")
    if cfg.get("voice_engine") == "demo":
        issues.append("voice_engine='demo' es un tono de prueba, NO una voz: "
                      "bloqueado en produccion")
    model = cfg.get("ollama_model", "")
    if model and ollama_models and model not in ollama_models:
        issues.append(f"ollama_model='{model}' no esta instalado en Ollama "
                      f"(instalados: {', '.join(ollama_models)})")
    if not issues:
        return _comp("config", "Configuracion", "Configuration", "available",
                     "sin ajustes incompatibles detectados")
    # El workflow vacio es "falta configurar", no un error de compatibilidad;
    # si es el unico aviso, el estado es configuration_required.
    only_workflow = len(issues) == 1 and "comfyui_workflow vacio" in issues[0]
    return _comp("config", "Configuracion", "Configuration",
                 "configuration_required" if only_workflow else "incompatible",
                 " | ".join(issues),
                 "Revisa config.json o pide a Milo que lo corrija contigo")


# ---------------------------------------------------------------- publico

def run_health(cfg=None):
    """Reporte completo de salud. Nunca lanza; cada sonda es independiente."""
    cfg = dict(cfg or {})
    components = []

    def add(fn, *args):
        try:
            result = fn(*args)
        except Exception as e:  # una sonda rota no tumba el reporte
            result = _comp(getattr(fn, "__name__", "probe"), "Sonda",
                           "Probe", "error", f"{type(e).__name__}: {e}")
        if isinstance(result, list):
            components.extend(result)
        elif result:
            components.append(result)
        return result

    add(_probe_os)
    add(_probe_python)
    add(_probe_deps)
    try:
        ff_comps, ff = _probe_ffmpeg(cfg)
        components.extend(ff_comps)
    except Exception as e:
        ff = None
        components.append(_comp("ffmpeg", "FFmpeg", "FFmpeg", "error", str(e)))
    try:
        gpu_comps, gpu_info = _probe_nvidia()
        components.extend(gpu_comps)
    except Exception as e:
        gpu_info = None
        components.append(_comp("gpu", "GPU NVIDIA", "NVIDIA GPU", "error", str(e)))
    add(_probe_nvenc, ff)
    add(_probe_ram_disk)
    comfy_stats = None
    try:
        comp, comfy_stats = _probe_comfyui(cfg)
        components.append(comp)
    except Exception as e:
        components.append(_comp("comfyui", "ComfyUI", "ComfyUI", "error", str(e)))
    # VRAM via ComfyUI si nvidia-smi no pudo (p. ej. ComfyUI en contenedor)
    if comfy_stats:
        for c in components:
            if c["id"] == "vram" and c["state"] == "not_verified":
                dev = (comfy_stats.get("devices") or [{}])[0]
                if dev.get("vram_total"):
                    c["state"] = "available"
                    c["detail"] = (f"{_gb(dev['vram_total'])} GB total, "
                                   f"{_gb(dev.get('vram_free'))} GB libre "
                                   "(segun ComfyUI)")
            if c["id"] == "gpu" and c["state"] == "missing":
                dev = (comfy_stats.get("devices") or [{}])[0]
                if dev.get("name"):
                    c["state"] = "available"
                    c["detail"] = f"{dev['name']} (segun ComfyUI; nvidia-smi no visible)"
    ollama_models = []
    try:
        comp, ollama_models = _probe_ollama(cfg)
        components.append(comp)
    except Exception as e:
        components.append(_comp("ollama", "Ollama", "Ollama", "error", str(e)))
    add(_probe_tts, cfg)
    add(_probe_config, cfg, ollama_models)

    summary = {s: 0 for s in STATES}
    for c in components:
        summary[c["state"]] = summary.get(c["state"], 0) + 1
    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "platform": f"{platform.system()} {platform.release()}",
        "components": components,
        "summary": summary,
        "ollama_models": ollama_models,
        "gpu": gpu_info,
    }


_SECRET_PATTERNS = [
    (re.compile(r"(?i)(api[_-]?key|clave|token|secret|password|authorization)"
                r"(\s*[:=]\s*)\S+"), r"\1\2[OCULTO]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[OCULTO]"),
    (re.compile(r"Bearer\s+\S+"), "Bearer [OCULTO]"),
    (re.compile(r"(?i)([A-Za-z]:\\Users\\)[^\\]+"), r"\1<usuario>"),
    (re.compile(r"/home/[^/\s]+"), "/home/<usuario>"),
    (re.compile(r"/Users/[^/\s]+"), "/Users/<usuario>"),
]


def redact_text(text):
    """Quita claves y nombres de usuario de rutas. Para reportes enviables."""
    out = str(text)
    home = str(Path.home())
    if home and home != "/":
        out = out.replace(home, "<carpeta-usuario>")
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    if user and len(user) > 2:
        out = out.replace(f"\\{user}\\", "\\<usuario>\\")
        out = out.replace(f"/{user}/", "/<usuario>/")
    for pattern, repl in _SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


_STATE_ES = {
    "connected": "CONECTADO", "available": "DISPONIBLE", "missing": "FALTA",
    "incompatible": "INCOMPATIBLE",
    "configuration_required": "FALTA CONFIGURAR",
    "not_verified": "NO VERIFICADO", "error": "ERROR",
}


def export_text(report):
    """Texto plano del reporte, sin secretos, para enviar a Milo."""
    lines = ["CreatorTube - Reporte de salud del sistema",
             f"Fecha: {report.get('generated_at', '?')} | "
             f"Sistema: {report.get('platform', '?')}",
             "(sin claves ni datos privados: seguro para enviar)", ""]
    for c in report.get("components", []):
        state = _STATE_ES.get(c["state"], c["state"].upper())
        lines.append(f"[{state}] {c['label_es']}: {c['detail']}")
        if c.get("fix_es") and c["state"] not in ("connected", "available"):
            lines.append(f"    -> {c['fix_es']}")
    lines.append("")
    summary = report.get("summary", {})
    lines.append("Resumen: " + ", ".join(
        f"{_STATE_ES.get(k, k)}={v}" for k, v in summary.items() if v))
    return redact_text("\n".join(lines))


def export_report(cfg=None):
    """Atajo para la API: corre la salud y devuelve el texto exportable."""
    return export_text(run_health(cfg))


def model_cards(cfg=None):
    """Tarjetas del Model Manager con estados reales (vocabulario Fase 1).

    Local/gratis primero; los de pago salen de providers.test_provider
    (sin llamadas de red ni gasto de creditos).
    """
    cfg = dict(cfg or {})
    report = run_health(cfg)
    by_id = {c["id"]: c for c in report["components"]}

    def card(cid, name, kind, comp_id, paid=False):
        c = by_id.get(comp_id, {})
        return {"id": cid, "name": name, "kind": kind,
                "state": c.get("state", "not_verified"),
                "detail": c.get("detail", ""), "fix_es": c.get("fix_es", ""),
                "paid": paid, "testable": True}

    cards = [
        card("comfyui", "ComfyUI + FLUX (imagen local)", "image", "comfyui"),
        {"id": "wan", "name": "Wan 2.2 (clips IA)", "kind": "video",
         "state": "not_verified",
         "detail": "Modelos detectables en el inventario de ComfyUI; "
                   "generar clips aun NO verificado en Fase 1 (falta el "
                   "workflow Wan de tu PC y una prueba real).",
         "fix_es": "Exporta el workflow Wan en formato API y enviaselo a Milo.",
         "paid": False, "testable": True},
        card("ollama", "Ollama (guion local)", "script", "ollama"),
        card("edge_tts", "edge-tts (voz gratis)", "voice", "dep_edge_tts"),
        card("ffmpeg", "FFmpeg (render)", "render", "ffmpeg"),
        card("nvenc", "NVENC (render con GPU)", "render", "nvenc"),
    ]
    try:
        import providers
        for state in providers.provider_states(cfg):
            cards.append({"id": state["id"], "name": state["label_es"],
                          "kind": "api", "state": state["state"],
                          "detail": state["detail"],
                          "fix_es": state.get("fix_es", ""),
                          "paid": True, "testable": True,
                          "enabled": state["enabled"],
                          "key_set": state["key_set"]})
    except Exception as e:
        cards.append({"id": "providers", "name": "Proveedores de pago",
                      "kind": "api", "state": "error",
                      "detail": f"providers.py no cargo: {e}",
                      "fix_es": "", "paid": True, "testable": False})
    return cards


def test_model(model_id, cfg=None):
    """Prueba real de un componente local (sin gastar creditos nunca)."""
    cfg = dict(cfg or {})
    if model_id in ("claude", "elevenlabs", "wavespeed", "higgsfield"):
        import providers
        return providers.test_provider(model_id, cfg)
    report = run_health(cfg)
    by_id = {c["id"]: c for c in report["components"]}
    comp = by_id.get(model_id) or by_id.get(f"dep_{model_id}")
    if comp is None:
        return {"id": model_id, "state": "error",
                "detail": f"componente desconocido: {model_id}", "fix_es": ""}
    return {"id": model_id, "state": comp["state"],
            "detail": comp["detail"], "fix_es": comp["fix_es"]}


if __name__ == "__main__":
    cfg = {}
    cfg_path = ROOT / "config.json"
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    print(export_text(run_health(cfg)))
