"""Control de calidad automatico (QC) de CreatorTube (Fase 1).

Revisa con ffprobe que el video final existe, tiene el formato/duracion
esperados, audio real (no silencio), todas las escenas con assets
validos y en orden, subtitulos limpios (sin JSON ni [IMG:]) y que en
produccion ninguna imagen sea placeholder ni la voz un tono.

Escribe qc-report.json y qc-report.md en la carpeta del proyecto.
"""
import json
import re
from pathlib import Path

import guards
import render
import voice

_SRT_BLOCK_RE = re.compile(
    r"(\d+)\s*\n(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*"
    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*\n(.*?)(?=\n\s*\n|\Z)", re.S)


def parse_srt(text):
    """[{index, start_s, end_s, text}] de un SRT. [] si no parsea."""
    entries = []
    for m in _SRT_BLOCK_RE.finditer(text or ""):
        start = int(m.group(2)) * 3600 + int(m.group(3)) * 60 + \
            int(m.group(4)) + int(m.group(5)) / 1000
        end = int(m.group(6)) * 3600 + int(m.group(7)) * 60 + \
            int(m.group(8)) + int(m.group(9)) / 1000
        entries.append({"index": int(m.group(1)), "start_s": start,
                        "end_s": end, "text": m.group(10).strip()})
    return entries


def _valid_png(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.verify()
        return Path(path).stat().st_size > 1000
    except Exception:
        return False


def _check(checks, name, status, detail):
    checks.append({"name": name, "status": status, "detail": detail})


def run_qc(project_dir, cfg=None, expected=None, scenes=None, assets=None,
           mode="production", write=True):
    """Corre el QC completo.

    expected: {width, height, fps, duration_s, scene_count} (opcional).
    scenes: lista de escenas (para contar/ordenar); si no, se cuentan los
            archivos scenes/NNN.* de la carpeta.
    assets: lista de dicts de store.list_assets (procedencia). Sin
            metadatos, la procedencia queda 'warn' (no se inventa un ok).
    Devuelve {passed, mode, project_dir, checks:[{name,status,detail}]}
    con status ok|fail|warn. passed = sin ningun fail."""
    cfg = cfg or {}
    project_dir = Path(project_dir)
    expected = expected or {}
    checks = []
    final = project_dir / "video-final.mp4"

    # --- Video final ---
    if not final.exists() or final.stat().st_size == 0:
        _check(checks, "final_exists", "fail",
               "No existe video-final.mp4 (o esta vacio).")
        report = {"passed": False, "mode": mode,
                  "project_dir": str(project_dir), "checks": checks}
        if write:
            _write_reports(project_dir, report)
        return report
    _check(checks, "final_exists", "ok",
           f"video-final.mp4 ({final.stat().st_size} bytes)")

    probe = render.probe_media(cfg, final)
    if not probe["has_video"] or probe["duration_s"] <= 0.3:
        _check(checks, "final_valid", "fail",
               f"El video final esta danado (duracion {probe['duration_s']} s).")
    else:
        _check(checks, "final_valid", "ok",
               f"Duracion {probe['duration_s']:.1f} s, "
               f"codec {probe['video_codec'] or '?'}")

    exp_w = expected.get("width") or cfg.get("width")
    exp_h = expected.get("height") or cfg.get("height")
    if exp_w and exp_h:
        ok = probe["width"] == int(exp_w) and probe["height"] == int(exp_h)
        _check(checks, "resolution", "ok" if ok else "fail",
               f"{probe['width']}x{probe['height']} "
               f"(esperado {exp_w}x{exp_h})")
    exp_fps = expected.get("fps") or cfg.get("fps")
    if exp_fps and probe["fps"]:
        ok = abs(probe["fps"] - float(exp_fps)) <= 1.0
        _check(checks, "fps", "ok" if ok else "fail",
               f"{probe['fps']} fps (esperado {exp_fps})")
    exp_dur = expected.get("duration_s")
    if exp_dur:
        tol = max(2.0, float(exp_dur) * 0.10)
        ok = abs(probe["duration_s"] - float(exp_dur)) <= tol
        _check(checks, "duration", "ok" if ok else "fail",
               f"{probe['duration_s']:.1f} s (esperado ~{exp_dur:.1f} s)")

    # --- Audio ---
    if not probe["has_audio"]:
        _check(checks, "audio_stream", "fail",
               "El video final no tiene pista de audio.")
        _check(checks, "audio_not_silent", "fail", "Sin audio que revisar.")
    else:
        _check(checks, "audio_stream", "ok",
               f"Pista de audio {probe['audio_codec'] or '?'}")
        audio = voice.validate_audio(final, cfg)
        if audio["silent"]:
            _check(checks, "audio_not_silent", "fail",
                   f"El audio esta en silencio ({audio['mean_volume_db']} dB).")
        elif audio["mean_volume_db"] is None:
            _check(checks, "audio_not_silent", "warn",
                   "No pude medir el volumen del audio final.")
        else:
            _check(checks, "audio_not_silent", "ok",
                   f"Volumen medio {audio['mean_volume_db']} dB")

    # --- Escenas y assets ---
    scene_dir = project_dir / "scenes"
    pngs = sorted(scene_dir.glob("*.png")) if scene_dir.exists() else []
    wavs = sorted(scene_dir.glob("*.wav")) if scene_dir.exists() else []
    mp4s = sorted(scene_dir.glob("*.mp4")) if scene_dir.exists() else []
    expected_count = expected.get("scene_count") or \
        (len(scenes) if scenes else None)
    found_count = max(len(pngs), len(wavs), len(mp4s))
    if expected_count is not None:
        ok = found_count == int(expected_count)
        _check(checks, "scene_count", "ok" if ok else "fail",
               f"{found_count} escenas en disco "
               f"(esperadas {expected_count})")
    # Orden: indices 000,001,... sin huecos en cada tipo presente.
    order_ok, order_detail = True, "Indices consecutivos desde 000"
    for label, files in (("png", pngs), ("wav", wavs), ("mp4", mp4s)):
        idxs = []
        for f in files:
            m = re.match(r"(\d+)", f.stem)
            if m:
                idxs.append(int(m.group(1)))
        if idxs and idxs != list(range(len(idxs))):
            order_ok = False
            order_detail = f"Huecos en escenas .{label}: {idxs}"
    _check(checks, "scene_order", "ok" if order_ok else "fail", order_detail)

    bad = [f.name for f in pngs if not _valid_png(f)]
    bad += [f.name for f in wavs
            if not voice.validate_audio(f, cfg)["valid"]]
    if not pngs and not wavs:
        _check(checks, "scene_assets", "fail",
               "No hay assets de escena (png/wav) en scenes/.")
    elif bad:
        _check(checks, "scene_assets", "fail",
               f"Assets danados o en silencio: {', '.join(bad)}")
    else:
        _check(checks, "scene_assets", "ok",
               f"{len(pngs)} imagenes y {len(wavs)} voces validas")

    # --- Subtitulos ---
    srt = project_dir / "subtitles.srt"
    if not srt.exists():
        _check(checks, "subtitles_exists", "fail",
               "No existe subtitles.srt.")
    else:
        _check(checks, "subtitles_exists", "ok", "subtitles.srt presente")
        text = srt.read_text(encoding="utf-8", errors="replace")
        entries = parse_srt(text)
        if not entries:
            _check(checks, "subtitles_parse", "fail",
                   "subtitles.srt no se puede leer como SRT.")
        else:
            _check(checks, "subtitles_parse", "ok",
                   f"{len(entries)} bloques de subtitulo")
            if expected_count is not None and \
                    len(entries) != int(expected_count):
                _check(checks, "subtitles_count", "warn",
                       f"{len(entries)} subtitulos para "
                       f"{expected_count} escenas")
        if guards.detect_json_leakage(text) or guards.detect_img_leakage(text):
            _check(checks, "subtitles_no_leakage", "fail",
                   "Los subtitulos contienen JSON o prompts [IMG:] filtrados.")
        else:
            _check(checks, "subtitles_no_leakage", "ok",
                   "Subtitulos limpios (sin JSON ni [IMG:])")

    # --- Procedencia (placeholder / tono) ---
    if assets is None:
        _check(checks, "placeholder_provenance", "warn",
               "Sin metadatos de procedencia (proyecto sin registro en "
               "store); no se puede confirmar que las imagenes sean IA real.")
        _check(checks, "tone_provenance", "warn",
               "Sin metadatos de procedencia; no se puede confirmar que "
               "la voz sea real.")
    else:
        images = [a for a in assets if a.get("kind") == "image"]
        voices = [a for a in assets if a.get("kind") == "voice"]
        bad_img = [a for a in images
                   if guards.check_asset_provenance(
                       a.get("source", ""), "image", mode)]
        bad_voice = [a for a in voices
                     if guards.check_asset_provenance(
                         a.get("source", ""), "voice", mode)]
        if mode == "diagnostic":
            _check(checks, "placeholder_provenance", "warn",
                   "Modo diagnostico: placeholders permitidos y etiquetados, "
                   "esto NO es un video de produccion.")
            _check(checks, "tone_provenance", "warn",
                   "Modo diagnostico: tono de prueba permitido y "
                   "etiquetado, esto NO es un video de produccion.")
        else:
            _check(checks, "placeholder_provenance",
                   "fail" if bad_img or not images else "ok",
                   ("Imagenes placeholder/sin procedencia: "
                    f"{len(bad_img)} de {len(images)}") if bad_img or not images
                   else f"{len(images)} imagenes con fuente real "
                        f"({sorted({a.get('source') for a in images})})")
            _check(checks, "tone_provenance",
                   "fail" if bad_voice or not voices else "ok",
                   ("Voces tono/sin procedencia: "
                    f"{len(bad_voice)} de {len(voices)}") if bad_voice or not voices
                   else f"{len(voices)} voces con fuente real "
                        f"({sorted({a.get('source') for a in voices})})")

    report = {"passed": not any(c["status"] == "fail" for c in checks),
              "mode": mode, "project_dir": str(project_dir),
              "probe": probe, "checks": checks}
    if write:
        _write_reports(project_dir, report)
    return report


def _write_reports(project_dir, report):
    project_dir = Path(project_dir)
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "qc-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# QC CreatorTube", "",
             f"- Carpeta: `{report['project_dir']}`",
             f"- Modo: {report['mode']}",
             f"- Resultado: {'APROBADO' if report['passed'] else 'RECHAZADO'}",
             "", "| Revision | Estado | Detalle |", "|---|---|---|"]
    icons = {"ok": "OK", "fail": "FALLO", "warn": "AVISO"}
    for c in report["checks"]:
        lines.append(f"| {c['name']} | {icons.get(c['status'], c['status'])} "
                     f"| {c['detail']} |")
    (project_dir / "qc-report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
