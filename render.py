"""Render FFmpeg de CreatorTube (Fase 1).

- Detecta encoders de verdad: libx264 siempre; h264_nvenc se PRUEBA con
  un encode minimo (estar listado no significa usable sin GPU/driver).
- Perfiles quality/balanced/fast, formatos 16:9 / 9:16 / 1:1.
- Escena con Ken Burns (zoompan) identico al build historico en CPU.
- Subtitulos quemados con estilo, musica mezclada, loudnorm opcional.
- Progreso desde ffmpeg -progress, cancelacion, y un candado global:
  un solo trabajo pesado a la vez (la RTX 3060 no se satura).
"""
import json
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

_HEAVY_LOCK = threading.Lock()
_ENCODER_CACHE = {}

FORMATS = {
    "long": {"width": 1920, "height": 1080, "label": "Largo YouTube 16:9"},
    "short": {"width": 1080, "height": 1920, "label": "Short vertical 9:16"},
    "square": {"width": 1080, "height": 1080, "label": "Cuadrado 1:1"},
    "1920x1080": {"width": 1920, "height": 1080, "label": "1920x1080"},
    "1080x1920": {"width": 1080, "height": 1920, "label": "1080x1920"},
    "1080x1080": {"width": 1080, "height": 1080, "label": "1080x1080"},
}

# preset/crf x264 y preset/cq nvenc por perfil. balanced = historico
# (preset medium) para no bajar la calidad del camino CPU actual.
PROFILES = {
    "quality": {"x264_preset": "slow", "x264_crf": 18,
                "nvenc_preset": "p6", "nvenc_cq": 19},
    "balanced": {"x264_preset": "medium", "x264_crf": 20,
                 "nvenc_preset": "p5", "nvenc_cq": 21},
    "fast": {"x264_preset": "veryfast", "x264_crf": 23,
             "nvenc_preset": "p3", "nvenc_cq": 24},
}

DEFAULT_SUBTITLE_STYLE = {
    "font_size": 22, "primary_color": "#FFFFFF", "outline_color": "#000000",
    "outline": 2, "border_style": 1, "alignment": 2, "margin_v": 36,
    "font_name": "",
}


class RenderError(RuntimeError):
    """Error de render en espanol claro."""


class RenderCancelled(RenderError):
    pass


def resolve_ffmpeg(cfg=None):
    cfg = cfg or {}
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


def resolve_ffprobe(cfg=None):
    cfg = cfg or {}
    p = cfg.get("ffprobe_path", "ffprobe")
    if p and (Path(p).exists() or shutil.which(p)):
        return p
    # ffprobe suele venir junto a ffmpeg (imageio solo trae ffmpeg).
    ff = resolve_ffmpeg(cfg)
    sibling = Path(ff).with_name("ffprobe.exe" if str(ff).endswith(".exe")
                                  else "ffprobe")
    if sibling.exists():
        return str(sibling)
    return p or "ffprobe"


def require_ffmpeg(cfg=None):
    ff = resolve_ffmpeg(cfg)
    if not ff or not (Path(ff).exists() or shutil.which(ff)):
        raise RenderError(
            "Falta FFmpeg (el motor que monta el video). Cierra "
            "CreatorTube, corre 1-INSTALAR.bat, espera a que termine y "
            "abre de nuevo con 2-ABRIR.bat.")
    return ff


def _listed_encoders(ffmpeg):
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-encoders"],
                           capture_output=True, text=True, timeout=30)
        return set(re.findall(r"^\s*[VAS.][\w.]{5}\s+(\S+)", r.stdout, re.M))
    except Exception:
        return set()


def _probe_encoder(ffmpeg, encoder):
    """Encode real de 0.2 s. Listado != usable (sin GPU, nvenc falla)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "probe.mp4"
        cmd = [ffmpeg, "-y", "-f", "lavfi",
               "-i", "color=c=black:s=256x144:r=30:d=0.2",
               "-c:v", encoder, "-pix_fmt", "yuv420p", str(out)]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except Exception as e:
            return False, str(e)[-300:]
        if r.returncode == 0 and out.exists() and out.stat().st_size > 0:
            return True, "encode de prueba OK"
        tail = (r.stderr or "").strip().splitlines()
        return False, (tail[-1][:300] if tail else "encode de prueba fallo")


def detect_encoders(cfg=None, probe=True, use_cache=True):
    """{libx264:{listed,usable,detail}, h264_nvenc:{...}, preferred}.
    preferred = 'h264_nvenc' solo si el encode de prueba paso de verdad;
    si no, 'libx264'. En una maquina sin NVIDIA reporta nvenc no usable,
    aunque ffmpeg lo liste."""
    ffmpeg = resolve_ffmpeg(cfg)
    if use_cache and ffmpeg in _ENCODER_CACHE:
        return dict(_ENCODER_CACHE[ffmpeg])
    listed = _listed_encoders(ffmpeg)
    result = {}
    for encoder in ("libx264", "h264_nvenc"):
        is_listed = encoder in listed
        if not is_listed:
            result[encoder] = {"listed": False, "usable": False,
                               "detail": "no aparece en ffmpeg -encoders"}
        elif probe:
            usable, detail = _probe_encoder(ffmpeg, encoder)
            result[encoder] = {"listed": True, "usable": usable,
                               "detail": detail}
        else:
            result[encoder] = {"listed": True, "usable": None,
                               "detail": "sin probar"}
    result["preferred"] = ("h264_nvenc" if result["h264_nvenc"]["usable"]
                           else "libx264")
    if use_cache:
        _ENCODER_CACHE[ffmpeg] = dict(result)
    return result


def encoder_args(cfg=None, profile="balanced", encoder="auto"):
    """Argumentos de encoder segun perfil. auto = nvenc si de verdad
    funciona, si no libx264 (misma calidad historica en CPU)."""
    prof = PROFILES.get(profile, PROFILES["balanced"])
    chosen = encoder
    if chosen in (None, "auto", ""):
        chosen = detect_encoders(cfg)["preferred"]
    if chosen == "h264_nvenc":
        return chosen, ["-c:v", "h264_nvenc", "-preset", prof["nvenc_preset"],
                        "-cq", str(prof["nvenc_cq"]), "-b:v", "0"]
    return "libx264", ["-c:v", "libx264", "-preset", prof["x264_preset"],
                       "-crf", str(prof["x264_crf"])]


def is_busy():
    return _HEAVY_LOCK.locked()


class heavy_job:
    """Un solo trabajo pesado (render/ComfyUI) a la vez. Espera su turno;
    si cancel_event se activa mientras espera, lanza RenderCancelled."""

    def __init__(self, cancel_event=None, log=None):
        self.cancel_event = cancel_event
        self.log = log

    def __enter__(self):
        waited = False
        while not _HEAVY_LOCK.acquire(timeout=0.5):
            if self.cancel_event is not None and hasattr(self.cancel_event,"is_set") and self.cancel_event.is_set():
                raise RenderCancelled("Trabajo cancelado mientras esperaba "
                                      "su turno de render.")
            if not waited and self.log:
                self.log("  Esperando turno: hay otro trabajo pesado en curso...")
            waited = True
        return self

    def __exit__(self, *exc):
        _HEAVY_LOCK.release()
        return False


def run_ffmpeg(cmd, total_duration_s=None, on_progress=None,
               cancel_event=None, log=None):
    """Corre ffmpeg leyendo -progress. on_progress(porcentaje 0-100).
    Cancelacion: termina el proceso y lanza RenderCancelled."""
    full = [cmd[0], "-hide_banner", "-nostats", "-progress", "pipe:1"] + \
        list(cmd[1:])
    proc = subprocess.Popen(full, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    stderr_lines = []

    def _drain_stderr():
        for line in proc.stderr:
            stderr_lines.append(line)

    thread = threading.Thread(target=_drain_stderr, daemon=True)
    thread.start()
    try:
        for line in proc.stdout:
            if cancel_event is not None and hasattr(cancel_event,"is_set") and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise RenderCancelled("Render cancelado por el usuario. "
                                      "Las escenas terminadas quedan guardadas.")
            if on_progress and total_duration_s:
                m = re.match(r"out_time_ms=(\d+)", line.strip())
                if m:
                    pct = min(100.0, int(m.group(1)) / 1e6
                              / total_duration_s * 100.0)
                    on_progress(round(pct, 1))
        proc.wait()
    finally:
        thread.join(timeout=2)
        for pipe in (proc.stdout, proc.stderr):
            try:
                if pipe:
                    pipe.close()
            except Exception:
                pass
    if proc.returncode != 0:
        tail = "".join(stderr_lines)[-1500:]
        raise RenderError(f"FFmpeg fallo al renderizar:\n{tail}")
    if on_progress:
        on_progress(100.0)
    return proc.returncode


def srt_time(t):
    total_ms = int(round(max(0.0, float(t)) * 1000))
    h, rem_ms = divmod(total_ms, 3600000)
    m, rem_ms = divmod(rem_ms, 60000)
    s, ms = divmod(rem_ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def make_srt(timings):
    """timings: [(inicio, fin, texto)] -> texto SRT."""
    return "\n".join(
        f"{n + 1}\n{srt_time(a)} --> {srt_time(b)}\n{txt}\n"
        for n, (a, b, txt) in enumerate(timings))


def _ass_color(hex_color, default="&HFFFFFF"):
    """#RRGGBB -> &HBBGGRR (formato ASS). Acepta ya-ASS tal cual."""
    if not hex_color:
        return default
    text = str(hex_color).strip()
    if text.startswith("&H"):
        return text
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", text)
    if not m:
        return default
    rr, gg, bb = m.group(1)[0:2], m.group(1)[2:4], m.group(1)[4:6]
    return f"&H{bb}{gg}{rr}".upper()


def subtitle_filter(srt_path, style=None):
    """Filtro subtitles= con estilo (tamano, colores, borde, margen,
    alineacion 1-9 estilo ASS)."""
    st = dict(DEFAULT_SUBTITLE_STYLE)
    if style:
        st.update({k: v for k, v in style.items() if v is not None})
    srt_esc = str(srt_path).replace("\\", "/").replace(":", "\\:") \
        .replace("'", "\\'")
    parts = [f"FontSize={st['font_size']}",
             f"PrimaryColour={_ass_color(st['primary_color'])}",
             f"OutlineColour={_ass_color(st['outline_color'], '&H000000')}",
             f"BorderStyle={st['border_style']}",
             f"Outline={st['outline']}",
             f"Alignment={st['alignment']}",
             f"MarginV={st['margin_v']}"]
    if st.get("font_name"):
        parts.insert(0, f"FontName={st['font_name']}")
    return f"subtitles='{srt_esc}':force_style='{','.join(parts)}'"


def render_scene(cfg, image_path, audio_path, out_mp4, duration_s,
                 zoom=None, profile="balanced", encoder="auto",
                 on_progress=None, cancel_event=None, log=None):
    """Una escena: imagen con Ken Burns + voz (+0.4 s de respiro).
    Mismo zoompan historico; solo cambia el encoder si NVENC funciona."""
    cfg = cfg or {}
    ffmpeg = require_ffmpeg(cfg)
    width = int(cfg.get("width", 1920)); height = int(cfg.get("height", 1080))
    fps = int(cfg.get("fps", 30))
    zoom = cfg.get("zoom", 0.0008) if zoom is None else zoom
    frames = max(1, int(duration_s * fps))
    vf = (f"scale={width * 2}:{height * 2},"
          f"zoompan=z='min(zoom+{zoom},1.12)':d={frames}:"
          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
          f"s={width}x{height}:fps={fps},format=yuv420p")
    chosen, enc_args = encoder_args(cfg, profile, encoder)
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with heavy_job(cancel_event, log):
        run_ffmpeg([ffmpeg, "-y", "-loop", "1", "-i", str(image_path),
                    "-i", str(audio_path), "-vf", vf,
                    "-af", "apad=pad_dur=0.4", "-t", f"{duration_s:.2f}"]
                   + enc_args + ["-c:a", "aac", "-ar", "44100", str(out_mp4)],
                   total_duration_s=duration_s, on_progress=on_progress,
                   cancel_event=cancel_event, log=log)
    return {"path": str(out_mp4), "encoder": chosen, "duration_s": duration_s}


def concat_scenes(cfg, scene_mp4s, out_mp4, list_path=None,
                  cancel_event=None, log=None):
    """Une las escenas sin recodificar (concat demuxer, -c copy)."""
    ffmpeg = require_ffmpeg(cfg)
    out_mp4 = Path(out_mp4)
    list_path = Path(list_path) if list_path else out_mp4.with_name("concat.txt")
    list_path.write_text(
        "\n".join(f"file '{Path(p).resolve().as_posix()}'"
                  for p in scene_mp4s), encoding="utf-8")
    with heavy_job(cancel_event, log):
        run_ffmpeg([ffmpeg, "-y", "-f", "concat", "-safe", "0",
                    "-i", str(list_path), "-c", "copy", str(out_mp4)],
                   cancel_event=cancel_event, log=log)
    return {"path": str(out_mp4)}


def final_render(cfg, joined_mp4, out_mp4, srt_path=None,
                 burn_subtitles=True, subtitle_style=None, music_file="",
                 music_volume=0.08, loudnorm=False, profile="balanced",
                 encoder="auto", total_duration_s=None, on_progress=None,
                 cancel_event=None, log=None):
    """Paso final: subtitulos quemados + musica bajita + loudnorm opcional.
    Devuelve {path, encoder, burned, music}. Si no hay nada que aplicar,
    copia el unido (como el build historico)."""
    import shutil as _shutil
    cfg = cfg or {}
    ffmpeg = require_ffmpeg(cfg)
    music = bool(music_file and Path(music_file).exists())
    burn = bool(burn_subtitles and srt_path and Path(srt_path).exists())
    if not music and not burn and not loudnorm:
        _shutil.copy(joined_mp4, out_mp4)
        return {"path": str(out_mp4), "encoder": "copy", "burned": False,
                "music": False}
    inputs = ["-i", str(joined_mp4)]
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music_file)]
    filt = []
    audio_label = "0:a"
    if music:
        filt.append(f"[1:a]volume={music_volume}[mus];"
                    "[0:a][mus]amix=inputs=2:duration=first:"
                    "dropout_transition=2[amix]")
        audio_label = "[amix]"
    if loudnorm:
        filt.append(f"{audio_label}loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        audio_label = "[aout]"
    if burn:
        style = dict(subtitle_style or {})
        if "font_size" not in style and cfg.get("subtitle_size"):
            style["font_size"] = cfg["subtitle_size"]
        filt.append(f"[0:v]{subtitle_filter(srt_path, style)}[vout]")
    chosen, enc_args = encoder_args(cfg, profile, encoder)
    cmd = [ffmpeg, "-y"] + inputs + ["-filter_complex", ";".join(filt),
                                     "-map", "[vout]" if burn else "0:v",
                                     "-map", audio_label] + enc_args + \
        ["-c:a", "aac", "-shortest", str(out_mp4)]
    with heavy_job(cancel_event, log):
        run_ffmpeg(cmd, total_duration_s=total_duration_s,
                   on_progress=on_progress, cancel_event=cancel_event,
                   log=log)
    return {"path": str(out_mp4), "encoder": chosen, "burned": burn,
            "music": music}


def probe_media(cfg, path):
    """ffprobe JSON normalizado: {duration_s, width, height, fps,
    has_video, has_audio, video_codec, audio_codec}. Sin ffprobe, cae a
    parsear ffmpeg -i (duracion y resolucion basicas)."""
    cfg = cfg or {}
    path = str(path)
    probe = resolve_ffprobe(cfg)
    if probe and (Path(probe).exists() or shutil.which(probe)):
        r = subprocess.run(
            [probe, "-v", "error", "-show_streams", "-show_format",
             "-of", "json", path], capture_output=True, text=True)
        try:
            data = json.loads(r.stdout)
        except Exception:
            data = {}
        if data:
            video = next((s for s in data.get("streams", [])
                          if s.get("codec_type") == "video"), {})
            audio = next((s for s in data.get("streams", [])
                          if s.get("codec_type") == "audio"), {})
            fps = 0.0
            rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or ""
            if "/" in str(rate):
                num, den = str(rate).split("/", 1)
                fps = float(num) / float(den) if float(den) else 0.0
            duration = float((data.get("format") or {}).get("duration") or 0)
            return {"duration_s": duration,
                    "width": int(video.get("width") or 0),
                    "height": int(video.get("height") or 0),
                    "fps": round(fps, 3),
                    "has_video": bool(video), "has_audio": bool(audio),
                    "video_codec": video.get("codec_name", ""),
                    "audio_codec": audio.get("codec_name", "")}
    # Respaldo sin ffprobe.
    r = subprocess.run([resolve_ffmpeg(cfg), "-i", path],
                       capture_output=True, text=True)
    text = r.stderr
    dur = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", text)
    res = re.search(r"Video:.*?(\d{3,5})x(\d{3,5})", text)
    fps_m = re.search(r"([\d.]+) fps", text)
    return {"duration_s": (int(dur.group(1)) * 3600 + int(dur.group(2)) * 60
                           + float(dur.group(3))) if dur else 0.0,
            "width": int(res.group(1)) if res else 0,
            "height": int(res.group(2)) if res else 0,
            "fps": float(fps_m.group(1)) if fps_m else 0.0,
            "has_video": "Video:" in text, "has_audio": "Audio:" in text,
            "video_codec": "", "audio_codec": ""}
