#!/usr/bin/env python3
"""CreatorTube - cliente ComfyUI real (Fase 1, WS-B).

Habla con el ComfyUI local de Freddy (127.0.0.1:8188, el que arranca
OmniTube con FLUX.2 Klein 4B y Wan 2.2 5B). Sin dependencias externas:
solo urllib de la libreria estandar.

Honestidad Fase 1:
- Sin el workflow real exportado de su PC (klein_api.json) y sin su
  reporte de modelos, FLUX NO esta verificado. generate_image exige un
  workflow configurado; nunca usa la plantilla de ejemplo en silencio
  ni devuelve una imagen de respaldo como si fuera IA.
- Wan: se detectan los modelos en el inventario y se evalua la VRAM,
  pero generate_clip lanza NotVerifiedError en Fase 1 (sin clips falsos).

La sustitucion de {{PROMPT}}/{{SEED}}/{{WIDTH}}/{{HEIGHT}} se hace sobre
el JSON ya parseado (recorriendo valores), no con replace sobre el texto:
un prompt con comillas o saltos de linea no puede romper el workflow.
"""
import copy
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_URL = "http://127.0.0.1:8188"
MODEL_KINDS = ("checkpoints", "diffusion_models", "unet", "clip",
               "text_encoders", "vae", "loras")

# Nodos relevantes para FLUX/Wan: se reporta cuales existen en /object_info.
# No es una lista de "obligatorios": el workflow real manda.
RELEVANT_NODES = (
    "UNETLoader", "CheckpointLoaderSimple", "CLIPLoader", "DualCLIPLoader",
    "VAELoader", "LoraLoader", "CLIPTextEncode", "EmptyLatentImage",
    "EmptySD3LatentImage", "KSampler", "KSamplerAdvanced", "VAEDecode",
    "SaveImage", "PreviewImage", "ModelSamplingFlux", "FluxGuidance",
    "WanImageToVideo", "WanFirstLastFrameToVideo", "EmptyHunyuanLatentVideo",
    "SaveAnimatedWEBP", "VHS_VideoCombine",
)

_PLACEHOLDERS = ("{{PROMPT}}", "{{SEED}}", "{{WIDTH}}", "{{HEIGHT}}",
                 "{{NEGATIVE}}")

# Una sola generacion a la vez: con 12 GB de VRAM, dos trabajos pesados
# en paralelo tumban ComfyUI. El lock es del proceso (CreatorTube).
_GENERATION_LOCK = threading.Lock()


class ComfyUIError(RuntimeError):
    """Error de ComfyUI con mensaje en espanol claro para Freddy."""


class NotVerifiedError(ComfyUIError):
    """Capacidad aun no verificada en la PC de Freddy (Fase 1)."""


def _base(cfg):
    cfg = cfg or {}
    return str(cfg.get("comfyui_url") or DEFAULT_URL).rstrip("/")


def _get_json(url, timeout=5):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _post_json(url, body, timeout=30):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8", "replace")) if raw else {}


def _gb(nbytes):
    try:
        return round(float(nbytes) / (1024 ** 3), 1)
    except Exception:
        return None


# ------------------------------------------------------------ descubrimiento

def _is_flux_model(name):
    n = name.lower()
    return "flux" in n or "klein" in n


def _is_wan_model(name):
    return "wan" in name.lower()


def assess_wan(models, vram_total_gb=None):
    """Detecta modelos Wan en el inventario y evalua si caben en la VRAM.

    Solo por nombre (el endpoint /models no da tamanos): Wan 2.2 5B en
    fp8/gguf suele caber en 12 GB; 14B en fp16 no. Se dice tal cual,
    sin prometer que funcione: eso se verifica en la PC de Freddy.
    """
    wan = sorted({m for kind in models.values() for m in kind
                  if _is_wan_model(m)})
    if not wan:
        return {"state": "missing", "models": [],
                "assessment_es": "No se detectaron modelos Wan en ComfyUI. "
                                 "Si OmniTube los instalo, abre OmniTube "
                                 "primero y repite la deteccion."}
    notes = []
    for m in wan:
        low = m.lower()
        if "14b" in low and ("fp16" in low or "bf16" in low):
            notes.append(f"{m}: 14B en fp16/bf16 probablemente NO cabe en "
                         "12 GB de VRAM sin offload agresivo")
        elif "5b" in low:
            notes.append(f"{m}: 5B, deberia caber en 12 GB (mejor en fp8/gguf)")
        elif "1.3b" in low or "1_3b" in low:
            notes.append(f"{m}: 1.3B, cabe de sobra en 12 GB")
        else:
            notes.append(f"{m}: tamano no deducible del nombre; "
                         "verificar en la PC")
    vram_note = (f" VRAM detectada: {vram_total_gb} GB."
                 if vram_total_gb else "")
    return {"state": "not_verified", "models": wan,
            "assessment_es": "Modelos Wan detectados, clips aun NO "
                             "verificados en Fase 1. " + "; ".join(notes)
                             + vram_note}


def discover(cfg=None, write_report=True, timeout=5):
    """Inventario real de ComfyUI. Nunca lanza: si no responde, lo dice.

    Sigue escribiendo reporte-comfyui.txt en la carpeta de CreatorTube
    (compatibilidad con el boton actual) para que Freddy se lo envie a Milo.
    """
    base = _base(cfg)
    result = {
        "state": "missing", "url": base, "reachable": False,
        "system": {}, "devices": [], "gpu": None,
        "vram_total_gb": None, "vram_free_gb": None,
        "models": {k: [] for k in MODEL_KINDS}, "model_counts": {},
        "nodes": {"checked": False, "present": [], "missing": [],
                  "relevant_checked": list(RELEVANT_NODES)},
        "queue": {"running": None, "pending": None},
        "flux": {"state": "missing", "models": []},
        "wan": {"state": "missing", "models": [], "assessment_es": ""},
        "error_es": "", "report_path": str(ROOT / "reporte-comfyui.txt"),
        "report_text": "",
    }
    lines = [f"ComfyUI: {base}"]
    try:
        stats = _get_json(base + "/system_stats", timeout=timeout)
    except Exception as e:
        result["error_es"] = (
            "ComfyUI no responde. Abre OmniTube primero (arranca ComfyUI) "
            f"y reintenta. Detalle: {type(e).__name__}: {e}")
        lines.append(f"ComfyUI NO responde ({e}). Abre OmniTube primero y reintenta.")
        result["report_text"] = "\n".join(lines)
        if write_report:
            _write_report(result["report_text"])
        return result

    result["reachable"] = True
    result["state"] = "connected"
    result["system"] = stats.get("system", {}) if isinstance(stats, dict) else {}
    result["devices"] = stats.get("devices", []) if isinstance(stats, dict) else []
    dev = result["devices"][0] if result["devices"] else {}
    result["gpu"] = dev.get("name")
    result["vram_total_gb"] = _gb(dev.get("vram_total"))
    result["vram_free_gb"] = _gb(dev.get("vram_free"))
    lines.append(f"GPU: {dev.get('name', '?')}  VRAM total: "
                 f"{result['vram_total_gb']} GB  libre: {result['vram_free_gb']} GB")
    sysinfo = result["system"]
    if sysinfo:
        lines.append(f"ComfyUI {sysinfo.get('comfyui_version', '?')} | "
                     f"Python {sysinfo.get('python_version', '?')} | "
                     f"PyTorch {sysinfo.get('pytorch_version', '?')} | "
                     f"RAM total {_gb(sysinfo.get('ram_total'))} GB")

    for kind in MODEL_KINDS:
        try:
            models = _get_json(f"{base}/models/{kind}", timeout=timeout)
            if isinstance(models, list):
                result["models"][kind] = [str(m) for m in models]
        except Exception:
            pass  # carpeta de modelos ausente en esta instalacion
        result["model_counts"][kind] = len(result["models"][kind])
        if result["models"][kind]:
            lines.append(f"\n[{kind}]")
            lines += [f"  - {m}" for m in result["models"][kind]]

    flux_models = sorted({m for kind in result["models"].values()
                          for m in kind if _is_flux_model(m)})
    result["flux"] = {
        "state": "not_verified" if flux_models else "missing",
        "models": flux_models,
    }
    if flux_models:
        lines.append("\n[FLUX detectado - aun NO verificado generando]")
        lines += [f"  - {m}" for m in flux_models]

    result["wan"] = assess_wan(result["models"], result["vram_total_gb"])
    lines.append(f"\n[Wan] {result['wan']['assessment_es']}")

    try:
        object_info = _get_json(base + "/object_info", timeout=max(timeout, 10))
        present = [n for n in RELEVANT_NODES if n in object_info]
        result["nodes"] = {
            "checked": True, "present": present,
            "missing": [n for n in RELEVANT_NODES if n not in object_info],
            "relevant_checked": list(RELEVANT_NODES),
            "total_node_types": len(object_info),
        }
        lines.append(f"\n[Nodos] {len(object_info)} tipos en total. "
                     f"Relevantes presentes: {', '.join(present) or 'ninguno'}")
        if result["nodes"]["missing"]:
            lines.append("Relevantes ausentes: "
                         + ", ".join(result["nodes"]["missing"]))
    except Exception as e:
        lines.append(f"\n[Nodos] no se pudo leer /object_info ({e})")

    try:
        q = queue_status(cfg, timeout=timeout)
        result["queue"] = q
        lines.append(f"\n[Cola] corriendo: {q['running']}, en espera: {q['pending']}")
    except Exception:
        pass

    result["report_text"] = "\n".join(lines)
    if write_report:
        _write_report(result["report_text"])
        result["report_text"] += ("\n\nReporte guardado en reporte-comfyui.txt "
                                  "(en la carpeta de CreatorTube). "
                                  "Enviaselo a Milo.")
    return result


def _write_report(text):
    try:
        (ROOT / "reporte-comfyui.txt").write_text(text, encoding="utf-8")
    except Exception:
        pass  # el reporte en memoria sigue disponible


def queue_status(cfg=None, timeout=5):
    q = _get_json(_base(cfg) + "/queue", timeout=timeout)
    return {"running": len(q.get("queue_running", [])),
            "pending": len(q.get("queue_pending", []))}


def free_memory(cfg=None, timeout=10):
    """Pide a ComfyUI descargar modelos de VRAM (POST /free)."""
    return _post_json(_base(cfg) + "/free",
                      {"unload_models": True, "free_memory": True},
                      timeout=timeout)


# ---------------------------------------------------------------- workflows

def load_workflow(source):
    """Carga un workflow en formato API desde ruta, dict o texto JSON.

    Rechaza el formato de interfaz (con 'nodes'/'links'): ese no se puede
    enviar a /prompt; hay que exportarlo como API desde ComfyUI.
    """
    if isinstance(source, dict) and ("path" in source or "json" in source
                                     or "workflow" in source) \
            and not any(isinstance(v, dict) and "class_type" in v
                        for v in source.values()):
        # envoltorio de la API: {"path": ...} | {"json": ...} | {"workflow": ...}
        inner = source.get("path") or source.get("json") \
            or source.get("workflow")
        if not inner:
            raise ComfyUIError("No llego ningun workflow: manda 'path' o 'json'.")
        return load_workflow(inner)
    if isinstance(source, dict):
        wf = source
    elif isinstance(source, (str, Path)) and Path(str(source)).exists():
        try:
            wf = json.loads(Path(str(source)).read_text(encoding="utf-8"))
        except Exception as e:
            raise ComfyUIError(
                f"No pude leer el workflow {source}: {e}. "
                "Revisa que sea el JSON exportado en formato API.")
    elif isinstance(source, str):
        try:
            wf = json.loads(source)
        except Exception:
            raise ComfyUIError(
                "El workflow no es JSON valido ni una ruta existente. "
                "Exportalo desde ComfyUI con 'Save (API Format)'.")
    else:
        raise ComfyUIError(f"Workflow no reconocido: {type(source).__name__}")
    if isinstance(wf, dict) and isinstance(wf.get("prompt"), dict):
        # envoltorio {"prompt": {...nodos...}} de una peticion guardada
        inner = wf["prompt"]
        if inner and all(isinstance(v, dict) and "class_type" in v
                         for v in inner.values()):
            wf = inner
    if not isinstance(wf, dict) or not wf:
        raise ComfyUIError("El workflow esta vacio.")
    if "nodes" in wf and "links" in wf:
        raise ComfyUIError(
            "Ese JSON es el formato de interfaz de ComfyUI, no el formato "
            "API. En ComfyUI activa 'Dev mode' y usa 'Save (API Format)', "
            "o exporta klein_api.json desde OmniTube.")
    bad = [k for k, v in wf.items()
           if not (isinstance(v, dict) and "class_type" in v)]
    if bad:
        raise ComfyUIError(
            "El workflow no parece formato API: los nodos "
            f"{', '.join(map(str, bad[:5]))} no tienen 'class_type'. "
            "Exportalo con 'Save (API Format)'.")
    return wf


def _scan_placeholders(obj, found=None):
    found = set() if found is None else found
    if isinstance(obj, str):
        for ph in _PLACEHOLDERS:
            if ph in obj:
                found.add(ph)
    elif isinstance(obj, dict):
        for v in obj.values():
            _scan_placeholders(v, found)
    elif isinstance(obj, list):
        for v in obj:
            _scan_placeholders(v, found)
    return found


def workflow_model_name(wf):
    """Nombre del modelo principal declarado en el workflow, si lo hay."""
    for node in wf.values():
        inputs = node.get("inputs", {}) if isinstance(node, dict) else {}
        for key in ("unet_name", "ckpt_name", "model_name", "diffusion_model"):
            if inputs.get(key):
                return str(inputs[key])
    return None


def validate_workflow(wf, cfg=None, object_info=None, check_server=False,
                      timeout=10):
    """Valida estructura, placeholders y (si se puede) nodos contra el servidor.

    Devuelve {valid, errors, warnings, placeholders, node_types,
    missing_nodes, model}. No lanza por workflow invalido: lo reporta.
    """
    errors, warnings = [], []
    try:
        wf = load_workflow(wf)
    except ComfyUIError as e:
        return {"valid": False, "errors": [str(e)], "warnings": [],
                "placeholders": [], "node_types": [], "missing_nodes": [],
                "model": None}
    node_types = sorted({n.get("class_type", "?") for n in wf.values()})
    placeholders = sorted(_scan_placeholders(wf))
    if "{{PROMPT}}" not in placeholders:
        has_text_node = any(n.get("class_type") == "CLIPTextEncode"
                            for n in wf.values())
        if has_text_node:
            warnings.append("Sin {{PROMPT}}: se escribira el prompt en el "
                            "nodo CLIPTextEncode principal (no negativo).")
        else:
            errors.append("El workflow no tiene {{PROMPT}} ni nodo "
                          "CLIPTextEncode donde poner el prompt.")
    model = workflow_model_name(wf)
    if model and ("REEMPLAZAR" in model or "REPLACE" in model):
        errors.append(f"El modelo '{model}' es de la plantilla de ejemplo: "
                      "pon el nombre real de tu modelo FLUX o exporta "
                      "klein_api.json desde OmniTube/ComfyUI.")
    if not model:
        warnings.append("No se detecto nodo cargador de modelo "
                        "(unet_name/ckpt_name): no se podra registrar "
                        "que modelo genero la imagen.")
    missing_nodes = []
    if object_info is None and check_server:
        try:
            object_info = _get_json(_base(cfg) + "/object_info", timeout=timeout)
        except Exception as e:
            warnings.append(f"No se pudo verificar los nodos contra ComfyUI "
                            f"({type(e).__name__}); validacion parcial.")
    if object_info is not None:
        missing_nodes = [t for t in node_types if t not in object_info]
        if missing_nodes:
            errors.append("A tu ComfyUI le faltan estos nodos del workflow: "
                          + ", ".join(missing_nodes)
                          + ". Instala el custom node que los trae o usa "
                            "el workflow exportado de tu propio ComfyUI.")
    return {"valid": not errors, "errors": errors, "warnings": warnings,
            "placeholders": placeholders, "node_types": node_types,
            "missing_nodes": missing_nodes, "model": model}


def prepare_workflow(wf, prompt, seed=0, width=None, height=None,
                     negative=""):
    """Devuelve (workflow_listo, aplicados) sustituyendo sobre el JSON parseado.

    - {{PROMPT}}/{{NEGATIVE}}: texto, seguro con comillas y saltos de linea.
    - {{SEED}}/{{WIDTH}}/{{HEIGHT}} como valor completo: quedan como numeros.
    - Sin placeholders: apunta a los campos de nodo conocidos
      (CLIPTextEncode.text, KSampler.seed, Empty*LatentImage.width/height).
    """
    wf = copy.deepcopy(load_workflow(wf))
    applied = {"prompt": False, "seed": False, "width": False,
               "height": False, "via": []}
    values = {"{{PROMPT}}": prompt, "{{NEGATIVE}}": negative or "",
              "{{SEED}}": seed, "{{WIDTH}}": width, "{{HEIGHT}}": height}

    def walk(obj):
        if isinstance(obj, dict):
            return {k: walk(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [walk(v) for v in obj]
        if isinstance(obj, str):
            if obj in values and values[obj] is not None:
                key = obj.strip("{}").lower()
                if key in applied:
                    applied[key] = True
                applied["via"].append(f"placeholder {obj}")
                return values[obj]  # numero si es SEED/WIDTH/HEIGHT
            out = obj
            for ph, val in values.items():
                if val is not None and ph in out:
                    key = ph.strip("{}").lower()
                    if key in applied:
                        applied[key] = True
                    applied["via"].append(f"placeholder {ph} (en texto)")
                    out = out.replace(ph, str(val))
            return out
        return obj

    wf = walk(wf)

    # Respaldo por campos de nodo cuando no habia placeholders.
    if not applied["prompt"]:
        candidates = [(nid, n) for nid, n in wf.items()
                      if n.get("class_type") == "CLIPTextEncode"
                      and isinstance(n.get("inputs", {}).get("text"), str)]
        positive = [(nid, n) for nid, n in candidates
                    if "neg" not in str(n.get("_meta", {}).get("title", "")).lower()
                    and "neg" not in str(nid).lower()]
        target = (positive or candidates or [None])[0]
        if target:
            nid, node = target
            node["inputs"]["text"] = prompt
            applied["prompt"] = True
            applied["via"].append(f"nodo {nid} CLIPTextEncode.text")
    if not applied["seed"]:
        for nid, node in wf.items():
            inputs = node.get("inputs", {})
            for key in ("seed", "noise_seed"):
                if isinstance(inputs.get(key), (int, float)):
                    inputs[key] = int(seed)
                    applied["seed"] = True
                    applied["via"].append(f"nodo {nid} {key}")
                    break
            if applied["seed"]:
                break
    if width is not None and not applied["width"] or \
            height is not None and not applied["height"]:
        for nid, node in wf.items():
            if "Latent" in str(node.get("class_type", "")):
                inputs = node.get("inputs", {})
                if width is not None and isinstance(inputs.get("width"), (int, float)):
                    inputs["width"] = int(width)
                    applied["width"] = True
                    applied["via"].append(f"nodo {nid} width")
                if height is not None and isinstance(inputs.get("height"), (int, float)):
                    inputs["height"] = int(height)
                    applied["height"] = True
                    applied["via"].append(f"nodo {nid} height")
    applied["via"] = sorted(set(applied["via"]))
    return wf, applied


def substitute_workflow(wf, prompt, seed=0, width=None, height=None,
                        negative=""):
    """Solo el workflow listo (ver prepare_workflow para el detalle)."""
    return prepare_workflow(wf, prompt, seed, width, height, negative)[0]


# ---------------------------------------------------------------- generacion

def _comfyui_alive(cfg):
    try:
        _get_json(_base(cfg) + "/system_stats", timeout=3)
        return True
    except Exception:
        return False


_COMFYUI_PATH_FILE = ROOT / "comfyui_path.txt"
_SKIP_DIRS = {"node_modules", ".git", "__pycache__", "windows", "system32",
              "site-packages", "models", "output", "temp"}


def _is_comfyui_folder(path):
    return (path / "main.py").exists() and (
        (path / "comfy").is_dir() or (path / "models").is_dir()
        or path.name.lower() == "comfyui")


def _search_roots(cfg):
    roots = [Path(p) for p in (cfg or {}).get("comfyui_search_roots", [])]
    if roots:
        return roots
    home = Path.home()
    roots = [ROOT.parent, ROOT.parent.parent, home, home / "Documents",
             home / "OneDrive", home / "OneDrive" / "Documents",
             home / "Desktop", home / "OneDrive" / "Desktop"]
    for env in ("LOCALAPPDATA", "APPDATA", "ProgramFiles",
                "ProgramFiles(x86)", "ProgramData"):
        if os.environ.get(env):
            roots.append(Path(os.environ[env]))
    roots += [Path("C:/"), Path("D:/")]
    seen, unique = set(), []
    for root in roots:
        key = str(root).lower()
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def _has_flux_models(folder):
    """True si esa instalacion de ComfyUI tiene los modelos FLUX de Freddy
    (hay PCs con mas de un ComfyUI y solo uno tiene los modelos)."""
    try:
        folder = Path(folder)
        vae = folder / "models" / "vae"
        if vae.is_dir() and any("flux" in f.name.lower() for f in vae.iterdir()):
            return True
        for sub in ("diffusion_models", "unet", "checkpoints"):
            d = folder / "models" / sub
            if d.is_dir() and any("flux" in f.name.lower() for f in d.iterdir()):
                return True
    except OSError:
        pass
    return False


def _find_comfyui(cfg):
    """Busca la instalacion de ComfyUI en la PC (la que instalo OmniTube).

    OmniTube puede instalarlo fuera de Documentos (AppData, Program
    Files, su propia carpeta), asi que ademas de las rutas conocidas se
    hace una busqueda acotada en profundidad buscando una carpeta
    ComfyUI con main.py. La ruta encontrada se recuerda en
    comfyui_path.txt para no buscar de nuevo."""
    configured = (cfg or {}).get("comfyui_path", "")
    if configured and (Path(configured) / "main.py").exists():
        return Path(configured)
    try:
        remembered = _COMFYUI_PATH_FILE.read_text(
            encoding="utf-8").strip()
    except OSError:
        remembered = ""
    if remembered and (Path(remembered) / "main.py").exists() \
            and _has_flux_models(remembered):
        return Path(remembered)
    # Ruta real de Freddy (foto OmniTube 20 dic): D:\ComfyUI_Root\ComfyUI
    for cand in (Path("D:/ComfyUI_Root/ComfyUI"), Path("C:/ComfyUI_Root/ComfyUI")):
        if _is_comfyui_folder(cand) and _has_flux_models(cand):
            return cand
    names = ("ComfyUI", "ComfyUI_Root/ComfyUI", "OmniTube/ComfyUI", "omnitube/ComfyUI",
             "ComfyUI_windows_portable/ComfyUI", "OmniTube",
             "Programs/OmniTube/ComfyUI", "Programs/ComfyUI")
    roots = _search_roots(cfg)
    for base in roots:
        for name in names:
            cand = base / name
            if _is_comfyui_folder(cand) and _has_flux_models(cand):
                return cand
    # Busqueda acotada: maximo 4 niveles bajo cada raiz, sin entrar en
    # carpetas pesadas (modelos, site-packages...).
    for base in roots:
        if not base.is_dir():
            continue
        base_depth = len(base.parts)
        for dirpath, dirnames, filenames in os.walk(base):
            depth = len(Path(dirpath).parts) - base_depth
            dirnames[:] = [d for d in dirnames
                           if d.lower() not in _SKIP_DIRS]
            if depth >= 4:
                dirnames[:] = []
            if (Path(dirpath).name.lower() == "comfyui"
                    and "main.py" in filenames):
                return Path(dirpath)
    return None


def _running_has_flux(cfg):
    """El ComfyUI encendido tiene el VAE de FLUX.2 en su inventario?"""
    try:
        import urllib.request as _u
        with _u.urlopen(_base(cfg) + "/object_info/VAELoader", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        vaes = data["VAELoader"]["input"]["required"]["vae_name"][0]
        return any("flux2-vae" in str(v) for v in vaes)
    except Exception:
        return False

def ensure_comfyui_running(cfg, wait_s=120):
    """CreatorTube actua solo: si ComfyUI no responde, lo arranca el mismo
    desde la instalacion existente en la PC y espera a que este listo.
    OmniTube ya no necesita estar abierto."""
    if _comfyui_alive(cfg) and _running_has_flux(cfg):
        return True
    # Si el encendido es el equivocado (sin FLUX), arrancar el correcto
    # en el puerto 8189 y trabajar con ese, sin cerrar nada de Freddy.
    port = "8188"
    if _comfyui_alive(cfg):
        port = "8189"
        cfg["comfyui_url"] = "http://127.0.0.1:8189"
        if _comfyui_alive(cfg) and _running_has_flux(cfg):
            return True
    folder = _find_comfyui(cfg)
    if folder is None:
        raise ComfyUIError(
            "ComfyUI no esta encendido y no encontre su carpeta en tu PC "
            "tras buscar en AppData, Documentos, Escritorio y las carpetas "
            "de OmniTube. Mandame una foto de donde esta instalada la "
            "carpeta ComfyUI y dejo la ruta guardada para que CreatorTube "
            "lo arranque solo siempre.")
    try:
        _COMFYUI_PATH_FILE.write_text(str(folder), encoding="utf-8")
    except OSError:
        pass
    pythons = [folder.parent / "python_embeded" / "python.exe",
               folder / "python_embeded" / "python.exe",
               folder / "venv" / "Scripts" / "python.exe",
               folder / ".venv" / "Scripts" / "python.exe",
               folder.parent / "venv" / "Scripts" / "python.exe",
               folder.parent / ".venv" / "Scripts" / "python.exe",
               Path(sys.executable)]
    python = next((str(p) for p in pythons if p.exists()), sys.executable)
    # El arranque queda registrado: si falla, el log dice por que en vez
    # de un error generico tras 2 minutos de espera.
    log_path = ROOT / "comfyui-arranque.log"
    try:
        log = open(log_path, "ab")
        log.write(("\n--- CreatorTube arranca ComfyUI: %s con %s ---\n"
                   % (folder, python)).encode("utf-8", "replace"))
        log.flush()
    except OSError:
        log = subprocess.DEVNULL
    kwargs = {"cwd": str(folder), "stdout": log, "stderr": log}
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # detached
    proc = subprocess.Popen([python, "main.py", "--listen", "127.0.0.1",
                             "--port", port], **kwargs)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if _comfyui_alive(cfg):
            return True
        if proc.poll() is not None:
            raise ComfyUIError(
                "ComfyUI se cerro al arrancar (codigo %s). El detalle "
                "quedo en comfyui-arranque.log, en la carpeta de "
                "CreatorTube; mandame ese archivo y lo resuelvo."
                % proc.returncode)
        time.sleep(3)
    raise ComfyUIError(
        "Arranque ComfyUI pero no respondio en 2 minutos. Revisa que "
        "ningun otro programa este usando el puerto 8188. El detalle "
        "quedo en comfyui-arranque.log.")


def _resolve_workflow(cfg, workflow):
    source = workflow if workflow is not None else (cfg or {}).get("comfyui_workflow", "")
    if not source and (ROOT / "workflows" / "klein_api.json").exists():
        source = str(ROOT / "workflows" / "klein_api.json")
    if not source:
        raise ComfyUIError(
            "Falta configurar el workflow FLUX (klein_api.json). Exportalo "
            "desde OmniTube/ComfyUI en formato API y pon su ruta en "
            "config.json -> comfyui_workflow. Sin eso no hay imagenes IA "
            "reales y CreatorTube no va a fingirlas con un respaldo.")
    return load_workflow(source), (str(source) if isinstance(source, (str, Path))
                                  else "workflow en memoria")


def _submit_and_wait(cfg, wf, timeout_s, poll_s, progress=None):
    base = _base(cfg)
    try:
        resp = _post_json(base + "/prompt",
                          {"prompt": wf, "client_id": str(uuid.uuid4())},
                          timeout=30)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:500]
        except Exception:
            pass
        raise ComfyUIError(
            f"ComfyUI rechazo el workflow (HTTP {e.code}). Suele ser un nodo "
            f"o modelo que no existe en tu instalacion. Detalle: {detail}")
    except Exception as e:
        raise ComfyUIError(
            "No pude enviar el trabajo a ComfyUI. Abre OmniTube/ComfyUI y "
            f"reintenta. Detalle: {type(e).__name__}: {e}")
    pid = resp.get("prompt_id")
    if not pid:
        raise ComfyUIError(f"ComfyUI no devolvio prompt_id: {resp}")
    deadline = time.time() + timeout_s
    last_state = ""
    while time.time() < deadline:
        time.sleep(max(0.2, poll_s))
        try:
            hist = _get_json(f"{base}/history/{pid}", timeout=15)
        except Exception as e:
            raise ComfyUIError(
                "Se perdio la conexion con ComfyUI mientras generaba. "
                f"Revisa que OmniTube siga abierto. Detalle: {e}")
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                msgs = status.get("messages", [])
                raise ComfyUIError(
                    "ComfyUI fallo generando la imagen. "
                    f"Detalle del servidor: {str(msgs)[:500]}")
            for node_out in entry.get("outputs", {}).values():
                for im in node_out.get("images", []):
                    return pid, im
            raise ComfyUIError(
                "ComfyUI termino el trabajo pero no entrego ninguna imagen. "
                "Revisa que el workflow tenga un nodo SaveImage.")
        if progress:
            try:
                q = queue_status(cfg, timeout=5)
                state = f"corriendo={q['running']} en_espera={q['pending']}"
                if state != last_state:
                    last_state = state
                    progress({"prompt_id": pid, "queue": q})
            except Exception:
                pass
    raise ComfyUIError(
        f"ComfyUI tardo mas de {int(timeout_s)} segundos en una imagen y "
        "CreatorTube dejo de esperar. Revisa la cola en ComfyUI; si la "
        "GPU esta ocupada con otro trabajo, espera a que termine.")


def generate_image(cfg, prompt, out_png, seed=0, width=1280, height=720,
                   workflow=None, timeout_s=600, poll_s=2.0, retries=1,
                   progress=None, negative=""):
    """Genera UNA imagen real con ComfyUI. Devuelve la procedencia.

    Secuencial (lock global): nunca dos generaciones a la vez, para cuidar
    los 12 GB de VRAM. Reintenta solo fallos de ejecucion (no de config).
    Lanza ComfyUIError en espanol si algo falla; jamas devuelve un respaldo.
    """
    cfg = cfg or {}
    # Compatibilidad API: generate_image(cfg, prompt, estilo) sin ruta.
    # Si el tercer argumento no parece una ruta .png, es el estilo: se
    # suma al prompt y la imagen va a output/imagen-suelta.png.
    if isinstance(out_png, str) and not out_png.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp")):
        if out_png.strip():
            prompt = f"{prompt}, {out_png.strip()}"
        out_png = ROOT / "output" / "imagen-suelta.png"
    wf_raw, wf_name = _resolve_workflow(cfg, workflow)
    ensure_comfyui_running(cfg)
    check = validate_workflow(wf_raw, cfg=cfg, check_server=True)
    if not check["valid"]:
        raise ComfyUIError("Workflow no valido: " + " | ".join(check["errors"]))
    wf, applied = prepare_workflow(wf_raw, prompt, seed=seed, width=width,
                                   height=height, negative=negative)
    if not applied["prompt"]:
        raise ComfyUIError(
            "No encontre donde poner el prompt en el workflow "
            "(ni {{PROMPT}} ni CLIPTextEncode). Exporta klein_api.json "
            "de nuevo o agrega {{PROMPT}} al texto del nodo positivo.")
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    attempts = max(0, int(retries)) + 1
    last_error = None
    with _GENERATION_LOCK:
        for attempt in range(1, attempts + 1):
            try:
                pid, im = _submit_and_wait(cfg, wf, timeout_s, poll_s, progress)
                query = urllib.parse.urlencode({
                    "filename": im.get("filename", ""),
                    "subfolder": im.get("subfolder", ""),
                    "type": im.get("type", "output")})
                req = urllib.request.Request(f"{_base(cfg)}/view?{query}")
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = resp.read()
                if len(data) < 1000 or not data.startswith(b"\x89PNG"):
                    raise ComfyUIError(
                        "ComfyUI entrego un archivo que no es un PNG valido "
                        f"({len(data)} bytes). No lo guardo como imagen buena.")
                tmp = out_png.with_suffix(out_png.suffix + ".tmp")
                tmp.write_bytes(data)
                tmp.replace(out_png)
                if cfg.get("comfyui_free_after") or \
                        cfg.get("comfyui_unload_between_steps"):
                    try:
                        free_memory(cfg)
                    except Exception:
                        pass
                return {"source": "comfyui", "model": check["model"],
                        "workflow": wf_name, "seed": seed,
                        "width": width, "height": height,
                        "prompt_id": pid, "attempts": attempt,
                        "applied": applied["via"],
                        "file": str(out_png), "bytes": len(data)}
            except ComfyUIError as e:
                last_error = e
                if attempt < attempts:
                    time.sleep(2)
    raise last_error or ComfyUIError("ComfyUI fallo sin detalle.")


def generate_clip(cfg, prompt, out_mp4, seed=0, width=832, height=480,
                  seconds=5, workflow=None, **kwargs):
    """Interfaz Wan preparada, pero NO verificada en Fase 1.

    Detecta modelos con discover()/assess_wan(). Generar clips de verdad
    exige el workflow Wan exportado de la PC de Freddy y una prueba real
    en su RTX 3060; hasta entonces esto lanza NotVerifiedError en vez de
    entregar un clip falso.
    """
    raise NotVerifiedError(
        "Clips Wan todavia NO verificados en Fase 1: falta el workflow Wan "
        "exportado de tu ComfyUI y una prueba real en tu RTX 3060 (12 GB). "
        "Corre la deteccion de modelos (reporte-comfyui.txt) y enviaselo a "
        "Milo junto con el workflow Wan en formato API para conectarlo. "
        "CreatorTube no entrega clips de mentira.")


def wan_test_clip(cfg, out_mp4, prompt=None, timeout_s=1800):
    """Prueba de clip animado Wan 2.2 (texto a video, 3s vertical).
    Descubre los nombres reales de modelos en el ComfyUI de Freddy."""
    import time as _t
    ensure_comfyui_running(cfg)
    base = _base(cfg)
    def _names(node, field):
        info = _get_json(f"{base}/object_info/{node}", timeout=20)
        return info[node]["input"]["required"][field][0]
    unets = _names("UNETLoader", "unet_name")
    clips = _names("CLIPLoader", "clip_name")
    vaes = _names("VAELoader", "vae_name")
    def _pick(names, *keys):
        for k in keys:
            for n in names:
                if k in n.lower():
                    return n
        return None
    unet = _pick(unets, "wan2.2_ti2v_5b", "wan2.2", "wan")
    clip = _pick(clips, "umt5", "wan")
    vae = _pick(vaes, "wan2.2_vae", "wan")
    if not (unet and clip and vae):
        raise ComfyUIError(
            f"Faltan modelos Wan. unet={unet} clip={clip} vae={vae}. "
            f"UNETs: {unets} CLIPs: {clips} VAEs: {vaes}")
    prompt = prompt or (
        "original 3D animated story, a beautiful curvy Latina woman in an "
        "elegant fitted red dress walking through falling snow toward the "
        "camera, smiling, hair moving in the wind, warm cinematic light, "
        "vertical composition, smooth motion")
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, deformed hands, extra fingers, text, watermark", "clip": ["2", 0]}},
        "6": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": 480, "height": 832, "length": 81, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": 42, "steps": 20, "cfg": 5.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "VHS_VideoCombine", "inputs": {"images": ["8", 0], "frame_rate": 16, "loop_count": 0, "filename_prefix": "creatortube-wan", "format": "video/h264-mp4", "pingpong": False, "save_output": True}},
    }
    t0 = _t.time()
    resp = _post_json(base + "/prompt", {"prompt": wf, "client_id": str(uuid.uuid4())}, timeout=30)
    pid = resp.get("prompt_id")
    if not pid:
        raise ComfyUIError(f"ComfyUI no devolvio prompt_id: {resp}")
    deadline = _t.time() + timeout_s
    while _t.time() < deadline:
        _t.sleep(5)
        hist = _get_json(f"{base}/history/{pid}", timeout=15)
        if pid in hist:
            entry = hist[pid]
            if entry.get("status", {}).get("status_str") == "error":
                raise ComfyUIError("ComfyUI fallo el clip Wan: " + str(entry.get("status", {}).get("messages"))[:600])
            for node_out in entry.get("outputs", {}).values():
                for key in ("gifs", "videos", "images"):
                    for im in node_out.get(key, []):
                        fn = im.get("filename", "")
                        if fn.lower().endswith((".mp4", ".webm", ".gif")):
                            q = urllib.parse.urlencode({"filename": fn, "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
                            data = urllib.request.urlopen(f"{base}/view?{q}", timeout=60).read()
                            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
                            Path(out_mp4).write_bytes(data)
                            return {"ok": True, "seconds": round(_t.time() - t0),
                                    "unet": unet, "file": str(out_mp4)}
            raise ComfyUIError("Wan termino pero no entrego video. Salidas: " + str(entry.get("outputs"))[:400])
    raise ComfyUIError("El clip Wan tardo mas de 30 minutos y deje de esperar.")


def _upload_image(cfg, path):
    import mimetypes, uuid as _u
    base = _base(cfg)
    data = Path(path).read_bytes()
    boundary = "----ct" + _u.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; "
            f"filename=\"{Path(path).name}\"\r\nContent-Type: image/png\r\n\r\n"
            ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/upload/image", data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}"})
    resp = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
    return resp.get("name") or Path(path).name


def wan_clip_from_image(cfg, image_png, out_mp4, motion_prompt, timeout_s=1800):
    """Anima UNA imagen FLUX con Wan 2.2 ti2v: la cara/cuerpo salen de la
    imagen aprobada, Wan solo pone el movimiento. Calidad muy superior
    a texto-a-video."""
    import time as _t
    ensure_comfyui_running(cfg)
    base = _base(cfg)
    def _names(node, field):
        info = _get_json(f"{base}/object_info/{node}", timeout=20)
        return info[node]["input"]["required"][field][0]
    unets = _names("UNETLoader", "unet_name")
    clips = _names("CLIPLoader", "clip_name")
    vaes = _names("VAELoader", "vae_name")
    def _pick(names, *keys):
        for k in keys:
            for n in names:
                if k in n.lower():
                    return n
    unet = _pick(unets, "wan2.2_ti2v_5b", "wan2.2", "wan")
    clip = _pick(clips, "umt5", "wan")
    vae = _pick(vaes, "wan2.2_vae", "wan")
    if not (unet and clip and vae):
        raise ComfyUIError(f"Faltan modelos Wan: unet={unet} clip={clip} vae={vae}")
    img_name = _upload_image(cfg, image_png)
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": motion_prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, deformed hands, extra fingers, morphing face, text, watermark", "clip": ["2", 0]}},
        "6": {"class_type": "LoadImage", "inputs": {"image": img_name}},
        "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["3", 0], "width": 480, "height": 832, "length": 81, "batch_size": 1, "start_image": ["6", 0]}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["7", 0], "seed": 11, "steps": 30, "cfg": 3.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "VHS_VideoCombine", "inputs": {"images": ["9", 0], "frame_rate": 16, "loop_count": 0, "filename_prefix": "creatortube-wan-i2v", "format": "video/h264-mp4", "pingpong": False, "save_output": True}},
    }
    t0 = _t.time()
    resp = _post_json(base + "/prompt", {"prompt": wf, "client_id": str(uuid.uuid4())}, timeout=30)
    pid = resp.get("prompt_id")
    if not pid:
        raise ComfyUIError(f"ComfyUI no devolvio prompt_id: {resp}")
    deadline = _t.time() + timeout_s
    while _t.time() < deadline:
        _t.sleep(5)
        hist = _get_json(f"{base}/history/{pid}", timeout=15)
        if pid in hist:
            entry = hist[pid]
            if entry.get("status", {}).get("status_str") == "error":
                raise ComfyUIError("ComfyUI fallo el clip Wan i2v: " + str(entry.get("status", {}).get("messages"))[:600])
            for node_out in entry.get("outputs", {}).values():
                for key in ("gifs", "videos", "images"):
                    for im in node_out.get(key, []):
                        fn = im.get("filename", "")
                        if fn.lower().endswith((".mp4", ".webm", ".gif")):
                            q = urllib.parse.urlencode({"filename": fn, "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
                            data = urllib.request.urlopen(f"{base}/view?{q}", timeout=60).read()
                            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
                            Path(out_mp4).write_bytes(data)
                            return {"ok": True, "seconds": round(_t.time() - t0), "unet": unet}
            raise ComfyUIError("Wan i2v termino sin entregar video.")
    raise ComfyUIError("El clip Wan i2v tardo mas de 30 minutos.")


def wan14b_clip_from_image(cfg, image_png, out_mp4, motion_prompt, timeout_s=3600):
    """Clip con Wan 2.2 14B i2v (high+low noise). Movimiento amplio sin
    romper la cara. Mas lento en RTX 3060."""
    import time as _t
    ensure_comfyui_running(cfg)
    base = _base(cfg)
    def _names(node, field):
        info = _get_json(f"{base}/object_info/{node}", timeout=20)
        return info[node]["input"]["required"][field][0]
    unets = _names("UNETLoader", "unet_name")
    clips = _names("CLIPLoader", "clip_name")
    vaes = _names("VAELoader", "vae_name")
    try:
        visions = _names("CLIPVisionLoader", "clip_name")
    except Exception:
        visions = []
    def _pick(names, *keys):
        for k in keys:
            for n in names:
                if k in n.lower():
                    return n
    high = _pick(unets, "high_noise", "high")
    low = _pick(unets, "low_noise", "low")
    clip = _pick(clips, "umt5", "wan")
    vae = _pick([v for v in vaes if "2.2" not in v], "wan2.1_vae", "wan_vae", "wan")
    vision = _pick(visions, "clip_vision_h", "vision")
    if not (high and low and clip and vae and vision):
        raise ComfyUIError(
            f"Faltan piezas Wan 14B: high={high} low={low} clip={clip} "
            f"vae={vae} vision={vision}. UNETs={unets} CLIPs={clips} "
            f"VAEs={vaes} VISION={visions}")
    img_name = _upload_image(cfg, image_png)
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": high, "weight_dtype": "default"}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": low, "weight_dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "wan"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "5": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": vision}},
        "6": {"class_type": "LoadImage", "inputs": {"image": img_name}},
        "7": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["5", 0], "image": ["6", 0], "crop": "center"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"text": motion_prompt, "clip": ["3", 0]}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, deformed hands, extra fingers, morphing face, robotic motion, text, watermark", "clip": ["3", 0]}},
        "10": {"class_type": "WanImageToVideo", "inputs": {"positive": ["8", 0], "negative": ["9", 0], "vae": ["4", 0], "clip_vision_output": ["7", 0], "start_image": ["6", 0], "width": 480, "height": 832, "length": 81, "batch_size": 1}},
        "11": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
        "12": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["2", 0], "shift": 8.0}},
        "13": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["11", 0], "add_noise": "enable", "noise_seed": 42, "steps": 20, "cfg": 3.5, "sampler_name": "euler", "scheduler": "simple", "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["10", 2], "start_at_step": 0, "end_at_step": 10, "return_with_leftover_noise": "enable"}},
        "14": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["12", 0], "add_noise": "disable", "noise_seed": 42, "steps": 20, "cfg": 3.5, "sampler_name": "euler", "scheduler": "simple", "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["13", 0], "start_at_step": 10, "end_at_step": 10000, "return_with_leftover_noise": "disable"}},
        "15": {"class_type": "VAEDecode", "inputs": {"samples": ["14", 0], "vae": ["4", 0]}},
        "16": {"class_type": "VHS_VideoCombine", "inputs": {"images": ["15", 0], "frame_rate": 16, "loop_count": 0, "filename_prefix": "creatortube-wan14b", "format": "video/h264-mp4", "pingpong": False, "save_output": True}},
    }
    t0 = _t.time()
    try:
        resp = _post_json(base + "/prompt", {"prompt": wf, "client_id": str(uuid.uuid4())}, timeout=30)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:800]
        raise ComfyUIError(f"ComfyUI rechazo el workflow 14B (HTTP {e.code}): {detail}")
    pid = resp.get("prompt_id")
    if not pid:
        raise ComfyUIError(f"ComfyUI no devolvio prompt_id: {resp}")
    deadline = _t.time() + timeout_s
    while _t.time() < deadline:
        _t.sleep(10)
        hist = _get_json(f"{base}/history/{pid}", timeout=15)
        if pid in hist:
            entry = hist[pid]
            if entry.get("status", {}).get("status_str") == "error":
                raise ComfyUIError("ComfyUI fallo el clip 14B: " + str(entry.get("status", {}).get("messages"))[:800])
            for node_out in entry.get("outputs", {}).values():
                for key in ("gifs", "videos", "images"):
                    for im in node_out.get(key, []):
                        fn = im.get("filename", "")
                        if fn.lower().endswith((".mp4", ".webm", ".gif")):
                            q = urllib.parse.urlencode({"filename": fn, "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
                            data = urllib.request.urlopen(f"{base}/view?{q}", timeout=60).read()
                            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
                            Path(out_mp4).write_bytes(data)
                            return {"ok": True, "seconds": round(_t.time() - t0), "unet": high}
            raise ComfyUIError("Wan 14B termino sin entregar video.")
    raise ComfyUIError("El clip 14B tardo mas de 60 minutos.")
