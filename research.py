#!/usr/bin/env python3
"""
Modulo de investigacion de CreationTube.
Busca videos reales en YouTube (yt-dlp, sin clave), detecta outliers
(vistas vs suscriptores del canal y vistas por dia) y propone como
modelar el titulo en otro idioma cambiando el angulo. Nunca copia literal:
copiar guion/miniatura ajenos arriesga rechazo por contenido reutilizado.

Uso:
  python research.py niches
  python research.py scan "prehistoric ocean" --lang es
  python research.py compare --lang es
"""
import argparse, json, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "research"

# Nichos faceless conocidos; rpm = nivel orientativo de pago por mil vistas
# (estimacion de mercado, NO garantia: varia por pais, temporada y canal)
NICHES = {
    "finanzas-personales": {"rpm": "alto", "en": "personal finance explained",
                            "es": "finanzas personales explicado", "pt": "financas pessoais explicado"},
    "historias-dinero": {"rpm": "alto", "en": "how he lost billions story",
                         "es": "como perdio miles de millones historia", "pt": "como perdeu bilhoes historia"},
    "oceano-prehistorico": {"rpm": "medio", "en": "prehistoric ocean documentary",
                            "es": "oceano prehistorico documental", "pt": "oceano pre-historico documentario"},
    "evolucion-humana": {"rpm": "medio", "en": "how ancient humans survived",
                         "es": "como sobrevivian los humanos antiguos", "pt": "como os humanos antigos sobreviviam"},
    "animales-extremos": {"rpm": "medio-bajo", "en": "most dangerous animal documentary",
                          "es": "animal mas peligroso documental", "pt": "animal mais perigoso documentario"},
    "que-pasaria-si": {"rpm": "medio", "en": "what if you were immortal",
                       "es": "que pasaria si fueras inmortal", "pt": "e se voce fosse imortal"},
    "historia-oscura": {"rpm": "medio", "en": "dark history documentary",
                        "es": "historia oscura documental", "pt": "historia sombria documentario"},
    "misterios": {"rpm": "medio", "en": "unsolved mystery documentary",
                  "es": "misterio sin resolver documental", "pt": "misterio nao resolvido documentario"},
    "tecnologia-ia": {"rpm": "alto", "en": "artificial intelligence explained",
                      "es": "inteligencia artificial explicado", "pt": "inteligencia artificial explicado"},
    "salud-longevidad": {"rpm": "alto", "en": "how to live longer science",
                         "es": "como vivir mas anos ciencia", "pt": "como viver mais ciencia"},
    "negocios-empires": {"rpm": "alto", "en": "how this company became a billion dollar empire",
                         "es": "como esta empresa se volvio millonaria", "pt": "como esta empresa virou bilionaria"},
    "espacio": {"rpm": "medio", "en": "space documentary universe",
                "es": "documental del universo espacio", "pt": "documentario do universo espaco"},
}

def ytdlp_json(args):
    exe = [sys.executable, "-m", "yt_dlp"] if _has_module() else ["yt-dlp"]
    import os
    if os.environ.get("CREATIONTUBE_NO_CERT") == "1":
        exe += ["--no-check-certificates"]
    r = subprocess.run(exe + args, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"yt-dlp fallo: {r.stderr[-600:]}")
    return json.loads(r.stdout)

_HAS = None
def _has_module():
    global _HAS
    if _HAS is None:
        try:
            import yt_dlp  # noqa
            _HAS = True
        except Exception:
            _HAS = False
    return _HAS

def search(query, n=15):
    data = ytdlp_json(["--flat-playlist", "-J", f"ytsearch{n}:{query}"])
    return [e for e in data.get("entries", []) if e.get("view_count")]

def enrich(video_id):
    """Fecha de subida y suscriptores del canal (la busqueda plana no los trae)."""
    try:
        d = ytdlp_json(["-J", "--skip-download", f"https://www.youtube.com/watch?v={video_id}"])
        return {"upload_date": d.get("upload_date"),
                "subs": d.get("channel_follower_count"),
                "likes": d.get("like_count")}
    except Exception:
        return {"upload_date": None, "subs": None, "likes": None}

def score(v):
    views = v.get("view_count") or 0
    subs = v.get("subs") or 0
    ratio = views / subs if subs else 0
    vpd = 0
    if v.get("upload_date"):
        try:
            up = datetime.strptime(v["upload_date"], "%Y%m%d").replace(tzinfo=timezone.utc)
            days = max(1, (datetime.now(timezone.utc) - up).days)
            vpd = views / days
        except Exception:
            pass
    v["outlier_ratio"] = round(ratio, 1)
    v["views_per_day"] = int(vpd)
    # Pierre: canal chico/nuevo + muchas vistas recientes = senal fuerte
    v["score"] = round(min(ratio, 200) + min(vpd / 1000, 200) + min(views / 100000, 100), 1)
    v["signal"] = ("OUTLIER FUERTE" if ratio >= 20 and views >= 100000 else
                   "buena senal" if ratio >= 5 or vpd >= 5000 else "normal")
    return v

TEMPLATES = {
    "es": ["¿Qué pasaría si {topic}?", "Cómo {topic} lo cambió todo",
           "La verdad oscura detrás de {topic}", "Por qué {topic} era una pesadilla",
           "{topic}: lo que nadie te contó"],
    "en": ["What If {topic}?", "How {topic} Changed Everything",
           "The Dark Truth Behind {topic}", "Why {topic} Was a Nightmare",
           "{topic}: What Nobody Told You"],
    "pt": ["E se {topic}?", "Como {topic} mudou tudo",
           "A verdade sombria por trás de {topic}", "Por que {topic} era um pesadelo",
           "{topic}: o que ninguém te contou"],
}

def model_titles(title, lang):
    """Conserva la estructura ganadora, cambia el angulo. El tema fino lo
    ajusta Milo al hacer el pack; aqui van las estructuras listas."""
    topic = re.sub(r"\|.*$", "", title).strip()
    topic = re.sub(r"^(how|why|what if|the|this)\s+", "", topic, flags=re.I)
    topic = topic[:70].rstrip(" .,:;")
    if lang != "en":  # traducir el tema si deep-translator esta instalado
        try:
            from deep_translator import GoogleTranslator
            topic = GoogleTranslator(source="auto", target=lang).translate(topic)
        except Exception:
            pass
    return [t.format(topic=topic) for t in TEMPLATES.get(lang, TEMPLATES["en"])]

def scan(query, lang="es", n=15, enrich_top=6, log=print):
    log(f"Buscando en YouTube: {query!r} ...")
    vids = search(query, n)
    vids.sort(key=lambda v: v.get("view_count") or 0, reverse=True)
    for v in vids[:enrich_top]:
        log(f"  Revisando canal y fecha: {v.get('title','')[:60]}")
        v.update(enrich(v["id"]))
    for v in vids:
        score(v)
    vids.sort(key=lambda v: v["score"], reverse=True)
    lines = [f"# Investigacion: {query}",
             f"Fecha: {datetime.now():%Y-%m-%d %H:%M}  |  Idioma destino: {lang}",
             "",
             "Regla: modelar estructura y cambiar angulo. Nunca copiar guion,",
             "miniatura ni titulo literal (riesgo de contenido reutilizado).",
             ""]
    for i, v in enumerate(vids, 1):
        lines += [f"## {i}. {v.get('title')}",
                  f"- Canal: {v.get('channel')} ({v.get('subs') or '?'} subs)",
                  f"- Vistas: {v.get('view_count'):,} | {v['views_per_day']:,}/dia | "
                  f"outlier x{v['outlier_ratio']} | {v['signal']} | score {v['score']}",
                  f"- Duracion: {int((v.get('duration') or 0)//60)} min | "
                  f"https://www.youtube.com/watch?v={v['id']}",
                  f"- Titulos modelados ({lang}), cambia el angulo fino con Milo:"]
        lines += [f"  - {t}" for t in model_titles(v.get("title", ""), lang)[:3]]
        lines.append("")
    report = "\n".join(lines)
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{datetime.now():%Y%m%d-%H%M}-{re.sub(r'[^a-z0-9]+','-',query.lower())[:40]}.md"
    path.write_text(report, encoding="utf-8")
    log(f"Reporte guardado: {path}")
    return report, vids

def compare(lang="es", log=print):
    rows = []
    for name, info in NICHES.items():
        q = info.get(lang, info["en"])
        try:
            _, vids = scan(q, lang=lang, n=10, enrich_top=3, log=log)
            top = vids[0] if vids else {}
            outliers = sum(1 for v in vids if v["signal"] == "OUTLIER FUERTE")
            rows.append((name, info["rpm"], top.get("score", 0), outliers,
                         top.get("title", "")))
        except Exception as e:
            log(f"[aviso] {name}: {e}")
    rows.sort(key=lambda r: (r[2], r[3]), reverse=True)
    lines = [f"# Comparacion de nichos ({lang}) — {datetime.now():%Y-%m-%d}",
             "RPM orientativo, no garantia. Score = outlier + velocidad + vistas.", ""]
    for name, rpm, sc, out, title in rows:
        lines.append(f"- **{name}** | RPM {rpm} | score top {sc} | outliers {out} | ej: {title}")
    report = "\n".join(lines)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{datetime.now():%Y%m%d-%H%M}-comparacion-nichos-{lang}.md").write_text(report, encoding="utf-8")
    return report

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["niches", "scan", "compare"])
    ap.add_argument("query", nargs="?", default="")
    ap.add_argument("--lang", default="es", choices=["es", "en", "pt"])
    a = ap.parse_args()
    if a.cmd == "niches":
        for name, info in NICHES.items():
            print(f"{name:22s} RPM {info['rpm']:11s} ES: {info['es']}")
    elif a.cmd == "scan":
        # Metodo Gabriel: el outlier se busca en otro idioma y se modela
        # hacia el idioma destino (ingles -> espanol/portugues).
        source = "en" if a.lang != "en" else "es"
        q = NICHES[a.query][source] if a.query in NICHES else a.query
        print(scan(q, lang=a.lang)[0])
    else:
        print(compare(lang=a.lang))
