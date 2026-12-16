#!/usr/bin/env python3
"""
Piloto automatico de CreationTube.
Cadena completa: investiga nicho -> detecta outlier -> modela titulo en
otro idioma -> guion original -> video -> (opcional) borrador privado en
YouTube para que Freddy apruebe. Nunca publica en publico solo.

Guion: si Ollama corre en la PC (gratis, local) lo escribe el modelo local.
Si no, deja el pedido listo en queue/ para que Milo entregue el pack.

Uso:
  python autopilot.py oceano-prehistorico --lang es
  python autopilot.py "how ancient humans survived" --lang en --dry-run
"""
import argparse, json, urllib.request
from pathlib import Path

import research
from app import build, load_config, slugify

ROOT = Path(__file__).resolve().parent

def ollama_script(title, lang, minutes=10):
    """Guion original por escenas con modelo local. None si Ollama no corre."""
    prompt = f"""Write an ORIGINAL faceless YouTube script in language '{lang}'.
Title: {title}
Length: about {minutes} minutes ({minutes*150} words of narration).
Format exactly:
# Chapter Name
[IMG: visual prompt, stickman character Mr. Taro] Narration sentence(s).
One [IMG:] line per scene, 6-10 seconds of narration each.
Strong hook in the first 30 seconds. Do not copy any existing video."""
    body = json.dumps({"model": "llama3.1", "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        out = json.loads(urllib.request.urlopen(req, timeout=900).read())
        return out.get("response", "").strip() or None
    except Exception:
        return None

def run(query, lang="es", dry_run=False, log=print):
    # Metodo Gabriel: el outlier se busca en OTRO idioma (ingles por defecto)
    # y se modela hacia el idioma destino.
    source = "en" if lang != "en" else "es"
    q = research.NICHES[query][source] if query in research.NICHES else query
    report, vids = research.scan(q, lang=lang, log=log)
    if not vids:
        raise RuntimeError("La investigacion no devolvio videos")
    best = vids[0]
    modeled = research.model_titles(best.get("title", ""), lang)[0]
    log(f"Outlier elegido: {best.get('title')} "
        f"({best.get('view_count'):,} vistas, x{best['outlier_ratio']})")
    log(f"Titulo modelado ({lang}): {modeled}")
    if dry_run:
        log("Dry-run: no se genero video. Reporte en research/")
        return {"modeled_title": modeled, "source": best.get("title")}
    script = None
    try:
        import providers
        script = providers.claude_script(load_config(), modeled, lang)
        if script: log("Guion escrito por Claude API")
    except Exception as e:
        log(f"[aviso] Claude no disponible ({e}); sigo con Ollama/Milo")
    if not script:
        script = ollama_script(modeled, lang)
    if script:
        pack = f"Title: {modeled}\n\n{script}\n"
        cfg = load_config(); cfg["language"] = lang
        proj = build(pack, cfg, log=log)
        log(f"Video listo en {proj}. Revisalo y subilo tu: la herramienta "
            "nunca publica en publico sin tu aprobacion.")
        return {"modeled_title": modeled, "project": str(proj)}
    # Sin Ollama: pedido para Milo, que es el cerebro de guiones verificados
    req = ROOT / "queue" / f"PEDIDO-{slugify(modeled)}.md"
    req.parent.mkdir(exist_ok=True)
    req.write_text(
        f"# Pedido de pack para Milo\n\nTitulo modelado ({lang}): {modeled}\n"
        f"Video outlier de referencia: {best.get('title')}\n"
        f"Canal: {best.get('channel')} | Vistas: {best.get('view_count'):,} | "
        f"outlier x{best['outlier_ratio']}\n"
        f"Link: https://www.youtube.com/watch?v={best['id']}\n\n"
        "Milo: entrega el pack completo (titulo final, descripcion, tags, "
        "miniatura y guion por escenas con angulo cambiado) y dejalo en queue/.\n",
        encoding="utf-8")
    log(f"Ollama no esta corriendo: deje el pedido para Milo en {req}")
    return {"modeled_title": modeled, "request": str(req)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--lang", default="es", choices=["es", "en", "pt"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    run(a.query, lang=a.lang, dry_run=a.dry_run)
