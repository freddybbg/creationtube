"""TEST 17-20: interrupcion/reanudacion, corrupcion, placeholder y JSON.

Todo con DB y carpetas temporales. El proveedor de imagenes inyectado es
de prueba (escribe un PNG real con Pillow y declara su fuente); en
diagnostico el placeholder etiquetado esta permitido, en produccion no.
"""
import hashlib
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from tests._helpers import base_cfg, isolated_db, make_pack, png_bytes
except ImportError:
    from _helpers import base_cfg, isolated_db, make_pack, png_bytes

import guards
import pipeline
import store

FFMPEG = shutil.which("ffmpeg")


def png_provider(source="comfyui", fail_at=None, calls=None):
    """Proveedor de imagenes de prueba: PNG real + fuente declarada."""
    def provider(cfg, scene, out_png, idx):
        if calls is not None:
            calls.append(idx)
        if fail_at is not None and idx == fail_at:
            raise RuntimeError("proveedor caido a proposito (test)")
        Path(out_png).parent.mkdir(parents=True, exist_ok=True)
        Path(out_png).write_bytes(png_bytes())
        return source
    return provider


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipUnless(FFMPEG, "FFmpeg no esta en PATH")
class Test17InterruptResume(unittest.TestCase):
    """TEST 17: interrumpir a mitad y reanudar solo lo que falta."""

    def test_17_fail_mid_produce_then_resume_only_missing(self):
        """TEST 17: el proveedor falla en la escena 2 -> pausa con lo
        valido guardado; al reanudar solo se generan las imagenes que
        faltan y el video termina."""
        tmp, db = isolated_db(self)
        cfg = base_cfg()
        project = pipeline.create_project_from_pack(
            make_pack(3), cfg=cfg, fmt="long", style="stickman",
            mode="diagnostic", db_path=db, root=tmp)
        pid = project["id"]
        proj_dir = Path(project["output_dir"])

        calls1 = []
        with self.assertRaises(pipeline.PipelinePaused):
            pipeline.produce_project(
                pid, cfg=cfg, log=lambda *a: None, db_path=db,
                image_provider=png_provider(fail_at=1, calls=calls1))
        paused = store.get_project(pid, db_path=db)
        self.assertEqual(paused["status"], "paused")
        self.assertTrue((proj_dir / "scenes" / "000.png").is_file())
        self.assertTrue((proj_dir / "scenes" / "000.wav").is_file())
        self.assertFalse((proj_dir / "video-final.mp4").exists())
        voice0 = digest(proj_dir / "scenes" / "000.wav")
        image0 = digest(proj_dir / "scenes" / "000.png")

        calls2 = []
        result = pipeline.resume_project(
            pid, cfg=cfg, log=lambda *a: None, db_path=db,
            image_provider=png_provider(calls=calls2))
        self.assertEqual(result["status"], "done")
        # Solo faltaban las imagenes 1 y 2; la 0 no se regenero.
        self.assertEqual(calls2, [1, 2])
        self.assertEqual(digest(proj_dir / "scenes" / "000.wav"), voice0)
        self.assertEqual(digest(proj_dir / "scenes" / "000.png"), image0)
        self.assertTrue(Path(result["final_path"]).is_file())
        events = [e["event"] for e in store.list_events(pid, db_path=db)]
        self.assertIn("paused", events)
        self.assertIn("done", events)


@unittest.skipUnless(FFMPEG, "FFmpeg no esta en PATH")
class Test18CorruptRecovery(unittest.TestCase):
    """TEST 18: assets corruptos se detectan y se regeneran."""

    def test_18_corrupt_assets_regenerated_on_resume(self):
        """TEST 18: PNG y WAV corruptos + MP4 de escena corrupto se
        rehacen al reanudar; lo valido no se toca."""
        tmp, db = isolated_db(self)
        cfg = base_cfg()
        project = pipeline.create_project_from_pack(
            make_pack(3), cfg=cfg, fmt="long", style="stickman",
            mode="diagnostic", db_path=db, root=tmp)
        pid = project["id"]
        proj_dir = Path(project["output_dir"])
        result = pipeline.produce_project(
            pid, cfg=cfg, log=lambda *a: None, db_path=db,
            image_provider=png_provider())
        self.assertEqual(result["status"], "done")
        good_image2 = digest(proj_dir / "scenes" / "002.png")

        # Corromper: imagen escena 1, voz escena 0, video escena 2.
        (proj_dir / "scenes" / "001.png").write_bytes(b"PNG CORRUPTO" * 50)
        (proj_dir / "scenes" / "000.wav").write_bytes(b"WAV CORRUPTO" * 50)
        (proj_dir / "scenes" / "002.mp4").write_bytes(b"MP4 CORRUPTO" * 50)

        calls = []
        result2 = pipeline.resume_project(
            pid, cfg=cfg, log=lambda *a: None, db_path=db,
            image_provider=png_provider(calls=calls))
        self.assertEqual(result2["status"], "done")
        self.assertEqual(calls, [1])  # solo la imagen corrupta
        self.assertEqual(digest(proj_dir / "scenes" / "002.png"),
                         good_image2)
        self.assertTrue((proj_dir / "scenes" / "000.wav").stat().st_size
                        > 1000)
        self.assertTrue(result2["qc"]["passed"],
                        [c for c in result2["qc"]["checks"]
                         if c["status"] == "fail"])


class Test19PlaceholderBlocked(unittest.TestCase):
    """TEST 19: placeholder bloqueado en produccion."""

    def test_19_placeholder_provider_pauses_production(self):
        """TEST 19: proveedor que devuelve 'placeholder' en produccion
        -> pausa, archivo borrado, proyecto nunca 'done'."""
        tmp, db = isolated_db(self)
        cfg = base_cfg(mode="production", voice_engine="edge")
        project = pipeline.create_project_from_pack(
            make_pack(2), cfg=cfg, fmt="long", style="stickman",
            mode="production", db_path=db, root=tmp)
        with self.assertRaises(pipeline.PipelinePaused):
            pipeline.produce_project(
                project["id"], cfg=cfg, steps=("images",),
                log=lambda *a: None, db_path=db,
                image_provider=png_provider(source="placeholder"))
        proj_dir = Path(project["output_dir"])
        self.assertFalse((proj_dir / "scenes" / "000.png").exists())
        self.assertEqual(store.get_project(project["id"], db_path=db)
                         ["status"], "paused")

    def test_19_no_provider_pauses_production(self):
        """TEST 19: sin proveedor real (None) produccion pausa con error
        claro de FLUX, no usa dibujo de respaldo."""
        tmp, db = isolated_db(self)
        cfg = base_cfg(mode="production", voice_engine="edge")
        project = pipeline.create_project_from_pack(
            make_pack(2), cfg=cfg, fmt="long", style="stickman",
            mode="production", db_path=db, root=tmp)
        with self.assertRaises(pipeline.PipelinePaused) as ctx:
            pipeline.produce_project(
                project["id"], cfg=cfg, steps=("images",),
                log=lambda *a: None, db_path=db,
                image_provider=lambda *a: None)
        self.assertIn("FLUX", str(ctx.exception))

    def test_19_guards_provenance_matrix(self):
        """TEST 19: matriz de procedencia imagen/voz x produccion/diag."""
        for source in ("placeholder", "respaldo", "pillow", ""):
            self.assertIsNotNone(guards.check_asset_provenance(
                source, "image", "production"), source)
        for source in ("comfyui", "wavespeed"):
            self.assertIsNone(guards.check_asset_provenance(
                source, "image", "production"), source)
        self.assertIsNone(guards.check_asset_provenance(
            "placeholder", "image", "diagnostic"))


class Test20RawJsonBlocked(unittest.TestCase):
    """TEST 20: JSON crudo / prompts filtrados bloqueados siempre."""

    def test_20_json_pack_rejected(self):
        """TEST 20: pack con JSON en la narracion se rechaza al crear."""
        tmp, db = isolated_db(self)
        cfg = base_cfg()
        bad_pack = (
            "Title: Video Roto\nThumbnail text: X\nDescription: Y\n"
            "Tags: a\n\n# Capitulo\n"
            '[IMG: un gato] {"pack": {"scenes": [{"narration": "hola"}]}}\n')
        with self.assertRaises(guards.ProductionGuardError):
            pipeline.create_project_from_pack(
                bad_pack, cfg=cfg, mode="diagnostic", db_path=db, root=tmp)

    def test_20_img_leak_and_long_scene_rejected(self):
        """TEST 20: [IMG:] dentro de la narracion y escena >120 palabras
        se rechazan tambien en diagnostico."""
        errors = guards.check_narration("[IMG: un gato] Hola mundo hoy.")
        self.assertTrue(any(e.code == "img_leakage" for e in errors))
        long_text = " ".join(["palabra"] * 200) + "."
        errors = guards.check_narration(long_text)
        self.assertTrue(any(e.code == "scene_too_long" for e in errors))
        tmp, db = isolated_db(self)
        pack = ("Title: Largo\nThumbnail text: X\nDescription: Y\n"
                "Tags: a\n\n# C\n[IMG: un gato en el tejado] "
                + long_text + "\n")
        with self.assertRaises(guards.ProductionGuardError):
            pipeline.create_project_from_pack(
                pack, cfg=base_cfg(), mode="diagnostic", db_path=db,
                root=tmp)

    def test_20_clean_pack_passes(self):
        """TEST 20: el pack limpio equivalente si pasa las guardas."""
        meta, scenes = pipeline.parse_pack(make_pack(3))
        guards.validate_pack(meta, scenes, mode="production")
        self.assertEqual(len(scenes), 3)
        for scene in scenes:
            self.assertNotIn("[IMG:", scene["narration"])
            self.assertNotIn('{"', scene["narration"])


if __name__ == "__main__":
    unittest.main()
