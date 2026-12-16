"""Perfiles de canal de CreationTube (Fase 1 del master prompt).

SQLite local (creationtube.db, junto a la app). Cada canal guarda su
idioma, nicho, formato, estilo, calidad, voz, ritmo y reglas, para que
los proyectos de un canal nunca se mezclen con los de otro. La base de
datos NO se toca en las actualizaciones en un clic.
"""
import os, sqlite3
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
]

FIELDS = ["id", "name", "language", "niche", "fmt", "style", "quality",
          "voice", "cadence", "rules", "active"]


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Crea la tabla y siembra los 3 canales de Freddy si esta vacia."""
    with _conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS channels ("
            "id TEXT PRIMARY KEY, name TEXT, language TEXT, niche TEXT, "
            "fmt TEXT, style TEXT, quality TEXT, voice TEXT, cadence TEXT, "
            "rules TEXT, active INTEGER DEFAULT 0)")
        if conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0] == 0:
            conn.executemany(
                f"INSERT INTO channels ({','.join(FIELDS)}) "
                f"VALUES ({','.join('?' * len(FIELDS))})",
                [[s[f] for f in FIELDS] for s in SEEDS])
    return list_channels()


def list_channels():
    with _conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS channels ("
            "id TEXT PRIMARY KEY, name TEXT, language TEXT, niche TEXT, "
            "fmt TEXT, style TEXT, quality TEXT, voice TEXT, cadence TEXT, "
            "rules TEXT, active INTEGER DEFAULT 0)")
        rows = conn.execute(
            "SELECT * FROM channels ORDER BY active DESC, name").fetchall()
    if not rows:
        return init_db()
    return [dict(r) for r in rows]


def get_active():
    for ch in list_channels():
        if ch["active"]:
            return ch
    return list_channels()[0]


def set_active(channel_id):
    """Marca un canal como activo (solo uno). Devuelve el canal o None."""
    init_db()
    with _conn() as conn:
        if not conn.execute("SELECT 1 FROM channels WHERE id=?",
                            (channel_id,)).fetchone():
            return None
        conn.execute("UPDATE channels SET active=0")
        conn.execute("UPDATE channels SET active=1 WHERE id=?", (channel_id,))
    return get_active()


def apply_to_cfg(cfg, channel_id=None):
    """Aplica el perfil del canal a la config de creacion.
    Devuelve (cfg, canal). Los ajustes manuales de la pantalla pueden
    sobrescribir despues; el canal manda en nombre e idioma por defecto."""
    ch = None
    if channel_id:
        for c in list_channels():
            if c["id"] == channel_id:
                ch = c
                break
    if ch is None:
        ch = get_active()
    cfg = dict(cfg)
    cfg["channel"] = ch["name"]
    cfg["channel_id"] = ch["id"]
    cfg["language"] = ch["language"]
    cfg["quality"] = ch.get("quality") or cfg.get("quality", "gratis")
    return cfg, ch
