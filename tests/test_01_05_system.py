"""TEST 01-05 y 16: arranque Windows, salud, dependencias, FFmpeg, encoders.

Lo que exige la PC Windows / GPU de Freddy se reporta SKIP con el motivo
exacto (NOT VERIFIED), nunca PASS. Lo demas corre de verdad en cualquier
maquina con Python + FFmpeg.
"""
import importlib.util
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from tests._helpers import ROOT, base_cfg
except ImportError:  # discover sin paquete
    from _helpers import ROOT, base_cfg

import health
import render

HAS_NVIDIA_SMI = shutil.which("nvidia-smi") is not None
ON_WINDOWS = sys.platform.startswith("win")


class Test01WindowsStartup(unittest.TestCase):
    """TEST 01: arranque en Windows (1-INSTALAR.bat / 2-ABRIR.bat)."""

    @unittest.skipUnless(
        ON_WINDOWS,
        "TEST 01 NOT VERIFIED aqui: el arranque con .bat solo se puede "
        "probar en la PC Windows de Freddy (doble clic a 1-INSTALAR.bat "
        "y 2-ABRIR.bat, o 3-DIAGNOSTICO.bat y enviar el reporte).")
    def test_01_bat_launchers_exist(self):
        for name in ("1-INSTALAR.bat", "2-ABRIR.bat", "3-DIAGNOSTICO.bat"):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_01_bat_files_present_in_repo(self):
        """TEST 01 (parcial, repo): los .bat existen y usan el lanzador py."""
        for name in ("1-INSTALAR.bat", "2-ABRIR.bat", "3-DIAGNOSTICO.bat"):
            path = ROOT / name
            self.assertTrue(path.is_file(), f"falta {name}")
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertIn("py", text.lower(), name)


class Test02Health(unittest.TestCase):
    """TEST 02: salud del sistema (estructura real; GPU honesta)."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = base_cfg()  # ComfyUI/Ollama en puerto cerrado a proposito
        cls.report = health.run_health(cls.cfg)
        cls.by_id = {c["id"]: c for c in cls.report["components"]}

    def test_02_health_structure(self):
        """TEST 02: run_health devuelve componentes con estados validos."""
        self.assertIn("generated_at", self.report)
        self.assertIn("summary", self.report)
        expected = {"os", "python", "ffmpeg", "ffprobe", "gpu", "vram",
                    "nvenc", "ram", "disk", "comfyui", "ollama", "tts",
                    "config"}
        self.assertTrue(expected.issubset(self.by_id),
                        f"faltan: {expected - set(self.by_id)}")
        for comp in self.report["components"]:
            self.assertIn(comp["state"], health.STATES, comp)
            self.assertTrue(comp["label_es"], comp)
        total = sum(self.report["summary"].values())
        self.assertEqual(total, len(self.report["components"]))

    def test_02_gpu_honest_when_absent(self):
        """TEST 02 (parcial): sin GPU NVIDIA, gpu/vram/nvenc NO fingen ok."""
        if HAS_NVIDIA_SMI:
            self.skipTest("Hay nvidia-smi: la parte GPU real se verifica "
                          "en el test de PC (TEST 02 real).")
        self.assertIn(self.by_id["gpu"]["state"],
                      ("missing", "not_verified", "error"))
        self.assertIn(self.by_id["vram"]["state"],
                      ("missing", "not_verified", "error"))
        self.assertIn(self.by_id["nvenc"]["state"],
                      ("missing", "not_verified", "error",
                       "configuration_required"))

    def test_02_comfyui_ollama_missing_is_honest(self):
        """TEST 02: ComfyUI/Ollama apagados = missing con arreglo en ES."""
        for cid in ("comfyui", "ollama"):
            self.assertEqual(self.by_id[cid]["state"], "missing", cid)
            self.assertTrue(self.by_id[cid]["fix_es"], cid)

    def test_02_export_text_no_secrets(self):
        """TEST 02: export_text es texto enviable, sin claves."""
        cfg = base_cfg(apis={"enabled": False,
                             "elevenlabs_key": "sk-secreto-de-prueba-123"})
        text = health.export_text(health.run_health(cfg))
        self.assertNotIn("sk-secreto-de-prueba-123", text)
        self.assertIn("Reporte de salud", text)

    @unittest.skipUnless(
        ON_WINDOWS and HAS_NVIDIA_SMI,
        "TEST 02 (GPU/VRAM reales) NOT VERIFIED aqui: requiere la PC de "
        "Freddy (RTX 3060 12GB). Evidencia: reporte-diagnostico.txt de "
        "3-DIAGNOSTICO.bat con OmniTube abierto.")
    def test_02_real_gpu_on_freddy_pc(self):
        self.assertEqual(self.by_id["gpu"]["state"], "available")
        self.assertIn("3060", self.by_id["gpu"]["detail"])


class Test03Dependencies(unittest.TestCase):
    """TEST 03: deteccion de dependencias coincide con la realidad."""

    def test_03_dep_detection_matches_reality(self):
        """TEST 03: cada dep_* refleja si el modulo importa de verdad."""
        report = health.run_health(base_cfg())
        by_id = {c["id"]: c for c in report["components"]}
        for cid, mod in (("dep_pillow", "PIL"), ("dep_edge_tts", "edge_tts"),
                         ("dep_yt_dlp", "yt_dlp"),
                         ("dep_deep_translator", "deep_translator"),
                         ("dep_imageio_ffmpeg", "imageio_ffmpeg")):
            self.assertIn(cid, by_id)
            installed = importlib.util.find_spec(mod) is not None
            if installed:
                self.assertEqual(by_id[cid]["state"], "available", cid)
            else:
                self.assertEqual(by_id[cid]["state"], "missing", cid)
                self.assertIn("1-INSTALAR", by_id[cid]["fix_es"], cid)

    def test_03_pillow_available(self):
        """TEST 03: Pillow (requirements.txt) esta disponible."""
        self.assertIsNotNone(importlib.util.find_spec("PIL"))

    def test_03_requirements_file(self):
        """TEST 03: requirements.txt declara las 5 dependencias."""
        text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        for dep in ("Pillow", "edge-tts", "yt-dlp", "deep-translator",
                    "imageio-ffmpeg"):
            self.assertIn(dep, text)


class Test04Ffmpeg(unittest.TestCase):
    """TEST 04: FFmpeg/ffprobe reales y resolubles."""

    def test_04_ffmpeg_ffprobe_run(self):
        """TEST 04: ffmpeg y ffprobe responden -version."""
        cfg = base_cfg()
        ff = render.resolve_ffmpeg(cfg)
        fp = render.resolve_ffprobe(cfg)
        self.assertTrue(ff and Path(ff).exists() or shutil.which(ff or ""))
        for exe in (ff, fp):
            out = subprocess.run([exe, "-version"], capture_output=True,
                                 text=True, timeout=30)
            self.assertEqual(out.returncode, 0, exe)
            self.assertIn("version", (out.stdout + out.stderr).lower())

    def test_04_health_reports_ffmpeg_available(self):
        """TEST 04: health marca ffmpeg/ffprobe available con version."""
        report = health.run_health(base_cfg())
        by_id = {c["id"]: c for c in report["components"]}
        self.assertEqual(by_id["ffmpeg"]["state"], "available")
        self.assertEqual(by_id["ffprobe"]["state"], "available")
        self.assertIn("ffmpeg version", by_id["ffmpeg"]["detail"].lower())


class Test05Encoders(unittest.TestCase):
    """TEST 05: deteccion de encoders honesta (NVENC probado, no listado)."""

    @classmethod
    def setUpClass(cls):
        cls.enc = render.detect_encoders(base_cfg())

    def test_05_libx264_usable(self):
        """TEST 05: libx264 listado y usable de verdad (encode de prueba)."""
        self.assertTrue(self.enc["libx264"]["listed"])
        self.assertTrue(self.enc["libx264"]["usable"],
                        self.enc["libx264"]["detail"])

    def test_05_nvenc_honesty(self):
        """TEST 05: NVENC usable solo si el encode de prueba pasa.

        En la VM (sin GPU) h264_nvenc aparece listado pero NO usable, y
        el preferido debe ser libx264: nada de fingir GPU.
        """
        nv = self.enc["h264_nvenc"]
        self.assertIn("listed", nv)
        self.assertIn("usable", nv)
        self.assertTrue(nv["detail"])
        if not HAS_NVIDIA_SMI:
            self.assertFalse(nv["usable"],
                             "sin GPU NVENC no puede ser usable")
            self.assertEqual(self.enc["preferred"], "libx264")
        if nv["usable"]:
            self.assertEqual(self.enc["preferred"], "h264_nvenc")
        else:
            self.assertEqual(self.enc["preferred"], "libx264")

    def test_05_encoder_args_auto(self):
        """TEST 05: encoder_args(auto) elige el preferido real."""
        chosen, args = render.encoder_args(base_cfg(), "fast", "auto")
        self.assertEqual(chosen, self.enc["preferred"])
        self.assertIn(chosen, args)

    @unittest.skipUnless(
        HAS_NVIDIA_SMI,
        "TEST 05 (NVENC real) NOT VERIFIED aqui: sin GPU NVIDIA. En la PC "
        "de Freddy el probe debe dar h264_nvenc usable (RTX 3060); "
        "evidencia: seccion encoders de reporte-diagnostico.txt.")
    def test_05_nvenc_real_encode(self):
        self.assertTrue(self.enc["h264_nvenc"]["usable"])


class Test16GpuRender(unittest.TestCase):
    """TEST 16: render con GPU (NVENC) en la PC de Freddy."""

    @unittest.skipUnless(
        HAS_NVIDIA_SMI,
        "TEST 16 NOT VERIFIED aqui: render GPU requiere la RTX 3060 de "
        "Freddy. El render CPU equivalente si corre en TEST 13/14; el "
        "diagnostico en su PC probara el encoder preferido real.")
    def test_16_gpu_render(self):
        enc = render.detect_encoders(base_cfg())
        self.assertEqual(enc["preferred"], "h264_nvenc")


if __name__ == "__main__":
    unittest.main()
