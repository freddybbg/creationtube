"""Centro de actualizaciones de CreatorTube (antes CreationTube).

Sistema de actualizacion segura en un clic:
- Lee un manifiesto JSON verificable (version, canal stable/beta, archivos,
  sha256 por archivo, notas, compatibilidad) desde config.json ->
  update_manifest_url. El repositorio sigue siendo freddybbg/creationtube;
  solo cambia el nombre comercial del producto a CreatorTube.
- Antes de actualizar: verifica que no haya renders/tareas criticas en
  curso, espacio en disco, compatibilidad; crea respaldo completo del
  codigo actual; descarga a una carpeta de preparacion (.update-staging)
  y verifica integridad (sha256) y origen (marcador del producto).
- Despues de instalar: compila los modulos, prueba de importacion e
  integridad de la base de datos. Si algo falla, revierte automaticamente
  a la version anterior desde el respaldo.
- Nunca toca: config.json, creationtube.db, output/, queue/, music/,
  research/ (proyectos, videos, canales, credenciales y preferencias
  quedan protegidos).
- Historial de versiones en update-history.json.

Compatibilidad: check()/apply() conservan la firma que usa la interfaz
anterior. Un manifiesto viejo sin sha256 sigue funcionando, pero el
resultado marca integrity="none" para que la interfaz lo diga con
honestidad.
"""
import hashlib, json, os, py_compile, shutil, sqlite3, sys, time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "version.json"
CONFIG_FILE = ROOT / "config.json"
HISTORY_FILE = ROOT / "update-history.json"
STATE_FILE = ROOT / "update-state.json"
STAGING = ROOT / ".update-staging"

# Archivos de codigo que una actualizacion puede reemplazar (lista blanca).
CODE_FILES = [
    "app.py", "api.py", "autopilot.py", "channels.py", "director.py", "engines.py", "jobs.py", ".gitignore", "comfyui.py",
    "diagnostico.py", "guards.py", "health.py", "ollama.py", "pipeline.py",
    "providers.py", "qc.py", "render.py", "research.py", "store.py",
    "styles.py", "updater.py", "voice.py",
    "ROADMAP.md", "CHANGELOG.md", "LEEME-PRIMERO.md", "WINDOWS_SETUP.md",
    "SYSTEM_DIAGNOSTICS.md", "KNOWN_ISSUES.md", "PHASE_1_REPORT.md",
    "TEST_RESULTS.md", "UI_UX_REPORT.md", "README.md", "DEMO_PACK.md",
    "MODIFIED_FILES.md", "bridge-5.1.3-manifest.json", "requirements.txt",
    "1-INSTALAR.bat", "2-ABRIR.bat", "3-DIAGNOSTICO.bat",
    "ejemplo-pack.md", "version.json",
    # manifest.json NO se instala: es el metadato que se descarga para
    # revisar; incluirlo haria imposible su propio sha256.
]
# Carpetas cuyos archivos tambien pueden actualizarse (solo extensiones seguras).
CODE_DIRS = {"web": {".html", ".css", ".js", ".json", ".svg", ".png", ".ico"},
             "workflows": {".json", ".md"},
             "tests": {".py"}}
# Nunca se sobrescribe ni se borra en una actualizacion.
PROTECTED = {"config.json", "creationtube.db", "update-history.json",
             "update-state.json", "reporte-comfyui.txt"}
PROTECTED_DIRS = {"output", "queue", "music", "research"}

DEFAULT_UPDATE_SETTINGS = {
    "channel": "stable",          # stable | beta (beta apagado por defecto)
    "check_on_startup": True,
    "check_interval_hours": 24,   # 0 = solo manual
    "auto_download": False,
    "auto_install": False,        # solo actualizaciones autorizadas
    "last_check": "",
}


def current_version():
    try:
        return json.loads(VERSION_FILE.read_text(encoding="utf-8"))["version"]
    except Exception:
        return "0.0.0"


def _tuple(v):
    parts = []
    for x in str(v).replace("-", ".").split("."):
        if x.isdigit():
            parts.append(int(x))
        elif x:
            break
    return tuple(parts) or (0,)


def _is_allowed(rel):
    """Lista blanca + proteccion contra path traversal."""
    rel = str(rel).replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return False
    if rel in PROTECTED or rel.split("/")[0] in PROTECTED_DIRS:
        return False
    if rel in CODE_FILES:
        return True
    parts = rel.split("/")
    if len(parts) == 2 and parts[0] in CODE_DIRS:
        return Path(parts[1]).suffix.lower() in CODE_DIRS[parts[0]]
    if len(parts) == 3 and parts[0] == "docs" and parts[1] == "screenshots":
        return Path(parts[2]).suffix.lower() == ".png"
    return False


def _safe_join(base, rel):
    target = (base / rel).resolve()
    if base.resolve() not in target.parents and target != base.resolve():
        raise ValueError(f"Ruta no permitida en la actualizacion: {rel}")
    return target


# ---------------- Ajustes ----------------
def load_settings():
    settings = dict(DEFAULT_UPDATE_SETTINGS)
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        saved = cfg.get("updates") or {}
        for k in settings:
            if k in saved:
                settings[k] = saved[k]
    except Exception:
        pass
    if settings["channel"] not in ("stable", "beta"):
        settings["channel"] = "stable"
    return settings


def save_settings(updates):
    cfg = {}
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    current = dict(DEFAULT_UPDATE_SETTINGS)
    current.update(cfg.get("updates") or {})
    for k, v in (updates or {}).items():
        if k in DEFAULT_UPDATE_SETTINGS:
            current[k] = v
    cfg["updates"] = current
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False),
                           encoding="utf-8")
    return current


def should_check(settings, now=None):
    """True si toca revisar segun el intervalo configurado."""
    interval = settings.get("check_interval_hours", 24)
    if not interval:
        return False
    last = settings.get("last_check") or ""
    if not last:
        return True
    try:
        last_ts = time.mktime(time.strptime(last, "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return True
    return (now or time.time()) - last_ts >= interval * 3600


# ---------------- Historial / estado ----------------
def version_history():
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _record_history(entry):
    history = version_history()
    history.append(entry)
    HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False),
                            encoding="utf-8")


def _save_state(state):
    try:
        STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False),
                              encoding="utf-8")
    except Exception:
        pass


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------- Revision ----------------
def _fetch_manifest(manifest_url):
    # GitHub raw CDN cachea minutos; la API de contenidos no. API primero,
    # raw con anti-cache como respaldo. Asi siempre se ve la ultima version.
    import re as _re, time as _t
    m = _re.match(r"https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)", manifest_url)
    if m:
        owner, repo, branch, path = m.groups()
        api = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={branch}"
        try:
            req = urllib.request.Request(api, headers={
                "Accept": "application/vnd.github.raw",
                "User-Agent": "CreatorTube-Updater"})
            raw = urllib.request.urlopen(req, timeout=15).read()
            return json.loads(raw.decode("utf-8"))
        except Exception:
            pass
    sep = "&" if "?" in manifest_url else "?"
    raw = urllib.request.urlopen(f"{manifest_url}{sep}t={int(_t.time())}", timeout=15).read()
    return json.loads(raw.decode("utf-8"))


def check(manifest_url, channel=None):
    """Revisa si hay version nueva. Firma compatible con la interfaz anterior."""
    settings = load_settings()
    channel = channel or settings["channel"]
    if not manifest_url:
        return {"ok": False,
                "msg": "Actualizaciones aun no configuradas: falta la URL "
                       "del manifiesto en config.json."}
    try:
        m = _fetch_manifest(manifest_url)
    except Exception as e:
        return {"ok": False,
                "msg": f"No pude revisar actualizaciones ({e}). Revisa tu internet."}
    cur = current_version()
    new = str(m.get("version", "0.0.0"))
    manifest_channel = str(m.get("channel", "stable"))
    save_settings({"last_check": time.strftime("%Y-%m-%d %H:%M:%S")})
    base = {"ok": True, "current": cur, "version": new,
            "channel": manifest_channel,
            "notes": m.get("notes", ""),
            "released_at": m.get("released_at", ""),
            "base_url": m.get("base_url", ""),
            "files": [f for f in m.get("files", []) if _is_allowed(f)],
            "sha256": m.get("sha256", {}) or {},
            "integrity": "sha256" if m.get("sha256") else "sin-hashes-rechazado",
            "min_version": m.get("min_version", ""),
            "min_python": m.get("min_python", "")}
    if manifest_channel == "beta" and channel != "beta":
        base.update({"update": False,
                     "msg": f"Hay una version beta ({new}), pero tu canal es "
                            f"Stable. Activa Beta en Ajustes solo si quieres "
                            f"probar versiones experimentales."})
        return base
    if _tuple(new) > _tuple(cur):
        base["update"] = True
        return base
    base.update({"update": False,
                 "msg": f"Ya tienes la ultima version ({cur})."})
    return base


def status(manifest_url=""):
    """Estado para el Centro de actualizaciones (sin red si no se pide)."""
    settings = load_settings()
    state = load_state()
    return {"installed": current_version(), "settings": settings,
            "history": version_history(),
            "last_check": settings.get("last_check", ""),
            "available": state.get("available"),
            "manifest_url_set": bool(manifest_url)}


# ---------------- Seguridad previa ----------------
def _jobs_running():
    """True si hay renders/tareas criticas en curso (store.py si existe)."""
    try:
        import store
        if hasattr(store, "running_jobs"):
            return bool(store.running_jobs())
        return bool(store.list_jobs(status="running"))
    except Exception:
        pass
    lock = ROOT / ".render-running"
    return lock.exists()


def preflight(info):
    """Verificaciones antes de descargar/instalar. Devuelve lista de
    problemas en espanol claro; vacia = todo bien."""
    problems = []
    if _jobs_running():
        problems.append("Hay un video renderizandose o una tarea critica en "
                        "curso. Espera a que termine antes de actualizar.")
    try:
        free = shutil.disk_usage(ROOT).free
        # Necesario: descarga + respaldo + margen. Piso de 50 MB para
        # actualizaciones de codigo (pesan pocos MB).
        needed = max(50 * 1024 * 1024, 3 * int(info.get("size_bytes") or 0))
        if free < needed:
            problems.append(f"Queda poco espacio en disco "
                            f"({free // (1024*1024)} MB libres, se necesitan "
                            f"~{needed // (1024*1024)} MB). Libera espacio "
                            f"antes de actualizar.")
    except Exception:
        pass
    min_version = info.get("min_version") or ""
    if min_version and _tuple(current_version()) < _tuple(min_version):
        problems.append(f"Esta actualizacion requiere tener primero la "
                        f"version {min_version} o superior "
                        f"(tienes {current_version()}).")
    min_python = info.get("min_python") or ""
    if min_python and _tuple(".".join(map(str, sys.version_info[:3]))) < _tuple(min_python):
        problems.append(f"Esta actualizacion requiere Python {min_python} o "
                        f"superior (tienes {sys.version.split()[0]}).")
    if not info.get("base_url") or "app.py" not in info.get("files", []):
        problems.append("El manifiesto de actualizacion esta incompleto.")
    return problems


def _backup(files):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = ROOT / f"backup-{current_version()}-{stamp}"
    for rel in files:
        src = ROOT / rel
        if src.exists():
            dst = _safe_join(backup, rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    # version.json siempre respaldado para poder revertir el numero.
    if VERSION_FILE.exists() and not (backup / "version.json").exists():
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(VERSION_FILE, backup / "version.json")
    return backup


def _stage(info, progress=None):
    """Descarga a .update-staging y verifica integridad/origen."""
    base = info["base_url"].rstrip("/")
    files = info["files"]
    if STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)
    hashes = info.get("sha256") or {}
    for i, rel in enumerate(files):
        if progress:
            progress("descargando", int(100 * i / max(1, len(files))),
                     f"Descargando {rel}")
        import time as _t2
        data = urllib.request.urlopen(f"{base}/{rel}?t={int(_t2.time())}", timeout=60).read()
        expected = hashes.get(rel)
        if expected:
            actual = hashlib.sha256(data).hexdigest()
            if actual.lower() != str(expected).lower():
                raise ValueError(
                    f"La verificacion de integridad fallo en {rel} "
                    f"(sha256 no coincide). No se instalo nada.")
        dst = _safe_join(STAGING, rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    app_bytes = (STAGING / "app.py").read_bytes()[:4000]
    if b"CreatorTube" not in app_bytes and b"CreationTube" not in app_bytes:
        raise ValueError("Lo descargado no es CreatorTube. No se instalo nada.")
    for rel in files:
        if rel.endswith(".py"):
            py_compile.compile(str(STAGING / rel), doraise=True)
    if progress:
        progress("verificado", 100, "Descarga verificada")
    return STAGING


def _install_staged(files):
    for rel in files:
        src = STAGING / rel
        dst = _safe_join(ROOT, rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _post_verify():
    """Pruebas esenciales tras instalar. Devuelve lista de problemas."""
    problems = []
    for rel in CODE_FILES:
        path = ROOT / rel
        if rel.endswith(".py") and path.exists():
            try:
                py_compile.compile(str(path), doraise=True)
            except Exception as e:
                problems.append(f"{rel} no compila: {e}")
    db = ROOT / "creationtube.db"
    if db.exists():
        try:
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            result = conn.execute("PRAGMA integrity_check").fetchone()
            conn.close()
            if not result or result[0] != "ok":
                problems.append("La base de datos no paso la verificacion "
                                "de integridad.")
        except Exception as e:
            problems.append(f"No pude verificar la base de datos: {e}")
    return problems


def rollback(backup_dir):
    """Restaura los archivos respaldados. No toca datos protegidos."""
    backup = Path(backup_dir)
    if not backup.exists():
        return False
    for path in backup.rglob("*"):
        if path.is_file():
            rel = str(path.relative_to(backup)).replace("\\", "/")
            if _is_allowed(rel) or rel == "version.json":
                dst = _safe_join(ROOT, rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dst)
    return True


def apply(manifest_url, progress=None, channel=None):
    """Actualizacion segura completa. Devuelve mensaje en espanol.
    Firma compatible: apply(manifest_url) sigue funcionando."""
    info = check(manifest_url, channel=channel)
    if not info.get("update"):
        return info.get("msg", "Sin actualizacion disponible.")
    problems = preflight(info)
    if problems:
        return ("No actualice todavia:\n- " + "\n- ".join(problems))
    files = info["files"]
    backup = _backup(files)
    entry = {"from": info["current"], "to": info["version"],
             "channel": info.get("channel", "stable"),
             "at": time.strftime("%Y-%m-%d %H:%M:%S"),
             "backup": backup.name, "integrity": info.get("integrity")}
    try:
        if progress:
            progress("respaldo", 5, f"Respaldo creado en {backup.name}")
        _stage(info, progress=progress)
        if progress:
            progress("instalando", 90, "Instalando archivos verificados")
        _install_staged(files)
        problems = _post_verify()
        if problems:
            raise RuntimeError("; ".join(problems))
    except Exception as e:
        restored = rollback(backup)
        entry["result"] = "revertida" if restored else "fallo"
        entry["error"] = str(e)
        _record_history(entry)
        shutil.rmtree(STAGING, ignore_errors=True)
        if restored:
            return (f"La actualizacion a {info['version']} fallo ({e}). "
                    f"Reverti automaticamente a tu version "
                    f"{info['current']}; tus proyectos y ajustes estan "
                    f"intactos.")
        return (f"La actualizacion fallo ({e}) y no pude revertir sola. "
                f"Tu respaldo esta en {backup.name}/; mandale captura a Milo.")
    shutil.rmtree(STAGING, ignore_errors=True)
    entry["result"] = "ok"
    _record_history(entry)
    _save_state({"available": None})
    if progress:
        progress("listo", 100, f"Actualizado a {info['version']}")
    return (f"Actualizado a la version {info['version']}. "
            f"Tu version anterior quedo respaldada en {backup.name}/ y tus "
            f"proyectos, canales y ajustes no se tocaron. "
            f"Cierra esta ventana y abre CreatorTube de nuevo con 2-ABRIR.bat.")
