#!/usr/bin/env python3
"""CreatorTube (antes CreationTube) — router JSON de la interfaz web.

Punto de entrada para el coordinador (app.py):

    import api
    status, ctype, body = api.handle(method, path, query, body_bytes, cfg)

- `path` sin query string (ej. "/api/projects/abc"), `query` dict de listas
  o dict simple, `body_bytes` bytes crudos, `cfg` dict de config (o None).
- Devuelve siempre (status:int, content_type:str, body:bytes).
- Errores: {"error": "...", "detail_es": "..."} en espanol claro.
- Modulos de WS-A/WS-B (store, pipeline, guards, qc, health, comfyui,
  ollama, voice) se importan perezosamente. Si una funcion aun no existe,
  se usa un respaldo real y honesto cuando es posible (canales en SQLite,
  proyectos/escenas/trabajos en un JSON local, chequeos reales de salud,
  Ollama/ComfyUI por HTTP, build legado de app.py) o se responde
  501 {"error": "pendiente", ...}. Nunca se inventan datos.
- Las claves API jamas salen por esta API: settings devuelve set/empty.
"""
import importlib, importlib.util, json, os, re, shutil, sqlite3, subprocess
import sys, threading, time, urllib.request, uuid
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
STATE_PATH = ROOT / "creationtube-ui-state.json"   # respaldo si store.py falta
LOG_PATH = ROOT / "creationtube.log"
_LOCK = threading.Lock()
_LOG_LINES = []
_CANCEL_EVENTS = {}
# Centro de actualizaciones: progreso de la instalacion en curso.
_UPDATE_PROGRESS = {"phase": "inactivo", "percent": 0, "message": "",
                    "running": False, "result": "", "needs_restart": False}
_NOTIFICATIONS_READ = set()
# Regeneracion por escena: una a la vez (ComfyUI/GPU), estado visible.
_REGEN_LOCK = threading.Lock()
_REGEN_STATE = {}  # scene_id -> {status: generando|lista|error, msg}

CHANNEL_EXTRA = ["logo", "banner", "audience", "visual_identity",
                 "script_style", "duration", "subtitle_format",
                 "thumbnail_config", "seo_config", "publish_cadence"]
CHANNEL_FIELDS = ["id", "name", "language", "niche", "fmt", "style",
                  "quality", "voice", "cadence", "rules", "active"] + CHANNEL_EXTRA

# ---------------------------------------------------------------- utilidades

def _log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    _LOG_LINES.append(line)
    del _LOG_LINES[:-300]
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def _json(status, obj):
    return status, "application/json; charset=utf-8", \
        json.dumps(obj, ensure_ascii=False).encode("utf-8")

def _err(status, error, detail_es=""):
    return _json(status, {"error": error, "detail_es": detail_es or error})

def _pendiente(que, fase="Fase 1"):
    return _err(501, "pendiente",
                f"{que} todavia no esta conectado en el backend ({fase}). "
                "No se simula: cuando el modulo este listo, este boton "
                "funcionara sin cambiar la pantalla.")

def _mod(name):
    try:
        return importlib.import_module(name)
    except Exception:
        return None

def _call(mod, names, *args, **kw):
    """Busca la primera funcion existente; devuelve (True, resultado)."""
    if mod is None:
        return False, None
    for n in names:
        fn = getattr(mod, n, None)
        if callable(fn):
            return True, fn(*args, **kw)
    return False, None

def _load_cfg(cfg):
    base = {}
    if CONFIG_PATH.exists():
        try:
            base = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            base = {}
    if cfg:
        merged = dict(base); merged.update(cfg); return merged
    return base

def _body(body_bytes):
    if not body_bytes:
        return {}
    try:
        data = json.loads(body_bytes.decode("utf-8"))
        return data if isinstance(data, dict) else {"value": data}
    except Exception:
        return {}

def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")

def _slug(text):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(text or "").lower()).strip("-")
    return s[:60] or "video"

# ------------------------------------------------- estado respaldo (JSON)
# Solo se usa si store.py (WS-A) no ofrece la funcion. Datos reales del
# usuario, persistidos en disco; el coordinador puede migrarlos a SQLite.

def _state():
    if STATE_PATH.exists():
        try:
            d = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                d.setdefault("projects", []); d.setdefault("scenes", [])
                d.setdefault("jobs", []); return d
        except Exception:
            pass
    return {"projects": [], "scenes": [], "jobs": []}

def _save_state(d):
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_PATH)

# ------------------------------------------------------------------ canales

def _channels_conn():
    db = Path(os.environ.get("CREATIONTUBE_DB", ROOT / "creationtube.db"))
    conn = sqlite3.connect(db); conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE IF NOT EXISTS channels ("
                 "id TEXT PRIMARY KEY, name TEXT, language TEXT, niche TEXT, "
                 "fmt TEXT, style TEXT, quality TEXT, voice TEXT, "
                 "cadence TEXT, rules TEXT, active INTEGER DEFAULT 0)")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(channels)")}
    for extra in CHANNEL_EXTRA:      # columnas nuevas, aditivas e idempotentes
        if extra not in cols:
            conn.execute(f"ALTER TABLE channels ADD COLUMN {extra} TEXT DEFAULT ''")
    return conn

def _channel_out(row):
    ch = {f: (row.get(f) if isinstance(row, dict) else row[f])
          if (f in row if isinstance(row, dict) else True) else ""
          for f in CHANNEL_FIELDS}
    ch["active"] = bool(ch.get("active"))
    if not ch.get("duration"):
        ch["duration"] = ch.get("publish_cadence") or ""
    for jf in ("thumbnail_config", "seo_config"):
        if isinstance(ch.get(jf), (dict, list)):
            ch[jf] = json.dumps(ch[jf], ensure_ascii=False)
    ch["format"] = ch.get("fmt") or "long"
    ch["default_voice"] = ch.get("voice") or ""
    return ch

def _list_channels():
    mod = _mod("channels")
    if mod is not None:
        try:
            rows = mod.list_channels()
            # completar campos extra desde SQLite si el modulo no los trae
            extra = {}
            try:
                with _channels_conn() as conn:
                    for r in conn.execute("SELECT * FROM channels"):
                        extra[r["id"]] = dict(r)
            except Exception:
                pass
            out = []
            for r in rows:
                merged = dict(extra.get(r.get("id"), {})); merged.update(r)
                out.append(_channel_out(merged))
            return out
        except Exception:
            pass
    with _channels_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM channels ORDER BY active DESC, name").fetchall()
    return [_channel_out(dict(r)) for r in rows]

def _channel_write(data, channel_id=None, create=False):
    """CRUD real sobre SQLite (respaldo) si channels.py aun no lo ofrece."""
    mod = _mod("channels")
    names = (["create_channel", "add_channel"] if create else
             ["update_channel", "edit_channel", "save_channel"])
    try:
        ok, res = _call(mod, names, data) if create else \
            _call(mod, names, channel_id, data)
        if ok and isinstance(res, dict):
            return _channel_out(res)
    except TypeError:
        pass
    data = dict(data)
    if data.get("duration") and not data.get("publish_cadence"):
        data["publish_cadence"] = data["duration"]
    fields = {f: data.get(f) for f in CHANNEL_FIELDS if f in data}
    if "format" in data and "fmt" not in fields:
        fields["fmt"] = data["format"]
    if "default_voice" in data and "voice" not in fields:
        fields["voice"] = data["default_voice"]
    with _channels_conn() as conn:
        if create:
            cid = fields.get("id") or _slug(fields.get("name", "canal"))
            base, n = cid, 2
            while conn.execute("SELECT 1 FROM channels WHERE id=?", (cid,)).fetchone():
                cid = f"{base}-{n}"; n += 1
            fields["id"] = cid
            fields.setdefault("active", 0)
            cols = [f for f in CHANNEL_FIELDS if f in fields]
            conn.execute(f"INSERT INTO channels ({','.join(cols)}) "
                         f"VALUES ({','.join('?' * len(cols))})",
                         [fields[c] for c in cols])
            channel_id = cid
        else:
            fields.pop("id", None)
            if fields:
                sets = ",".join(f"{c}=?" for c in fields)
                cur = conn.execute(f"UPDATE channels SET {sets} WHERE id=?",
                                   [*fields.values(), channel_id])
                if cur.rowcount == 0:
                    return None
        row = conn.execute("SELECT * FROM channels WHERE id=?",
                           (channel_id,)).fetchone()
    return _channel_out(dict(row)) if row else None

# ------------------------------------------------------- proyectos / escenas

PROJECT_FIELDS = ["id", "channel_id", "title", "topic", "language", "format",
                  "style", "quality", "mode", "status", "step", "meta", "seo",
                  "voice", "subtitle_format", "music_file", "output_dir",
                  "created_at", "updated_at"]

STATUS_ES = {"draft": "pendiente", "pending": "pendiente",
             "running": "produciendo", "done": "listo", "completed": "listo",
             "paused": "pausado", "queued": "en_cola", "cancelled": "cancelado",
             "failed": "error"}
def _project_out(p):
    p = dict(p or {})
    meta = p.get("meta") if isinstance(p.get("meta"), dict) else {}
    pack_meta = meta.get("pack_meta") if isinstance(meta.get("pack_meta"), dict) else {}
    p["meta"] = {**pack_meta, **{k: v for k, v in meta.items() if k != "pack_meta"}}
    p["seo"] = meta.get("seo") or {k: pack_meta.get(k, "") for k in
                ("title", "thumbnail_text", "description", "tags")}
    p["step"] = meta.get("step") or p.get("step") or 1
    for k in ("voice", "subtitle_format", "music_file"):
        if not p.get(k) and meta.get(k):
            p[k] = meta[k]
    p["raw_status"] = p.get("status", "")
    p["status"] = STATUS_ES.get(p.get("status"), p.get("status") or "pendiente")
    thumb = _project_thumb(p)
    if thumb:
        p["thumbnail_url"] = thumb
    return p

def _project_thumb(p):
    out = p.get("output_dir") or ""
    if out:
        for name in ("miniatura.jpg", "miniatura.png", "thumbnail.jpg"):
            f = ROOT / "output" / out / name if not Path(out).is_absolute() \
                else Path(out) / name
            if f.exists():
                try:
                    rel = f.resolve().relative_to((ROOT / "output").resolve())
                    return "/api/assets/" + rel.as_posix()
                except Exception:
                    return None
    return None

def _list_projects():
    ok, res = _call(_mod("store"), ["list_projects", "get_projects"])
    if ok and isinstance(res, list):
        return [_project_out(p) for p in res]
    with _LOCK:
        return [_project_out(p) for p in _state()["projects"]]

def _get_project(pid):
    ok, res = _call(_mod("store"), ["get_project"], pid)
    if ok:
        return _project_out(res) if res else None
    with _LOCK:
        for p in _state()["projects"]:
            if p.get("id") == pid:
                return _project_out(p)
    return None

def _create_project(data):
    store = _mod("store")
    if store is not None and hasattr(store, "create_project"):
        out_dir = data.get("output_dir") or str(
            ROOT / "output" / _slug(data.get("channel_id") or "sin-canal")
            / _slug(data.get("title") or data.get("topic") or "video"))
        res = store.create_project(
            title=data.get("title") or data.get("topic") or "Video sin titulo",
            channel_id=data.get("channel_id", ""), topic=data.get("topic", ""),
            language=data.get("language", "es"),
            format=data.get("format", "long"), style=data.get("style", "stickman"),
            quality=data.get("quality", "gratis"),
            mode=data.get("mode", "production"), status="pending",
            output_dir=out_dir,
            meta={"seo": data.get("seo") or {}, "step": 1})
        return _project_out(res)
    p = {f: data.get(f) for f in PROJECT_FIELDS if f in data}
    p.update({"id": uuid.uuid4().hex[:12], "status": "pendiente", "step": 1,
              "meta": data.get("meta") or {}, "seo": data.get("seo") or {},
              "created_at": _now(), "updated_at": _now()})
    p.setdefault("title", data.get("topic") or "Video sin titulo")
    p.setdefault("format", "long"); p.setdefault("style", "stickman")
    p.setdefault("language", "es"); p.setdefault("quality", "gratis")
    p.setdefault("mode", "production")
    with _LOCK:
        d = _state(); d["projects"].insert(0, p); _save_state(d)
    return _project_out(p)

def _update_project(pid, data):
    store = _mod("store")
    if store is not None and hasattr(store, "update_project"):
        fields, meta = {}, {}
        for k, v in data.items():
            if k in ("channel_id", "title", "slug", "topic", "language",
                     "format", "style", "quality", "mode", "output_dir"):
                fields[k] = v
            elif k == "status":
                fields[k] = {"pendiente": "pending", "produciendo": "running",
                             "listo": "done", "en_curso": "pending"}.get(v, v)
            elif k == "meta" and isinstance(v, dict):
                meta.update(v)
            elif k != "id":
                meta[k] = v          # seo, step, voice, music_file...
        res = store.update_project(pid, meta=meta or None, **fields)
        return _project_out(res) if res else None
    with _LOCK:
        d = _state()
        for p in d["projects"]:
            if p.get("id") == pid:
                for k, v in data.items():
                    if k != "id":
                        p[k] = v
                p["updated_at"] = _now(); _save_state(d)
                return _project_out(p)
    return None

def _delete_project(pid):
    ok, _ = _call(_mod("store"), ["delete_project", "remove_project"], pid)
    if ok:
        return True
    with _LOCK:
        d = _state(); before = len(d["projects"])
        d["projects"] = [p for p in d["projects"] if p.get("id") != pid]
        d["scenes"] = [s for s in d["scenes"] if s.get("project_id") != pid]
        _save_state(d)
        return len(d["projects"]) < before

def _list_scenes(pid):
    ok, res = _call(_mod("store"), ["list_scenes", "get_scenes"], pid)
    if ok and isinstance(res, list):
        proj = _get_project(pid) or {}
        return [_scene_out(s, proj.get("output_dir", "")) for s in res]
    with _LOCK:
        scenes = [s for s in _state()["scenes"] if s.get("project_id") == pid]
    scenes.sort(key=lambda s: s.get("position", 0))
    return [_scene_out(s) for s in scenes]

def _scene_out(s, output_dir=""):
    s = dict(s or {})
    s.setdefault("asset_type", "image"); s.setdefault("provider", "")
    s["position"] = s.get("idx", s.get("position", 0))
    s["state"] = STATUS_ES.get(s.get("status"), s.get("state") or s.get("status") or "pendiente")
    if s.get("duration") is None:
        s["duration"] = s.get("duration_s")
    if output_dir and not s.get("image_path"):
        cand = Path(output_dir) / "scenes" / f"{int(s['position']):03d}.png"
        if cand.exists():
            s["image_path"] = str(cand)
    img = s.get("image_path") or s.get("asset_path") or ""
    if img and not s.get("image_url"):
        f = Path(img) if Path(img).is_absolute() else ROOT / img
        try:
            rel = f.resolve().relative_to((ROOT / "output").resolve())
            if f.exists():
                s["image_url"] = "/api/assets/" + rel.as_posix()
        except Exception:
            pass
    return s

def _save_scenes(pid, scenes):
    ok, _ = _call(_mod("store"), ["save_scenes", "replace_scenes"], pid, scenes)
    if ok:
        return _list_scenes(pid)
    with _LOCK:
        d = _state()
        d["scenes"] = [s for s in d["scenes"] if s.get("project_id") != pid]
        for i, s in enumerate(scenes):
            s = dict(s); s.setdefault("id", uuid.uuid4().hex[:12])
            s["project_id"] = pid; s["position"] = i
            d["scenes"].append(s)
        _save_state(d)
    return _list_scenes(pid)

def _find_scene(sid):
    ok, res = _call(_mod("store"), ["get_scene"], sid)
    if ok and res:
        return dict(res)
    with _LOCK:
        for s in _state()["scenes"]:
            if s.get("id") == sid:
                return dict(s)
    return None

# ------------------------------------------------------------------- guion

def _parse_pack(text):
    """Mismo formato que app.parse_pack (Title/# Chapter/[IMG:]/narracion)."""
    meta = {"title": "", "thumbnail_text": "", "description": "", "tags": ""}
    scenes, chapter, cur = [], "", None
    def flush():
        nonlocal cur
        if cur and cur["narration"].strip():
            cur["narration"] = " ".join(cur["narration"].split())
            scenes.append(cur)
        cur = None
    labels = [("title", ("title:", "titulo:", "título:")),
              ("thumbnail_text", ("thumbnail text:", "texto de la miniatura:", "miniatura:")),
              ("description", ("description:", "descripcion:", "descripción:")),
              ("tags", ("tags:", "etiquetas:"))]
    for raw in str(text or "").splitlines():
        line, low = raw.strip(), raw.strip().lower()
        matched = False
        for key, labs in labels:
            if low.startswith(labs):
                meta[key] = line.split(":", 1)[1].strip(); matched = True; break
        if matched:
            continue
        if line.startswith("#"):
            flush(); chapter = line.lstrip("#").strip(); continue
        m = re.match(r"\[IMG:\s*(.*?)\]\s*(.*)", line, re.I)
        if m:
            flush()
            cur = {"chapter": chapter, "prompt": m.group(1).strip(),
                   "narration": m.group(2).strip()}
            continue
        if not line:
            if cur and cur["narration"]:
                flush()
            continue
        if cur is None:
            cur = {"chapter": chapter, "prompt": "", "narration": line}
        else:
            cur["narration"] += " " + line
    flush()
    if not meta["title"] and scenes:
        meta["title"] = scenes[0]["narration"][:70]
    for s in scenes:
        if not s["prompt"]:
            s["prompt"] = s["narration"][:160]
    return meta, scenes

def _guard_scenes(scenes, mode="production"):
    """Errores de guardia en espanol; usa guards.py si WS-A ya lo entrego."""
    guards = _mod("guards")
    if guards is not None and hasattr(guards, "check_scenes"):
        return [str(e) for e in guards.check_scenes(scenes)]
    errors = []
    if not scenes:
        errors.append("El guion no tiene escenas. Pega el pack completo "
                      "(titulo + # capitulos + [IMG: ...] + narracion).")
    for i, s in enumerate(scenes, 1):
        nar = s.get("narration", "")
        if '{"pack"' in nar or "[IMG:" in nar.upper():
            errors.append(f"Escena {i}: la narracion trae codigo interno "
                          "([IMG:] o JSON). Revisa el pack y reintenta.")
        if len(nar.split()) > 120:
            errors.append(f"Escena {i}: {len(nar.split())} palabras, demasiado "
                          "larga (maximo 120 por escena). Divide el guion "
                          "con mas lineas [IMG: ...].")
        if not nar.strip():
            errors.append(f"Escena {i}: sin narracion.")
    return errors

def _ollama_generate(cfg, prompt, model=""):
    mod = _mod("ollama")
    ok, res = _call(mod, ["generate", "generate_text", "chat"], cfg, prompt, model)
    if ok and res:
        return str(res.get("pack_text") if isinstance(res, dict) else res)
    base = (cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
    if not model:
        models = _ollama_models(cfg)
        if not models:
            raise RuntimeError("Ollama no responde o no tiene modelos. "
                               "Abre Ollama en tu PC o pega un pack de Milo.")
        model = models[0].get("name", "")
    req = urllib.request.Request(
        base + "/api/generate",
        data=json.dumps({"model": model, "prompt": prompt,
                         "stream": False}).encode(),
        headers={"Content-Type": "application/json"})
    out = json.loads(urllib.request.urlopen(req, timeout=600).read())
    return out.get("response", "")

def _ollama_models(cfg):
    ok, res = _call(_mod("ollama"), ["list_models", "models", "get_models"], cfg)
    if ok:
        if isinstance(res, dict):
            return res.get("models") or []
        if isinstance(res, list):
            return res
    base = (cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
    try:
        data = json.loads(urllib.request.urlopen(base + "/api/tags", timeout=3).read())
        return [{"name": m.get("name", ""), "size": m.get("size")}
                for m in data.get("models", [])]
    except Exception:
        return []

# ------------------------------------------------------------- salud/modelos

def _http_ok(url, timeout=2):
    try:
        urllib.request.urlopen(url, timeout=timeout)
        return True
    except Exception:
        return False

def _ffmpeg_path(cfg):
    p = cfg.get("ffmpeg_path") or "ffmpeg"
    if Path(p).exists() or shutil.which(p):
        return p
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return None

def _ram_gb():
    try:
        import psutil
        vm = psutil.virtual_memory()
        return {"total_gb": round(vm.total / 1e9, 1),
                "used_gb": round(vm.used / 1e9, 1)}
    except Exception:
        pass
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, v = line.split(":", 1); info[k] = int(v.split()[0]) * 1024
        return {"total_gb": round(info["MemTotal"] / 1e9, 1),
                "used_gb": round((info["MemTotal"] - info.get("MemAvailable", 0)) / 1e9, 1)}
    except Exception:
        return None

def _gpu_info(cfg):
    ok, res = _call(_mod("health"), ["gpu_info", "get_gpu"], cfg)
    if ok and res:
        return res
    base = (cfg.get("comfyui_url") or "http://127.0.0.1:8188").rstrip("/")
    try:
        stats = json.loads(urllib.request.urlopen(base + "/system_stats", timeout=2).read())
        dev = (stats.get("devices") or [{}])[0]
        if dev.get("name"):
            return {"name": dev["name"],
                    "vram_total_gb": round(dev.get("vram_total", 0) / 1e9, 1),
                    "vram_free_gb": round(dev.get("vram_free", 0) / 1e9, 1),
                    "source": "ComfyUI"}
    except Exception:
        pass
    return None

def _health(cfg):
    ok, res = _call(_mod("health"), ["run_health", "get_health", "health_report"], cfg)
    if ok and isinstance(res, dict) and res.get("components"):
        comps = [{"id": c.get("id"), "name": c.get("label_es") or c.get("name") or c.get("id"),
                  "label_en": c.get("label_en", ""), "state": c.get("state"),
                  "detail": c.get("detail", ""), "fix_es": c.get("fix_es", "")}
                 for c in res["components"]]
        gpu = res.get("gpu")
        if gpu and gpu.get("vram_total_mb"):
            gpu = {**gpu, "vram_total_gb": round(gpu["vram_total_mb"] / 1024, 1)}
        try:
            disk = shutil.disk_usage(ROOT)
            disk_info = {"free_gb": round(disk.free / 1e9, 1),
                         "total_gb": round(disk.total / 1e9, 1)}
        except Exception:
            disk_info = None
        return {"components": comps, "gpu": gpu or _gpu_info(cfg),
                "ram": _ram_gb(), "disk": disk_info,
                "summary": res.get("summary"), "ollama_models": res.get("ollama_models"),
                "mode": cfg.get("mode", "production"), "version": _version()}
    comfy = (cfg.get("comfyui_url") or "http://127.0.0.1:8188").rstrip("/")
    ollama = (cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
    ff = _ffmpeg_path(cfg)
    apis = cfg.get("apis") or {}
    paid_on = bool(apis.get("enabled"))
    def comp(cid, name, state, detail, fix=""):
        return {"id": cid, "name": name, "state": state,
                "detail": detail, "fix_es": fix}
    components = [
        comp("python", "Python", "ok", sys.version.split()[0]),
        comp("ffmpeg", "FFmpeg (montaje)", "ok" if ff else "error",
             ff or "no encontrado", "Corre 1-INSTALAR.bat"),
        comp("pillow", "Pillow (imagenes)",
             "ok" if importlib.util.find_spec("PIL") else "error",
             "instalado" if importlib.util.find_spec("PIL") else "falta",
             "Corre 1-INSTALAR.bat"),
        comp("edge_tts", "Voz edge-tts (gratis)",
             "ok" if (importlib.util.find_spec("edge_tts") or shutil.which("edge-tts")) else "error",
             "instalado" if importlib.util.find_spec("edge_tts") else "falta",
             "Corre 1-INSTALAR.bat"),
        comp("yt_dlp", "yt-dlp (investigacion)",
             "ok" if (importlib.util.find_spec("yt_dlp") or shutil.which("yt-dlp")) else "error",
             "instalado" if importlib.util.find_spec("yt_dlp") else "falta",
             "Corre 1-INSTALAR.bat"),
        comp("comfyui", "ComfyUI (FLUX/Wan local)",
             "ok" if _http_ok(comfy + "/system_stats") else "warn",
             comfy if _http_ok(comfy + "/system_stats") else "no responde",
             "Abre OmniTube/ComfyUI primero y reintenta"),
        comp("ollama", "Ollama (guiones locales)",
             "ok" if _http_ok(ollama + "/api/tags") else "warn",
             ollama if _http_ok(ollama + "/api/tags") else "no responde",
             "Instala/abre Ollama, o pega packs de Milo"),
        comp("paid_apis", "APIs pagadas",
             "warn" if paid_on else "ok",
             "ACTIVADAS (pueden gastar dinero)" if paid_on
             else "desactivadas (defecto seguro, $0)"),
    ]
    try:
        disk = shutil.disk_usage(ROOT)
        disk_info = {"free_gb": round(disk.free / 1e9, 1),
                     "total_gb": round(disk.total / 1e9, 1)}
    except Exception:
        disk_info = None
    return {"components": components, "gpu": _gpu_info(cfg), "ram": _ram_gb(),
            "disk": disk_info, "mode": cfg.get("mode", "production"),
            "version": _version()}

def _version():
    try:
        return json.loads((ROOT / "version.json").read_text(encoding="utf-8"))["version"]
    except Exception:
        return "desconocida"

def _models(cfg):
    ok, res = _call(_mod("health"), ["model_cards", "list_models", "models"], cfg)
    if ok and isinstance(res, list) and res:
        return res
    h = {c["id"]: c for c in _health(cfg)["components"]}
    apis = cfg.get("apis") or {}
    paid_on = bool(apis.get("enabled"))
    def card(cid, name, kind, state, detail, paid=False):
        return {"id": cid, "name": name, "kind": kind, "state": state,
                "detail": detail, "paid": paid, "testable": True}
    cards = [
        card("comfyui", "ComfyUI + FLUX (imagen local)", "image",
             h["comfyui"]["state"], h["comfyui"]["detail"]),
        card("wan", "Wan 2.2 (clips IA)", "video", "pendiente",
             "Pendiente Fase 2: adaptador Wan aun no conectado"),
        card("ollama", "Ollama (guion local)", "script",
             h["ollama"]["state"], h["ollama"]["detail"]),
        card("edge_tts", "edge-tts (voz gratis)", "voice",
             h["edge_tts"]["state"], h["edge_tts"]["detail"]),
        card("ffmpeg", "FFmpeg (render)", "render",
             h["ffmpeg"]["state"], h["ffmpeg"]["detail"]),
    ]
    for cid, name, key in [("claude", "Claude (guion API)", "claude_key"),
                           ("elevenlabs", "ElevenLabs (voz API)", "elevenlabs_key"),
                           ("wavespeed", "WaveSpeed (imagen API)", "wavespeed_key"),
                           ("higgsfield", "Higgsfield (clips API)", "higgsfield_key")]:
        has_key = bool(apis.get(key) or os.environ.get(
            {"claude": "ANTHROPIC_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY",
             "wavespeed": "WAVESPEED_API_KEY",
             "higgsfield": "HIGGSFIELD_API_KEY"}[cid]))
        state = "ok" if (has_key and paid_on) else "warn"
        detail = ("clave puesta y APIs activadas" if has_key and paid_on else
                  "clave puesta, pero APIs pagadas DESACTIVADAS" if has_key else
                  "sin clave (ruta gratis)")
        cards.append(card(cid, name, "api", state, detail, paid=True))
    return cards

def _model_test(cfg, mid):
    if mid == "wan":
        return {"id": mid, "ok": False, "state": "not_verified",
                "msg_es": "Pendiente Fase 2: Wan aun no esta verificado en "
                          "tu PC (falta su workflow y una prueba real)."}
    ok, res = _call(_mod("health"), ["test_model", "test_component"], mid, cfg)
    if ok and isinstance(res, dict) and res.get("state"):
        return {"id": mid, "state": res["state"],
                "ok": res["state"] in ("connected", "available", "ok"),
                "msg_es": (res.get("detail") or "") +
                          ((" -> " + res["fix_es"]) if res.get("fix_es") else "")}
    ok, res = _call(_mod("providers"), ["test_provider", "test"], mid, cfg)
    if ok and isinstance(res, dict):
        return {"id": mid, "state": res.get("state"),
                "ok": res.get("state") in ("connected", "available", "ok"),
                "msg_es": (res.get("detail") or "") +
                          ((" -> " + res["fix_es"]) if res.get("fix_es") else "")}
    if mid == "comfyui":
        base = (cfg.get("comfyui_url") or "http://127.0.0.1:8188").rstrip("/")
        good = _http_ok(base + "/system_stats", 4)
        return {"id": mid, "ok": good,
                "msg_es": "ComfyUI responde." if good else
                "ComfyUI no responde. Abre OmniTube primero y reintenta."}
    if mid == "ollama":
        models = _ollama_models(cfg)
        return {"id": mid, "ok": bool(models), "models": models,
                "msg_es": f"Ollama responde con {len(models)} modelo(s)."
                if models else "Ollama no responde o no tiene modelos."}
    if mid == "edge_tts":
        good = bool(importlib.util.find_spec("edge_tts") or shutil.which("edge-tts"))
        return {"id": mid, "ok": good,
                "msg_es": "edge-tts instalado." if good else
                "edge-tts no instalado. Corre 1-INSTALAR.bat."}
    if mid == "ffmpeg":
        ff = _ffmpeg_path(cfg)
        return {"id": mid, "ok": bool(ff),
                "msg_es": f"FFmpeg listo: {ff}" if ff else
                "FFmpeg no encontrado. Corre 1-INSTALAR.bat."}
    if mid == "wan":
        return {"id": mid, "ok": False,
                "msg_es": "Pendiente Fase 2: Wan aun no esta conectado."}
    apis = cfg.get("apis") or {}
    if not apis.get("enabled"):
        return {"id": mid, "ok": False,
                "msg_es": "APIs pagadas desactivadas (defecto seguro). "
                          "Activalas en Ajustes solo si quieres gastar."}
    return {"id": mid, "ok": False,
            "msg_es": "Prueba pagada no ejecutada para no gastar dinero; "
                      "la clave se valida en el primer uso real."}

# ------------------------------------------------------------------- costos

def _costs(cfg):
    ledger = []
    path = ROOT / "output" / "gastos-api.json"
    if path.exists():
        try:
            ledger = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            ledger = []
    by_provider = {}
    for e in ledger if isinstance(ledger, list) else []:
        by_provider[e.get("proveedor", "?")] = round(
            by_provider.get(e.get("proveedor", "?"), 0) + float(e.get("usd", 0)), 4)
    estimates = {}
    prov = _mod("providers")
    if prov is not None and hasattr(prov, "estimate"):
        for mode in ("gratis", "barato", "pro"):
            try:
                estimates[mode] = prov.estimate(10, 60, mode)
            except Exception:
                pass
    return {"ledger": ledger if isinstance(ledger, list) else [],
            "ledger_total": round(sum(by_provider.values()), 4),
            "by_provider": by_provider, "estimates_10min_60scenes": estimates,
            "paid_enabled": bool((cfg.get("apis") or {}).get("enabled")),
            "note_es": "Estimaciones orientativas segun precios del "
                       "proveedor; el gasto real queda en el libro (ledger)."}

# ------------------------------------------------------------------ ajustes

SECRET_KEYS = ["claude_key", "elevenlabs_key", "wavespeed_key", "higgsfield_key"]

def _settings_out(cfg):
    out = {k: v for k, v in cfg.items() if k != "apis"}
    apis = dict(cfg.get("apis") or {})
    for k in SECRET_KEYS:
        apis[k] = "set" if apis.get(k) else "empty"
    apis["enabled"] = bool(apis.get("enabled"))
    out["apis"] = apis
    out.setdefault("mode", "production")
    return out

def _settings_save(cfg, data):
    current = {}
    if CONFIG_PATH.exists():
        try:
            current = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            current = {}
    for k, v in data.items():
        if k == "apis" and isinstance(v, dict):
            apis = dict(current.get("apis") or {})
            for ak, av in v.items():
                if ak in SECRET_KEYS:
                    if av and av not in ("set", "empty", "***"):
                        apis[ak] = av          # clave nueva, solo en su PC
                else:
                    apis[ak] = av
            current["apis"] = apis
        else:
            current[k] = v
    CONFIG_PATH.write_text(json.dumps(current, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    return _settings_out(_load_cfg(None))

# -------------------------------------------------------------------- jobs

def _job_out(j):
    j = dict(j or {})
    j["status"] = STATUS_ES.get(j.get("status"), j.get("status") or "pendiente")
    if not j.get("title") and j.get("project_id"):
        proj = _get_project(j["project_id"]) or {}
        j["title"] = proj.get("title", "")
        j.setdefault("output_dir", proj.get("output_dir", ""))
    j["steps"] = (j.get("payload") or {}).get("steps", [])
    return j

def _list_jobs():
    ok, res = _call(_mod("store"), ["list_jobs", "get_jobs"])
    if ok and isinstance(res, list):
        return [_job_out(j) for j in res]
    with _LOCK:
        return list(_state()["jobs"])

def _job_update(jid, **fields):
    with _LOCK:
        d = _state()
        for j in d["jobs"]:
            if j.get("id") == jid:
                j.update(fields); _save_state(d); return dict(j)
    return None

def _produce(cfg, project, steps):
    """pipeline.py (WS-A) si existe; si no, build legado de app.py en hilo."""
    pipe = _mod("pipeline")
    if pipe is not None and hasattr(pipe, "enqueue_produce") \
            and hasattr(pipe, "run_job"):
        if not _list_scenes(project["id"]):
            return None, _err(422, "sin_escenas",
                              "El proyecto no tiene escenas todavia. "
                              "Completa el paso Guion primero.")
        job = pipe.enqueue_produce(project["id"], steps=tuple(steps))
        cancel = threading.Event()
        _CANCEL_EVENTS[job["id"]] = cancel
        run_cfg = dict(cfg)
        run_cfg.setdefault("channel_id", project.get("channel_id", ""))
        run_cfg["language"] = project.get("language", run_cfg.get("language", "es"))
        run_cfg["quality"] = project.get("quality", "gratis")
        if project.get("music_file"):
            run_cfg["music_file"] = project["music_file"]
        def run_pipeline_job():
            try:
                pipe.run_job(job["id"], cfg=run_cfg, log=_log,
                             cancel_event=cancel)
            except Exception as e:
                _log(f"ERROR produciendo {project.get('title')}: {e}")
            finally:
                _CANCEL_EVENTS.pop(job["id"], None)
        threading.Thread(target=run_pipeline_job, daemon=True).start()
        return _job_out(job), None
    scenes = _list_scenes(project["id"])
    if not scenes:
        return None, _err(422, "sin_escenas",
                          "El proyecto no tiene escenas todavia. "
                          "Completa el paso Guion primero.")
    errors = _guard_scenes(scenes, project.get("mode", "production"))
    if errors:
        return None, _json(422, {"error": "guardia", "errors": errors,
                                 "detail_es": " ".join(errors)})
    meta = project.get("meta") or {}; seo = project.get("seo") or {}
    lines = [f"Title: {seo.get('title') or meta.get('title') or project.get('title','')}",
             f"Thumbnail text: {seo.get('thumbnail_text') or meta.get('thumbnail_text','')}",
             f"Description: {seo.get('description') or meta.get('description','')}",
             f"Tags: {seo.get('tags') or meta.get('tags','')}", ""]
    chapter = None
    for s in scenes:
        if s.get("chapter") and s["chapter"] != chapter:
            chapter = s["chapter"]; lines.append(f"# {chapter}")
        lines.append(f"[IMG: {s.get('prompt','')}] {s.get('narration','')}")
    pack = "\n".join(lines)
    job = {"id": uuid.uuid4().hex[:12], "project_id": project["id"],
           "title": project.get("title", ""), "steps": steps,
           "status": "en_cola", "progress": 0, "priority": 0,
           "created_at": _now(), "log": [], "error": ""}
    with _LOCK:
        d = _state(); d["jobs"].insert(0, job); _save_state(d)
    _update_project(project["id"], {"status": "produciendo"})

    def run_job():
        _job_update(job["id"], status="corriendo", started_at=_now())
        def jlog(msg):
            _log(str(msg))
            with _LOCK:
                d = _state()
                for j in d["jobs"]:
                    if j.get("id") == job["id"]:
                        j.setdefault("log", []).append(str(msg))
                        j["log"] = j["log"][-80:]
                _save_state(d)
        try:
            app = _mod("app")
            if app is None or not hasattr(app, "build"):
                raise RuntimeError("El motor de produccion (pipeline.py) "
                                   "todavia no esta conectado.")
            run_cfg = dict(cfg)
            run_cfg["channel_id"] = project.get("channel_id", "")
            run_cfg["language"] = project.get("language", run_cfg.get("language", "es"))
            run_cfg["quality"] = project.get("quality", "gratis")
            if project.get("music_file"):
                run_cfg["music_file"] = project["music_file"]
            proj_dir = app.build(pack, run_cfg, log=jlog,
                                 fmt=project.get("format", "long"),
                                 style=project.get("style", "stickman"))
            rel = ""
            try:
                rel = Path(proj_dir).resolve().relative_to(
                    (ROOT / "output").resolve()).as_posix()
            except Exception:
                rel = str(proj_dir)
            _job_update(job["id"], status="listo", progress=100,
                        finished_at=_now(), output_dir=rel)
            _update_project(project["id"], {"status": "listo",
                                            "output_dir": rel})
        except Exception as e:
            _job_update(job["id"], status="error", error=str(e),
                        finished_at=_now())
            _update_project(project["id"], {"status": "error"})
            _log(f"ERROR produciendo {project.get('title')}: {e}")
    threading.Thread(target=run_job, daemon=True).start()
    return job, None

# ------------------------------------------------------------------- router

def handle(method, path, query, body_bytes, cfg):
    """Contrato WS-C: (status, content_type, body_bytes)."""
    method = (method or "GET").upper()
    path = unquote(path or "/").rstrip("/") or "/"
    query = {k: (v[0] if isinstance(v, list) and v else v)
             for k, v in (query or {}).items()}
    data = _body(body_bytes)
    cfg = _load_cfg(cfg)
    seg = [s for s in path.split("/") if s]
    try:
        return _route(method, path, seg, query, data, cfg)
    except Exception as e:                       # nunca tumbar el servidor
        _log(f"ERROR api {method} {path}: {e}")
        return _err(500, "error_interno",
                    f"Algo fallo en CreatorTube: {e}. "
                    "Revisa Salud del sistema o manda captura a Milo.")

def _route(method, path, seg, query, data, cfg):
    # ---- assets seguros bajo output/ (miniaturas, escenas, audio, video)
    if method == "GET" and seg[:2] == ["api", "assets"]:
        rel = Path(*seg[2:]) if len(seg) > 2 else Path()
        base = (ROOT / "output").resolve()
        target = (base / rel).resolve()
        if base not in target.parents and target != base:
            return _err(403, "prohibido", "Ruta fuera de la carpeta output.")
        if not target.is_file():
            return _err(404, "no_encontrado", "Ese archivo todavia no existe.")
        ctype = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png", ".webp": "image/webp",
                 ".mp3": "audio/mpeg", ".wav": "audio/wav",
                 ".mp4": "video/mp4", ".srt": "text/plain; charset=utf-8",
                 ".txt": "text/plain; charset=utf-8"}.get(
                     target.suffix.lower(), "application/octet-stream")
        return 200, ctype, target.read_bytes()

    if seg[:1] != ["api"]:
        return _err(404, "no_encontrado", "Ruta desconocida.")
    r = seg[1:]

    # ---- dashboard (solo datos reales)
    if method == "GET" and r == ["dashboard"]:
        projects = _list_projects(); jobs = _list_jobs()
        health = _health(cfg)
        conn = {c["id"]: c["state"] for c in health["components"]}
        costs = _costs(cfg)
        return _json(200, {
            "channels": len(_list_channels()),
            "projects": {
                "active": sum(1 for p in projects if p.get("status") in
                              ("produciendo", "en_curso", "corriendo")),
                "done": sum(1 for p in projects if p.get("status") == "listo"),
                "pending": sum(1 for p in projects if p.get("status") not in
                               ("listo", "produciendo", "en_curso", "corriendo")),
                "total": len(projects)},
            "jobs_running": sum(1 for j in jobs
                                if j.get("status") in ("corriendo", "en_cola")),
            "recent_projects": projects[:8],
            "connections": {"comfyui": conn.get("comfyui"),
                            "ollama": conn.get("ollama"),
                            "edge_tts": conn.get("edge_tts") or conn.get("dep_edge_tts") or conn.get("tts"),
                            "ffmpeg": conn.get("ffmpeg")},
            "gpu": health.get("gpu"), "ram": health.get("ram"),
            "disk": health.get("disk"),
            "costs": {"ledger_total": costs["ledger_total"],
                      "by_provider": costs["by_provider"]},
            "mode": cfg.get("mode", "production"),
            "version": _version()})

    # ---- canales
    if r == ["channels"]:
        if method == "GET":
            return _json(200, {"channels": _list_channels()})
        if method == "POST":
            if not str(data.get("name", "")).strip():
                return _err(422, "falta_nombre", "Ponle un nombre al canal.")
            ch = _channel_write(data, create=True)
            _log(f"Canal creado: {ch['name']}")
            return _json(201, {"channel": ch})
    if len(r) >= 2 and r[0] == "channels":
        cid = r[1]
        if method == "PUT" and len(r) == 2:
            ch = _channel_write(data, channel_id=cid)
            return _json(200, {"channel": ch}) if ch else \
                _err(404, "no_encontrado", "Ese canal no existe.")
        if method == "DELETE" and len(r) == 2:
            ok, _ = _call(_mod("channels"),
                          ["delete_channel", "remove_channel"], cid)
            if not ok:
                with _LOCK, _channels_conn() as conn:
                    cur = conn.execute("DELETE FROM channels WHERE id=?", (cid,))
                    ok = cur.rowcount > 0
            return _json(200, {"ok": bool(ok)}) if ok else \
                _err(404, "no_encontrado", "Ese canal no existe.")
        if method == "POST" and len(r) == 3 and r[2] == "activate":
            mod = _mod("channels")
            ch = None
            if mod is not None and hasattr(mod, "set_active"):
                ch = mod.set_active(cid)
                ch = _channel_out(ch) if ch else None
            else:
                with _channels_conn() as conn:
                    if conn.execute("SELECT 1 FROM channels WHERE id=?",
                                    (cid,)).fetchone():
                        conn.execute("UPDATE channels SET active=0")
                        conn.execute("UPDATE channels SET active=1 WHERE id=?",
                                     (cid,))
                        ch = _channel_out(dict(conn.execute(
                            "SELECT * FROM channels WHERE id=?",
                            (cid,)).fetchone()))
            return _json(200, {"channel": ch}) if ch else \
                _err(404, "no_encontrado", "Ese canal no existe.")
        if method == "POST" and len(r) == 3 and r[2] == "duplicate":
            ok, res = _call(_mod("channels"), ["duplicate_channel"], cid)
            if ok and isinstance(res, dict):
                return _json(201, {"channel": _channel_out(res)})
            src = next((c for c in _list_channels() if c["id"] == cid), None)
            if not src:
                return _err(404, "no_encontrado", "Ese canal no existe.")
            copy = dict(src); copy.pop("id", None); copy["active"] = 0
            copy["name"] = src["name"] + " (copia)"
            return _json(201, {"channel": _channel_write(copy, create=True)})

    # ---- proyectos
    if r == ["projects"]:
        if method == "GET":
            return _json(200, {"projects": _list_projects()})
        if method == "POST":
            return _json(201, {"project": _create_project(data)})
    if len(r) >= 2 and r[0] == "projects":
        pid = r[1]
        if len(r) == 2:
            if method == "GET":
                p = _get_project(pid)
                return _json(200, {"project": p, "scenes": _list_scenes(pid)}) \
                    if p else _err(404, "no_encontrado", "Ese proyecto no existe.")
            if method == "PUT":
                p = _update_project(pid, data)
                return _json(200, {"project": p}) if p else \
                    _err(404, "no_encontrado", "Ese proyecto no existe.")
            if method == "DELETE":
                return _json(200, {"ok": True}) if _delete_project(pid) else \
                    _err(404, "no_encontrado", "Ese proyecto no existe.")
        if method == "POST" and r[2:] == ["script"]:
            project = _get_project(pid)
            if not project:
                return _err(404, "no_encontrado", "Ese proyecto no existe.")
            source = data.get("source", "pack")
            if source == "ollama" and _mod("ollama") is not None \
                    and hasattr(_mod("ollama"), "generate_script"):
                try:
                    gen = _mod("ollama").generate_script(
                        cfg, data.get("topic") or project.get("topic")
                        or project.get("title"),
                        language=project.get("language", "es"),
                        minutes=int(data.get("minutes") or 10),
                        model=data.get("model") or None)
                    text = gen.get("pack_text", "") if isinstance(gen, dict) else str(gen)
                except Exception as e:
                    return _err(503, "ollama_no_disponible", str(e))
            elif source == "ollama":
                minutes = int(data.get("minutes") or 10)
                lang = project.get("language", "es")
                prompt = (
                    f"Write an ORIGINAL faceless YouTube script in language "
                    f"'{lang}' about: {data.get('topic') or project.get('topic') or project.get('title')}. "
                    f"About {minutes} minutes ({minutes * 150} words). "
                    "Format exactly:\nTitle: ...\nThumbnail text: ...\n"
                    "Description: ...\nTags: a, b, c\n\n# Chapter Name\n"
                    "[IMG: visual prompt, no text] Narration sentences.\n"
                    "One [IMG:] line per scene, 25-40 words of narration "
                    "each. Strong hook first 30 seconds. Do not copy any "
                    "existing video. Real facts only; never invent numbers.")
                try:
                    text = _ollama_generate(cfg, prompt, data.get("model", ""))
                except Exception as e:
                    return _err(503, "ollama_no_disponible", str(e))
            else:
                text = data.get("text", "")
            ok, res = _call(_mod("pipeline"),
                            ["import_script", "save_script"], pid, text, cfg)
            if ok and isinstance(res, dict) and res.get("scenes") is not None:
                return _json(200, res)
            meta, scenes = _parse_pack(text)
            errors = _guard_scenes(scenes, project.get("mode", "production"))
            if errors:
                return _json(422, {"error": "guardia", "errors": errors,
                                   "detail_es": " ".join(errors)})
            saved = _save_scenes(pid, scenes)
            seo = dict(project.get("seo") or {})
            for k in ("title", "thumbnail_text", "description", "tags"):
                if meta.get(k):
                    seo[k] = meta[k]
            _update_project(pid, {"meta": {"pack_meta": meta, "pack_text": text}, "seo": seo,
                                  "title": meta.get("title") or project["title"],
                                  "status": "en_curso"})
            _log(f"Guion guardado: {meta.get('title')} ({len(saved)} escenas)")
            return _json(200, {"meta": meta, "scenes": saved})
        if method == "GET" and r[2:] == ["scenes"]:
            return _json(200, {"scenes": _list_scenes(pid)})
        if method == "POST" and r[2:] == ["produce"]:
            project = _get_project(pid)
            if not project:
                return _err(404, "no_encontrado", "Ese proyecto no existe.")
            steps = data.get("steps") or ["voice", "images", "render"]
            job, failure = _produce(cfg, project, steps)
            if failure:
                return failure
            return _json(202, {"job": job})
        if method == "GET" and r[2:] == ["qc"]:
            project = _get_project(pid)
            if not project:
                return _err(404, "no_encontrado", "Ese proyecto no existe.")
            qc_mod = _mod("qc")
            if qc_mod is not None and hasattr(qc_mod, "run_qc") \
                    and project.get("output_dir"):
                store = _mod("store")
                assets = store.list_assets(pid) if store is not None \
                    and hasattr(store, "list_assets") else None
                res = qc_mod.run_qc(project["output_dir"], cfg=cfg,
                                    scenes=_list_scenes(pid), assets=assets,
                                    mode=project.get("mode", "production"))
                checks = [{"name": c.get("name"), "ok": c.get("status") == "ok",
                           "status": c.get("status"), "detail": c.get("detail", "")}
                          for c in res.get("checks", [])]
                return _json(200, {"qc": {"ok": bool(res.get("passed")),
                                          "checks": checks,
                                          "mode": res.get("mode")}})
            scenes = _list_scenes(pid)
            checks = []
            def chk(name, good, detail):
                checks.append({"name": name, "ok": bool(good), "detail": detail})
            chk("Escenas", scenes, f"{len(scenes)} escena(s)")
            chk("Narracion limpia", not _guard_scenes(scenes),
                "sin JSON/[IMG:] en la narracion" if scenes else "sin guion")
            out = project.get("output_dir") or ""
            final = (ROOT / "output" / out / "video-final.mp4") if out else None
            chk("Video final", final and final.exists(),
                str(final) if final and final.exists() else "todavia no producido")
            if final and final.exists():
                chk("Tamano del video", final.stat().st_size > 10000,
                    f"{round(final.stat().st_size / 1e6, 2)} MB")
                probe = cfg.get("ffprobe_path") or "ffprobe"
                if shutil.which(probe) or Path(probe).exists():
                    try:
                        outp = subprocess.run(
                            [probe, "-v", "error", "-show_entries",
                             "format=duration", "-of", "csv=p=0", str(final)],
                            capture_output=True, text=True, timeout=30)
                        dur = float(outp.stdout.strip())
                        chk("Duracion real (ffprobe)", dur > 1, f"{dur:.1f} s")
                    except Exception as e:
                        chk("Duracion real (ffprobe)", False, str(e))
            return _json(200, {"qc": {"checks": checks,
                                      "ok": all(c["ok"] for c in checks),
                                      "note_es": "QC basico real; el QC "
                                      "completo llega con qc.py (WS-A)."}})
        if method == "GET" and r[2:] == ["export"]:
            project = _get_project(pid)
            if not project:
                return _err(404, "no_encontrado", "Ese proyecto no existe.")
            seo = project.get("seo") or {}; meta = project.get("meta") or {}
            text = (f"TITULO:\n{seo.get('title') or meta.get('title') or project.get('title','')}\n\n"
                    f"TEXTO MINIATURA:\n{seo.get('thumbnail_text') or meta.get('thumbnail_text','')}\n\n"
                    f"DESCRIPCION:\n{seo.get('description') or meta.get('description','')}\n\n"
                    f"TAGS:\n{seo.get('tags') or meta.get('tags','')}\n\n"
                    f"HASHTAGS:\n{seo.get('hashtags','')}\n\n"
                    f"CAPITULOS:\n{seo.get('chapters','')}\n")
            return 200, "text/plain; charset=utf-8", text.encode("utf-8")

    # ---- escenas
    if len(r) >= 2 and r[0] == "scenes":
        sid = r[1]
        scene = _find_scene(sid)
        if method == "PUT" and len(r) == 2:
            store = _mod("store")
            if store is not None and hasattr(store, "update_scene") and scene:
                fields = {k: v for k, v in data.items()
                          if k in ("chapter", "narration", "prompt",
                                   "duration_s", "transition", "music", "status")}
                res = store.update_scene(sid, **fields)
                return _json(200, {"scene": _scene_out(res)})
            if not scene:
                return _err(404, "no_encontrado", "Esa escena no existe.")
            with _LOCK:
                d = _state()
                for s in d["scenes"]:
                    if s.get("id") == sid:
                        s.update({k: v for k, v in data.items() if k != "id"})
                        _save_state(d); return _json(200, {"scene": _scene_out(s)})
        if method == "DELETE" and len(r) == 2:
            ok, _ = _call(_mod("store"), ["delete_scene"], sid)
            if ok:
                return _json(200, {"ok": True})
            if not scene:
                return _err(404, "no_encontrado", "Esa escena no existe.")
            with _LOCK:
                d = _state()
                d["scenes"] = [s for s in d["scenes"] if s.get("id") != sid]
                _save_state(d)
            return _json(200, {"ok": True})
        if method == "POST" and r[2:] == ["duplicate"]:
            store = _mod("store")
            if store is not None and hasattr(store, "duplicate_scene") and scene:
                try:
                    res = store.duplicate_scene(sid)
                    return _json(201, {"scene": _scene_out(res),
                                       "scenes": _list_scenes(res["project_id"])})
                except Exception:
                    # store puede chocar ids estables tras reordenar; respaldo
                    scenes = _list_scenes(scene["project_id"])
                    copy = dict(scene); copy["id"] = uuid.uuid4().hex[:12]
                    idx = next(i for i, x in enumerate(scenes)
                               if x["id"] == sid)
                    scenes.insert(idx + 1, copy)
                    saved = _save_scenes(scene["project_id"], scenes)
                    return _json(201, {"scene": _scene_out(copy),
                                       "scenes": saved})
            if not scene:
                return _err(404, "no_encontrado", "Esa escena no existe.")
            copy = dict(scene); copy["id"] = uuid.uuid4().hex[:12]
            copy["position"] = scene.get("position", 0) + 0.5
            with _LOCK:
                d = _state(); d["scenes"].append(copy)
                sibs = sorted([s for s in d["scenes"]
                               if s.get("project_id") == scene["project_id"]],
                              key=lambda s: s.get("position", 0))
                for i, s in enumerate(sibs):
                    s["position"] = i
                _save_state(d)
            return _json(201, {"scene": _scene_out(copy),
                               "scenes": _list_scenes(scene["project_id"])})
        if method == "POST" and r[2:] == ["reorder"]:
            order = data.get("order") or []
            store = _mod("store")
            ok = False
            if store is not None and hasattr(store, "reorder_scenes") and scene:
                try:
                    store.reorder_scenes(scene["project_id"], order); ok = True
                except Exception as e:
                    return _err(422, "orden_invalido", str(e))
            if not ok:
                with _LOCK:
                    d = _state(); pos = {i: n for n, i in enumerate(order)}
                    for s in d["scenes"]:
                        if s.get("id") in pos:
                            s["position"] = pos[s["id"]]
                    _save_state(d)
            pid = scene["project_id"] if scene else data.get("project_id", "")
            return _json(200, {"scenes": _list_scenes(pid)})
        if method == "POST" and r[2:] == ["regenerate"]:
            what = data.get("what", "both")
            pipe = _mod("pipeline")
            if pipe is not None and hasattr(pipe, "regenerate_scene"):
                if _REGEN_STATE.get(sid, {}).get("status") == "generando":
                    return _json(202, {"ok": True, "msg_es":
                                       "Esa escena ya se esta generando; espera."})
                _REGEN_STATE[sid] = {"status": "generando",
                                     "msg": "Generando imagen nueva..."}
                def regen():
                    with _REGEN_LOCK:  # una escena a la vez en la GPU
                        try:
                            pipe.regenerate_scene(sid, what=what, cfg=cfg, log=_log)
                            _REGEN_STATE[sid] = {"status": "lista",
                                                 "msg": "Imagen nueva lista."}
                            _log(f"Escena regenerada ({what}): {sid}")
                        except Exception as e:
                            _REGEN_STATE[sid] = {"status": "error",
                                                 "msg": str(e)}
                            _log(f"ERROR regenerando escena {sid}: {e}")
                threading.Thread(target=regen, daemon=True).start()
                return _json(202, {"ok": True, "msg_es":
                                   "Regenerando en segundo plano; revisa el log."})
            return _pendiente(f"Regenerar {what} de una escena suelta "
                              "(pipeline.py de WS-A)")


    # ---- Centro de Produccion (Fase 2)
    if method == "GET" and len(r) == 3 and r[0] == "projects" and r[2] == "production":
        import shutil as _shutil
        project = _get_project(r[1])
        if not project:
            return _err(404, "no_encontrado", "Ese proyecto no existe.")
        scenes = _list_scenes(r[1])
        director = _mod("director")
        board = director.storyboard(scenes, project.get("title", "")) if director else {"scenes": []}
        out = Path(project.get("output_dir") or "")
        done = 0
        rows = []
        for i, sc in enumerate(scenes):
            img = out / "scenes" / f"{i:03d}.png"
            has = img.exists()
            done += 1 if has else 0
            d = board["scenes"][i] if i < len(board["scenes"]) else {}
            rows.append({"index": i, "id": sc.get("id"),
                         "narration": sc.get("narration", ""),
                         "format": d.get("format", ""),
                         "prompt": d.get("prompt", sc.get("prompt", "")),
                         "image_ready": has,
                         "regen": _REGEN_STATE.get(sc.get("id"), {}),
                         "image_url": ("/api/assets/" + img.resolve().relative_to((ROOT / "output").resolve()).as_posix() + f"?v={int(img.stat().st_mtime)}") if has and str(img.resolve()).startswith(str((ROOT / "output").resolve())) else None})
        disks = []
        for label, path in (("proyectos", str(out or ROOT)), ("sistema", str(ROOT))):
            try:
                u = _shutil.disk_usage(path)
                disks.append({"label": label, "path": path,
                              "free_gb": round(u.free / 1e9, 1),
                              "total_gb": round(u.total / 1e9, 1)})
            except Exception:
                pass
        return _json(200, {"project": _project_out(project), "scenes": rows,
                           "anchor": board.get("anchor", ""),
                           "progress": round(done / max(1, len(scenes)) * 100),
                           "gpu": _gpu_info(cfg), "ram_gb": _ram_gb(),
                           "disks": disks,
                           "storage_cfg": {k: cfg.get(k, "") for k in
                               ("models_dir", "projects_dir", "cache_dir",
                                "temp_dir", "exports_dir")}})

    # ---- trabajos / cola de render
    if method == "GET" and r == ["jobs"]:
        return _json(200, {"jobs": _list_jobs()})
    if len(r) >= 2 and r[0] == "jobs":
        jid = r[1]
        if method == "PUT" and len(r) == 2:
            store = _mod("store")
            if store is not None and hasattr(store, "update_job"):
                job = store.update_job(jid, priority=data.get("priority"))
                return _json(200, {"job": _job_out(job)}) if job else \
                    _err(404, "no_encontrado", "Ese trabajo no existe.")
            job = _job_update(jid, **{k: v for k, v in data.items() if k != "id"})
            return _json(200, {"job": job}) if job else \
                _err(404, "no_encontrado", "Ese trabajo no existe.")
        if method == "POST" and r[2:] == ["cancel"]:
            event = _CANCEL_EVENTS.get(jid)
            if event:
                event.set()
            ok, res = _call(_mod("store"), ["cancel_job"], jid)
            job = _job_out(res) if ok and res else _job_update(jid, status="cancelado")
            return _json(200, {"job": job, "note_es":
                               "Cancelacion pedida. Si el render ya estaba "
                               "corriendo, se detiene en la siguiente escena."}) \
                if job else _err(404, "no_encontrado", "Ese trabajo no existe.")
        if method == "POST" and r[2:] == ["retry"]:
            job = next((j for j in _list_jobs() if j.get("id") == jid), None)
            if not job:
                return _err(404, "no_encontrado", "Ese trabajo no existe.")
            project = _get_project(job.get("project_id", ""))
            if not project:
                return _err(404, "no_encontrado", "El proyecto ya no existe.")
            store, pipe = _mod("store"), _mod("pipeline")
            if store is not None and pipe is not None \
                    and hasattr(store, "retry_job") and hasattr(pipe, "run_job"):
                retried = store.retry_job(jid)
                cancel = threading.Event(); _CANCEL_EVENTS[jid] = cancel
                def rerun():
                    try:
                        pipe.run_job(jid, cfg=cfg, log=_log, cancel_event=cancel)
                    except Exception as e:
                        _log(f"ERROR reintentando trabajo {jid}: {e}")
                    finally:
                        _CANCEL_EVENTS.pop(jid, None)
                threading.Thread(target=rerun, daemon=True).start()
                return _json(202, {"job": _job_out(retried)})
            new_job, failure = _produce(cfg, project,
                                        job.get("steps") or ["voice", "images", "render"])
            return failure or _json(202, {"job": new_job})

    # ---- estilos
    if method == "GET" and r == ["styles"]:
        mod = _mod("styles")
        styles = []
        if mod is not None:
            raw = {}
            if hasattr(mod, "list_styles"):
                try:
                    raw = {x["id"]: x for x in mod.list_styles()}
                except Exception:
                    raw = {}
            if not raw:
                raw = getattr(mod, "STYLES", {}) or {}
            items = raw.items() if isinstance(raw, dict) else \
                [(s.get("id", ""), s) for s in raw]
            for sid, s in items:
                s = dict(s or {})
                styles.append({
                    "id": sid, "label": s.get("label", sid),
                    "label_es": s.get("label_es", s.get("label", sid)),
                    "label_en": s.get("label_en", s.get("label", sid)),
                    "status": s.get("status", "functional"),
                    "reason_es": s.get("reason_es") or s.get("reason") or "",
                    "image_style": s.get("image_style", ""),
                    "palette": s.get("palette", []),
                    "voice_rate": s.get("voice_rate", "+0%"),
                    "music_volume": s.get("music_volume"),
                    "zoom": s.get("zoom")})
            formats = getattr(mod, "FORMATS", {}) or {}
        else:
            formats = {}
        return _json(200, {"styles": styles, "formats": formats})

    # ---- salud / modelos / comfyui / ollama
    if method == "GET" and r == ["health"]:
        return _json(200, _health(cfg))
    if method == "GET" and r == ["health", "export"]:
        ok, res = _call(_mod("health"), ["export_report", "export_text"], cfg)
        if ok and res:
            return 200, "text/plain; charset=utf-8", str(res).encode("utf-8")
        h = _health(cfg)
        lines = [f"CreatorTube {h['version']} — Salud del sistema",
                 f"Modo: {h['mode']}", ""]
        for c in h["components"]:
            lines.append(f"[{c['state']}] {c['name']}: {c['detail']}"
                         + (f" -> {c['fix_es']}" if c.get("fix_es") else ""))
        lines += ["", f"GPU: {h.get('gpu') or 'no detectada'}",
                  f"RAM: {h.get('ram') or 'no detectada'}",
                  f"Disco: {h.get('disk') or 'no detectado'}",
                  "", "Sin claves ni secretos en este reporte."]
        return 200, "text/plain; charset=utf-8", "\n".join(lines).encode("utf-8")
    if method == "GET" and r == ["models"]:
        return _json(200, {"models": _models(cfg)})
    if method == "POST" and len(r) == 3 and r[0] == "models" and r[2] == "test":
        return _json(200, _model_test(cfg, r[1]))
    if method == "POST" and r == ["comfyui", "discover"]:
        ok, res = _call(_mod("comfyui"), ["discover", "inventory"], cfg)
        if ok:
            if isinstance(res, dict):
                return _json(200, {**res, "report": res.get("report_text", "")})
            return _json(200, {"report": str(res)})
        app = _mod("app")
        if app is not None and hasattr(app, "comfyui_discover"):
            return _json(200, {"report": app.comfyui_discover(cfg)})
        return _pendiente("Detectar modelos ComfyUI (comfyui.py de WS-B)")
    if method == "POST" and r == ["comfyui", "start"]:
        comfy = _mod("comfyui")
        if comfy is not None and hasattr(comfy, "ensure_comfyui_running"):
            try:
                ok = comfy.ensure_comfyui_running(cfg)
            except Exception as e:
                return _json(200, {"ok": False, "msg_es": f"No pude arrancar ComfyUI: {e}"})
            return _json(200, {"ok": bool(ok), "msg_es": (
                "ComfyUI correcto encendido y conectado." if ok else
                "No encontré un ComfyUI con modelos FLUX en tu PC.")})
        return _json(200, {"ok": False, "msg_es": "Motor ComfyUI no disponible."})
    if method == "POST" and r == ["comfyui", "install-vhs"]:
        # Instala VHS_VideoCombine (clips Wan) en el ComfyUI correcto.
        # Solo con permiso de Freddy (boton en Centro de instalacion).
        import subprocess as _sp
        comfy = _mod("comfyui")
        folder = comfy._find_comfyui(cfg) if comfy else None
        if not folder:
            return _json(200, {"ok": False, "msg_es": "No encontre tu ComfyUI con modelos FLUX."})
        dest = folder / "custom_nodes" / "ComfyUI-VideoHelperSuite"
        if dest.is_dir():
            return _json(200, {"ok": True, "msg_es": "VHS ya estaba instalado. Reinicia ComfyUI y listo."})
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            r1 = _sp.run(["git", "clone", "--depth", "1",
                          "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git",
                          str(dest)], capture_output=True, text=True, timeout=300)
            if r1.returncode != 0:
                return _json(200, {"ok": False, "msg_es": "Git fallo: " + (r1.stderr or "")[-300:]})
            req = dest / "requirements.txt"
            if req.exists():
                _sp.run([sys.executable, "-m", "pip", "install", "-r", str(req)],
                        capture_output=True, text=True, timeout=600)
        except Exception as e:
            return _json(200, {"ok": False, "msg_es": f"No pude instalar VHS: {e}"})
        return _json(200, {"ok": True, "msg_es": "VHS instalado en tu ComfyUI. Cierra ComfyUI si esta abierto y vuelve a producir: ya podra guardar clips animados Wan."})
    if method == "POST" and r == ["wan", "test"]:
        comfy = _mod("comfyui")
        try:
            out = ROOT / "output" / "clip-wan-prueba.mp4"
            img = ROOT / "output" / "clip-wan-base.png"
            comfy.generate_image(cfg,
                "original 3D animated story character, beautiful curvy Latina woman, "
                "same beautiful curvy athletic body type, slim waist, wide hips, long toned legs, "
                "long wavy dark brown hair, expressive brown eyes, elegant fitted red winter dress "
                "with cream coat, standing on a snowy sidewalk holding a small gift box with both hands "
                "correctly, surprised happy expression, cozy suburban house warm porch light, snowflakes, "
                "golden hour, smooth stylized 3D render, soft skin shading, detailed hair, warm cinematic "
                "lighting, vertical 9:16, character large in frame, no text, no watermark",
                img, seed=42, width=720, height=1280)
            res = comfy.wan_clip_from_image(cfg, img, out,
                "she walks quickly toward the camera, then turns around laughing and waves, "
                "hair flying, coat swinging wide, snow kicking up from her boots, joyful energetic "
                "dancing steps, big expressive smile, face stays identical, fluid lifelike motion")
            return _json(200, {"ok": True, "msg_es": f"Clip animado listo en {res['seconds']}s con {res['unet']}. Guardado en output/clip-wan-prueba.mp4", **res})
        except Exception as e:
            return _json(200, {"ok": False, "msg_es": str(e)})
    if method == "POST" and r == ["comfyui", "workflow"]:
        wf = data.get("json") or data.get("workflow")
        comfy = _mod("comfyui")
        if comfy is not None and hasattr(comfy, "validate_workflow") and wf:
            res = comfy.validate_workflow(wf, cfg=cfg)
            return _json(200, {"ok": bool(res.get("valid")), **res,
                               "nodes": len(res.get("node_types", [])),
                               "classes": res.get("node_types", []),
                               "note_es": " ".join(res.get("errors", []) +
                                                   res.get("warnings", []))})
        if isinstance(wf, str):
            try:
                wf = json.loads(wf)
            except Exception:
                return _err(422, "json_invalido",
                            "El workflow no es JSON valido. Exportalo desde "
                            "ComfyUI con 'Save (API Format)'.")
        if isinstance(wf, dict) and wf:
            nodes = [v for v in wf.values() if isinstance(v, dict)]
            classes = sorted({n.get("class_type", "?") for n in nodes})
            return _json(200, {"ok": bool(classes), "nodes": len(nodes),
                               "classes": classes,
                               "note_es": "Validacion basica de estructura; "
                               "la importacion completa llega con comfyui.py."})
        return _err(422, "sin_workflow", "Pega el JSON del workflow API.")
    if method == "GET" and r == ["ollama", "models"]:
        return _json(200, {"models": _ollama_models(cfg)})
    if method == "POST" and r == ["ollama", "test"]:
        return _json(200, _model_test(cfg, "ollama"))

    # ---- investigacion (research.py real, yt-dlp)
    if method == "GET" and r == ["research", "niches"]:
        mod = _mod("research")
        niches = []
        if mod is not None:
            for name, info in (getattr(mod, "NICHES", {}) or {}).items():
                niches.append({"id": name, "rpm_tier": info.get("rpm", ""),
                               "queries": {k: info.get(k, "")
                                           for k in ("en", "es", "pt")}})
        return _json(200, {"niches": niches,
                           "note_es": "Nivel RPM orientativo, no garantia: "
                           "varia por pais, temporada y canal."})
    if method == "GET" and r == ["research", "reports"]:
        folder = ROOT / "research"; reports = []
        if folder.exists():
            for f in sorted(folder.glob("*.md"), reverse=True)[:50]:
                reports.append({"name": f.name,
                                "modified": time.strftime(
                                    "%Y-%m-%d %H:%M",
                                    time.localtime(f.stat().st_mtime)),
                                "text": f.read_text(encoding="utf-8",
                                                    errors="replace")[:20000]})
        return _json(200, {"reports": reports})
    if method == "POST" and r == ["research", "scan"]:
        mod = _mod("research")
        if mod is None or not hasattr(mod, "scan"):
            return _pendiente("Investigacion de nichos (research.py)")
        q = str(data.get("query") or data.get("q") or "").strip()
        lang = data.get("lang", "es")
        if not q:
            return _err(422, "falta_tema", "Escribe un nicho o tema a investigar.")
        if q in getattr(mod, "NICHES", {}):
            source = "en" if lang != "en" else "es"
            q = mod.NICHES[q][source]
        try:
            report, vids = mod.scan(q, lang=lang, log=_log)
        except Exception as e:
            return _err(503, "investigacion_fallo",
                        f"No pude investigar en YouTube: {e}. "
                        "Revisa tu internet y que yt-dlp este instalado "
                        "(1-INSTALAR.bat).")
        videos = []
        for v in vids:
            videos.append({
                "id": v.get("id"), "title": v.get("title"),
                "channel": v.get("channel"), "subs": v.get("subs"),
                "views": v.get("view_count"), "duration": v.get("duration"),
                "upload_date": v.get("upload_date"),
                "views_per_day": v.get("views_per_day"),
                "outlier_ratio": v.get("outlier_ratio"),
                "signal": v.get("signal"), "score": v.get("score"),
                "url": f"https://www.youtube.com/watch?v={v.get('id')}",
                "model_titles": mod.model_titles(v.get("title", ""), lang)[:3]
                if hasattr(mod, "model_titles") else []})
        return _json(200, {"query": q, "lang": lang, "videos": videos,
                           "report": report})

    # ---- voz / imagen / miniatura / seo asistido (honesto si falta motor)
    if method == "POST" and r == ["voice", "preview"]:
        text = str(data.get("text") or "").strip()[:600]
        if not text:
            return _err(422, "falta_texto", "Escribe un texto corto para probar la voz.")
        voice_mod = _mod("voice")
        if voice_mod is not None and hasattr(voice_mod, "generate_voice"):
            run_cfg = dict(cfg)
            chosen = data.get("voice") or ""
            if chosen.startswith("es-"):
                run_cfg["edge_voice_es"] = chosen
            elif chosen:
                run_cfg["edge_voice_en"] = chosen
            run_cfg["language"] = data.get("language", "es")
            out = ROOT / "output" / "voice-preview.wav"
            try:
                res = voice_mod.generate_voice(run_cfg, text, out,
                                               mode=cfg.get("mode", "production"))
            except Exception as e:
                return _err(503, "voz_fallo", str(e))
            return _json(200, {"ok": True, "voice": chosen,
                               "engine": res.get("engine"),
                               "audio_url": "/api/assets/voice-preview.wav"})
        if importlib.util.find_spec("edge_tts"):
            try:
                import asyncio, edge_tts
                voice = data.get("voice") or (
                    cfg.get("edge_voice_es", "es-MX-JorgeNeural")
                    if data.get("language", "es") == "es"
                    else cfg.get("edge_voice_en", "en-US-ChristopherNeural"))
                out = ROOT / "output" / "voice-preview.mp3"
                out.parent.mkdir(exist_ok=True)
                asyncio.run(edge_tts.Communicate(text, voice).save(str(out)))
                return _json(200, {"ok": True, "voice": voice,
                                   "audio_url": "/api/assets/voice-preview.mp3"})
            except Exception as e:
                return _err(503, "voz_fallo",
                            f"edge-tts fallo (necesita internet): {e}")
        return _pendiente("Vista previa de voz (voice.py de WS-A / edge-tts)")
    if method == "POST" and r == ["images", "generate"]:
        comfy = _mod("comfyui")
        if comfy is not None and hasattr(comfy, "generate_image"):
            if not str(data.get("prompt", "")).strip():
                return _err(422, "falta_prompt", "Escribe el prompt de la imagen.")
            style_suffix = ""
            styles_mod = _mod("styles")
            if styles_mod is not None and hasattr(styles_mod, "get_style"):
                st = styles_mod.get_style(data.get("style", "")) or {}
                style_suffix = st.get("image_style", "")
            import time as _t; out = ROOT / "output" / f"imagen-suelta-{int(_t.time())}.png"
            try:
                render_mod = _mod("render")
                heavy = getattr(render_mod, "heavy_job", None)
                prompt = data["prompt"] + (", " + style_suffix if style_suffix else "")
                if heavy is not None:
                    with heavy():
                        res = comfy.generate_image(cfg, prompt, out)
                else:
                    res = comfy.generate_image(cfg, prompt, out)
            except Exception as e:
                return _err(503, "imagen_fallo", str(e))
            return _json(200, {"ok": True, "result": res,
                               "image_url": f"/api/assets/{out.name}"})
        ok, res = _call(_mod("pipeline"), ["generate_image"], cfg, data)
        if ok:
            return _json(200, res if isinstance(res, dict) else {"ok": True})
        return _pendiente("Generar imagen suelta con FLUX local "
                          "(comfyui.py de WS-B). En produccion no se usan "
                          "imagenes de relleno.")
    if method == "POST" and r == ["thumbnail", "generate"]:
        # Miniatura real: imagen real de la primera escena + texto encima.
        # Sin imagen real no se inventa arte de relleno.
        pid = data.get("project_id", "")
        project = _get_project(pid) if pid else None
        if not project:
            return _err(422, "falta_proyecto",
                        "Elige un proyecto primero para generar su miniatura.")
        out_dir = ROOT / (project.get("output_dir") or "")
        scenes_dir = out_dir / "scenes"
        src = None
        if scenes_dir.exists():
            for cand in sorted(scenes_dir.glob("*.png")) + \
                    sorted(scenes_dir.glob("*.jpg")):
                src = cand; break
        if src is None and (out_dir / "miniatura.jpg").exists():
            src = out_dir / "miniatura.jpg"
        if src is None:
            return _err(422, "sin_imagen_real",
                        "Este proyecto aun no tiene imagenes reales. "
                        "Produce las imagenes (FLUX local) y luego genera "
                        "la miniatura; no uso arte de relleno.")
        try:
            from PIL import Image, ImageDraw, ImageFont
            seo = project.get("seo") or {}
            text = (data.get("thumbnail_text") or
                    seo.get("thumbnail_text") or
                    (project.get("meta") or {}).get("pack_meta", {})
                    .get("thumbnail_text", "") or "").strip()
            img = Image.open(src).convert("RGB")
            tw, th = (720, 1280) if project.get("format") == "short" \
                else (1280, 720)
            img = img.resize((tw, th))
            if text:
                d = ImageDraw.Draw(img, "RGBA")
                d.rectangle([0, th - 190, tw, th], fill=(4, 7, 18, 205))
                font = ImageFont.load_default()
                for name in ("arialbd.ttf", "arial.ttf",
                             "DejaVuSans-Bold.ttf",
                             "/usr/share/fonts/truetype/dejavu/"
                             "DejaVuSans-Bold.ttf"):
                    try:
                        font = ImageFont.truetype(name, 72); break
                    except Exception:
                        pass
                d.text((tw // 2, th - 95), text[:42], fill=(255, 214, 64),
                       font=font, anchor="mm",
                       stroke_width=3, stroke_fill=(0, 0, 0))
            out_dir.mkdir(parents=True, exist_ok=True)
            img.save(out_dir / "miniatura.jpg", quality=90)
        except Exception as e:
            return _err(503, "miniatura_fallo",
                        f"No pude generar la miniatura: {e}")
        rel = str((out_dir / "miniatura.jpg").relative_to(ROOT / "output")) \
            .replace("\\", "/")
        return _json(200, {"ok": True, "thumbnail_url": f"/api/assets/{rel}",
                           "msg_es": "Miniatura generada desde la imagen "
                                     "real de la primera escena."})
    if method == "POST" and r == ["seo", "generate"]:
        topic = data.get("topic") or data.get("title") or ""
        if not topic:
            return _err(422, "falta_tema", "Escribe el tema o titulo primero.")
        try:
            text = _ollama_generate(cfg,
                "YouTube SEO in language '" + data.get("language", "es") +
                "' for a faceless video about: " + str(topic) +
                "\nReply ONLY with lines:\nTitle: ...\nThumbnail text: ...\n"
                "Description: ...\nTags: a, b, c\nHashtags: #a #b\n"
                "No income or score promises.", data.get("model", ""))
        except Exception as e:
            return _err(503, "ollama_no_disponible", str(e))
        seo = {}
        for line in text.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                key = {"title": "title", "thumbnail text": "thumbnail_text",
                       "description": "description", "tags": "tags",
                       "hashtags": "hashtags"}.get(k.strip().lower())
                if key:
                    seo[key] = v.strip()
        return _json(200, {"seo": seo, "raw": text})

    # ---- biblioteca de medios / musica local (archivos reales)
    if method == "GET" and r == ["media"]:
        base = ROOT / "output"; files = []
        if base.exists():
            for f in sorted(base.rglob("*"), key=lambda p: -p.stat().st_mtime
                            if p.is_file() else 0)[:200]:
                if f.is_file() and f.suffix.lower() in (
                        ".mp4", ".jpg", ".jpeg", ".png", ".mp3", ".wav", ".srt", ".txt"):
                    rel = f.relative_to(base).as_posix()
                    files.append({"name": f.name, "path": rel,
                                  "url": "/api/assets/" + rel,
                                  "size_mb": round(f.stat().st_size / 1e6, 2),
                                  "modified": time.strftime(
                                      "%Y-%m-%d %H:%M",
                                      time.localtime(f.stat().st_mtime))})
        return _json(200, {"files": files})
    if method == "GET" and r == ["music"]:
        folder = ROOT / "music"; files = []
        if folder.exists():
            for f in sorted(folder.iterdir()):
                if f.is_file() and f.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"):
                    files.append({"name": f.name, "path": str(f)})
        return _json(200, {"files": files,
                           "note_es": "Solo musica local de tu carpeta music/. "
                           "Sin biblioteca en linea en Fase 1."})

    # ---- costos / ajustes / actualizaciones / log
    if method == "GET" and r == ["costs"]:
        return _json(200, _costs(cfg))
    if r == ["settings"]:
        if method == "GET":
            return _json(200, {"settings": _settings_out(cfg)})
        if method == "PUT":
            saved = _settings_save(cfg, data)
            _log("Ajustes guardados.")
            return _json(200, {"settings": saved})
    # ---- Centro de actualizaciones (sistema seguro, updater.py)
    if r[:1] == ["update"]:
        upd = _mod("updater")
        if upd is None:
            return _pendiente("Centro de actualizaciones (updater.py)")
        url = cfg.get("update_manifest_url", "")
        if method == "GET" and r == ["update", "status"]:
            st = upd.status(url) if hasattr(upd, "status") else {}
            return _json(200, {"installed": _version(), **st,
                               "progress": dict(_UPDATE_PROGRESS)})
        if method == "GET" and r == ["update", "check"]:
            info = upd.check(url)
            if info.get("update"):
                _log(f"Actualizacion disponible: {info.get('version')}")
            return _json(200, {"current": _version(), **(info or {})})
        if method == "PUT" and r == ["update", "settings"]:
            saved = upd.save_settings(data or {})
            return _json(200, {"settings": saved})
        if method == "GET" and r == ["update", "progress"]:
            return _json(200, dict(_UPDATE_PROGRESS))
        if method == "POST" and r in (["update", "install"],
                                      ["update", "apply"]):
            if _UPDATE_PROGRESS["running"]:
                return _err(409, "actualizando",
                            "Ya hay una actualizacion en curso.")
            def _run_update():
                _UPDATE_PROGRESS.update({"phase": "iniciando", "percent": 0,
                                         "message": "Preparando...",
                                         "running": True, "result": "",
                                         "needs_restart": False})
                def _progress(phase, percent, message):
                    _UPDATE_PROGRESS.update({"phase": phase,
                                             "percent": percent,
                                             "message": message})
                try:
                    msg = upd.apply(url, progress=_progress)
                    ok = str(msg).startswith("Actualizado")
                    _UPDATE_PROGRESS.update(
                        {"phase": "listo" if ok else "error",
                         "percent": 100 if ok else _UPDATE_PROGRESS["percent"],
                         "result": str(msg), "needs_restart": ok})
                    _log(str(msg))
                except Exception as e:
                    _UPDATE_PROGRESS.update(
                        {"phase": "error",
                         "result": f"No pude actualizar ({e}). Tu version "
                                   f"actual sigue intacta."})
                finally:
                    _UPDATE_PROGRESS["running"] = False
            threading.Thread(target=_run_update, daemon=True).start()
            return _json(202, {"ok": True,
                               "msg_es": "Actualizacion iniciada. Sigue el "
                                         "progreso en esta pantalla."})
        if method == "POST" and r == ["update", "restart"]:
            # Reinicio real del proceso servidor (mismo comando).
            def _restart():
                time.sleep(0.6)
                os.execv(sys.executable,
                         [sys.executable, str(ROOT / "app.py"), "serve"])
            threading.Thread(target=_restart, daemon=True).start()
            return _json(200, {"ok": True,
                               "msg_es": "Reiniciando CreatorTube..."})
    # ---- Notificaciones (centro interno, eventos reales)
    if r == ["notifications"]:
        if method == "GET":
            items = []
            store = _mod("store")
            if store is not None and hasattr(store, "list_events"):
                try:
                    for ev in store.list_events(limit=50):
                        items.append({
                            "id": f"ev-{ev.get('id')}",
                            "type": ev.get("event", "evento"),
                            "message": ev.get("message", ""),
                            "level": ev.get("level", "info"),
                            "at": ev.get("created_at", ""),
                            "read": f"ev-{ev.get('id')}" in _NOTIFICATIONS_READ})
                except Exception:
                    pass
            upd = _mod("updater")
            if upd is not None and hasattr(upd, "load_state"):
                available = (upd.load_state() or {}).get("available")
                if available:
                    items.insert(0, {
                        "id": "update-available", "type": "update",
                        "message": f"Actualizacion disponible: {available}. "
                                   f"Abre Sistema > Actualizaciones.",
                        "level": "info", "at": "",
                        "read": "update-available" in _NOTIFICATIONS_READ})
            return _json(200, {"notifications": items,
                               "unread": sum(1 for i in items if not i["read"])})
    if len(r) == 3 and r[0] == "notifications" and r[2] == "read" \
            and method == "POST":
        _NOTIFICATIONS_READ.add(r[1])
        return _json(200, {"ok": True})
    if method == "GET" and r == ["log"]:
        lines = list(_LOG_LINES)
        if LOG_PATH.exists():
            try:
                lines = LOG_PATH.read_text(encoding="utf-8",
                                           errors="replace").splitlines()[-120:]
            except Exception:
                pass
        return _json(200, {"lines": lines})

    return _err(404, "no_encontrado",
                f"Esta funcion todavia no existe en la API: {method} {path}")
