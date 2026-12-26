#!/usr/bin/env python3
"""
CreatorTube (antes CreationTube) — Fase 1, nucleo de produccion
Pega un pack (titulo + guion por escenas) y produce el video completo:
voz -> imagen por escena -> subtitulos -> musica -> render 1920x1080.

Uso:
  python app.py serve            # interfaz en http://127.0.0.1:8765
  python app.py build pack.md    # construir un video desde un archivo
  python app.py queue            # procesar todo lo que haya en queue/
  python app.py demo             # video de prueba sin internet ni ComfyUI
"""
import contextlib, importlib.util, json, os, re, secrets, shutil, subprocess, sys, threading, time, urllib.request, uuid, wave, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
try:
    from styles import FORMATS, STYLES, apply_preset
except Exception:
    FORMATS, STYLES, apply_preset = {}, {}, (lambda cfg, fmt="long", style="stickman": cfg)
CONFIG_PATH = ROOT / "config.json"
DEFAULTS = {
    "channel": "The Paper Dollar",
    "language": "en",
    "voice_engine": "auto",          # auto | edge | piper | windows | demo
    "edge_voice_en": "en-US-ChristopherNeural",
    "edge_voice_es": "es-MX-JorgeNeural",
    "piper_exe": "",
    "piper_model": "",
    "ffmpeg_path": "ffmpeg",
    "ffprobe_path": "ffprobe",
    "comfyui_url": "http://127.0.0.1:8188",
    "comfyui_workflow": "",          # ruta a workflow API con {{PROMPT}} y {{SEED}}
    "image_style": "clean flat stickman illustration, Mr. Taro character, bold shapes, high contrast, no text",
    "music_file": "",                # mp3/wav opcional, se mezcla bajito
    "music_volume": 0.08,
    "burn_subtitles": True,
    "width": 1920, "height": 1080, "fps": 30,
    # Fase 1 (CreatorTube): produccion bloquea rellenos; diagnostico es
    # el unico modo donde se permiten placeholders/tonos, etiquetado.
    "mode": "production",            # production | diagnostic
    "render_profile": "balanced",    # quality | balanced | fast
    "encoder": "auto",               # auto | libx264 | h264_nvenc
    "loudnorm": False,
    "subtitle_style": {},
    "custom_image_style": "",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "",              # vacio = primer modelo instalado
    "ollama_temperature": 0.7,
    "ollama_num_ctx": 0,
    "ollama_timeout_s": 900,
    "comfyui_free_after": False,
    "apis": {"enabled": False},      # pagadas APAGADAS hasta autorizar
    "updates": {"channel": "stable", "check_on_startup": True,
                "check_interval_hours": 24, "auto_download": False,
                "auto_install": False, "last_check": ""},
    "update_manifest_url": "https://raw.githubusercontent.com/freddybbg/creationtube/main/manifest.json",
}

def _resolve_ffmpeg(cfg):
    """FFmpeg sin depender del PATH: config -> PATH -> el que instala
    1-INSTALAR.bat (imageio-ffmpeg). Asi no falla si OmniTube lo tiene
    guardado en su propia carpeta."""
    p = cfg.get("ffmpeg_path", "ffmpeg")
    if p and (Path(p).exists() or shutil.which(p)):
        return p
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return p or "ffmpeg"

LOCAL_CONFIG_PATH = ROOT / "config.local.json"
_KEY_FIELDS = ("elevenlabs_key", "wavespeed_key", "higgsfield_key",
               "claude_key", "api_key", "token")

def _migrate_keys_to_local():
    """A2: las claves viven en config.local.json (nunca en el repo)."""
    try:
        if not CONFIG_PATH.exists():
            return
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        moved = {}
        for k in list(data):
            if any(k.endswith(f) or k == f for f in _KEY_FIELDS) and data[k]:
                moved[k] = data.pop(k)
        apis = data.get("apis") or {}
        for k in list(apis):
            if "key" in k and apis[k]:
                moved.setdefault("apis", {})[k] = apis.pop(k)
        if moved:
            local = {}
            if LOCAL_CONFIG_PATH.exists():
                local = json.loads(LOCAL_CONFIG_PATH.read_text(encoding="utf-8"))
            local.update(moved)
            LOCAL_CONFIG_PATH.write_text(json.dumps(local, indent=2), encoding="utf-8")
            CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"[aviso] migracion de claves: {e}")

def load_config():
    _migrate_keys_to_local()
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try: cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception as e: print(f"[aviso] config.json no se pudo leer: {e}")
    if LOCAL_CONFIG_PATH.exists():
        try: cfg.update(json.loads(LOCAL_CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception as e: print(f"[aviso] config.local.json no se pudo leer: {e}")
    for section in ("apis", "updates"):
        merged = dict(DEFAULTS.get(section) or {})
        merged.update(cfg.get(section) or {})
        cfg[section] = merged
    cfg["ffmpeg_path"] = _resolve_ffmpeg(cfg)
    return cfg

def slugify(text):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return (s[:60] or "video")

# ---------- Parseo del pack ----------
def parse_pack(text):
    """Formato Milo/OmniTube: Title:, Thumbnail text:, Description:, Tags:,
    # Chapter, [IMG: prompt], narracion. Sin [IMG] cada parrafo es una escena."""
    meta = {"title": "", "thumbnail_text": "", "description": "", "tags": ""}
    scenes, chapter, cur = [], "", None
    def flush():
        nonlocal cur
        if cur and cur["narration"].strip():
            cur["narration"] = " ".join(cur["narration"].split())
            scenes.append(cur)
        cur = None
    for raw in text.splitlines():
        line = raw.strip()
        low = line.lower()
        matched = False
        for key, labels in [("title", ("title:", "titulo:", "título:")),
                            ("thumbnail_text", ("thumbnail text:", "texto de la miniatura:", "miniatura:")),
                            ("description", ("description:", "descripcion:", "descripción:")),
                            ("tags", ("tags:", "etiquetas:"))]:
            if low.startswith(labels):
                meta[key] = line.split(":", 1)[1].strip(); matched = True; break
        if matched: continue
        if line.startswith("#"):
            flush(); chapter = line.lstrip("#").strip(); continue
        m = re.match(r"\[IMG:\s*(.*?)\]\s*(.*)", line, re.I)
        if m:
            flush()
            cur = {"chapter": chapter, "prompt": m.group(1).strip(), "narration": m.group(2).strip()}
            continue
        if not line:
            if cur and cur["narration"]: flush()
            continue
        if cur is None:
            cur = {"chapter": chapter, "prompt": "", "narration": line}
        else:
            cur["narration"] += " " + line
    flush()
    if not meta["title"]:
        meta["title"] = scenes[0]["narration"][:70] if scenes else "Video sin titulo"
    for s in scenes:
        if not s["prompt"]:
            s["prompt"] = s["narration"][:160]
    return meta, scenes

# ---------- Utilidades ----------
def run(cmd, **kw):
    print("  $", " ".join(str(c) for c in cmd[:6]), "..." if len(cmd) > 6 else "")
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"Comando fallo ({cmd[0]}):\n{r.stderr[-1500:]}")
    return r

def duration(cfg, path):
    # 1) WAV directo con Python: no depende de ffprobe (si ffprobe no esta
    #    en el PATH, antes cada escena duraba 0.4s y el video salia cortado).
    try:
        with contextlib.closing(wave.open(str(path), "rb")) as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        pass
    # 2) ffprobe si existe.
    probe = cfg.get("ffprobe_path", "ffprobe")
    if probe and (Path(probe).exists() or shutil.which(probe)):
        r = subprocess.run([probe, "-v", "error", "-show_entries",
                            "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True)
        try: return float(r.stdout.strip())
        except Exception: pass
    # 3) Leer la duracion de la salida de ffmpeg -i.
    try:
        r = subprocess.run([cfg["ffmpeg_path"], "-i", str(path)],
                           capture_output=True, text=True)
        m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return 0.0

def srt_time(t):
    h, rem = divmod(t, 3600); m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):06.3f}".replace(".", ",")

# ---------- Voz ----------
def _make_voice_once(cfg, text, out_wav):
    engine = cfg["voice_engine"]
    if engine == "auto":
        engine = "demo"
        try:
            import providers
            if providers.api_cfg(cfg).get("elevenlabs_key") and cfg.get("quality") in ("barato", "pro"):
                engine = "elevenlabs"
        except Exception:
            pass
        if engine == "demo":
            if importlib.util.find_spec("edge_tts") or shutil.which("edge-tts"): engine = "edge"
            elif cfg["piper_exe"] and Path(cfg["piper_exe"]).exists(): engine = "piper"
            elif os.name == "nt": engine = "windows"
    cfg["_voice_engine_used"] = engine
    if engine == "elevenlabs":
        import providers
        mp3 = out_wav.with_suffix(".mp3")
        providers.elevenlabs_voice(cfg, text, mp3)
        run([cfg["ffmpeg_path"], "-y", "-i", str(mp3), "-ar", "44100", str(out_wav)])
        mp3.unlink(missing_ok=True)
    elif engine == "edge":
        voice = cfg["edge_voice_es"] if cfg["language"] == "es" else cfg["edge_voice_en"]
        mp3 = out_wav.with_suffix(".mp3")
        txt = out_wav.with_suffix(".txt")
        txt.write_text(text, encoding="utf-8")
        # Modulo de Python (no depende del PATH) y texto en archivo
        # (escenas largas no chocan con el limite de la linea de comandos).
        run([sys.executable, "-m", "edge_tts", "--voice", voice,
             "--rate", cfg.get("voice_rate", "+0%"),
             "--file", str(txt), "--write-media", str(mp3)])
        run([cfg["ffmpeg_path"], "-y", "-i", str(mp3), "-ar", "44100", str(out_wav)])
        mp3.unlink(missing_ok=True); txt.unlink(missing_ok=True)
    elif engine == "piper":
        r = subprocess.run([cfg["piper_exe"], "--model", cfg["piper_model"],
                            "--output_file", str(out_wav)],
                           input=text, capture_output=True, text=True)
        if r.returncode != 0: raise RuntimeError(f"Piper fallo: {r.stderr[-800:]}")
    elif engine == "windows":
        ps = ("Add-Type -AssemblyName System.Speech; "
              "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.SetOutputToWaveFile('{out_wav}'); "
              "$s.Speak([Console]::In.ReadToEnd()); $s.Dispose()")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           input=text, capture_output=True, text=True)
        if r.returncode != 0: raise RuntimeError(f"Voz de Windows fallo: {r.stderr[-800:]}")
    else:  # demo: tono suave, duracion segun palabras (solo para probar)
        secs = max(2.0, len(text.split()) / 2.5)
        run([cfg["ffmpeg_path"], "-y", "-f", "lavfi",
             "-i", f"sine=frequency=220:duration={secs:.2f}",
             "-af", "volume=0.05", "-ar", "44100", str(out_wav)])
    return engine

def make_voice(cfg, text, out_wav):
    """Voz con respaldo: si la voz elegida falla (sin internet, API caida),
    en Windows se usa la voz del sistema en vez de perder todo el video."""
    try:
        return _make_voice_once(cfg, text, out_wav)
    except Exception as e:
        out_wav.unlink(missing_ok=True)
        if os.name == "nt" and cfg.get("_voice_engine_used") != "windows":
            print(f"  [aviso] La voz principal fallo ({e}); uso la voz de Windows.")
            cfg2 = dict(cfg); cfg2["voice_engine"] = "windows"
            return _make_voice_once(cfg2, text, out_wav)
        raise RuntimeError(
            "No pude generar la voz. Revisa tu internet y corre "
            f"1-INSTALAR.bat; si sigue, mandale captura a Milo. Detalle: {e}")

# ---------- Imagenes ----------
def placeholder_image(cfg, prompt, chapter, out_png, idx):
    """Arte de respaldo con Mr. Taro (stickman) si ComfyUI no esta disponible."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = cfg["width"], cfg["height"]
    palettes = [tuple(p) for p in cfg.get("palette", [(18,24,48),(48,18,32),(16,42,36),(52,36,12)])]
    bg = palettes[idx % len(palettes)]
    img = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(img)
    for y in range(H):  # degradado vertical
        f = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c * (1 - 0.45 * f)) for c in bg))
    cx, cy = W // 2, H // 2 - 60  # Mr. Taro stickman
    d.ellipse([cx-70, cy-230, cx+70, cy-90], outline=(255,255,255), width=14)
    d.line([cx, cy-90, cx, cy+150], fill=(255,255,255), width=14)
    d.line([cx, cy-20, cx-150, cy+70], fill=(255,255,255), width=14)
    d.line([cx, cy-20, cx+150, cy-90], fill=(255,255,255), width=14)
    d.line([cx, cy+150, cx-120, cy+330], fill=(255,255,255), width=14)
    d.line([cx, cy+150, cx+120, cy+330], fill=(255,255,255), width=14)
    d.ellipse([cx-32, cy-185, cx-12, cy-165], fill=(255,255,255))
    d.ellipse([cx+12, cy-185, cx+32, cy-165], fill=(255,255,255))
    font = ImageFont.load_default()
    for name in ("arial.ttf", "DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try: font = ImageFont.truetype(name, 54); break
        except Exception: pass
    label = (chapter or prompt)[:64]
    d.text((W//2, H-110), label, fill=(255,214,64), font=font, anchor="mm")
    img.save(out_png)

def comfyui_image(cfg, prompt, out_png, seed):
    wf_path = Path(cfg["comfyui_workflow"])
    wf = json.loads(wf_path.read_text(encoding="utf-8")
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
                           f"&subfolder={im.get('subfolder','')}&type={im.get('type','output')}")
                    out_png.write_bytes(urllib.request.urlopen(url, timeout=60).read())
                    return
            raise RuntimeError("ComfyUI termino sin entregar imagen")
    raise RuntimeError("ComfyUI tardo demasiado (10 min) en una imagen")

def make_image(cfg, scene, out_png, idx):
    prompt = f"{scene['prompt']}, {cfg['image_style']}"
    if cfg.get("quality") in ("barato", "pro"):
        try:
            import providers
            if providers.api_cfg(cfg).get("wavespeed_key"):
                aspect = "9:16" if cfg["height"] > cfg["width"] else "16:9"
                providers.wavespeed_image(cfg, prompt, out_png, aspect)
                return "wavespeed"
        except Exception as e:
            print(f"  [aviso] WaveSpeed fallo en escena {idx+1} ({e}); sigo con respaldo local")
    if cfg["comfyui_workflow"] and Path(cfg["comfyui_workflow"]).exists():
        try:
            comfyui_image(cfg, prompt, out_png, 1000 + idx); return "comfyui"
        except Exception as e:
            print(f"  [aviso] ComfyUI fallo en escena {idx+1} ({e}); uso imagen de respaldo")
    placeholder_image(cfg, scene["prompt"], scene["chapter"], out_png, idx)
    return "respaldo"

# ---------- Construccion ----------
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
        return path.stat().st_size > 1000
    except Exception:
        return False

def _valid_mp4(cfg, path):
    try:
        return path.stat().st_size > 10000 and duration(cfg, path) > 0.3
    except Exception:
        return False

def _require_tools(cfg):
    """Antes de renderizar: si falta una pieza, decirlo en espanol claro
    y con la solucion, no con un error tecnico."""
    ff = cfg.get("ffmpeg_path", "")
    if not ff or not (Path(ff).exists() or shutil.which(ff)):
        raise ValueError("Falta FFmpeg (el motor que monta el video). "
                         "Cierra CreatorTube, corre 1-INSTALAR.bat, espera a que "
                         "termine y abre de nuevo con 2-ABRIR.bat.")
    try:
        import PIL  # noqa: F401
    except Exception:
        raise ValueError("Faltan las piezas de imagenes. Cierra CreatorTube, "
                         "corre 1-INSTALAR.bat, espera a que termine y abre "
                         "de nuevo con 2-ABRIR.bat.")

def _legacy_build(pack_text, cfg=None, log=print, fmt="long", style="stickman"):
    cfg = apply_preset(cfg or load_config(), fmt, style)
    meta, scenes = parse_pack(pack_text)
    if not scenes: raise ValueError("El pack no tiene escenas. Revisa el formato del guion.")
    for sc in scenes:
        if '{"pack"' in sc["narration"] or len(sc["narration"].split()) > 120:
            raise ValueError("El guion llego mal formado (una escena gigante o codigo interno). "
                             "No renderizo basura: vuelve a pegar el pack completo y reintenta.")
    _require_tools(cfg)
    # Cada canal en su propia carpeta: los proyectos nunca se mezclan.
    chan_dir = slugify(cfg.get("channel_id") or cfg.get("channel", ""))
    proj = ROOT / "output" / chan_dir / slugify(meta["title"]) if chan_dir \
        else ROOT / "output" / slugify(meta["title"])
    (proj / "scenes").mkdir(parents=True, exist_ok=True)
    state_path = proj / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    log(f"Proyecto: {meta['title']}  ({len(scenes)} escenas)")
    timings, t = [], 0.0
    for i, scene in enumerate(scenes):
        wav = proj / "scenes" / f"{i:03d}.wav"
        png = proj / "scenes" / f"{i:03d}.png"
        mp4 = proj / "scenes" / f"{i:03d}.mp4"
        # Un intento anterior interrumpido puede dejar archivos a medias;
        # reutilizarlos rompe el video para siempre. Se validan y, si
        # estan danados, se rehace solo esa pieza.
        for path, valid in ((wav, _valid_wav), (png, _valid_png)):
            if path.exists() and not valid(path):
                log(f"  Escena {i+1}: archivo anterior danado, lo rehago.")
                path.unlink(); mp4.unlink(missing_ok=True)
        if mp4.exists() and not _valid_mp4(cfg, mp4):
            log(f"  Escena {i+1}: video anterior danado, lo rehago.")
            mp4.unlink()
        if not wav.exists():
            log(f"  Escena {i+1}/{len(scenes)}: voz...")
            make_voice(cfg, scene["narration"], wav)
        if not png.exists():
            log(f"  Escena {i+1}/{len(scenes)}: imagen ({make_image(cfg, scene, png, i)})")
        dur = duration(cfg, wav) + 0.4
        if not mp4.exists():
            frames = max(1, int(dur * cfg["fps"]))
            zoom = cfg.get("zoom", 0.0008)
            vf = (f"scale={cfg['width']*2}:{cfg['height']*2},"
                  f"zoompan=z='min(zoom+{zoom},1.12)':d={frames}:"
                  f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                  f"s={cfg['width']}x{cfg['height']}:fps={cfg['fps']},format=yuv420p")
            run([cfg["ffmpeg_path"], "-y", "-loop", "1", "-i", str(png),
                 "-i", str(wav), "-vf", vf, "-af", "apad=pad_dur=0.4",
                 "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "medium",
                 "-c:a", "aac", "-ar", "44100", str(mp4)])
        timings.append((t, t + dur, scene["narration"])); t += dur
        state[f"scene_{i}"] = "ok"; state_path.write_text(json.dumps(state, indent=2))
    # Subtitulos
    srt = proj / "subtitles.srt"
    srt.write_text("\n".join(
        f"{n+1}\n{srt_time(a)} --> {srt_time(b)}\n{txt}\n"
        for n, (a, b, txt) in enumerate(timings)), encoding="utf-8")
    # Union de escenas
    lst = proj / "concat.txt"
    lst.write_text("\n".join(f"file 'scenes/{i:03d}.mp4'" for i in range(len(scenes))))
    joined = proj / "joined.mp4"
    run([cfg["ffmpeg_path"], "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", str(joined)])
    # Musica + subtitulos quemados
    final = proj / "video-final.mp4"
    music = cfg["music_file"] and Path(cfg["music_file"]).exists()
    inputs = ["-i", str(joined)] + (["-stream_loop", "-1", "-i", cfg["music_file"]] if music else [])
    filt = []
    if music:
        filt.append(f"[1:a]volume={cfg['music_volume']}[mus];"
                    f"[0:a][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]")
    if cfg["burn_subtitles"]:
        srt_esc = str(srt).replace("\\", "/").replace(":", "\\:")
        filt.append(f"[0:v]subtitles='{srt_esc}':force_style="
                    f"'FontSize={cfg.get('subtitle_size', 22)},PrimaryColour=&HFFFFFF,OutlineColour=&H000000,"
                    f"BorderStyle=1,Outline=2,Alignment=2,MarginV=36'[vout]")
    if filt:
        cmd = [cfg["ffmpeg_path"], "-y"] + inputs + ["-filter_complex", ";".join(filt)]
        cmd += ["-map", "[vout]" if cfg["burn_subtitles"] else "0:v",
                "-map", "[aout]" if music else "0:a",
                "-c:v", "libx264", "-preset", "medium", "-c:a", "aac",
                "-shortest", str(final)]
        try:
            run(cmd)
        except Exception as e:
            # Nunca perder el video completo por el ultimo paso: si el
            # filtro de subtitulos/musica falla, entrega el video unido
            # y los subtitulos quedan en subtitles.srt para YouTube.
            log(f"  [aviso] El paso final con subtitulos/musica fallo ({e}); "
                "entrego el video sin subtitulos quemados, el .srt va aparte.")
            shutil.copy(joined, final)
    else:
        shutil.copy(joined, final)
    # Miniatura + metadatos
    thumb_src = proj / "scenes" / "000.png"
    if thumb_src.exists():
        from PIL import Image
        Image.open(thumb_src).convert("RGB").resize(tuple(cfg.get("thumb_size",(1280,720)))).save(proj / "miniatura.jpg")
    (proj / "publicar.txt").write_text(
        f"CANAL:\n{cfg.get('channel', '')}\n\nTITULO:\n{meta['title']}\n\nTEXTO MINIATURA:\n{meta['thumbnail_text']}\n\n"
        f"DESCRIPCION:\n{meta['description']}\n\nTAGS:\n{meta['tags']}\n", encoding="utf-8")
    log(f"LISTO: {final}  ({t/60:.1f} min)")
    return proj


def _comfyui_image_provider(cfg, scene, out_png, idx):
    """Proveedor de imagenes real: ComfyUI/FLUX local (comfyui.py).
    Devuelve la fuente real o None si no hay workflow configurado;
    en produccion pipeline pausa con error claro, nunca rellena."""
    if not cfg.get("comfyui_workflow"):
        return None
    import comfyui as comfyui_mod
    try:
        import render as render_mod
        lock_ctx = render_mod.heavy_job()
    except Exception:
        import contextlib as _ctx
        lock_ctx = _ctx.nullcontext()
    with lock_ctx:
        result = comfyui_mod.generate_image(
            cfg, scene.get("prompt", ""), out_png, seed=1000 + idx,
            width=cfg.get("width", 1920), height=cfg.get("height", 1080))
    if isinstance(result, dict):
        return result.get("source", "comfyui")
    return "comfyui"


def build(pack_text, cfg=None, log=print, fmt="long", style="stickman"):
    """Construye un video desde un pack. Fase 1: pipeline con guardas de
    produccion, checkpoints y reanudacion; si los modulos nuevos no estan
    (instalacion puente), usa el motor anterior sin romper nada."""
    cfg = cfg or load_config()
    try:
        import pipeline
    except Exception:
        return _legacy_build(pack_text, cfg, log=log, fmt=fmt, style=style)
    return pipeline.build_compat(
        pack_text, cfg, log=log, fmt=fmt, style=style,
        image_provider=_comfyui_image_provider)


def comfyui_discover(cfg=None):
    """Lista los modelos reales instalados (FLUX, Wan, etc.) y guarda
    reporte-comfyui.txt para enviarselo a Milo."""
    cfg = cfg or load_config()
    try:
        import comfyui as comfyui_mod
        info = comfyui_mod.discover(cfg)
        if isinstance(info, dict) and info.get("report_text"):
            return info["report_text"]
        if isinstance(info, str):
            return info
    except Exception:
        pass  # respaldo: deteccion anterior, abajo
    base = cfg["comfyui_url"].rstrip("/")
    lines = [f"ComfyUI: {base}"]
    try:
        stats = json.loads(urllib.request.urlopen(base + "/system_stats", timeout=5).read())
        dev = (stats.get("devices") or [{}])[0]
        lines.append(f"GPU: {dev.get('name','?')}  VRAM total: {round(dev.get('vram_total',0)/1e9,1)} GB")
    except Exception as e:
        lines.append(f"ComfyUI NO responde ({e}). Abre OmniTube primero y reintenta.")
        (ROOT / "reporte-comfyui.txt").write_text("\n".join(lines), encoding="utf-8")
        return "\n".join(lines)
    for kind in ("checkpoints", "diffusion_models", "unet", "clip", "text_encoders", "vae", "loras"):
        try:
            models = json.loads(urllib.request.urlopen(f"{base}/models/{kind}", timeout=5).read())
            if models:
                lines.append(f"\n[{kind}]")
                lines += [f"  - {m}" for m in models]
        except Exception:
            pass
    (ROOT / "reporte-comfyui.txt").write_text("\n".join(lines), encoding="utf-8")
    lines.append("\nReporte guardado en reporte-comfyui.txt (en la carpeta de CreatorTube). Enviaselo a Milo.")
    return "\n".join(lines)

def process_queue(cfg=None):
    cfg = cfg or load_config()
    q = ROOT / "queue"; q.mkdir(exist_ok=True)
    packs = sorted(q.glob("*.md")) + sorted(q.glob("*.txt"))
    if not packs: print("Cola vacia. Pon packs .md en la carpeta queue/"); return
    for p in packs:
        try:
            build(p.read_text(encoding="utf-8"), cfg)
            p.rename(q / f"{p.stem}.hecho{p.suffix}")
        except Exception as e:
            print(f"[error] {p.name}: {e}")
            p.rename(q / f"{p.stem}.error{p.suffix}")

def preflight(cfg=None):
    """Diagnostico: revisa todo ANTES de crear, en espanol claro."""
    cfg = cfg or load_config()
    lines, ok = [], True
    def check(name, good, fix=""):
        nonlocal ok
        lines.append(f"{'✅' if good else '❌'} {name}" + ("" if good else f"  -> {fix}"))
        ok = ok and good
    check(f"Python {sys.version.split()[0]}", True)
    check("FFmpeg (montaje de video)",
          bool(Path(cfg["ffmpeg_path"]).exists() or shutil.which(cfg["ffmpeg_path"])),
          "corre 1-INSTALAR.bat (lo instala solo) o manda captura a Milo")
    try:
        import PIL; check(f"Pillow {PIL.__version__} (imagenes)", True)
    except Exception:
        check("Pillow (imagenes)", False, "corre 1-INSTALAR.bat")
    check("Voz edge-tts (gratis)",
          bool(importlib.util.find_spec("edge_tts") or shutil.which("edge-tts")),
          "corre 1-INSTALAR.bat; sin el usa la voz de Windows")
    try:
        import yt_dlp; check("yt-dlp (investigacion de nichos)", True)
    except Exception:
        check("yt-dlp (investigacion de nichos)", bool(shutil.which("yt-dlp")),
              "corre 1-INSTALAR.bat")
    try:
        urllib.request.urlopen(cfg["comfyui_url"] + "/system_stats", timeout=3)
        lines.append("✅ ComfyUI responde (imagenes con tu RTX 3060)")
    except Exception:
        lines.append("⚠️ ComfyUI no responde: se usan imagenes stickman de respaldo. "
                     "Abre OmniTube/ComfyUI para imagenes IA.")
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3)
        lines.append("✅ Ollama responde (guiones automaticos locales)")
    except Exception:
        lines.append("⚠️ Ollama no esta instalado: los guiones los entrega Milo en packs.")
    try:
        import providers
        a = providers.api_cfg(cfg)
        for name, key in [("Claude (guion)", "claude_key"),
                          ("ElevenLabs (voz)", "elevenlabs_key"),
                          ("WaveSpeed (imagen)", "wavespeed_key"),
                          ("Higgsfield (clips)", "higgsfield_key")]:
            lines.append(f"{'✅' if a.get(key) else '⚠️'} API {name}: " +
                         ("clave puesta" if a.get(key) else "sin clave, se usa ruta gratis"))
        for mode in ("barato", "pro"):
            e = providers.estimate(10, 60, mode)
            lines.append(f"💵 Video 10 min modo {mode}: ~${e['total']} "
                         f"(guion ${e['guion_claude']}, voz ${e['voz']}, "
                         f"imagenes ${e['imagenes']}, clips ${e['clips_video']})")
    except Exception as e:
        lines.append(f"⚠️ Proveedores API no disponibles: {e}")
    lines.append("")
    lines.append("TODO LISTO para crear videos." if ok else
                 "Falta lo marcado con ❌. Corre 1-INSTALAR.bat y vuelve a revisar.")
    return "\n".join(lines)

DEMO_PACK = """Title: Why Mr. Taro Never Pays Interest
Thumbnail text: STOP PAYING INTEREST
Description: A short demo made with CreatorTube.
Tags: money, credit cards, personal finance

# The Problem
[IMG: Mr. Taro shocked looking at a giant credit card bill] Every month, millions of people pay interest on money they already spent.
[IMG: Mr. Taro emptying his wallet into a bank] That interest does not buy food. It does not pay rent. It just disappears.
# The Fix
[IMG: Mr. Taro smiling, holding a simple budget notebook] The fix is boring, and that is why it works. Pay the full balance, every single month.
"""

# ---------- Interfaz web local ----------
LOG = []
def ui_log(msg):
    LOG.append(str(msg)); print(msg)

PAGE = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>CreatorTube</title><style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,sans-serif;color:#eef2ff;
background:radial-gradient(900px 500px at 85% -10%,rgba(124,58,237,.35),transparent),
radial-gradient(800px 500px at -10% 110%,rgba(34,211,238,.25),transparent),#070b1a;min-height:100vh}
.layout{display:flex;min-height:100vh}
aside{width:230px;padding:22px 14px;background:rgba(13,18,40,.72);backdrop-filter:blur(14px);
border-right:1px solid rgba(103,232,249,.18)}
.logo{font-size:24px;font-weight:800;letter-spacing:.5px;padding:4px 10px 18px}
.logo span{background:linear-gradient(90deg,#22d3ee,#a78bfa);-webkit-background-clip:text;color:transparent}
nav button{display:block;width:100%;text-align:left;margin:6px 0;padding:13px 16px;border-radius:16px;
border:1px solid transparent;background:transparent;color:#c7d2fe;font-size:16px;cursor:pointer}
nav button:hover{background:rgba(56,189,248,.12)}
nav button.on{background:linear-gradient(90deg,rgba(34,211,238,.22),rgba(167,139,250,.22));
border-color:rgba(103,232,249,.45);color:#fff;box-shadow:0 0 18px rgba(34,211,238,.25)}
main{flex:1;padding:26px;max-width:980px;margin:0 auto;width:100%}
.top{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}
h1{margin:0;font-size:30px}.sub{color:#a5b4fc;margin:6px 0 20px}
.card{background:rgba(17,24,54,.66);border:1px solid rgba(103,232,249,.22);border-radius:24px;
padding:22px;margin:18px 0;backdrop-filter:blur(12px);box-shadow:0 18px 50px rgba(0,0,0,.35)}
.card h2{margin-top:0}
textarea{width:100%;height:300px;background:rgba(7,11,26,.8);color:#fff;border:1px solid rgba(103,232,249,.3);
border-radius:18px;padding:14px;font-size:15px}
input,select{padding:12px;border-radius:14px;border:1px solid rgba(103,232,249,.3);
background:rgba(7,11,26,.85);color:#fff;font-size:15px}
button.go{background:linear-gradient(90deg,#06b6d4,#8b5cf6);border:0;color:#fff;padding:15px 30px;
font-size:18px;font-weight:800;border-radius:18px;cursor:pointer;box-shadow:0 0 24px rgba(56,189,248,.45)}
button.ghost{background:rgba(17,24,54,.8);color:#67e8f9;border:1px solid rgba(103,232,249,.5);
padding:11px 18px;font-size:15px;border-radius:16px;cursor:pointer}
pre{background:rgba(4,7,18,.85);border:1px solid rgba(103,232,249,.18);padding:16px;border-radius:18px;
white-space:pre-wrap;min-height:110px;color:#dbeafe}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:12px 0}
.sec{display:none}.sec.on{display:block}
.pill{display:inline-block;padding:6px 14px;border-radius:999px;border:1px solid rgba(103,232,249,.4);
color:#a5f3fc;margin:4px 4px 4px 0;font-size:14px}
</style></head><body><div class="layout">
<aside><div class="logo">🎬 Creation<span>Tube</span></div><nav>
<button class="on" onclick="show('crear',this)">🎬 Crear video</button>
<button onclick="show('canales',this);loadChannels()">📺 Mis canales</button>
<button onclick="show('investigar',this)">🔎 Investigar nicho</button>
<button onclick="show('salud',this)">🩺 Salud del sistema</button>
<button onclick="show('modelos',this)">🧠 Mis modelos IA</button>
</nav><p style="color:#818cf8;font-size:13px;padding:14px 10px">Fase 1 · local en tu PC<br>RTX 3060 · $0 por video</p></aside>
<main>
<div class="top"><div><h1>Centro de mando</h1><p class="sub">Investiga, modela y crea videos completos en tu propia PC.</p></div>
<button id="upd" class="ghost" onclick="actualizar()">⬆ Revisar actualizaciones</button></div>

<section id="crear" class="sec on"><div class="card">
<h2>🎬 Crear video</h2>
<p>Pega el pack completo (título + guion con [IMG: ...] por escena). El video sale en la carpeta <b>output</b>.</p>
<div class="row"><label>Formato <select id="fmt">
<option value="long">Largo YouTube 16:9</option><option value="short">Short vertical 9:16</option>
<option value="square">Cuadrado 1:1</option></select></label>
<label>Estilo <select id="style">
<option value="stickman">Stickman Mr. Taro</option><option value="toll-tale-3d">Pueblo 3D</option>
<option value="documentary">Documental</option><option value="horror">Terror / misterio</option>
<option value="explainer">Explicativo</option><option value="kids">Infantil</option>
<option value="anime">Anime</option><option value="realistic">Realista</option>
<option value="retro">Retro / historia</option><option value="space">Espacio / ciencia</option></select></label>
<label>Idioma <select id="vlang"><option value="en">English</option>
<option value="es">Español</option></select></label>
<label>Calidad <select id="quality">
<option value="gratis">Gratis local ($0)</option>
<option value="barato">Barato API (~$0.70/video 10 min)</option>
<option value="pro">Pro API (~$4.30/video 10 min)</option></select></label></div>
<textarea id="pack" placeholder="Title: ...&#10;&#10;# Chapter&#10;[IMG: prompt] Narración..."></textarea>
<div class="row"><button class="go" onclick="go()">Crear mi video</button></div>
</div></section>

<section id="canales" class="sec"><div class="card">
<h2>📺 Mis canales</h2>
<p>Cada canal guarda su idioma, nicho, formato, estilo, voz y reglas. El canal activo manda en la pantalla de crear y sus videos salen en su propia carpeta, sin mezclarse con los demás.</p>
<div id="channel-list">Cargando tus canales...</div>
</div></section>

<section id="investigar" class="sec"><div class="card">
<h2>🔎 Investigar nicho / tendencia</h2>
<p>Busca videos reales en YouTube, detecta outliers y modela títulos al idioma destino cambiando el ángulo.</p>
<div class="row"><input id="q" style="flex:1;min-width:220px" placeholder="evolucion-humana, finanzas-personales o tema libre">
<select id="lang"><option value="es">Español</option><option value="en">English</option>
<option value="pt">Português</option></select>
<button class="go" onclick="research()">Investigar</button></div>
<span class="pill">evolucion-humana</span><span class="pill">oceano-prehistorico</span>
<span class="pill">finanzas-personales</span><span class="pill">misterios</span>
<span class="pill">espacio</span><span class="pill">historia-oscura</span>
</div></section>

<section id="salud" class="sec"><div class="card">
<h2>🩺 Salud del sistema</h2>
<p>Revisa Python, FFmpeg, voz, ComfyUI, Ollama y APIs antes de crear, con la solución en español claro si falta algo.</p>
<button class="go" onclick="diag()">Revisar mi PC</button>
</div></section>

<section id="modelos" class="sec"><div class="card">
<h2>🧠 Mis modelos IA</h2>
<p>Detecta los modelos que ya tienes instalados (FLUX, Wan, etc.). Abre OmniTube primero para encender ComfyUI.</p>
<button class="go" onclick="reporte()">Detectar mis modelos FLUX/Wan</button>
</div></section>

<pre id="log">Listo.</pre>
</main></div>
<script>
function show(id,btn){document.querySelectorAll('.sec').forEach(e=>e.classList.remove('on'));
document.getElementById(id).classList.add('on');
document.querySelectorAll('nav button').forEach(e=>e.classList.remove('on'));btn.classList.add('on');}
function poll(){setInterval(async()=>{const r=await fetch('/log');
document.getElementById('log').textContent=await r.text();},1500);}
async function diag(){document.getElementById('log').textContent='Revisando tu PC...';
const r=await fetch('/preflight');document.getElementById('log').textContent=await r.text();}
async function reporte(){document.getElementById('log').textContent='Detectando modelos en tu PC... (abre OmniTube primero)';
const r=await fetch('/reporte');document.getElementById('log').textContent=await r.text();}
async function research(){document.getElementById('log').textContent='Investigando en YouTube...';
const q=document.getElementById('q').value, lang=document.getElementById('lang').value;
await fetch('/research',{method:'POST',body:JSON.stringify({q:q,lang:lang})});poll();}
let activeChannel='';
function applyChannel(ch){activeChannel=ch.id;
document.getElementById('fmt').value=ch.fmt;document.getElementById('style').value=ch.style;
document.getElementById('vlang').value=ch.language;document.getElementById('quality').value=ch.quality;}
async function loadChannels(){const r=await fetch('/channels');const list=await r.json();
const box=document.getElementById('channel-list');box.innerHTML='';
list.forEach(ch=>{if(ch.active)applyChannel(ch);
const d=document.createElement('div');d.className='card';d.style.margin='12px 0';
d.innerHTML='<h3 style="margin:0 0 6px">'+ch.name+(ch.active?' ✅ activo':'')+'</h3>'
+'<p style="margin:4px 0;color:#a5b4fc">'+ch.niche+'</p>'
+'<span class="pill">'+(ch.language==='es'?'Español':'English')+'</span>'
+'<span class="pill">'+ch.fmt+'</span><span class="pill">'+ch.style+'</span>'
+'<span class="pill">'+ch.voice+'</span><span class="pill">'+ch.cadence+'</span>'
+'<p style="margin:8px 0">'+ch.rules+'</p>';
if(!ch.active){const b=document.createElement('button');b.className='go';
b.textContent='Usar este canal';b.onclick=async()=>{
await fetch('/channel-activate',{method:'POST',body:JSON.stringify({id:ch.id})});
loadChannels();document.getElementById('log').textContent='Canal activo: '+ch.name;};
d.appendChild(b);}box.appendChild(d);});}
async function go(){document.getElementById('log').textContent='Trabajando...';
await fetch('/build',{method:'POST',body:JSON.stringify({pack:document.getElementById('pack').value,channel:activeChannel,fmt:document.getElementById('fmt').value,style:document.getElementById('style').value,lang:document.getElementById('vlang').value,quality:document.getElementById('quality').value})});poll();}
async function actualizar(){const b=document.getElementById('upd');b.textContent='Revisando...';
const r=await fetch('/update-check');const t=await r.text();
document.getElementById('log').textContent=t;
if(t.includes('DISPONIBLE')){b.textContent='⬆ Actualizar ahora';
b.onclick=async()=>{b.textContent='Actualizando... no cierres';
const r2=await fetch('/update-apply');document.getElementById('log').textContent=await r2.text();
b.textContent='✔ Actualizado';};}
else b.textContent='⬆ Revisar actualizaciones';}
loadChannels();
</script></body></html>"""


def update_check_text():
    import updater
    cfg = load_config()
    info = updater.check(cfg.get("update_manifest_url", ""))
    if info.get("update"):
        return (f"⬆ ACTUALIZACION DISPONIBLE: version {info['version']} "
                f"(tienes {info['current']}).\n{info.get('notes','')}\n"
                "Pulsa el boton 'Actualizar ahora' arriba a la derecha.")
    return info.get("msg", "Sin novedades.")

def update_apply_text():
    import updater
    cfg = load_config()
    try:
        return updater.apply(cfg.get("update_manifest_url", ""))
    except Exception as e:
        return f"No pude actualizar ({e}). Tu version actual sigue intacta."

SESSION_TOKEN = secrets.token_urlsafe(32)
_ALLOWED_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
_ALLOWED_ORIGINS = {"http://127.0.0.1:8765", "http://localhost:8765"}

class Handler(BaseHTTPRequestHandler):
    def handle(self):
        # Si el navegador cierra/recarga a mitad de respuesta, Windows
        # lanza ConnectionAbortedError: es inofensivo, no ensuciar la consola.
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass
    def log_message(self, *a): pass

    def _guard(self):
        """A1: token + Origin/Referer + Host (anti DNS rebinding)."""
        host = self.headers.get("Host", "")
        if host not in _ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin") or self.headers.get("Referer", "")
        if origin and not any(origin.startswith(o) for o in _ALLOWED_ORIGINS):
            return False
        if self.command in ("POST", "PUT", "DELETE"):
            return secrets.compare_digest(
                self.headers.get("X-CreatorTube-Token", ""), SESSION_TOKEN)
        return True

    def _forbidden(self):
        body = b'{"error":"403","detail_es":"Peticion rechazada por seguridad."}'
        self.send_response(403)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def _api_or_web(self):
        """Interfaz nueva (web/) + API JSON (api.py). Las rutas anteriores
        (/preflight, /reporte, /build...) siguen funcionando abajo."""
        import mimetypes
        from urllib.parse import urlparse, parse_qs
        u = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length else b""
        if u.path.startswith("/api/"):
            try:
                import api as api_mod
                status, ctype, data = api_mod.handle(
                    self.command, u.path, parse_qs(u.query), body,
                    load_config())
            except Exception as e:
                status, ctype = 500, "application/json; charset=utf-8"
                data = json.dumps(
                    {"error": "error_interno",
                     "detail_es": f"Algo fallo en CreatorTube: {e}"},
                    ensure_ascii=False).encode("utf-8")
        else:
            rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (ROOT / "web" / rel).resolve()
            if (ROOT / "web").resolve() not in f.parents or not f.is_file():
                # Sin web/ (instalacion puente): interfaz anterior.
                if u.path in ("/", ""):
                    status, ctype, data = 200, "text/html; charset=utf-8", \
                        PAGE.encode("utf-8")
                else:
                    status, ctype, data = 404, "text/plain", b"no encontrado"
            else:
                status, data = 200, f.read_bytes()
                if f.name == "index.html":
                    data = data.replace(b"</head>",
                        f'<meta name="ct-token" content="{SESSION_TOKEN}"></head>'.encode())
                ctype = mimetypes.guess_type(f.name)[0] or "text/html"
                if ctype.startswith("text/") or "javascript" in ctype:
                    ctype += "; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)

    def _is_new_ui(self):
        from urllib.parse import urlparse
        path = urlparse(self.path).path
        return path.startswith("/api/") or path in (
            "/", "/index.html", "/app.css", "/app.js", "/i18n.js")

    def do_PUT(self):
        if not self._guard():
            return self._forbidden()
        self._api_or_web()

    def do_DELETE(self):
        if not self._guard():
            return self._forbidden()
        self._api_or_web()

    def do_GET(self):
        if not self._guard():
            return self._forbidden()
        if self._is_new_ui():
            return self._api_or_web()
        routes = {"/": PAGE, "/preflight": None, "/reporte": None,
                  "/update-check": None, "/update-apply": None}
        if self.path == "/":
            text = PAGE
        elif self.path == "/preflight":
            text = preflight()
        elif self.path == "/reporte":
            text = comfyui_discover()
        elif self.path == "/update-check":
            text = update_check_text()
        elif self.path == "/update-apply":
            text = update_apply_text()
        elif self.path == "/channels":
            import channels as channels_mod
            text = json.dumps(channels_mod.list_channels(), ensure_ascii=False)
        else:
            text = "\n".join(LOG[-60:])
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type",
                         "text/html; charset=utf-8" if self.path == "/" else
                         "application/json; charset=utf-8" if self.path == "/channels" else
                         "text/plain; charset=utf-8")
        self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        if not self._guard():
            return self._forbidden()
        if self._is_new_ui():
            return self._api_or_web()
        text = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8")
        if self.path == "/channel-activate":
            import channels as channels_mod
            try:
                ch = channels_mod.set_active(json.loads(text).get("id", ""))
                reply = json.dumps(ch or {}, ensure_ascii=False)
            except Exception as e:
                reply = json.dumps({"error": str(e)})
            body = reply.encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers(); self.wfile.write(body)
            return
        LOG.clear()
        def job():
            try:
                if self.path == "/research":
                    import research as research_mod
                    data = json.loads(text)
                    q = data.get("q", "").strip()
                    lang = data.get("lang", "es")
                    if q in research_mod.NICHES:
                        # Metodo Gabriel: buscar el outlier en OTRO idioma
                        # (ingles si el destino es es/pt) y modelarlo al destino.
                        source = "en" if lang != "en" else "es"
                        q = research_mod.NICHES[q][source]
                    report, _ = research_mod.scan(q, lang=lang, log=ui_log)
                    ui_log(report)
                else:
                    try:
                        data = json.loads(text)
                    except ValueError:
                        if text.lstrip().startswith("{"):
                            ui_log("ERROR: los datos llegaron danados. Recarga la pagina y reintenta; no renderice nada.")
                        else:
                            build(text, log=ui_log)
                    else:
                        import channels as channels_mod
                        cfg, ch = channels_mod.apply_to_cfg(
                            load_config(), data.get("channel") or None)
                        # Lo que Freddy elija en pantalla manda sobre el perfil.
                        cfg["language"] = data.get("lang", ch["language"])
                        cfg["quality"] = data.get("quality", ch["quality"])
                        ui_log(f"Canal: {ch['name']}")
                        build(data.get("pack", ""), cfg, log=ui_log,
                              fmt=data.get("fmt", ch["fmt"]),
                              style=data.get("style", ch["style"]))
            except Exception as e: ui_log(f"ERROR: {e}")
        threading.Thread(target=job, daemon=True).start()
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")


def _start_update_checks():
    """Revision de actualizaciones al arrancar y periodica (configurable).
    Solo avisa; descargar/instalar automatico solo si Freddy lo activo
    en Ajustes (apagado por defecto)."""
    def _check_once():
        try:
            import updater
            cfg = load_config()
            settings = updater.load_settings()
            info = updater.check(cfg.get("update_manifest_url", ""))
            if info.get("update"):
                updater._save_state({"available": info.get("version")})
                ui_log(f"Actualizacion disponible: {info.get('version')} "
                       f"(tienes {info.get('current')}). Abre Sistema > "
                       f"Actualizaciones para instalarla en un clic.")
                try:
                    import store
                    store.log_event("", "update_available",
                                    f"Actualizacion disponible: "
                                    f"{info.get('version')}")
                except Exception:
                    pass
                if settings.get("auto_install"):
                    ui_log("Instalacion automatica activada por ti: "
                           "actualizando...")
                    ui_log(updater.apply(cfg.get("update_manifest_url", "")))
            else:
                updater._save_state({"available": None})
        except Exception:
            pass  # sin internet no pasa nada; se reintenta luego
    def _loop():
        try:
            import updater
            settings = updater.load_settings()
        except Exception:
            settings = {}
        if settings.get("check_on_startup", True):
            _check_once()
        while True:
            time.sleep(3600)
            try:
                import updater
                if updater.should_check(updater.load_settings()):
                    _check_once()
            except Exception:
                pass
    threading.Thread(target=_loop, daemon=True).start()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "serve":
        try:
            server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
        except OSError:
            print("CreatorTube ya esta abierto en otra ventana.")
            print("Abre http://127.0.0.1:8765 en tu navegador, o cierra la otra ventana negra y vuelve a correr 2-ABRIR.bat")
            webbrowser.open("http://127.0.0.1:8765")
            sys.exit(0)
        print("CreatorTube abierto en tu navegador: http://127.0.0.1:8765")
        print("Deja esta ventana abierta mientras creas videos. Ctrl+C para cerrar.")
        # Abrir el navegador DESPUES de que el servidor ya escucha,
        # para que nunca salga "no se puede conectar".
        threading.Timer(0.8, lambda: webbrowser.open("http://127.0.0.1:8765")).start()
        _start_update_checks()
        server.serve_forever()
    elif cmd == "build":
        build(Path(sys.argv[2]).read_text(encoding="utf-8"))
    elif cmd == "queue":
        process_queue()
    elif cmd == "preflight":
        print(preflight())
    elif cmd == "demo-short":
        cfg = load_config(); cfg["voice_engine"] = "demo"; cfg["comfyui_workflow"] = ""
        cfg["mode"] = "diagnostic"  # demo = diagnostico etiquetado, nunca produccion
        build(DEMO_PACK, cfg, fmt="short", style="documentary")
    elif cmd == "demo":
        cfg = load_config(); cfg["voice_engine"] = "demo"; cfg["comfyui_workflow"] = ""
        cfg["mode"] = "diagnostic"
        build(DEMO_PACK, cfg)
    else:
        print(__doc__)
