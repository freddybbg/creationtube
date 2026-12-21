"""Fase B: cola de trabajos. Un trabajo GPU a la vez, cancelable,
con log propio por trabajo y liberacion de VRAM entre motores."""
import json, threading, time
from pathlib import Path
import store

ROOT = Path(__file__).resolve().parent
_LOCK = threading.Lock()
_RUNNING = {}

def enqueue(project_id, kind="produce", payload=None):
    store.init_db()
    with store._conn() as c:
        jid = store._id("job")
        c.execute("INSERT INTO jobs(id,project_id,kind,status,payload_json,created_at,updated_at)"
                  " VALUES(?,?,?,'queued',?,?,?)",
                  (jid, project_id, kind, json.dumps(payload or {}),
                   store._now(), store._now()))
    return jid

def list_jobs(limit=30):
    store.init_db()
    with store._conn() as c:
        rows = c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                         (limit,)).fetchall()
    return [dict(r) for r in rows]

def cancel(job_id):
    store.init_db()
    with store._conn() as c:
        c.execute("UPDATE jobs SET status='cancelled',updated_at=? WHERE id=? AND status IN ('queued','running')",
                  (store._now(), job_id))
    ev = _RUNNING.get(job_id)
    if ev: ev.set()
    return True

def _set(job_id, status, progress=None, error=""):
    with store._conn() as c:
        c.execute("UPDATE jobs SET status=?,progress=COALESCE(?,progress),error=?,updated_at=? WHERE id=?",
                  (status, progress, error, store._now(), job_id))

def free_vram(cfg, next_engine="comfyui"):
    """Descarga Ollama y, si el siguiente motor no es ComfyUI, libera ComfyUI."""
    import urllib.request
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate",
            data=json.dumps({"model": (cfg or {}).get("ollama_model","qwen3:14b"),
                             "keep_alive": 0}).encode(),
            headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass
    if next_engine != "comfyui":
        try:
            import comfyui
            req = urllib.request.Request(comfyui._base(cfg) + "/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10).read()
        except Exception:
            pass

def run_next(cfg, runner):
    """Ejecuta el siguiente trabajo en cola (uno GPU a la vez)."""
    with _LOCK:
        store.init_db()
        with store._conn() as c:
            row = c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
            if not row: return None
            job = dict(row)
            c.execute("UPDATE jobs SET status='running',started_at=?,updated_at=? WHERE id=?",
                      (store._now(), store._now(), job["id"]))
    cancel_ev = threading.Event(); _RUNNING[job["id"]] = cancel_ev
    log_path = ROOT / "output" / f"job-{job['id']}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    def log(msg):
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    try:
        free_vram(cfg)
        runner(job, log, cancel_ev)
        _set(job["id"], "cancelled" if cancel_ev.is_set() else "done", 100)
    except Exception as e:
        log(f"ERROR: {e}"); _set(job["id"], "error", error=str(e))
    finally:
        _RUNNING.pop(job["id"], None)
    return job["id"]
