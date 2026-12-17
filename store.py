"""Almacen SQLite de CreatorTube (Fase 1): proyectos, escenas, assets,
cola de trabajos y eventos. Mismo archivo que channels.py
(creationtube.db, override con CREATIONTUBE_DB).

Seguro para ThreadingHTTPServer: conexion por llamada, WAL, busy_timeout
y un lock de escritura del proceso. La base nunca se toca en updates.
"""
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_WRITE_LOCK = threading.Lock()

JOB_STATES = ("queued", "running", "paused", "error", "done", "cancelled")
PROJECT_STATES = ("draft", "pending", "running", "paused", "error",
                  "done", "cancelled")
ASSET_KINDS = ("voice", "image", "scene_video", "final", "thumbnail",
               "subtitles")


def db_path(db_path=None):
    if db_path:
        return Path(db_path)
    return Path(os.environ.get("CREATIONTUBE_DB", ROOT / "creationtube.db"))


def _conn(path=None):
    p = db_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, channel_id TEXT DEFAULT '', title TEXT DEFAULT '',
    slug TEXT DEFAULT '', topic TEXT DEFAULT '', language TEXT DEFAULT 'en',
    format TEXT DEFAULT 'long', style TEXT DEFAULT 'stickman',
    quality TEXT DEFAULT 'gratis', mode TEXT DEFAULT 'production',
    status TEXT DEFAULT 'draft', output_dir TEXT DEFAULT '',
    meta_json TEXT DEFAULT '{}', created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS scenes (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id)
        ON DELETE CASCADE,
    idx INTEGER NOT NULL, chapter TEXT DEFAULT '',
    narration TEXT DEFAULT '', prompt TEXT DEFAULT '',
    duration_s REAL, transition TEXT DEFAULT '', music TEXT DEFAULT '',
    status TEXT DEFAULT 'pending', created_at TEXT, updated_at TEXT,
    UNIQUE(project_id, idx));
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
    scene_id TEXT DEFAULT '', kind TEXT NOT NULL, path TEXT DEFAULT '',
    source TEXT DEFAULT '', status TEXT DEFAULT 'ok',
    meta_json TEXT DEFAULT '{}', created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, project_id TEXT DEFAULT '', kind TEXT DEFAULT 'produce',
    status TEXT DEFAULT 'queued', priority INTEGER DEFAULT 0,
    progress REAL DEFAULT 0, error TEXT DEFAULT '',
    payload_json TEXT DEFAULT '{}', created_at TEXT, started_at TEXT,
    finished_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT DEFAULT '',
    job_id TEXT DEFAULT '', level TEXT DEFAULT 'info',
    event TEXT DEFAULT '', message TEXT DEFAULT '',
    data_json TEXT DEFAULT '{}', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_scenes_project ON scenes(project_id, idx);
CREATE INDEX IF NOT EXISTS idx_assets_project ON assets(project_id, kind);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, priority);
CREATE INDEX IF NOT EXISTS idx_events_project ON events(project_id, id);
"""


def init_db(path=None):
    with _WRITE_LOCK, _conn(path) as conn:
        conn.executescript(_SCHEMA)
    return str(db_path(path))


def _row(row):
    return dict(row) if row is not None else None


def _loads(text, default):
    try:
        return json.loads(text) if text else default
    except Exception:
        return default


# ---------- Proyectos ----------
_PROJECT_FIELDS = ("channel_id", "title", "slug", "topic", "language",
                   "format", "style", "quality", "mode", "status",
                   "output_dir")


def create_project(title="", channel_id="", slug="", topic="", language="en",
                   format="long", style="stickman", quality="gratis",
                   mode="production", status="draft", output_dir="",
                   meta=None, project_id=None, db_path=None):
    init_db(db_path)
    pid = project_id or _id("proj")
    now = _now()
    values = dict(channel_id=channel_id, title=title, slug=slug, topic=topic,
                  language=language, format=format, style=style,
                  quality=quality, mode=mode, status=status,
                  output_dir=str(output_dir))
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute(
            f"INSERT INTO projects (id,{','.join(_PROJECT_FIELDS)},meta_json,"
            "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [pid] + [values[f] for f in _PROJECT_FIELDS] +
            [json.dumps(meta or {}, ensure_ascii=False), now, now])
    log_event(pid, "project_created", f"Proyecto creado: {title}",
              db_path=db_path)
    return get_project(pid, db_path=db_path)


def get_project(project_id, db_path=None):
    init_db(db_path)
    with _conn(db_path) as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?",
                           (project_id,)).fetchone()
    proj = _row(row)
    if proj:
        proj["meta"] = _loads(proj.pop("meta_json", "{}"), {})
    return proj


def list_projects(status=None, channel_id=None, limit=100, db_path=None):
    init_db(db_path)
    sql, args = "SELECT * FROM projects WHERE 1=1", []
    if status:
        sql += " AND status=?"; args.append(status)
    if channel_id:
        sql += " AND channel_id=?"; args.append(channel_id)
    sql += " ORDER BY updated_at DESC LIMIT ?"; args.append(int(limit))
    with _conn(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        p = dict(r); p["meta"] = _loads(p.pop("meta_json", "{}"), {})
        out.append(p)
    return out


def update_project(project_id, db_path=None, **fields):
    init_db(db_path)
    meta = fields.pop("meta", None)
    sets, args = [], []
    for key in _PROJECT_FIELDS:
        if key in fields:
            sets.append(f"{key}=?"); args.append(fields[key])
    if meta is not None:
        current = get_project(project_id, db_path=db_path)
        if current is None:
            return None
        merged = dict(current.get("meta") or {}); merged.update(meta)
        sets.append("meta_json=?")
        args.append(json.dumps(merged, ensure_ascii=False))
    if not sets:
        return get_project(project_id, db_path=db_path)
    sets.append("updated_at=?"); args.append(_now()); args.append(project_id)
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute(f"UPDATE projects SET {','.join(sets)} WHERE id=?", args)
    return get_project(project_id, db_path=db_path)


def delete_project(project_id, db_path=None):
    init_db(db_path)
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute("DELETE FROM assets WHERE project_id=?", (project_id,))
        conn.execute("DELETE FROM scenes WHERE project_id=?", (project_id,))
        cur = conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
        return cur.rowcount > 0


def checkpoint(project_id, step, data=None, db_path=None):
    """Guarda un punto de control (paso terminado) en meta del proyecto."""
    proj = get_project(project_id, db_path=db_path)
    if proj is None:
        return None
    checks = dict((proj.get("meta") or {}).get("checkpoints") or {})
    checks[step] = {"at": _now(), "data": data or {}}
    update_project(project_id, db_path=db_path,
                   meta={"checkpoints": checks})
    log_event(project_id, "checkpoint", f"Punto de control: {step}",
              data=data or {}, db_path=db_path)
    return checks[step]


def get_checkpoint(project_id, step, db_path=None):
    proj = get_project(project_id, db_path=db_path)
    if not proj:
        return None
    return ((proj.get("meta") or {}).get("checkpoints") or {}).get(step)


# ---------- Escenas ----------
def replace_scenes(project_id, scenes, db_path=None):
    """Reemplaza las escenas del proyecto (ids estables por indice)."""
    init_db(db_path)
    now = _now()
    # Ids unicos garantizados: un id generado por indice puede chocar con
    # un id conservado de otra escena tras reordenar/duplicar.
    used = {sc["id"] for sc in scenes if sc.get("id")}
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute("DELETE FROM scenes WHERE project_id=?", (project_id,))
        for i, sc in enumerate(scenes):
            sid = sc.get("id")
            if not sid:
                sid = f"{project_id}-s{i:03d}"
                if sid in used:
                    import uuid as _uuid
                    sid = f"{sid}-{_uuid.uuid4().hex[:6]}"
                used.add(sid)
            conn.execute(
                "INSERT INTO scenes (id,project_id,idx,chapter,narration,"
                "prompt,duration_s,transition,music,status,created_at,"
                "updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, project_id, i,
                 sc.get("chapter", ""), sc.get("narration", ""),
                 sc.get("prompt") or sc.get("visual_prompt", ""),
                 sc.get("duration_s"), sc.get("transition", ""),
                 sc.get("music", ""), sc.get("status", "pending"), now, now))
    return list_scenes(project_id, db_path=db_path)


def add_scene(project_id, scene, idx=None, db_path=None):
    scenes = list_scenes(project_id, db_path=db_path)
    if idx is None:
        idx = len(scenes)
    scenes.insert(idx, dict(scene))
    return replace_scenes(project_id, scenes, db_path=db_path)[idx]


def list_scenes(project_id, db_path=None):
    init_db(db_path)
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM scenes WHERE project_id=? ORDER BY idx",
            (project_id,)).fetchall()
    return [dict(r) for r in rows]


def get_scene(scene_id, db_path=None):
    init_db(db_path)
    with _conn(db_path) as conn:
        row = conn.execute("SELECT * FROM scenes WHERE id=?",
                           (scene_id,)).fetchone()
    return _row(row)


_SCENE_FIELDS = ("chapter", "narration", "prompt", "duration_s",
                 "transition", "music", "status")


def update_scene(scene_id, db_path=None, **fields):
    init_db(db_path)
    sets, args = [], []
    for key in _SCENE_FIELDS:
        if key in fields:
            sets.append(f"{key}=?"); args.append(fields[key])
    if "visual_prompt" in fields:
        sets.append("prompt=?"); args.append(fields["visual_prompt"])
    if not sets:
        return get_scene(scene_id, db_path=db_path)
    sets.append("updated_at=?"); args.append(_now()); args.append(scene_id)
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute(f"UPDATE scenes SET {','.join(sets)} WHERE id=?", args)
    return get_scene(scene_id, db_path=db_path)


def delete_scene(scene_id, db_path=None):
    scene = get_scene(scene_id, db_path=db_path)
    if not scene:
        return False
    scenes = [s for s in list_scenes(scene["project_id"], db_path=db_path)
              if s["id"] != scene_id]
    replace_scenes(scene["project_id"], scenes, db_path=db_path)
    return True


def duplicate_scene(scene_id, db_path=None):
    scene = get_scene(scene_id, db_path=db_path)
    if not scene:
        return None
    copy = dict(scene); copy.pop("id", None)
    return add_scene(scene["project_id"], copy, idx=scene["idx"] + 1,
                     db_path=db_path)


def reorder_scenes(project_id, ordered_ids, db_path=None):
    scenes = {s["id"]: s for s in list_scenes(project_id, db_path=db_path)}
    if set(ordered_ids) != set(scenes):
        raise ValueError("El orden nuevo debe incluir todas las escenas "
                         "del proyecto, sin repetir.")
    return replace_scenes(project_id, [scenes[i] for i in ordered_ids],
                          db_path=db_path)


# ---------- Assets ----------
def upsert_asset(project_id, kind, path, source="", scene_id="",
                 status="ok", meta=None, db_path=None):
    """Registra (o actualiza) un asset con su procedencia (source).
    source es lo que QC/guards revisan: 'comfyui', 'edge', 'placeholder',
    'demo-tone', etc."""
    init_db(db_path)
    now = _now()
    with _WRITE_LOCK, _conn(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM assets WHERE project_id=? AND scene_id=? AND kind=?",
            (project_id, scene_id or "", kind)).fetchone()
        if row:
            conn.execute(
                "UPDATE assets SET path=?,source=?,status=?,meta_json=?,"
                "updated_at=? WHERE id=?",
                (str(path), source, status,
                 json.dumps(meta or {}, ensure_ascii=False), now, row["id"]))
            asset_id = row["id"]
        else:
            asset_id = _id("asset")
            conn.execute(
                "INSERT INTO assets (id,project_id,scene_id,kind,path,source,"
                "status,meta_json,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (asset_id, project_id, scene_id or "", kind, str(path),
                 source, status, json.dumps(meta or {}, ensure_ascii=False),
                 now, now))
    return get_asset(project_id, kind, scene_id=scene_id, db_path=db_path)


def get_asset(project_id, kind, scene_id="", db_path=None):
    init_db(db_path)
    with _conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM assets WHERE project_id=? AND scene_id=? AND kind=?",
            (project_id, scene_id or "", kind)).fetchone()
    asset = _row(row)
    if asset:
        asset["meta"] = _loads(asset.pop("meta_json", "{}"), {})
    return asset


def list_assets(project_id, kind=None, db_path=None):
    init_db(db_path)
    sql, args = "SELECT * FROM assets WHERE project_id=?", [project_id]
    if kind:
        sql += " AND kind=?"; args.append(kind)
    sql += " ORDER BY scene_id, kind"
    with _conn(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        a = dict(r); a["meta"] = _loads(a.pop("meta_json", "{}"), {})
        out.append(a)
    return out


def invalidate_asset(project_id, kind, scene_id="", db_path=None):
    """Marca un asset como invalido (se regenera al reanudar)."""
    init_db(db_path)
    with _WRITE_LOCK, _conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE assets SET status='invalid',updated_at=? WHERE "
            "project_id=? AND scene_id=? AND kind=?",
            (_now(), project_id, scene_id or "", kind))
        return cur.rowcount > 0


def resume_plan(project_id, validator=None, db_path=None):
    """Que falta regenerar: solo assets ausentes, invalidos, con archivo
    perdido o que el validador rechaza. validator(path, kind, asset)->bool.
    Devuelve {missing:[{scene_id,idx,kind,reason}], valid:[...]}."""
    scenes = list_scenes(project_id, db_path=db_path)
    missing, valid = [], []
    for scene in scenes:
        for kind in ("voice", "image"):
            asset = get_asset(project_id, kind, scene_id=scene["id"],
                              db_path=db_path)
            item = {"scene_id": scene["id"], "idx": scene["idx"],
                    "kind": kind}
            if not asset:
                missing.append({**item, "reason": "sin_registro"})
            elif asset["status"] != "ok":
                missing.append({**item, "reason": "invalido"})
            elif not asset["path"] or not Path(asset["path"]).exists():
                missing.append({**item, "reason": "archivo_perdido"})
            elif validator and not validator(asset["path"], kind, asset):
                missing.append({**item, "reason": "corrupto"})
            else:
                valid.append({**item, "path": asset["path"],
                              "source": asset["source"]})
    return {"missing": missing, "valid": valid}


# ---------- Cola de trabajos ----------
def enqueue_job(project_id="", kind="produce", priority=0, payload=None,
                db_path=None):
    init_db(db_path)
    job_id, now = _id("job"), _now()
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute(
            "INSERT INTO jobs (id,project_id,kind,status,priority,progress,"
            "error,payload_json,created_at,updated_at) "
            "VALUES (?,?,?,'queued',?,0,'',?,?,?)",
            (job_id, project_id, kind, int(priority),
             json.dumps(payload or {}, ensure_ascii=False), now, now))
    log_event(project_id, "job_queued", f"Trabajo en cola: {kind}",
              job_id=job_id, db_path=db_path)
    return get_job(job_id, db_path=db_path)


def get_job(job_id, db_path=None):
    init_db(db_path)
    with _conn(db_path) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?",
                           (job_id,)).fetchone()
    job = _row(row)
    if job:
        job["payload"] = _loads(job.pop("payload_json", "{}"), {})
    return job


def list_jobs(status=None, project_id=None, limit=100, db_path=None):
    init_db(db_path)
    sql, args = "SELECT * FROM jobs WHERE 1=1", []
    if status:
        sql += " AND status=?"; args.append(status)
    if project_id:
        sql += " AND project_id=?"; args.append(project_id)
    sql += " ORDER BY priority DESC, created_at ASC LIMIT ?"
    args.append(int(limit))
    with _conn(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        j = dict(r); j["payload"] = _loads(j.pop("payload_json", "{}"), {})
        out.append(j)
    return out


def update_job(job_id, status=None, progress=None, error=None, priority=None,
               db_path=None):
    if status is not None and status not in JOB_STATES:
        raise ValueError(f"Estado de trabajo no valido: {status}. "
                         f"Validos: {', '.join(JOB_STATES)}")
    init_db(db_path)
    sets, args = ["updated_at=?"], [_now()]
    if status is not None:
        sets.append("status=?"); args.append(status)
        if status == "running":
            sets.append("started_at=?"); args.append(_now())
        if status in ("done", "error", "cancelled"):
            sets.append("finished_at=?"); args.append(_now())
    if progress is not None:
        sets.append("progress=?")
        args.append(max(0.0, min(100.0, float(progress))))
    if error is not None:
        sets.append("error=?"); args.append(str(error))
    if priority is not None:
        sets.append("priority=?"); args.append(int(priority))
    args.append(job_id)
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute(f"UPDATE jobs SET {','.join(sets)} WHERE id=?", args)
    return get_job(job_id, db_path=db_path)


def claim_next_job(db_path=None):
    """Toma el siguiente trabajo en cola (prioridad, luego antiguedad) y
    lo marca running de forma atomica. None si la cola esta vacia."""
    init_db(db_path)
    with _WRITE_LOCK, _conn(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM jobs WHERE status='queued' "
            "ORDER BY priority DESC, created_at ASC LIMIT 1").fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE jobs SET status='running',started_at=?,updated_at=? "
            "WHERE id=? AND status='queued'", (_now(), _now(), row["id"]))
        job_id = row["id"]
    return get_job(job_id, db_path=db_path)


def cancel_job(job_id, db_path=None):
    job = get_job(job_id, db_path=db_path)
    if not job or job["status"] in ("done", "cancelled"):
        return job
    return update_job(job_id, status="cancelled", db_path=db_path)


def retry_job(job_id, db_path=None):
    return update_job(job_id, status="queued", progress=0, error="",
                      db_path=db_path)


# ---------- Eventos ----------
def log_event(project_id="", event="", message="", level="info", data=None,
              job_id="", db_path=None):
    init_db(db_path)
    with _WRITE_LOCK, _conn(db_path) as conn:
        conn.execute(
            "INSERT INTO events (project_id,job_id,level,event,message,"
            "data_json,created_at) VALUES (?,?,?,?,?,?,?)",
            (project_id or "", job_id or "", level, event, message,
             json.dumps(data or {}, ensure_ascii=False), _now()))


def list_events(project_id=None, limit=100, db_path=None):
    init_db(db_path)
    sql, args = "SELECT * FROM events WHERE 1=1", []
    if project_id:
        sql += " AND project_id=?"; args.append(project_id)
    sql += " ORDER BY id DESC LIMIT ?"; args.append(int(limit))
    with _conn(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        e = dict(r); e["data"] = _loads(e.pop("data_json", "{}"), {})
        out.append(e)
    return out
