"""Voz (TTS) de CreatorTube (Fase 1).

Motores: edge (edge-tts, gratis, necesita internet), piper (local, si
esta configurado), windows (System.Speech, solo Windows), elevenlabs
(SOLO si apis.enabled=true + clave + modo barato/pro; por defecto jamas
se dispara) y demo-tone (tono sine, SOLO modo diagnostico etiquetado).

En produccion, si no hay motor real disponible, error claro en espanol.
Nunca se sustituye la voz por un tono en silencio.
"""
import contextlib
import importlib.util
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

import guards

ENGINES = ("edge", "piper", "windows", "elevenlabs", "demo-tone")
_TONE_ALIASES = {"demo", "tone", "sine", "tono"}

# Voces edge conocidas (nombres reales del servicio edge-tts).
EDGE_VOICES = {
    "en": [
        {"id": "en-US-ChristopherNeural", "label": "Christopher (ingles, masculino)", "engine": "edge"},
        {"id": "en-US-EricNeural", "label": "Eric (ingles, masculino)", "engine": "edge"},
        {"id": "en-US-GuyNeural", "label": "Guy (ingles, masculino)", "engine": "edge"},
        {"id": "en-US-AriaNeural", "label": "Aria (ingles, femenina)", "engine": "edge"},
        {"id": "en-US-JennyNeural", "label": "Jenny (ingles, femenina)", "engine": "edge"},
    ],
    "es": [
        {"id": "es-MX-JorgeNeural", "label": "Jorge (espanol MX, masculino)", "engine": "edge"},
        {"id": "es-MX-DaliaNeural", "label": "Dalia (espanol MX, femenina)", "engine": "edge"},
        {"id": "es-ES-AlvaroNeural", "label": "Alvaro (espanol ES, masculino)", "engine": "edge"},
        {"id": "es-ES-ElviraNeural", "label": "Elvira (espanol ES, femenina)", "engine": "edge"},
        {"id": "es-US-AlonsoNeural", "label": "Alonso (espanol US, masculino)", "engine": "edge"},
    ],
}


class VoiceError(RuntimeError):
    """Error de voz en espanol claro, con salida practica."""


def list_voices(language="en", cfg=None):
    """Voces disponibles por idioma (edge) + motores locales si aplican."""
    voices = list(EDGE_VOICES.get(language, EDGE_VOICES["en"]))
    cfg = cfg or {}
    if cfg.get("piper_exe") and cfg.get("piper_model"):
        voices.append({"id": "piper", "label": "Piper local (tu modelo)",
                       "engine": "piper"})
    if os.name == "nt":
        voices.append({"id": "windows", "label": "Voz de Windows (sistema)",
                       "engine": "windows"})
    return voices


def _ffmpeg(cfg):
    p = (cfg or {}).get("ffmpeg_path", "ffmpeg")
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


def _elevenlabs_allowed(cfg):
    """ElevenLabs solo con interruptor explicito + clave + modo de pago.
    Por defecto (sin apis.enabled) JAMAS se llama."""
    apis = (cfg or {}).get("apis") or {}
    if not apis.get("enabled"):
        return False
    if cfg.get("quality") not in ("barato", "pro"):
        return False
    try:
        import providers
        return bool(providers.api_cfg(cfg).get("elevenlabs_key"))
    except Exception:
        return bool(apis.get("elevenlabs_key"))


def engine_available(cfg, engine):
    """(disponible, motivo_es). No hace llamadas de red ni de pago."""
    cfg = cfg or {}
    engine = "demo-tone" if engine in _TONE_ALIASES else engine
    if engine == "edge":
        ok = bool(importlib.util.find_spec("edge_tts") or shutil.which("edge-tts"))
        return ok, "" if ok else "edge-tts no esta instalado (corre 1-INSTALAR.bat)"
    if engine == "piper":
        exe, model = cfg.get("piper_exe", ""), cfg.get("piper_model", "")
        ok = bool(exe and model and Path(exe).exists() and Path(model).exists())
        return ok, "" if ok else "Piper no esta configurado (piper_exe/piper_model en config.json)"
    if engine == "windows":
        ok = os.name == "nt"
        return ok, "" if ok else "la voz de Windows solo existe en Windows"
    if engine == "elevenlabs":
        ok = _elevenlabs_allowed(cfg)
        return ok, "" if ok else ("ElevenLabs esta apagado: requiere "
                                  "apis.enabled=true, clave y modo barato/pro")
    if engine == "demo-tone":
        return True, "solo modo diagnostico"
    return False, f"motor de voz desconocido: {engine}"


def resolve_engine(cfg, mode="production", requested=None):
    """Decide el motor real. En produccion el tono esta prohibido y, sin
    motor real, se lanza VoiceError (nunca tono silencioso)."""
    cfg = cfg or {}
    wanted = requested or cfg.get("voice_engine", "auto") or "auto"
    if wanted in _TONE_ALIASES:
        wanted = "demo-tone"
    if wanted == "demo-tone":
        if mode != "diagnostic":
            raise VoiceError(
                "La voz 'demo' es un tono de prueba y esta bloqueada en "
                "produccion. Elige una voz real (edge-tts gratis, Piper o "
                "la voz de Windows), o activa el modo diagnostico si solo "
                "quieres probar el montaje.")
        return "demo-tone"
    if wanted != "auto":
        ok, why = engine_available(cfg, wanted)
        if not ok:
            raise VoiceError(
                f"La voz elegida ({wanted}) no esta disponible: {why}. "
                "Elige otra voz o deja el motor en 'auto'.")
        return wanted
    # auto: pago solo si esta explicitamente encendido; luego gratis local.
    for engine in ("elevenlabs", "edge", "piper", "windows"):
        ok, _ = engine_available(cfg, engine)
        if ok:
            return engine
    if mode == "diagnostic":
        return "demo-tone"
    raise VoiceError(
        "No hay ninguna voz real disponible: edge-tts no esta instalado, "
        "Piper no esta configurado y no estamos en Windows. Corre "
        "1-INSTALAR.bat (instala edge-tts gratis) y reintenta. No uso un "
        "tono de prueba en produccion.")


def audio_duration(cfg, path):
    """Duracion en segundos: WAV con Python, luego ffprobe, luego ffmpeg."""
    try:
        with contextlib.closing(wave.open(str(path), "rb")) as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        pass
    probe = (cfg or {}).get("ffprobe_path", "ffprobe")
    if probe and (Path(probe).exists() or shutil.which(probe)):
        r = subprocess.run([probe, "-v", "error", "-show_entries",
                            "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True)
        try:
            return float(r.stdout.strip())
        except Exception:
            pass
    try:
        r = subprocess.run([_ffmpeg(cfg), "-i", str(path)],
                           capture_output=True, text=True)
        m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return 0.0


def _wav_rms_db(path):
    """RMS en dBFS de un WAV PCM; None si no se puede leer."""
    try:
        with contextlib.closing(wave.open(str(path), "rb")) as w:
            frames = w.readframes(w.getnframes())
            width, channels = w.getsampwidth(), w.getnchannels()
        if width != 2 or not frames:
            return None
        samples = struct.unpack(f"<{len(frames) // 2}h", frames)
        if channels > 1:
            samples = samples[::channels]
        if not samples:
            return None
        rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0
        return 20 * math.log10(rms) if rms > 0 else -120.0
    except Exception:
        return None


def _volumedetect_db(cfg, path):
    """mean_volume de ffmpeg volumedetect; None si falla."""
    try:
        r = subprocess.run(
            [_ffmpeg(cfg), "-i", str(path), "-af", "volumedetect",
             "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
        return float(m.group(1)) if m else None
    except Exception:
        return None


def validate_audio(path, cfg=None, min_duration_s=0.3, silence_db=-50.0):
    """{valid, duration_s, silent, mean_volume_db, error_es}.
    Corrupto o silencio = no valido (nunca se marca escena buena)."""
    path = Path(path)
    result = {"valid": False, "duration_s": 0.0, "silent": False,
              "mean_volume_db": None, "error_es": ""}
    if not path.exists() or path.stat().st_size == 0:
        result["error_es"] = "El archivo de voz no existe o esta vacio."
        return result
    duration = audio_duration(cfg or {}, path)
    result["duration_s"] = round(duration, 3)
    if duration <= min_duration_s:
        result["error_es"] = ("El audio esta danado o es demasiado corto "
                              f"({duration:.2f} s).")
        return result
    mean_db = _wav_rms_db(path)
    if mean_db is None:
        mean_db = _volumedetect_db(cfg or {}, path)
    result["mean_volume_db"] = None if mean_db is None else round(mean_db, 1)
    if mean_db is not None and mean_db < silence_db:
        result["silent"] = True
        result["error_es"] = ("El audio esta en silencio "
                              f"({mean_db:.0f} dB); la voz no se genero bien.")
        return result
    result["valid"] = True
    return result


def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise VoiceError(f"Comando de voz fallo ({cmd[0]}): {r.stderr[-800:]}")
    return r


def _generate_once(cfg, engine, text, out_wav, rate):
    ffmpeg = _ffmpeg(cfg)
    if engine == "elevenlabs":
        import providers
        mp3 = out_wav.with_suffix(".mp3")
        providers.elevenlabs_voice(cfg, text, mp3)
        _run([ffmpeg, "-y", "-i", str(mp3), "-ar", "44100", str(out_wav)])
        mp3.unlink(missing_ok=True)
    elif engine == "edge":
        voice = cfg.get("edge_voice_es") if cfg.get("language") == "es" \
            else cfg.get("edge_voice_en", "en-US-ChristopherNeural")
        if cfg.get("edge_voice"):
            voice = cfg["edge_voice"]
        mp3, txt = out_wav.with_suffix(".mp3"), out_wav.with_suffix(".txt")
        txt.write_text(text, encoding="utf-8")
        try:
            _run([sys.executable, "-m", "edge_tts", "--voice", voice,
                  "--rate", rate or cfg.get("voice_rate", "+0%"),
                  "--file", str(txt), "--write-media", str(mp3)])
            _run([ffmpeg, "-y", "-i", str(mp3), "-ar", "44100", str(out_wav)])
        finally:
            mp3.unlink(missing_ok=True); txt.unlink(missing_ok=True)
    elif engine == "piper":
        r = subprocess.run([cfg["piper_exe"], "--model", cfg["piper_model"],
                            "--output_file", str(out_wav)],
                           input=text, capture_output=True, text=True)
        if r.returncode != 0:
            raise VoiceError(f"Piper fallo: {r.stderr[-800:]}")
    elif engine == "windows":
        ps = ("Add-Type -AssemblyName System.Speech; "
              "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.SetOutputToWaveFile('{out_wav}'); "
              "$s.Speak([Console]::In.ReadToEnd()); $s.Dispose()")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           input=text, capture_output=True, text=True)
        if r.returncode != 0:
            raise VoiceError(f"La voz de Windows fallo: {r.stderr[-800:]}")
    elif engine == "demo-tone":
        secs = max(2.0, len(text.split()) / 2.5)
        _run([ffmpeg, "-y", "-f", "lavfi",
              "-i", f"sine=frequency=220:duration={secs:.2f}",
              "-af", "volume=0.05", "-ar", "44100", str(out_wav)])
    else:  # pragma: no cover - resolve_engine ya filtro
        raise VoiceError(f"Motor de voz desconocido: {engine}")


def generate_voice(cfg, text, out_wav, mode="production", engine=None,
                   rate=None, log=None):
    """Genera la voz de UNA escena y la valida.

    Devuelve {engine, source, path, duration_s, fallback}. source es la
    procedencia para store/QC ('edge', 'windows', 'demo-tone', ...).
    En modo auto, si la voz principal falla y hay voz de Windows, se usa
    como respaldo (comportamiento historico), nunca un tono."""
    cfg = dict(cfg or {})
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    errors = guards.check_narration(text)
    if errors:
        raise errors[0]
    chosen = resolve_engine(cfg, mode=mode, requested=engine)
    # Guarda de procedencia antes de gastar tiempo/dinero.
    guards.validate_asset_provenance(chosen, kind="voice", mode=mode)
    fallback = False
    try:
        _generate_once(cfg, chosen, text, out_wav, rate)
    except Exception as e:
        out_wav.unlink(missing_ok=True)
        auto = not engine and (cfg.get("voice_engine", "auto") in ("auto", None, ""))
        if auto and os.name == "nt" and chosen != "windows":
            if log:
                log(f"  [aviso] La voz principal fallo ({e}); "
                    "uso la voz de Windows.")
            chosen, fallback = "windows", True
            _generate_once(cfg, chosen, text, out_wav, rate)
        else:
            raise VoiceError(
                "No pude generar la voz. Revisa tu internet y corre "
                f"1-INSTALAR.bat; si sigue, mandale captura a Milo. "
                f"Detalle: {e}")
    check = validate_audio(out_wav, cfg)
    if not check["valid"]:
        out_wav.unlink(missing_ok=True)
        raise VoiceError(
            f"La voz generada no paso la revision: {check['error_es']} "
            "Reintenta esta escena; las demas quedan guardadas.")
    return {"engine": chosen, "source": chosen, "path": str(out_wav),
            "duration_s": check["duration_s"], "fallback": fallback,
            "mean_volume_db": check["mean_volume_db"]}


def regenerate_scene_voice(cfg, text, out_wav, mode="production",
                           engine=None, rate=None, log=None):
    """Regenera la voz de una escena (borra la anterior)."""
    Path(out_wav).unlink(missing_ok=True)
    return generate_voice(cfg, text, out_wav, mode=mode, engine=engine,
                          rate=rate, log=log)
