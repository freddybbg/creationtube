"""Perfiles de canal de CreatorTube (Fase 1 del master prompt).

SQLite local (creationtube.db, junto a la app). Cada canal guarda su
idioma, nicho, formato, estilo, calidad, voz, ritmo y reglas, para que
los proyectos de un canal nunca se mezclen con los de otro. La base de
datos NO se toca en las actualizaciones en un clic.

Fase 1 agrega CRUD completo (crear/editar/duplicar/borrar) y campos
extendidos (logo, banner, audiencia, identidad visual, estilo de guion,
formato de subtitulos, miniatura, SEO, cadencia de publicacion) con
migracion segura: ALTER TABLE solo agrega columnas que falten, asi la
base que ya tiene Freddy en su PC sigue funcionando sin perder nada.
"""
import json
import os
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("CREATIONTUBE_DB", ROOT / "creationtube.db"))

SEEDS = [
    {
        "id": "the-paper-dollar", "name": "The Paper Dollar",
        "language": "en", "niche": "Historias de dinero y negocios (modelado)",
        "fmt": "long", "style": "stickman", "quality": "gratis",
        "voice": "Michael (ingles, masculino)", "cadence": "Prueba de 10 videos",
        "rules": "Video largo 16:9, Mr. Taro. Tema probado (outlier) + buen empaque. "
                 "Modelar cambiando el angulo, nunca copiar. Es el canal principal de la prueba.",
        "active": 1,
    },
    {
        "id": "finvora-money", "name": "Finvora Money",
        "language": "en", "niche": "Finanzas personales EE. UU. - Real Money. Real Numbers.",
        "fmt": "long", "style": "stickman", "quality": "gratis",
        "voice": "Michael (ingles, masculino)", "cadence": "1 video por semana",
        "rules": "Mr. Taro. SIN precios en la descripcion de YouTube (ni ebook ni afiliados); "
                 "los precios van solo en la pagina de venta. Sin promesas de puntaje de credito.",
        "active": 0,
    },
    {
        "id": "espanol-evolucion", "name": "Canal en espanol (evolucion humana)",
        "language": "es", "niche": "Evolucion humana / supervivencia antigua",
        "fmt": "long", "style": "documentary", "quality": "gratis",
        "voice": "Espanol masculino", "cadence": "Experimento en paralelo (en pausa)",
        "rules": "Modelar outliers en ingles al espanol cambiando el angulo. "
                 "En pausa hasta terminar la prueba de 10 videos de The Paper Dollar.",
        "active": 0,
    },
    {
        "id": "why-unfolded", "name": "Why Unfolded",
        "language": "en", "niche": "Education: Everyday Science, Hidden Engineering, How Things Work, Human Body, History of Inventions, What If?",
        "fmt": "long", "style": "hybrid-educational-documentary", "quality": "gratis",
        "voice": "Natural US English narration", "cadence": "Largos 6-10 min, Shorts 40-60 s",
        "rules": "Look closer. Learn why. Explainer Studio: precision primero, "
                 "fuentes verificadas en la descripcion, miniaturas honestas de "
                 "2-4 palabras, paleta Midnight Navy #101A31 / Turquoise #00DDE0 / "
                 "Amber #FFB000 / White #F7F8FA. Modelar, nunca copiar.",
        "active": 0,
    },
]

BASE_FIELDS = ["id", "name", "language", "niche", "fmt", "style", "quality",
               "voice", "cadence", "rules", "active"]
# Campos extendidos Fase 1 (texto; thumbnail_config/seo_config guardan
# JSON en texto y se devuelven como dict si el contenido es JSON).
EXTENDED_FIELDS = ["logo", "banner", "audience", "visual_identity",
                   "script_style", "subtitle_format", "thumbnail_config",
                   "seo_config", "publish_cadence"]
FIELDS = BASE_FIELDS + EXTENDED_FIELDS
_JSON_FIELDS = ("thumbnail_config", "seo_config")


def _db_path(db_path=None):
    return Path(db_path) if db_path else \
        Path(os.environ.get("CREATIONTUBE_DB", DB_PATH))


def _conn(db_path=None):
    path = _db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _ensure_schema(conn):
    """Crea la tabla si falta y agrega columnas extendidas que falten
    (migracion segura para bases existentes). Siembra si esta vacia."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS channels ("
        "id TEXT PRIMARY KEY, name TEXT, language TEXT, niche TEXT, "
        "fmt TEXT, style TEXT, quality TEXT, voice TEXT, cadence TEXT, "
        "rules TEXT, active INTEGER DEFAULT 0)")
    existing = {row[1] for row in conn.execute("PRAGMA table_info(channels)")}
    for field in EXTENDED_FIELDS:
        if field not in existing:
            conn.execute(
                f"ALTER TABLE channels ADD COLUMN {field} TEXT DEFAULT ''")
    have = {r[0] for r in conn.execute("SELECT id FROM channels")}
    missing = [s for s in SEEDS if s["id"] not in have]
    if missing:
        conn.executemany(
            f"INSERT INTO channels ({','.join(FIELDS)}) "
            f"VALUES ({','.join('?' * len(FIELDS))})",
            [[s.get(f, "" if f != "active" else 0) for f in FIELDS]
             for s in missing])


def _to_dict(row):
    ch = dict(row)
    for field in EXTENDED_FIELDS:
        ch.setdefault(field, "")
        if ch[field] is None:
            ch[field] = ""
    for field in _JSON_FIELDS:
        value = ch.get(field)
        if isinstance(value, str) and value.strip().startswith("{"):
            try:
                ch[field] = json.loads(value)
            except Exception:
                pass
    return ch


def _store_value(field, value):
    if field in _JSON_FIELDS and isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if field == "active":
        return 1 if value else 0
    return "" if value is None else str(value)


def init_db(db_path=None):
    """Crea/migra la tabla y siembra los 3 canales de Freddy si esta vacia."""
    with _conn(db_path) as conn:
        _ensure_schema(conn)
    return list_channels(db_path=db_path)


def list_channels(db_path=None):
    with _conn(db_path) as conn:
        _ensure_schema(conn)
        rows = conn.execute(
            "SELECT * FROM channels ORDER BY active DESC, name").fetchall()
    return [_to_dict(r) for r in rows]


def get_channel(channel_id, db_path=None):
    for ch in list_channels(db_path=db_path):
        if ch["id"] == channel_id:
            return ch
    return None


def get_active(db_path=None):
    channels = list_channels(db_path=db_path)
    for ch in channels:
        if ch["active"]:
            return ch
    return channels[0]


def set_active(channel_id, db_path=None):
    """Marca un canal como activo (solo uno). Devuelve el canal o None."""
    init_db(db_path=db_path)
    with _conn(db_path) as conn:
        if not conn.execute("SELECT 1 FROM channels WHERE id=?",
                            (channel_id,)).fetchone():
            return None
        conn.execute("UPDATE channels SET active=0")
        conn.execute("UPDATE channels SET active=1 WHERE id=?", (channel_id,))
    return get_active(db_path=db_path)


def _slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:60] or "canal"


def _unique_id(base, db_path=None):
    existing = {c["id"] for c in list_channels(db_path=db_path)}
    candidate, n = base, 2
    while candidate in existing:
        candidate = f"{base}-{n}"; n += 1
    return candidate


def create_channel(data, db_path=None):
    """Crea un canal. data: name (obligatorio) + cualquier campo de
    FIELDS. El id se genera del nombre si no viene. No roba el activo
    salvo que data['active'] sea verdadero."""
    data = dict(data or {})
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("El canal necesita un nombre.")
    init_db(db_path=db_path)
    channel_id = _unique_id(_slugify(data.get("id") or name), db_path=db_path)
    row = {f: data.get(f, "") for f in FIELDS}
    row.update({"id": channel_id, "name": name,
                "language": data.get("language") or "es",
                "fmt": data.get("fmt") or "long",
                "style": data.get("style") or "stickman",
                "quality": data.get("quality") or "gratis",
                "active": 1 if data.get("active") else 0})
    with _conn(db_path) as conn:
        if row["active"]:
            conn.execute("UPDATE channels SET active=0")
        conn.execute(
            f"INSERT INTO channels ({','.join(FIELDS)}) "
            f"VALUES ({','.join('?' * len(FIELDS))})",
            [_store_value(f, row[f]) for f in FIELDS])
    return get_channel(channel_id, db_path=db_path)


def update_channel(channel_id, data, db_path=None):
    """Actualiza campos de un canal (id no se cambia). Devuelve el canal
    o None si no existe."""
    if get_channel(channel_id, db_path=db_path) is None:
        return None
    data = dict(data or {})
    sets, args = [], []
    for field in FIELDS:
        if field in ("id", "active") or field not in data:
            continue
        sets.append(f"{field}=?")
        args.append(_store_value(field, data[field]))
    if sets:
        args.append(channel_id)
        with _conn(db_path) as conn:
            _ensure_schema(conn)
            conn.execute(
                f"UPDATE channels SET {','.join(sets)} WHERE id=?", args)
    if data.get("active"):
        set_active(channel_id, db_path=db_path)
    return get_channel(channel_id, db_path=db_path)


def duplicate_channel(channel_id, new_id=None, new_name=None, db_path=None):
    """Duplica un canal con id/nombre nuevos. La copia nace inactiva."""
    original = get_channel(channel_id, db_path=db_path)
    if original is None:
        return None
    data = dict(original)
    data["name"] = new_name or f"{original['name']} (copia)"
    data["id"] = new_id or _slugify(data["name"])
    data["active"] = 0
    return create_channel(data, db_path=db_path)


def delete_channel(channel_id, db_path=None):
    """Borra un canal. Si era el activo, activa el primero que quede.
    No borra el ultimo canal (siempre debe quedar uno)."""
    channels = list_channels(db_path=db_path)
    target = next((c for c in channels if c["id"] == channel_id), None)
    if target is None:
        return False
    if len(channels) <= 1:
        raise ValueError("No puedes borrar el unico canal; crea otro primero.")
    with _conn(db_path) as conn:
        conn.execute("DELETE FROM channels WHERE id=?", (channel_id,))
    if target["active"]:
        remaining = list_channels(db_path=db_path)
        if remaining:
            set_active(remaining[0]["id"], db_path=db_path)
    return True


def apply_to_cfg(cfg, channel_id=None, db_path=None):
    """Aplica el perfil del canal a la config de creacion.
    Devuelve (cfg, canal). Los ajustes manuales de la pantalla pueden
    sobrescribir despues; el canal manda en nombre e idioma por defecto."""
    ch = get_channel(channel_id, db_path=db_path) if channel_id else None
    if ch is None:
        ch = get_active(db_path=db_path)
    cfg = dict(cfg)
    cfg["channel"] = ch["name"]
    cfg["channel_id"] = ch["id"]
    cfg["language"] = ch["language"]
    cfg["quality"] = ch.get("quality") or cfg.get("quality", "gratis")
    # Campos extendidos: solo pisan la config si el canal los define.
    for field in ("visual_identity", "script_style", "subtitle_format",
                  "audience", "publish_cadence"):
        if ch.get(field):
            cfg[field] = ch[field]
    for field in _JSON_FIELDS:
        if ch.get(field):
            cfg[field] = ch[field]
    return cfg, ch
