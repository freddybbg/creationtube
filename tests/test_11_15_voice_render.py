"""TEST 11-15: voz, escenas, render horizontal/vertical y subtitulos.

Renders REALES con FFmpeg en modo diagnostico etiquetado (tono de prueba
+ placeholder permitido solo ahi). Resolucion completa del formato
(1920x1080 / 1080x1920: apply_preset la fija), fps reducido a 12 y
preset fast via cfg para que la suite tarde ~1-2 min, no media hora.
La narracion real edge-tts no se puede generar en la VM (red bloqueada
por el proxy): SKIP con motivo, nunca PASS fingido.
"""
import math
import shutil
import struct
import subprocess
import sys
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from tests._helpers import base_cfg, isolated_db, make_pack, tempdir
except ImportError:
    from _helpers import base_cfg, isolated_db, make_pack, tempdir

import guards
import pipeline
import qc
import render
import store
import voice

FFMPEG = shutil.which("ffmpeg")


def write_wav(path, seconds=2.0, freq=220, volume=0.2, rate=44100):
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        data = b"".join(
            struct.pack("<h", int(32767 * volume *
                                  math.sin(2 * math.pi * freq * i / rate)))
            for i in range(frames))
        w.writeframes(data)
    return path


@unittest.skipUnless(FFMPEG, "FFmpeg no esta en PATH")
class Test11Voice(unittest.TestCase):
    """TEST 11: voz (validacion real; edge-tts real NOT VERIFIED en VM)."""

    def test_11_validate_audio_ok_silence_corrupt(self):
        """TEST 11: audio valido pasa; silencio y corrupto se rechazan."""
        tmp = tempdir(self)
        cfg = base_cfg()
        ok = voice.validate_audio(write_wav(tmp / "ok.wav"), cfg)
        self.assertTrue(ok["valid"], ok)
        self.assertAlmostEqual(ok["duration_s"], 2.0, delta=0.2)
        silent = voice.validate_audio(
            write_wav(tmp / "silencio.wav", volume=0.0), cfg)
        self.assertFalse(silent["valid"])
        self.assertTrue(silent["silent"])
        corrupt = tmp / "corrupto.wav"
        corrupt.write_bytes(b"esto no es un wav de verdad" * 10)
        bad = voice.validate_audio(corrupt, cfg)
        self.assertFalse(bad["valid"])
        missing = voice.validate_audio(tmp / "no-existe.wav", cfg)
        self.assertFalse(missing["valid"])

    def test_11_tone_blocked_in_production(self):
        """TEST 11: el tono demo esta bloqueado en produccion, permitido
        solo en diagnostico etiquetado."""
        tmp = tempdir(self)
        cfg = base_cfg(voice_engine="demo")
        with self.assertRaises(voice.VoiceError):
            voice.generate_voice(cfg, "Hola mundo de prueba hoy.",
                                 tmp / "tono.wav", mode="production")
        self.assertFalse((tmp / "tono.wav").exists())
        result = voice.generate_voice(
            cfg, "Hola mundo de prueba hoy amigos.", tmp / "tono.wav",
            mode="diagnostic")
        self.assertEqual(result["source"], "demo-tone")
        self.assertTrue(voice.validate_audio(tmp / "tono.wav", cfg)["valid"])
        # La procedencia tono tambien la bloquea guards en produccion.
        self.assertIsNotNone(guards.check_asset_provenance(
            "demo-tone", "voice", "production"))
        self.assertIsNone(guards.check_asset_provenance(
            "demo-tone", "voice", "diagnostic"))

    def test_11_no_real_voice_no_silent_tone(self):
        """TEST 11: sin motor real, produccion falla claro (nunca tono)."""
        cfg = base_cfg(voice_engine="piper", piper_exe="", piper_model="")
        with self.assertRaises(voice.VoiceError):
            voice.resolve_engine(cfg, mode="production")
        # ElevenLabs apagado por defecto aunque haya clave y modo pro.
        cfg_paid = base_cfg(voice_engine="elevenlabs", quality="pro",
                            apis={"enabled": False,
                                  "elevenlabs_key": "clave-de-prueba"})
        ok, why = voice.engine_available(cfg_paid, "elevenlabs")
        self.assertFalse(ok)
        self.assertIn("apagado", why)

    def test_11_voice_list_and_narration_guard(self):
        """TEST 11: lista de voces y guarda de narracion con JSON."""
        voices = voice.list_voices("en", base_cfg())
        self.assertTrue(voices)
        tmp = tempdir(self)
        with self.assertRaises(guards.ProductionGuardError):
            voice.generate_voice(base_cfg(), '{"narration": "hola"}',
                                 tmp / "x.wav", mode="diagnostic")

    @unittest.skip(
        "TEST 11 (edge-tts real) NOT VERIFIED aqui: la VM tiene la red "
        "de edge-tts bloqueada por el proxy de salida, asi que no se "
        "puede generar narracion real en este entorno. En la PC de "
        "Freddy (con internet) debe generarse y validarse; el camino de "
        "codigo es el historico y la validacion de audio si corre aqui.")
    def test_11_real_edge_tts_generation(self):
        pass


class Test12Scenes(unittest.TestCase):
    """TEST 12: crear/editar/duplicar/borrar/reordenar escenas."""

    def test_12_scene_crud_and_reorder(self):
        """TEST 12: CRUD completo de escenas en store (DB temporal)."""
        tmp, db = isolated_db(self)
        project = store.create_project(title="Prueba escenas", db_path=db)
        pid = project["id"]
        scenes = store.replace_scenes(pid, [
            {"chapter": "A", "narration": "Primera escena de prueba.",
             "prompt": "un amanecer sobre la ciudad"},
            {"chapter": "A", "narration": "Segunda escena de prueba.",
             "prompt": "una moneda brillando en la mesa"},
            {"chapter": "B", "narration": "Tercera escena de prueba.",
             "prompt": "un cuaderno abierto con numeros"},
        ], db_path=db)
        self.assertEqual([s["idx"] for s in scenes], [0, 1, 2])
        # Editar
        edited = store.update_scene(scenes[1]["id"], db_path=db,
                                    narration="Segunda escena EDITADA.")
        self.assertEqual(edited["narration"], "Segunda escena EDITADA.")
        # Duplicar (tambien tras reordenar: regresion UNIQUE de WS-C)
        order = [scenes[2]["id"], scenes[0]["id"], scenes[1]["id"]]
        reordered = store.reorder_scenes(pid, order, db_path=db)
        self.assertEqual([s["id"] for s in reordered], order)
        dup = store.duplicate_scene(scenes[1]["id"], db_path=db)
        self.assertIsNotNone(dup)
        self.assertEqual(dup["narration"], "Segunda escena EDITADA.")
        self.assertEqual(len(store.list_scenes(pid, db_path=db)), 4)
        # Borrar
        self.assertTrue(store.delete_scene(dup["id"], db_path=db))
        remaining = store.list_scenes(pid, db_path=db)
        self.assertEqual([s["idx"] for s in remaining], [0, 1, 2])
        # Reordenar incompleto = error, no corrupcion silenciosa
        with self.assertRaises(ValueError):
            store.reorder_scenes(pid, [remaining[0]["id"]], db_path=db)


@unittest.skipUnless(FFMPEG, "FFmpeg no esta en PATH")
class Test13HorizontalRender(unittest.TestCase):
    """TEST 13: render horizontal 60-90 s (diagnostico, FFmpeg real)."""

    def test_13_horizontal_60_90s_diagnostic(self):
        """TEST 13: 6 escenas -> video-final 1920x1080 de 60-90 s con
        subtitulos quemados, QC aprobado en modo diagnostico etiquetado.
        fps=12 + preset fast via cfg (resolucion completa del formato)."""
        tmp, db = isolated_db(self)
        cfg = base_cfg()
        project = pipeline.create_project_from_pack(
            make_pack(6), cfg=cfg, fmt="long", style="stickman",
            mode="diagnostic", db_path=db, root=tmp)
        result = pipeline.produce_project(
            project["id"], cfg=cfg, log=lambda *a: None, db_path=db)
        self.assertEqual(result["status"], "done")
        final = Path(result["final_path"])
        self.assertTrue(final.is_file())
        probe = render.probe_media(cfg, final)
        self.assertEqual((probe["width"], probe["height"]), (1920, 1080))
        self.assertTrue(probe["has_audio"])
        self.assertGreaterEqual(probe["duration_s"], 60)
        self.assertLessEqual(probe["duration_s"], 90)
        self.assertTrue(result["qc"]["passed"],
                        [c for c in result["qc"]["checks"]
                         if c["status"] == "fail"])
        proj_dir = Path(project["output_dir"])
        self.assertTrue((proj_dir / "DIAGNOSTICO.txt").is_file())
        self.assertTrue((proj_dir / "subtitles.srt").is_file())
        self.assertTrue((proj_dir / "miniatura.jpg").is_file())
        self.assertTrue((proj_dir / "publicar.txt").is_file())


@unittest.skipUnless(FFMPEG, "FFmpeg no esta en PATH")
class Test14VerticalRender(unittest.TestCase):
    """TEST 14: render vertical 30-60 s (diagnostico, FFmpeg real)."""

    def test_14_vertical_30_60s_diagnostic(self):
        """TEST 14: 4 escenas -> video-final 1080x1920 de 30-60 s."""
        tmp, db = isolated_db(self)
        cfg = base_cfg()
        project = pipeline.create_project_from_pack(
            make_pack(4, title="Vertical Interest Test"), cfg=cfg,
            fmt="short", style="stickman", mode="diagnostic",
            db_path=db, root=tmp)
        result = pipeline.produce_project(
            project["id"], cfg=cfg, log=lambda *a: None, db_path=db)
        self.assertEqual(result["status"], "done")
        probe = render.probe_media(cfg, result["final_path"])
        self.assertEqual((probe["width"], probe["height"]), (1080, 1920))
        self.assertGreaterEqual(probe["duration_s"], 30)
        self.assertLessEqual(probe["duration_s"], 60)
        self.assertTrue(result["qc"]["passed"],
                        [c for c in result["qc"]["checks"]
                         if c["status"] == "fail"])


class Test15Subtitles(unittest.TestCase):
    """TEST 15: subtitulos SRT (parseo, tiempos, sin filtraciones)."""

    def test_15_srt_timing_and_parse(self):
        """TEST 15: make_srt genera bloques con tiempos crecientes y
        qc.parse_srt los lee de vuelta."""
        timings = [(0.0, 6.0, "Primera linea de narracion."),
                   (6.0, 11.0, "Segunda linea de narracion."),
                   (11.0, 16.0, "Tercera linea de narracion.")]
        text = render.make_srt(timings)
        entries = qc.parse_srt(text)
        self.assertEqual(len(entries), 3)
        self.assertAlmostEqual(entries[0]["start_s"], 0.0, delta=0.01)
        self.assertAlmostEqual(entries[1]["start_s"], 6.0, delta=0.01)
        self.assertAlmostEqual(entries[2]["end_s"], 16.0, delta=0.01)
        for prev, cur in zip(entries, entries[1:]):
            self.assertLessEqual(prev["end_s"], cur["start_s"] + 0.001)
        self.assertEqual(render.srt_time(3661), "01:01:01,000")

    def test_15_srt_fractional_seconds_bug(self):
        """TEST 15 (BUG de producto, ver WS-D-NOTES): srt_time trunca los
        milisegundos: srt_time(5.5) devuelve '00:00:05,000' en vez de
        '00:00:05,500' (render.py, int(s) en el formato). Cuando el
        coordinador lo corrija, este test pasara y unittest lo marcara
        como fallo inesperado para quitar el expectedFailure."""
        self.assertEqual(render.srt_time(5.5), "00:00:05,500")
        self.assertEqual(render.srt_time(3661.5), "01:01:01,500")

    def test_15_no_leakage_in_subtitles(self):
        """TEST 15: JSON/[IMG:] en subtitulos se bloquea; texto limpio pasa."""
        clean = render.make_srt([(0.0, 4.0, "Texto limpio para escuchar.")])
        guards.validate_subtitle_text(clean)  # no lanza
        for dirty in ('{"narration": "hola"}',
                      "[IMG: un gato] Hola mundo.",
                      "```json\n{\"a\": 1}\n```"):
            text = render.make_srt([(0.0, 4.0, dirty)])
            with self.assertRaises(guards.ProductionGuardError, msg=dirty):
                guards.validate_subtitle_text(text)


if __name__ == "__main__":
    unittest.main()
