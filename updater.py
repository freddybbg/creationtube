"""Actualizaciones en un clic para CreationTube.
Lee un manifiesto JSON (version, url del zip, notas) desde la URL de
config.json -> update_manifest_url. Si hay version nueva, descarga el
zip, respalda los archivos actuales en backup-<version>/ y reemplaza
solo el codigo. Nunca toca config.json, output/, queue/ ni music/."""
import hashlib, io, json, shutil, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "version.json"
CODE_FILES = ["app.py", "channels.py", "research.py", "autopilot.py",
              "providers.py", "styles.py", "updater.py", "ROADMAP.md",
              "requirements.txt",
              "1-INSTALAR.bat", "2-ABRIR.bat", "LEEME-PRIMERO.md",
              "ejemplo-pack.md", "version.json"]

def current_version():
    try:
        return json.loads(VERSION_FILE.read_text(encoding="utf-8"))["version"]
    except Exception:
        return "0.0.0"

def _tuple(v):
    return tuple(int(x) for x in str(v).split(".") if x.isdigit())

def check(manifest_url):
    if not manifest_url:
        return {"ok": False, "msg": "Actualizaciones aun no configuradas: falta la URL del manifiesto en config.json."}
    try:
        m = json.loads(urllib.request.urlopen(manifest_url, timeout=15).read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "msg": f"No pude revisar actualizaciones ({e}). Revisa tu internet."}
    cur, new = current_version(), str(m.get("version", "0.0.0"))
    if _tuple(new) > _tuple(cur):
        return {"ok": True, "update": True, "current": cur, "version": new,
                "base_url": m.get("base_url", ""), "files": m.get("files", []),
                "notes": m.get("notes", "")}
    return {"ok": True, "update": False, "current": cur,
            "msg": f"Ya tienes la ultima version ({cur})."}

def apply(manifest_url):
    info = check(manifest_url)
    if not info.get("update"):
        return info.get("msg", "Sin actualizacion disponible.")
    # Descarga archivo por archivo desde el repo (GitHub raw)
    base = info.get("base_url", "").rstrip("/")
    files = [f for f in info.get("files", CODE_FILES) if f in CODE_FILES]
    if not base or "app.py" not in files:
        return "El manifiesto de actualizacion esta incompleto. No actualice nada."
    downloaded = {}
    for f in files:
        downloaded[f] = urllib.request.urlopen(f"{base}/{f}", timeout=60).read()
    if b"CreationTube" not in downloaded["app.py"][:2000]:
        return "Lo descargado no es CreationTube. No actualice nada."
    backup = ROOT / f"backup-{info['current']}"
    backup.mkdir(exist_ok=True)
    for f, data in downloaded.items():
        src = ROOT / f
        if src.exists():
            shutil.copy2(src, backup / f)
        src.write_bytes(data)
    return (f"Actualizado a la version {info['version']}. "
            f"Tu version anterior quedo en {backup.name}/. "
            "Cierra esta ventana y abre CreationTube de nuevo con 2-ABRIR.bat.")
