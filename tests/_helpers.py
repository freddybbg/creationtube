"""Utilidades compartidas de la suite (no es un test: no empieza con test_).

- Mete la raiz del repo en sys.path para importar los modulos del producto.
- cfg de prueba: modo diagnostico explicito, fps reducido y perfil rapido
  para que los renders reales de FFmpeg tarden segundos, no minutos.
  La resolucion NO se reduce en el pipeline (apply_preset fija 1920x1080 /
  1080x1920 por formato); se verifica la logica de formato a resolucion
  completa y se baja solo el fps (12) y el preset del encoder (fast).
- Servidores mock de ComfyUI y Ollama (solo para tests, etiquetados mock).
"""
import io
import json
import os
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def tempdir(testcase):
    """Carpeta temporal que se limpia al terminar el test."""
    td = tempfile.TemporaryDirectory(prefix="creatortube-test-")
    testcase.addCleanup(td.cleanup)
    return Path(td.name)


def closed_port_url():
    """URL http://127.0.0.1:<puerto cerrado> para rutas de error reales."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}"


def base_cfg(**over):
    """Config de prueba segura: sin APIs pagadas, sin red externa."""
    cfg = {
        "channel": "Canal De Prueba",
        "channel_id": "canal-de-prueba",
        "language": "en",
        "quality": "gratis",
        "mode": "diagnostic",
        "voice_engine": "demo",
        "edge_voice_en": "en-US-ChristopherNeural",
        "edge_voice_es": "es-MX-JorgeNeural",
        "ffmpeg_path": "ffmpeg",
        "ffprobe_path": "ffprobe",
        "fps": 12,
        "render_profile": "fast",
        "encoder": "libx264",
        "burn_subtitles": True,
        "music_file": "",
        "music_volume": 0.08,
        "comfyui_url": closed_port_url(),
        "comfyui_workflow": "",
        "ollama_url": closed_port_url(),
        "ollama_model": "",
        "apis": {"enabled": False},
    }
    cfg.update(over)
    return cfg


# Narraciones de ~28 palabras: con el tono diagnostico (palabras/2.5 s)
# cada escena dura ~11.2 s + 0.4 s de respiro = ~11.6 s.
_NARRATIONS = [
    "Every month millions of people pay interest on money they already "
    "spent long ago and that quiet leak slowly empties the family budget "
    "without buying anything useful at all.",
    "The bank loves that leak because interest is pure profit for them "
    "while your future savings shrink a little more every single month "
    "that the balance stays alive.",
    "The fix is boring but it works wonders over time: pay the full "
    "balance every month and keep a small notebook where every dollar "
    "gets a clear job.",
    "When the balance reaches zero the same money starts working for "
    "you instead of the bank and the snowball finally rolls in your "
    "favor every month.",
    "Start tonight with one small extra payment above the minimum and "
    "watch how the interest charge shrinks next month while your "
    "confidence grows a little stronger daily.",
    "Freedom from interest is not luck or magic, it is a boring system "
    "repeated calmly every month until the debt disappears and your "
    "money stays home forever.",
]
_PROMPTS = [
    "a worried cartoon man staring at a giant glowing credit card bill, "
    "dark room, dramatic light, no text",
    "a smiling bank building swallowing gold coins from a small wallet, "
    "flat illustration, high contrast, no text",
    "a calm man writing a simple budget in a paper notebook at a "
    "kitchen table, warm morning light, no text",
    "a snowball rolling downhill growing bigger toward a sunrise, "
    "flat illustration, bold shapes, no text",
    "a hand dropping one extra coin into a glass jar labeled by shape "
    "only, close up, warm light, no text",
    "a free man walking away from broken chains toward a bright city "
    "skyline at dawn, flat illustration, no text",
]


def make_pack(n_scenes=3, title="Why Interest Eats Your Money"):
    """Pack legado valido (formato historico Title/# Chapter/[IMG:])."""
    lines = [f"Title: {title}",
             "Thumbnail text: STOP PAYING INTEREST",
             "Description: A diagnostic test pack for CreatorTube.",
             "Tags: money, interest, budget", "",
             "# The Problem"]
    for i in range(n_scenes):
        if i == n_scenes // 2 and n_scenes > 2:
            lines.append("# The Fix")
        lines.append(f"[IMG: {_PROMPTS[i % len(_PROMPTS)]}] "
                     f"{_NARRATIONS[i % len(_NARRATIONS)]}")
    return "\n".join(lines) + "\n"


def png_bytes(width=320, height=180, color=(24, 60, 140)):
    """PNG real generado con Pillow (para el mock de ComfyUI, >1000 bytes)."""
    from PIL import Image
    img = Image.new("RGB", (width, height), color)
    # Ruido determinista para que el PNG supere 1000 bytes sin azar.
    px = img.load()
    for y in range(height):
        for x in range(0, width, 7):
            px[x, y] = ((x * 3 + y) % 256, (y * 5 + x) % 256, 200)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class _MockServer:
    """Servidor HTTP mock en puerto efimero (127.0.0.1)."""

    def __init__(self, handler_cls):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        return False


def comfyui_mock():
    """Mock de ComfyUI: system_stats, models, object_info, queue,
    prompt/history/view. Etiquetado MOCK: no es FLUX real."""
    state = {"submitted": []}
    png = png_bytes()
    models = {
        "checkpoints": [],
        "diffusion_models": ["flux2-klein-4b-fp8.safetensors"],
        "unet": ["flux2-klein-4b-fp8.safetensors"],
        "clip": ["qwen_3_4b.safetensors"],
        "text_encoders": ["qwen_3_4b.safetensors"],
        "vae": ["flux2-vae.safetensors"],
        "loras": [],
    }
    node_types = ["UNETLoader", "CLIPLoader", "VAELoader", "CLIPTextEncode",
                  "EmptySD3LatentImage", "KSampler", "VAEDecode",
                  "SaveImage", "ModelSamplingFlux"]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # silencio
            pass

        def _json(self, obj, code=200):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/system_stats":
                self._json({
                    "system": {"comfyui_version": "mock-0.0",
                               "python_version": "3.12",
                               "pytorch_version": "mock",
                               "ram_total": 32 * 1024 ** 3},
                    "devices": [{"name": "NVIDIA GeForce RTX 3060 (MOCK)",
                                 "vram_total": 12 * 1024 ** 3,
                                 "vram_free": 10 * 1024 ** 3}]})
            elif path.startswith("/models/"):
                self._json(models.get(path.split("/")[-1], []))
            elif path == "/object_info":
                self._json({n: {} for n in node_types})
            elif path == "/queue":
                self._json({"queue_running": [], "queue_pending": []})
            elif path.startswith("/history/"):
                pid = path.split("/")[-1]
                self._json({pid: {
                    "status": {"status_str": "success"},
                    "outputs": {"9": {"images": [{
                        "filename": "mock_flux_00001_.png",
                        "subfolder": "", "type": "output"}]}}}})
            elif path == "/view":
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png)))
                self.end_headers()
                self.wfile.write(png)
            else:
                self._json({}, 404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            body = self.rfile.read(length) if length else b""
            if self.path == "/prompt":
                state["submitted"].append(json.loads(body or b"{}"))
                self._json({"prompt_id": "mock-prompt-1"})
            elif self.path == "/free":
                self._json({})
            else:
                self._json({}, 404)

    mock = _MockServer(Handler)
    mock.state = state
    return mock


MOCK_WORKFLOW = {
    "1": {"class_type": "UNETLoader",
          "inputs": {"unet_name": "flux2-klein-4b-fp8.safetensors"}},
    "2": {"class_type": "CLIPTextEncode",
          "inputs": {"text": "{{PROMPT}}"}},
    "3": {"class_type": "EmptySD3LatentImage",
          "inputs": {"width": "{{WIDTH}}", "height": "{{HEIGHT}}",
                     "batch_size": 1}},
    "4": {"class_type": "KSampler",
          "inputs": {"seed": "{{SEED}}", "steps": 4}},
    "9": {"class_type": "SaveImage",
          "inputs": {"filename_prefix": "mock_flux"}},
}


def _ollama_script(words_per_scene=30, scenes=6):
    """Guion estructurado valido del mock de Ollama (~180 palabras)."""
    narrations = [
        "Interest quietly eats your money every month while the balance "
        "stays alive and the bank collects profit from your hard work "
        "without giving you anything useful back at all today.",
        "Most families never notice the leak because the minimum payment "
        "looks small yet the total cost grows for years and steals "
        "future savings from children and from retirement plans too.",
        "The boring fix works wonders over time when you pay the full "
        "balance monthly and give every dollar a clear job inside a "
        "simple paper notebook on the kitchen table.",
        "Once the balance reaches zero the same money starts working for "
        "you instead of the bank and the snowball rolls in your favor "
        "month after month with growing strength daily.",
        "Start tonight with one small extra payment above the minimum "
        "and watch the interest charge shrink next month while your "
        "confidence grows stronger with every calm repeat of the system.",
        "Freedom from interest is not luck or magic at all it is a "
        "boring system repeated calmly until the debt disappears and "
        "your money finally stays home with your family forever now.",
    ]
    visuals = [
        "worried cartoon man staring at giant glowing credit card bill",
        "smiling bank building swallowing gold coins from small wallet",
        "calm man writing budget notebook at kitchen table morning",
        "snowball rolling downhill growing toward bright sunrise sky",
        "hand dropping extra coin into glass jar warm closeup",
        "free man walking away from broken chains toward skyline",
    ]
    return {"title": "Why Interest Eats Your Money",
            "chapters": [{"name": "The Problem", "scenes": [
                {"narration": narrations[i],
                 "visual_prompt": visuals[i],
                 "duration_s": 8, "transition": "cut", "music": "calm"}
                for i in range(scenes)]}]}


def ollama_mock(responses=None):
    """Mock de Ollama: /api/tags, /api/version, /api/generate.
    responses: lista de dicts a devolver en orden (defecto: guion valido)."""
    queue = list(responses) if responses is not None else [_ollama_script()]
    state = {"generate_calls": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/api/tags":
                self._json({"models": [{
                    "name": "llama3.1:8b", "size": 4_700_000_000,
                    "modified_at": "2026-12-16T00:00:00Z",
                    "details": {"family": "llama"}}]})
            elif self.path == "/api/version":
                self._json({"version": "0.0.0-mock"})
            else:
                self._json({}, 404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            self.rfile.read(length) if length else None
            if self.path == "/api/generate":
                state["generate_calls"] += 1
                payload = queue.pop(0) if queue else _ollama_script()
                text = payload if isinstance(payload, str) \
                    else json.dumps(payload)
                self._json({"response": text, "done": True})
            else:
                self._json({}, 404)

    mock = _MockServer(Handler)
    mock.state = state
    return mock


def isolated_db(testcase):
    """CREATIONTUBE_DB temporal + restauracion del entorno al salir."""
    tmp = tempdir(testcase)
    db = tmp / "creationtube-test.db"
    old = os.environ.get("CREATIONTUBE_DB")
    os.environ["CREATIONTUBE_DB"] = str(db)

    def restore():
        if old is None:
            os.environ.pop("CREATIONTUBE_DB", None)
        else:
            os.environ["CREATIONTUBE_DB"] = old
    testcase.addCleanup(restore)
    return tmp, str(db)
