"""TEST 06-10: ComfyUI, modelos FLUX, imagen, Ollama y guion estructurado.

ComfyUI/Ollama se prueban contra servidores MOCK locales (etiquetado mock
en cada test): eso verifica el cliente, no el FLUX/Ollama reales de la PC
de Freddy, que quedan SKIP NOT VERIFIED con el bloqueante exacto.
Las rutas de error (servidor apagado) son reales, sin mock.
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from tests._helpers import (MOCK_WORKFLOW, base_cfg, comfyui_mock,
                                ollama_mock, tempdir)
except ImportError:
    from _helpers import (MOCK_WORKFLOW, base_cfg, comfyui_mock,
                          ollama_mock, tempdir)

import comfyui
import guards
import ollama


class Test06ComfyUIConnection(unittest.TestCase):
    """TEST 06: conexion ComfyUI (error real + mock)."""

    def test_06_error_path_server_off(self):
        """TEST 06: ComfyUI apagado -> missing honesto, sin excepcion."""
        cfg = base_cfg()  # puerto cerrado
        result = comfyui.discover(cfg, write_report=False, timeout=2)
        self.assertFalse(result["reachable"])
        self.assertEqual(result["state"], "missing")
        self.assertIn("OmniTube", result["error_es"])
        self.assertEqual(result["flux"]["state"], "missing")

    def test_06_mock_server_connection(self):
        """TEST 06 (MOCK): discover conecta y lee GPU/VRAM del mock."""
        with comfyui_mock() as mock:
            cfg = base_cfg(comfyui_url=mock.url)
            result = comfyui.discover(cfg, write_report=False, timeout=5)
        self.assertTrue(result["reachable"])
        self.assertEqual(result["state"], "connected")
        self.assertIn("MOCK", result["gpu"])
        self.assertAlmostEqual(result["vram_total_gb"], 12.0, places=1)
        self.assertEqual(result["queue"], {"running": 0, "pending": 0})

    @unittest.skip(
        "TEST 06 (real) NOT VERIFIED aqui: ComfyUI real vive en la PC de "
        "Freddy (OmniTube). Evidencia necesaria: reporte-comfyui.txt "
        "generado con OmniTube abierto.")
    def test_06_real_comfyui_on_freddy_pc(self):
        pass


class Test07ModelDetection(unittest.TestCase):
    """TEST 07: deteccion de modelos FLUX/Wan (mock)."""

    def test_07_mock_model_detection(self):
        """TEST 07 (MOCK): inventario FLUX detectado, estado not_verified.

        Detectar el archivo NO es verificar que genera: el estado debe
        seguir not_verified hasta generar una imagen real en su PC.
        """
        with comfyui_mock() as mock:
            cfg = base_cfg(comfyui_url=mock.url)
            result = comfyui.discover(cfg, write_report=False, timeout=5)
        self.assertIn("flux2-klein-4b-fp8.safetensors",
                      result["models"]["diffusion_models"])
        self.assertEqual(result["flux"]["state"], "not_verified")
        self.assertTrue(result["flux"]["models"])
        self.assertTrue(result["nodes"]["checked"])
        self.assertIn("UNETLoader", result["nodes"]["present"])
        self.assertIn("assessment_es", result["wan"])

    def test_07_workflow_validation(self):
        """TEST 07: workflow valido pasa; plantilla REEMPLAZAR se rechaza."""
        ok = comfyui.validate_workflow(copy.deepcopy(MOCK_WORKFLOW))
        self.assertTrue(ok["valid"], ok["errors"])
        self.assertEqual(ok["model"], "flux2-klein-4b-fp8.safetensors")
        bad = copy.deepcopy(MOCK_WORKFLOW)
        bad["1"]["inputs"]["unet_name"] = "REEMPLAZAR_modelo.safetensors"
        rejected = comfyui.validate_workflow(bad)
        self.assertFalse(rejected["valid"])
        ui_format = {"nodes": [], "links": []}
        self.assertFalse(comfyui.validate_workflow(ui_format)["valid"])

    @unittest.skip(
        "TEST 07 (real) NOT VERIFIED aqui: faltan los nombres reales de "
        "modelos FLUX/Wan de Freddy (reporte-comfyui.txt) para confirmar "
        "que la deteccion coincide con su instalacion de OmniTube.")
    def test_07_real_models_on_freddy_pc(self):
        pass


class Test08ImageGeneration(unittest.TestCase):
    """TEST 08: generacion de imagen (mock; FLUX real BLOCKED)."""

    def test_08_mock_image_generation(self):
        """TEST 08 (MOCK): generate_image contra mock devuelve PNG real
        con procedencia 'comfyui' y el prompt sustituido sin romper JSON."""
        tmp = tempdir(self)
        out = tmp / "escena.png"
        prompt = 'a man saying "hello" over a city\nat dawn, no text'
        with comfyui_mock() as mock:
            cfg = base_cfg(comfyui_url=mock.url)
            result = comfyui.generate_image(
                cfg, prompt, out, seed=7, width=1280, height=720,
                workflow=copy.deepcopy(MOCK_WORKFLOW),
                timeout_s=30, poll_s=0.2, retries=0)
            submitted = mock.state["submitted"]
        self.assertEqual(result["source"], "comfyui")
        self.assertEqual(result["model"], "flux2-klein-4b-fp8.safetensors")
        self.assertTrue(out.is_file())
        self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))
        self.assertGreater(out.stat().st_size, 1000)
        # El workflow enviado lleva el prompt exacto y numeros como numeros.
        wf = submitted[0]["prompt"]
        self.assertEqual(wf["2"]["inputs"]["text"], prompt)
        self.assertEqual(wf["3"]["inputs"]["width"], 1280)
        self.assertEqual(wf["4"]["inputs"]["seed"], 7)

    def test_08_no_workflow_no_fake_image(self):
        """TEST 08: sin workflow configurado, error claro y ningun archivo
        de respaldo fingido."""
        tmp = tempdir(self)
        out = tmp / "no-debe-existir.png"
        cfg = base_cfg(comfyui_workflow="")
        with self.assertRaises(comfyui.ComfyUIError) as ctx:
            comfyui.generate_image(cfg, "un gato", out, workflow=None,
                                   timeout_s=5, poll_s=0.2, retries=0)
        self.assertIn("klein_api.json", str(ctx.exception))
        self.assertFalse(out.exists())

    def test_08_wan_clip_not_verified(self):
        """TEST 08: Wan declara NotVerified, no entrega clips falsos."""
        tmp = tempdir(self)
        with self.assertRaises(comfyui.NotVerifiedError):
            comfyui.generate_clip(base_cfg(), "un gato", tmp / "clip.mp4")
        self.assertFalse((tmp / "clip.mp4").exists())

    @unittest.skip(
        "TEST 08 (FLUX real) BLOCKED: requiere la PC de Freddy con "
        "OmniTube/ComfyUI abierto, su klein_api.json exportado en formato "
        "API y una imagen generada en su RTX 3060. El mock solo verifica "
        "el cliente HTTP, no la calidad ni la VRAM reales.")
    def test_08_real_flux_on_freddy_pc(self):
        pass


class Test09Ollama(unittest.TestCase):
    """TEST 09: Ollama (mock + error real)."""

    def test_09_error_path_server_off(self):
        """TEST 09: Ollama apagado -> missing honesto, sin excepcion."""
        cfg = base_cfg()  # puerto cerrado
        result = ollama.test_connection(cfg, timeout=2)
        self.assertEqual(result["state"], "missing")
        self.assertEqual(result["models"], [])
        self.assertTrue(result["error_es"])
        with self.assertRaises(ollama.OllamaError):
            ollama.generate_script(cfg, "Tema", minutes=1)

    def test_09_mock_connection_and_models(self):
        """TEST 09 (MOCK): conexion, lista de modelos y seleccion."""
        with ollama_mock() as mock:
            cfg = base_cfg(ollama_url=mock.url)
            result = ollama.test_connection(cfg, timeout=5)
            self.assertEqual(result["state"], "connected")
            self.assertEqual(result["version"], "0.0.0-mock")
            names = [m["name"] for m in result["models"]]
            self.assertEqual(names, ["llama3.1:8b"])
            # Sin modelo configurado: el primero instalado, nunca inventado.
            self.assertEqual(ollama.select_model(cfg), "llama3.1:8b")
            # Configurado sin sufijo :8b tambien resuelve.
            cfg2 = base_cfg(ollama_url=mock.url, ollama_model="llama3.1")
            self.assertEqual(ollama.select_model(cfg2), "llama3.1:8b")
            cfg3 = base_cfg(ollama_url=mock.url, ollama_model="no-existe")
            with self.assertRaises(ollama.OllamaError):
                ollama.select_model(cfg3)

    @unittest.skip(
        "TEST 09 (real) NOT VERIFIED aqui: Ollama real con un modelo "
        "descargado vive en la PC de Freddy. Evidencia: seccion Ollama "
        "de reporte-diagnostico.txt.")
    def test_09_real_ollama_on_freddy_pc(self):
        pass


class Test10StructuredScript(unittest.TestCase):
    """TEST 10: guion estructurado validado (logica real + mock)."""

    def test_10_structured_validation_ok(self):
        """TEST 10: guards valida y normaliza un guion estructurado."""
        obj = {"scenes": [{
            "chapter": "Inicio",
            "narration": "Interest quietly eats your money every month "
                         "while the balance stays alive and growing.",
            "visual_prompt": "worried man staring at giant glowing bill",
            "duration_s": 8, "transition": "cut", "music": "calm"}]}
        scenes = guards.validate_structured_script(obj)
        self.assertEqual(len(scenes), 1)
        self.assertEqual(scenes[0]["prompt"],
                         "worried man staring at giant glowing bill")
        self.assertEqual(scenes[0]["duration_s"], 8.0)

    def test_10_structured_validation_rejects_garbage(self):
        """TEST 10: JSON/[IMG:] en narracion, copia prompt=narracion y
        duraciones fuera de rango se rechazan."""
        base = {"chapter": "X", "duration_s": 8,
                "narration": "Interest eats your money every single month.",
                "visual_prompt": "giant glowing bill over a small house"}
        for mutate in (
                lambda s: s.update(narration='{"narration": "hola"}'),
                lambda s: s.update(narration="[IMG: un gato] Hola mundo."),
                lambda s: s.update(visual_prompt=s["narration"]),
                lambda s: s.update(duration_s=999),
                lambda s: s.update(narration=""),
                lambda s: s.update(visual_prompt="")):
            scene = dict(base)
            mutate(scene)
            with self.assertRaises(guards.ProductionGuardError, msg=scene):
                guards.validate_structured_script({"scenes": [scene]})
        with self.assertRaises(guards.ProductionGuardError):
            guards.validate_structured_script("esto no es json")
        with self.assertRaises(guards.ProductionGuardError):
            guards.validate_structured_script({"sin_escenas": []})

    def test_10_mock_generation(self):
        """TEST 10 (MOCK): generate_script devuelve pack limpio sin JSON."""
        with ollama_mock() as mock:
            cfg = base_cfg(ollama_url=mock.url)
            result = ollama.generate_script(cfg, "Interest", minutes=1)
        self.assertEqual(result["model"], "llama3.1:8b")
        self.assertGreaterEqual(result["words"], 80)
        pack = result["pack_text"]
        self.assertIn("Title:", pack)
        self.assertIn("[IMG:", pack)
        self.assertNotIn('{"', pack)
        # El pack generado pasa las guardas de produccion del pipeline.
        import pipeline
        meta, scenes = pipeline.parse_pack(pack)
        guards.validate_pack(meta, scenes, mode="production")

    def test_10_mock_invalid_then_retry(self):
        """TEST 10 (MOCK): respuesta invalida se reintenta con feedback;
        si nunca valida, error claro tras los intentos."""
        bad = {"title": "X", "chapters": [{"name": "C", "scenes": [
            {"narration": "[IMG: gato] texto filtrado aqui mismo hoy",
             "visual_prompt": "un gato", "duration_s": 8}]}]}
        with ollama_mock(responses=[bad]) as mock:
            cfg = base_cfg(ollama_url=mock.url)
            result = ollama.generate_script(cfg, "Interest", minutes=1)
            self.assertEqual(result["attempts"], 2)
        with ollama_mock(responses=[bad, bad, bad]) as mock:
            cfg = base_cfg(ollama_url=mock.url)
            with self.assertRaises(ollama.OllamaError):
                ollama.generate_script(cfg, "Interest", minutes=1)

    @unittest.skip(
        "TEST 10 (real) NOT VERIFIED aqui: la disciplina JSON y calidad "
        "de un modelo Ollama real solo se comprueba en la PC de Freddy "
        "con su modelo descargado.")
    def test_10_real_ollama_script_on_freddy_pc(self):
        pass


if __name__ == "__main__":
    unittest.main()
