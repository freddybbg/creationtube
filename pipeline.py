"""Pipeline de produccion de CreatorTube (Fase 1).

Extrae la logica de app.build() a un modulo con reglas de produccion:
- Guards antes de gastar tiempo: nada de JSON/[IMG:] en la narracion.
- Checkpoints por escena en store (SQLite) + state.json compatible.
- Si un proveedor falla, el proyecto queda en pausa/error con los
  assets validos guardados; reanudar regenera SOLO lo que falta o esta
  danado.
- Imagenes por callable inyectado (el coordinador conecta comfyui.py).
  Sin proveedor real: produccion = error claro; diagnostico =
  placeholder etiquetado. Nunca placeholder silencioso en produccion.
- build_compat() reproduce el comportamiento CLI historico (rutas
  output/<canal>/<slug>/, miniatura, publicar.txt) para que app.build
  sea una envoltura fina.
"""
import contextlib
import json
import os
import re
import shutil
import time
import urllib.request
import uuid
import wave
from pathlib import Path

import guards
import qc as qc_mod
import render
import store
import styles as styles_mod
import voice as voice_mod

ROOT = Path(__file__).resolve().parent


class PipelineError(RuntimeError):
    """Error de pipeline en espanol claro."""


class PipelinePaused(PipelineError):
    """Produccion pausada por fallo de proveedor/guarda. Los assets
    validos quedan guardados; reanudar regenera solo lo que falta."""

    def __init__(self, message_es, project_id=None, step=None):
        super().__init__(message_es)
        self.project_id = project_id
        self.step = step


def slugify(text):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:60] or "video"


def parse_pack(text):
    """Formato Milo/OmniTube (identico al historico de app.py):
    Title:, Thumbnail text:, Description:, Tags:, # Chapter,
    [IMG: prompt] narracion. Sin [IMG] cada parrafo es una escena."""
    meta = {"title": "", "thumbnail_text": "", "description": "", "tags": ""}
    scenes, chapter, cur = [], "", None

    def flush():
        nonlocal cur
        if cur and cur["narration"].strip():
            cur["narration"] = " ".join(cur["narration"].split())
            scenes.append(cur)
        cur = None

    for raw in (text or "").splitlines():
        line = raw.strip()
        low = line.lower()
        matched = False
        for key, labels in [("title", ("title:", "titulo:", "título:")),
                            ("thumbnail_text", ("thumbnail text:",
                                                "texto de la miniatura:",
                                                "miniatura:")),
                            ("description", ("description:", "descripcion:",
                                             "descripción:")),
                            ("tags", ("tags:", "etiquetas:"))]:
            if low.startswith(labels):
                meta[key] = line.split(":", 1)[1].strip()
                matched = True
                break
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
    if not meta["title"]:
        meta["title"] = scenes[0]["narration"][:70] if scenes else \
            "Video sin titulo"
    for s in scenes:
        if not s["prompt"]:
            # Historico: prompt derivado de la narracion. Se reescribe
            # como descripcion visual para no violar la guarda
            # prompt==narracion ni pedir texto dentro de la imagen.
            s["prompt"] = ("visual scene illustrating this idea, "
                           "characters and setting, no text: "
                           + s["narration"][:160])
            s["prompt_derived"] = True
    return meta, scenes


def _valid_wav(path):
    try:
        with contextlib.closing(wave.open(str(path), "rb")) as w:
            return w.getnframes() / float(w.getframerate()) > 0.3
    except Exception:
        return False


def _valid_png(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.verify()
        return Path(path).stat().st_size > 1000
    except Exception:
        return False


def _valid_mp4(cfg, path):
    try:
        return Path(path).stat().st_size > 10000 and \
            voice_mod.audio_duration(cfg, path) > 0.3
    except Exception:
        return False


def require_tools(cfg):
    render.require_ffmpeg(cfg)
    try:
        import PIL  # noqa: F401
    except Exception:
        raise PipelineError(
            "Faltan las piezas de imagenes. Cierra CreatorTube, corre "
            "1-INSTALAR.bat, espera a que termine y abre de nuevo con "
            "2-ABRIR.bat.")


def placeholder_image(cfg, prompt, chapter, out_png, idx):
    """SOLO diagnostico: arte de respaldo Mr. Taro (copia del historico
    de app.py). En produccion guards/pipeline lo bloquean."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = int(cfg.get("width", 1920)), int(cfg.get("height", 1080))
    palettes = [tuple(p) for p in cfg.get(
        "palette", [(18, 24, 48), (48, 18, 32), (16, 42, 36), (52, 36, 12)])]
    bg = palettes[idx % len(palettes)]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    for y in range(H):
        f = y / H
        d.line([(0, y), (W, y)],
               fill=tuple(int(c * (1 - 0.45 * f)) for c in bg))
    cx, cy = W // 2, H // 2 - 60
    d.ellipse([cx - 70, cy - 230, cx + 70, cy - 90],
              outline=(255, 255, 255), width=14)
    d.line([cx, cy - 90, cx, cy + 150], fill=(255, 255, 255), width=14)
    d.line([cx, cy - 20, cx - 150, cy + 70], fill=(255, 255, 255), width=14)
    d.line([cx, cy - 20, cx + 150, cy - 90], fill=(255, 255, 255), width=14)
    d.line([cx, cy + 150, cx - 120, cy + 330], fill=(255, 255, 255), width=14)
    d.line([cx, cy + 150, cx + 120, cy + 330], fill=(255, 255, 255), width=14)
    d.ellipse([cx - 32, cy - 185, cx - 12, cy - 165], fill=(255, 255, 255))
    d.ellipse([cx + 12, cy - 185, cx + 32, cy - 165], fill=(255, 255, 255))
    font = ImageFont.load_default()
    for name in ("arial.ttf", "DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, 54); break
        except Exception:
            pass
    label = "DIAGNOSTICO - " + (chapter or prompt)[:52]
    d.text((W // 2, H - 110), label, fill=(255, 214, 64), font=font,
           anchor="mm")
    img.save(out_png)
    return "placeholder"


def legacy_image_provider(cfg, scene, out_png, idx):
    """Proveedor historico real: WaveSpeed (solo apis.enabled + clave +
    modo barato/pro) o ComfyUI con workflow configurado. Devuelve la
    fuente ('wavespeed'|'comfyui') o None si no hay proveedor real.
    NUNCA devuelve placeholder."""
    # Fase 2: AI Video Director + Smart Prompt (colores naturales,
    # formato por escena, consistencia). Se puede apagar con
    # cfg["director"]=False.
    if cfg.get("director", True):
        try:
            import director as _director
            prompt = _director.smart_prompt(scene)
        except Exception:
            prompt = ("photorealistic, " + scene["prompt"] +
                      ", natural true-to-life colors of every object, "
                      "black rubber stays black, channel palette only in "
                      "background and ambient light, never tint the main "
                      "object, realistic materials, physically plausible "
                      "geometry, no deformed objects, no text, no watermark")
    else:
        prompt = styles_mod.build_image_prompt(
            cfg.get("style", "stickman"), scene["prompt"], cfg) \
            if cfg.get("image_prompt_template") else \
            f"{scene['prompt']}, {cfg.get('image_style', '')}"
    apis = cfg.get("apis") or {}
    if apis.get("enabled") and cfg.get("quality") in ("barato", "pro"):
        try:
            import providers
            if providers.api_cfg(cfg).get("wavespeed_key"):
                aspect = "9:16" if cfg.get("height", 1080) > \
                    cfg.get("width", 1920) else "16:9"
                providers.wavespeed_image(cfg, prompt, out_png, aspect)
                return "wavespeed"
        except Exception:
            raise
    workflow = cfg.get("comfyui_workflow", "")
    default_wf = ROOT / "workflows" / "klein_api.json"
    if (workflow and Path(workflow).exists()) or default_wf.exists():
        import comfyui as _comfy
        _comfy.generate_image(cfg, prompt, Path(out_png),
                              seed=int(cfg.get('regen_seed') or (1000 + idx)),
                              width=int(cfg.get("width", 1280)),
                              height=int(cfg.get("height", 720)))
        return "comfyui"
    return None


def _comfyui_image(cfg, prompt, out_png, seed):
    """Cliente ComfyUI minimo historico (el completo vive en comfyui.py
    de WS-B; el coordinador inyecta ese proveedor cuando este listo)."""
    wf = json.loads(Path(cfg["comfyui_workflow"]).read_text(encoding="utf-8")
                    .replace("{{PROMPT}}", json.dumps(prompt)[1:-1])
                    .replace("{{SEED}}", str(seed)))
    body = json.dumps({"prompt": wf, "client_id": str(uuid.uuid4())}).encode()
    req = urllib.request.Request(cfg["comfyui_url"] + "/prompt", data=body,
                                 headers={"Content-Type": "application/json"})
    pid = json.loads(urllib.request.urlopen(req, timeout=30).read())["prompt_id"]
    for _ in range(300):
        time.sleep(2)
        hist = json.loads(urllib.request.urlopen(
            f"{cfg['comfyui_url']}/history/{pid}", timeout=30).read())
        if pid in hist:
            for node in hist[pid]["outputs"].values():
                for im in node.get("images", []):
                    url = (f"{cfg['comfyui_url']}/view?filename={im['filename']}"
                           f"&subfolder={im.get('subfolder', '')}"
                           f"&type={im.get('type', 'output')}")
                    out_png.write_bytes(
                        urllib.request.urlopen(url, timeout=60).read())
                    return
            raise PipelineError("ComfyUI termino sin entregar imagen")
    raise PipelineError("ComfyUI tardo demasiado (10 min) en una imagen")


def _mode(cfg, mode=None):
    chosen = mode or (cfg or {}).get("mode") or "production"
    if chosen not in guards.MODES:
        raise PipelineError(f"Modo no valido: {chosen}. Usa 'production' "
                            "o 'diagnostic'.")
    return chosen


def project_dir_for(cfg, title, mode="production", root=None,
                    diagnostic_suffix=True):
    """output/<canal>/<slug>/ (diagnostico: slug-diagnostico)."""
    base = Path(root) if root else ROOT
    slug = slugify(title)
    if mode == "diagnostic" and diagnostic_suffix:
        slug += "-diagnostico"
    chan_dir = slugify(cfg.get("channel_id") or cfg.get("channel", ""))
    if chan_dir:
        return base / "output" / chan_dir / slug
    return base / "output" / slug


def create_project_from_pack(pack_text, cfg=None, fmt="long",
                             style="stickman", mode=None, channel_id=None,
                             db_path=None, root=None,
                             diagnostic_suffix=True):
    """Parsea + guardas + registra proyecto/escenas en store.
    Devuelve el dict del proyecto (con meta y output_dir)."""
    cfg = styles_mod.apply_preset(dict(cfg or {}), fmt, style)
    mode = _mode(cfg, mode)
    meta, scenes = parse_pack(pack_text)
    guards.validate_pack(meta, scenes, mode=mode)
    proj_dir = project_dir_for(cfg, meta["title"], mode, root,
                               diagnostic_suffix)
    (proj_dir / "scenes").mkdir(parents=True, exist_ok=True)
    if mode == "diagnostic":
        (proj_dir / "DIAGNOSTICO.txt").write_text(
            "MODO DIAGNOSTICO: este video puede contener imagenes de "
            "respaldo y/o tono de prueba. NO es un video de produccion "
            "ni para publicar.\n", encoding="utf-8")
    # Reusar proyecto existente con la misma carpeta (reanudar).
    existing = None
    for p in store.list_projects(db_path=db_path):
        if p.get("output_dir") == str(proj_dir):
            existing = p
            break
    meta_store = {"pack_meta": meta, "fmt": fmt, "style": style,
                  "channel": cfg.get("channel", "")}
    if existing:
        project = store.update_project(
            existing["id"], db_path=db_path, title=meta["title"],
            mode=mode, format=fmt, style=style, meta=meta_store)
    else:
        project = store.create_project(
            title=meta["title"],
            channel_id=channel_id or cfg.get("channel_id", ""),
            slug=slugify(meta["title"]), language=cfg.get("language", "en"),
            format=fmt, style=style, quality=cfg.get("quality", "gratis"),
            mode=mode, status="pending", output_dir=str(proj_dir),
            meta=meta_store, db_path=db_path)
    stored_scenes = store.replace_scenes(project["id"], scenes,
                                         db_path=db_path)
    project["scenes"] = stored_scenes
    project["pack_meta"] = meta
    store.log_event(project["id"], "script_validated",
                    f"Guion validado: {len(scenes)} escenas ({mode})",
                    db_path=db_path)
    return project


def _scene_paths(proj_dir, idx):
    base = Path(proj_dir) / "scenes" / f"{idx:03d}"
    return (base.with_suffix(".wav"), base.with_suffix(".png"),
            base.with_suffix(".mp4"))


def _asset_ok(project_id, scene_id, kind, path, validator, mode, db_path):
    """True si el asset existe, es valido y su procedencia es aceptable.
    Assets historicos sin registro: se aceptan solo en diagnostico o si
    el archivo es valido Y... en produccion sin procedencia no se marca
    bueno: se regenera (resume solo lo invalido)."""
    if not Path(path).exists():
        return False
    if not validator(path):
        return False
    asset = store.get_asset(project_id, kind, scene_id=scene_id,
                            db_path=db_path)
    if asset is None:
        return mode == "diagnostic"
    if asset["status"] != "ok":
        return False
    return guards.check_asset_provenance(asset.get("source", ""), kind,
                                         mode) is None


def _pause(project_id, step, error, db_path, job_id=None):
    store.update_project(project_id, db_path=db_path, status="paused",
                         meta={"last_error": str(error), "paused_step": step})
    store.log_event(project_id, "paused", str(error), level="error",
                    data={"step": step}, job_id=job_id or "", db_path=db_path)
    if job_id:
        store.update_job(job_id, status="paused", error=str(error),
                         db_path=db_path)
    raise PipelinePaused(
        f"{error} El proyecto quedo en pausa con lo ya generado "
        "guardado; corrige la causa y reanuda: solo se regenera lo que "
        "falta.", project_id=project_id, step=step)


def produce_project(project_id, cfg=None, steps=("voice", "images", "render"),
                    image_provider=None, log=print, db_path=None,
                    job_id=None, cancel_event=None, on_progress=None):
    """Produce (o reanuda) un proyecto: voz -> imagenes -> render + QC.

    image_provider: callable(cfg, scene, out_png, idx) -> fuente str
    ('comfyui', 'wavespeed', ...). None = proveedor historico real
    (legacy_image_provider); sin proveedor real, produccion pausa con
    error y diagnostico usa placeholder etiquetado.
    Devuelve {project, final_path, qc, status, duration_s}."""
    project = store.get_project(project_id, db_path=db_path)
    if project is None:
        raise PipelineError(f"Proyecto no encontrado: {project_id}")
    cfg = styles_mod.apply_preset(dict(cfg or {}), project["format"],
                                  project["style"])
    mode = _mode(cfg, project.get("mode"))
    cfg["mode"] = mode
    if project.get("channel_id"):
        cfg.setdefault("channel_id", project["channel_id"])
    cfg.setdefault("channel",
                   (project.get("meta") or {}).get("channel", ""))
    cfg.setdefault("language", project.get("language", "en"))
    cfg.setdefault("quality", project.get("quality", "gratis"))
    require_tools(cfg)
    proj_dir = Path(project["output_dir"])
    (proj_dir / "scenes").mkdir(parents=True, exist_ok=True)
    scenes = store.list_scenes(project_id, db_path=db_path)
    meta = (project.get("meta") or {}).get("pack_meta") or \
        {"title": project["title"], "thumbnail_text": "",
         "description": "", "tags": ""}
    guards.validate_pack(meta, scenes, mode=mode)
    store.update_project(project_id, db_path=db_path, status="running")
    if job_id:
        store.update_job(job_id, status="running", progress=0, error="",
                         db_path=db_path)
    log(f"Proyecto: {meta['title']}  ({len(scenes)} escenas, modo {mode})")
    state_path = proj_dir / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    total_units = max(1, len(scenes) * 2 + 1)
    done_units = [0]

    def progress():
        done_units[0] += 1
        pct = round(done_units[0] / total_units * 100, 1)
        if job_id:
            store.update_job(job_id, progress=pct, db_path=db_path)
        if on_progress:
            on_progress(pct)

    try:
        # ---- Voz e imagenes por escena (checkpoints) ----
        for i, scene in enumerate(scenes):
            if cancel_event is not None and cancel_event.is_set():
                _pause(project_id, "cancelled",
                       "Produccion cancelada por el usuario.", db_path, job_id)
            wav, png, mp4 = _scene_paths(proj_dir, i)
            for path, valid in ((wav, _valid_wav), (png, _valid_png)):
                if path.exists() and not valid(path):
                    log(f"  Escena {i + 1}: archivo anterior danado, lo rehago.")
                    path.unlink(); mp4.unlink(missing_ok=True)
            if mp4.exists() and not _valid_mp4(cfg, mp4):
                log(f"  Escena {i + 1}: video anterior danado, lo rehago.")
                mp4.unlink()
            if "voice" in steps:
                if not _asset_ok(project_id, scene["id"], "voice", wav,
                                 _valid_wav, mode, db_path):
                    log(f"  Escena {i + 1}/{len(scenes)}: voz...")
                    wav.unlink(missing_ok=True); mp4.unlink(missing_ok=True)
                    try:
                        result = voice_mod.generate_voice(
                            cfg, scene["narration"], wav, mode=mode, log=log)
                    except Exception as e:
                        _pause(project_id, "voice", str(e), db_path, job_id)
                    store.upsert_asset(
                        project_id, "voice", wav, source=result["source"],
                        scene_id=scene["id"],
                        meta={"duration_s": result["duration_s"],
                              "fallback": result["fallback"]},
                        db_path=db_path)
                progress()
            if "images" in steps:
                if not _asset_ok(project_id, scene["id"], "image", png,
                                 _valid_png, mode, db_path):
                    log(f"  Escena {i + 1}/{len(scenes)}: imagen...")
                    png.unlink(missing_ok=True); mp4.unlink(missing_ok=True)
                    provider = image_provider or legacy_image_provider
                    try:
                        source = provider(cfg, scene, png, i)
                    except Exception as e:
                        _pause(project_id, "images",
                               f"El proveedor de imagenes fallo en la "
                               f"escena {i + 1}: {e}", db_path, job_id)
                    if not source:
                        if mode == "diagnostic":
                            source = placeholder_image(
                                cfg, scene["prompt"], scene["chapter"],
                                png, i)
                        else:
                            _pause(
                                project_id, "images",
                                "No hay proveedor real de imagenes "
                                "conectado (ComfyUI/FLUX sin workflow o "
                                "apagado). En produccion no uso dibujos "
                                "de respaldo. Abre OmniTube/ComfyUI y "
                                "conecta tu FLUX, o activa el modo "
                                "diagnostico solo para probar el montaje.",
                                db_path, job_id)
                    err = guards.check_asset_provenance(source, "image", mode)
                    if err:
                        png.unlink(missing_ok=True)
                        _pause(project_id, "images", str(err), db_path, job_id)
                    if not _valid_png(png):
                        png.unlink(missing_ok=True)
                        _pause(project_id, "images",
                               f"La imagen de la escena {i + 1} salio "
                               "danada; reanuda para regenerarla.",
                               db_path, job_id)
                    store.upsert_asset(project_id, "image", png,
                                       source=source, scene_id=scene["id"],
                                       db_path=db_path)
                    log(f"  Escena {i + 1}/{len(scenes)}: imagen ({source})")
                progress()
            state[f"scene_{i}"] = "ok"
            state_path.write_text(json.dumps(state, indent=2),
                                  encoding="utf-8")
            store.checkpoint(project_id, f"scene_{i}", {"idx": i},
                             db_path=db_path)

        if "render" not in steps:
            store.update_project(project_id, db_path=db_path, status="pending")
            if job_id:
                store.update_job(job_id, status="done", progress=100,
                                 db_path=db_path)
            return {"project": store.get_project(project_id, db_path=db_path),
                    "final_path": None, "qc": None, "status": "pending",
                    "duration_s": 0}

        # ---- Render: todas las piezas deben estar validas ----
        plan = store.resume_plan(
            project_id,
            validator=lambda p, kind, a: _valid_wav(p) if kind == "voice"
            else _valid_png(p),
            db_path=db_path)
        if plan["missing"]:
            _pause(project_id, "render",
                   f"Faltan {len(plan['missing'])} piezas validas "
                   f"({plan['missing']}); no renderizo un video incompleto.",
                   db_path, job_id)
        timings, t = [], 0.0
        profile = cfg.get("render_profile", "balanced")
        encoder = cfg.get("encoder", "auto")
        for i, scene in enumerate(scenes):
            wav, png, mp4 = _scene_paths(proj_dir, i)
            dur = voice_mod.audio_duration(cfg, wav) + 0.4
            if not mp4.exists():
                log(f"  Escena {i + 1}/{len(scenes)}: render...")
                try:
                    render.render_scene(cfg, png, wav, mp4, dur,
                                        profile=profile, encoder=encoder,
                                        cancel_event=cancel_event, log=log)
                except render.RenderCancelled as e:
                    _pause(project_id, "render", str(e), db_path, job_id)
                except Exception as e:
                    _pause(project_id, "render", str(e), db_path, job_id)
                store.upsert_asset(project_id, "scene_video", mp4,
                                   source="ffmpeg", scene_id=scene["id"],
                                   db_path=db_path)
            timings.append((t, t + dur, scene["narration"]))
            t += dur
        srt = proj_dir / "subtitles.srt"
        srt_text = render.make_srt(timings)
        guards.validate_subtitle_text(srt_text)
        srt.write_text(srt_text, encoding="utf-8")
        store.upsert_asset(project_id, "subtitles", srt, source="pipeline",
                           db_path=db_path)
        joined = proj_dir / "joined.mp4"
        render.concat_scenes(
            cfg, [_scene_paths(proj_dir, i)[2] for i in range(len(scenes))],
            joined, list_path=proj_dir / "concat.txt",
            cancel_event=cancel_event, log=log)
        final = proj_dir / "video-final.mp4"
        try:
            render.final_render(
                cfg, joined, final, srt_path=srt,
                burn_subtitles=cfg.get("burn_subtitles", True),
                subtitle_style=cfg.get("subtitle_style"),
                music_file=cfg.get("music_file", ""),
                music_volume=cfg.get("music_volume", 0.08),
                loudnorm=bool(cfg.get("loudnorm")),
                profile=profile, encoder=encoder, total_duration_s=t,
                cancel_event=cancel_event, log=log)
        except Exception as e:
            # Historico: nunca perder el video completo por el ultimo paso.
            log(f"  [aviso] El paso final con subtitulos/musica fallo ({e}); "
                "entrego el video sin subtitulos quemados, el .srt va aparte.")
            shutil.copy(joined, final)
        store.upsert_asset(project_id, "final", final, source="ffmpeg",
                           db_path=db_path)
        progress()
        # Miniatura + publicar.txt (formato historico exacto).
        thumb_src = proj_dir / "scenes" / "000.png"
        if thumb_src.exists():
            from PIL import Image
            Image.open(thumb_src).convert("RGB").resize(
                tuple(cfg.get("thumb_size", (1280, 720)))).save(
                proj_dir / "miniatura.jpg")
            store.upsert_asset(project_id, "thumbnail",
                               proj_dir / "miniatura.jpg", source="pipeline",
                               db_path=db_path)
        (proj_dir / "publicar.txt").write_text(
            f"CANAL:\n{cfg.get('channel', '')}\n\nTITULO:\n{meta['title']}\n\n"
            f"TEXTO MINIATURA:\n{meta['thumbnail_text']}\n\n"
            f"DESCRIPCION:\n{meta['description']}\n\nTAGS:\n{meta['tags']}\n",
            encoding="utf-8")
        # ---- QC: incompleto/placeholder/tono nunca se marca done ----
        report = qc_mod.run_qc(
            proj_dir, cfg=cfg,
            expected={"width": cfg["width"], "height": cfg["height"],
                      "fps": cfg.get("fps", 30), "duration_s": t,
                      "scene_count": len(scenes)},
            scenes=scenes,
            assets=store.list_assets(project_id, db_path=db_path),
            mode=mode)
        store.checkpoint(project_id, "qc", {"passed": report["passed"]},
                         db_path=db_path)
        if not report["passed"]:
            failed = [c["name"] for c in report["checks"]
                      if c["status"] == "fail"]
            store.update_project(project_id, db_path=db_path, status="error",
                                 meta={"last_error": f"QC rechazo el video: {failed}"})
            if job_id:
                store.update_job(job_id, status="error",
                                 error=f"QC rechazo el video: {failed}",
                                 db_path=db_path)
            raise PipelineError(
                "El video se renderizo pero NO paso el control de calidad "
                f"({', '.join(failed)}). Revisa qc-report.md en la carpeta "
                "del proyecto; no lo marco como terminado.")
        store.update_project(project_id, db_path=db_path, status="done")
        if job_id:
            store.update_job(job_id, status="done", progress=100,
                             db_path=db_path)
        store.log_event(project_id, "done",
                        f"Video listo: {final} ({t / 60:.1f} min)",
                        job_id=job_id or "", db_path=db_path)
        log(f"LISTO: {final}  ({t / 60:.1f} min)")
        return {"project": store.get_project(project_id, db_path=db_path),
                "final_path": str(final), "qc": report, "status": "done",
                "duration_s": t}
    except PipelinePaused:
        raise
    except PipelineError:
        raise
    except Exception as e:
        store.update_project(project_id, db_path=db_path, status="error",
                             meta={"last_error": str(e)})
        if job_id:
            store.update_job(job_id, status="error", error=str(e),
                             db_path=db_path)
        raise


def resume_project(project_id, cfg=None, **kwargs):
    """Reanuda: regenera solo piezas ausentes/invalidas (ver produce)."""
    return produce_project(project_id, cfg=cfg, **kwargs)


def regenerate_scene(scene_id, what="both", cfg=None, image_provider=None,
                     log=print, db_path=None):
    """Regenera voz y/o imagen de UNA escena y deja el proyecto listo
    para re-renderizar (el mp4 de la escena se invalida)."""
    if what not in ("voice", "image", "both"):
        raise PipelineError("what debe ser 'voice', 'image' o 'both'.")
    scene = store.get_scene(scene_id, db_path=db_path)
    if scene is None:
        raise PipelineError(f"Escena no encontrada: {scene_id}")
    project = store.get_project(scene["project_id"], db_path=db_path)
    cfg = styles_mod.apply_preset(dict(cfg or {}), project["format"],
                                  project["style"])
    mode = _mode(cfg, project.get("mode"))
    cfg["mode"] = mode
    proj_dir = Path(project["output_dir"])
    wav, png, mp4 = _scene_paths(proj_dir, scene["idx"])
    # NO borrar mp4/png todavia: si la regeneracion falla, el original
    # (prueba de regresion) queda intacto. Se invalida al tener exito.
    store.invalidate_asset(project["id"], "scene_video", scene_id=scene_id,
                           db_path=db_path)
    result = {"scene_id": scene_id, "what": what}
    if what in ("voice", "both"):
        store.invalidate_asset(project["id"], "voice", scene_id=scene_id,
                               db_path=db_path)
        res = voice_mod.regenerate_scene_voice(
            cfg, scene["narration"], wav, mode=mode, log=log)
        store.upsert_asset(project["id"], "voice", wav, source=res["source"],
                           scene_id=scene_id, db_path=db_path)
        result["voice"] = res
    if what in ("image", "both"):
        provider = image_provider or legacy_image_provider
        # Generar a temporal con semilla nueva cada vez (misma semilla +
        # mismo prompt = misma imagen); reemplazar solo si sale valida.
        import time as _time
        cfg = dict(cfg); cfg["regen_seed"] = int(_time.time()) % 1000000
        tmp_png = png.with_name(png.stem + ".regen-tmp.png")
        tmp_png.unlink(missing_ok=True)
        try:
            source = provider(cfg, scene, tmp_png, scene["idx"])
            if not source:
                if mode == "diagnostic":
                    source = placeholder_image(cfg, scene["prompt"],
                                              scene["chapter"], tmp_png, scene["idx"])
                else:
                    raise PipelinePaused(
                        "No hay proveedor real de imagenes conectado; la "
                        "imagen no se regenero con placeholder en produccion. "
                        "Tu imagen original quedo intacta.",
                        project_id=project["id"], step="images")
            guards.validate_asset_provenance(source, "image", mode)
            if not _valid_png(tmp_png):
                raise PipelineError("La imagen regenerada salio danada; "
                                    "tu imagen original quedo intacta.")
        except Exception:
            tmp_png.unlink(missing_ok=True)
            raise
        tmp_png.replace(png)
        mp4.unlink(missing_ok=True)
        store.invalidate_asset(project["id"], "image", scene_id=scene_id,
                               db_path=db_path)
        store.upsert_asset(project["id"], "image", png, source=source,
                           scene_id=scene_id, db_path=db_path)
        result["image_source"] = source
    store.update_project(project["id"], db_path=db_path, status="pending")
    store.log_event(project["id"], "scene_regenerated",
                    f"Escena {scene['idx'] + 1} regenerada ({what})",
                    db_path=db_path)
    return result


def enqueue_produce(project_id, priority=0, steps=("voice", "images", "render"),
                    db_path=None):
    """Mete la produccion en la cola de store (jobs)."""
    return store.enqueue_job(project_id, kind="produce", priority=priority,
                             payload={"steps": list(steps)}, db_path=db_path)


def run_job(job_id, cfg=None, image_provider=None, log=print, db_path=None,
            cancel_event=None, on_progress=None):
    """Ejecuta un trabajo de la cola actualizando su estado/progreso."""
    job = store.get_job(job_id, db_path=db_path)
    if job is None:
        raise PipelineError(f"Trabajo no encontrado: {job_id}")
    steps = tuple((job.get("payload") or {}).get(
        "steps", ["voice", "images", "render"]))
    return produce_project(job["project_id"], cfg=cfg, steps=steps,
                           image_provider=image_provider, log=log,
                           db_path=db_path, job_id=job_id,
                           cancel_event=cancel_event,
                           on_progress=on_progress)


def build_compat(pack_text, cfg=None, log=print, fmt="long",
                 style="stickman", image_provider=None, db_path=None,
                 root=None):
    """Compatibilidad CLI historica: mismo pack, mismas rutas
    output/<canal>/<slug>/, miniatura y publicar.txt. Devuelve la
    carpeta del proyecto (Path), como app.build().

    Diferencias Fase 1 (a proposito): modo produccion por defecto
    bloquea placeholder/tono; el demo historico debe pasar
    cfg['mode']='diagnostic' (y voice_engine='demo') y conserva la
    misma ruta, con DIAGNOSTICO.txt dentro."""
    cfg = dict(cfg or {})
    mode = _mode(cfg)
    project = create_project_from_pack(
        pack_text, cfg=cfg, fmt=fmt, style=style, mode=mode,
        db_path=db_path, root=root, diagnostic_suffix=False)
    produce_project(project["id"], cfg=cfg, image_provider=image_provider,
                    log=log, db_path=db_path)
    return Path(project["output_dir"])
