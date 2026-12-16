"""Proveedores API opcionales: Claude, ElevenLabs, WaveSpeed, Higgsfield.
Las claves viven SOLO en config.json de la PC de Freddy o en variables de
entorno. Nunca se pegan en chats. Cada proveedor es opcional: sin clave,
la herramienta usa la ruta gratis local."""
import json, os, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEDGER = ROOT / "output" / "gastos-api.json"

# Precios verificados 14-dic-2026 (pueden cambiar; el estimador avisa)
PRICES = {
    "claude_haiku_in": 0.10, "claude_haiku_out": 0.50,      # por 1M tokens
    "claude_sonnet_in": 2.00, "claude_sonnet_out": 10.00,   # por 1M tokens
    "eleven_flash_1k": 0.04, "eleven_v4_1k": 0.08,          # por 1,000 caracteres
    "wavespeed_image_cheap": 0.005, "wavespeed_image_mid": 0.02,
    "wavespeed_image_pro": 0.04,                            # por imagen
    "wavespeed_video_s": 0.045, "higgsfield_video_s": 0.038,  # por segundo
}

def api_cfg(cfg):
    a = dict(cfg.get("apis", {}))
    for key, env in [("claude_key", "ANTHROPIC_API_KEY"),
                     ("elevenlabs_key", "ELEVENLABS_API_KEY"),
                     ("wavespeed_key", "WAVESPEED_API_KEY"),
                     ("higgsfield_key", "HIGGSFIELD_API_KEY")]:
        a[key] = os.environ.get(env) or a.get(key, "")
    return a

def estimate(minutes=10, scenes=60, mode="barato"):
    """Costo estimado por video segun modo de calidad."""
    chars = minutes * 900            # ~900 caracteres por minuto narrado
    if mode == "gratis":
        return {"guion_claude": 0, "voz": 0, "imagenes": 0, "clips_video": 0, "total": 0}
    if mode == "barato":
        guion = 3000/1e6*PRICES["claude_haiku_in"] + 4000/1e6*PRICES["claude_haiku_out"]
        voz = chars/1000*PRICES["eleven_flash_1k"]
        imgs = scenes*PRICES["wavespeed_image_cheap"]
        clips = 0
    else:  # pro
        guion = 3000/1e6*PRICES["claude_sonnet_in"] + 4000/1e6*PRICES["claude_sonnet_out"]
        voz = chars/1000*PRICES["eleven_v4_1k"]
        imgs = scenes*PRICES["wavespeed_image_pro"]
        clips = 6*5*PRICES["higgsfield_video_s"]   # solo 6 clips gancho de 5s
    total = guion + voz + imgs + clips
    return {"guion_claude": round(guion, 3), "voz": round(voz, 2),
            "imagenes": round(imgs, 2), "clips_video": round(clips, 2),
            "total": round(total, 2)}

def log_spend(provider, amount, note=""):
    LEDGER.parent.mkdir(exist_ok=True)
    data = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    data.append({"fecha": time.strftime("%Y-%m-%d %H:%M"), "proveedor": provider,
                 "usd": round(amount, 4), "nota": note})
    LEDGER.write_text(json.dumps(data, indent=2), encoding="utf-8")

def _post(url, body, headers, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())

def _get(url, headers, timeout=60):
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout).read()

# ---------- Claude: guion ----------
def claude_script(cfg, title, lang, minutes=10):
    a = api_cfg(cfg)
    if not a.get("claude_key"):
        return None
    model = a.get("claude_model", "claude-haiku-5-5")
    prompt = (f"Write an ORIGINAL faceless YouTube script in language '{lang}'.\n"
              f"Title: {title}\nLength: about {minutes} minutes "
              f"({minutes*150} words of narration).\nFormat exactly:\n"
              "# Chapter Name\n[IMG: visual prompt, stickman character Mr. Taro] "
              "Narration sentence(s).\nOne [IMG:] line per scene, 6-10 seconds "
              "of narration each. Strong hook in the first 30 seconds. "
              "Do not copy any existing video. Facts must be real; if unsure, "
              "say less rather than invent numbers.")
    out = _post("https://api.anthropic.com/v1/messages",
                {"model": model, "max_tokens": 8000,
                 "messages": [{"role": "user", "content": prompt}]},
                {"x-api-key": a["claude_key"], "anthropic-version": "2023-06-01"},
                timeout=600)
    text = "".join(b.get("text", "") for b in out.get("content", []))
    usage = out.get("usage", {})
    tier = "sonnet" if "sonnet" in model else "haiku"
    cost = (usage.get("input_tokens", 0)/1e6*PRICES[f"claude_{tier}_in"] +
            usage.get("output_tokens", 0)/1e6*PRICES[f"claude_{tier}_out"])
    log_spend("claude", cost, title[:60])
    return text.strip() or None

# ---------- ElevenLabs: voz ----------
def elevenlabs_voice(cfg, text, out_mp3):
    a = api_cfg(cfg)
    if not a.get("elevenlabs_key"):
        raise RuntimeError("Falta la clave de ElevenLabs en config.json")
    voice_id = a.get("elevenlabs_voice_id", "")
    if not voice_id:
        raise RuntimeError("Falta elevenlabs_voice_id en config.json (elige una voz en elevenlabs.io)")
    model = a.get("elevenlabs_model", "eleven_flash_v2_5")
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        data=json.dumps({"text": text, "model_id": model}).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": a["elevenlabs_key"],
                 "Accept": "audio/mpeg"})
    Path(out_mp3).write_bytes(urllib.request.urlopen(req, timeout=180).read())
    rate = PRICES["eleven_flash_1k"] if "flash" in model or "turbo" in model else PRICES["eleven_v4_1k"]
    log_spend("elevenlabs", len(text)/1000*rate, f"{len(text)} caracteres")

# ---------- WaveSpeed: imagen ----------
def wavespeed_image(cfg, prompt, out_png, aspect="16:9"):
    a = api_cfg(cfg)
    if not a.get("wavespeed_key"):
        raise RuntimeError("Falta la clave de WaveSpeed en config.json")
    model = a.get("wavespeed_image_model", "bytedance/seedream-v5.5")
    headers = {"Authorization": f"Bearer {a['wavespeed_key']}"}
    out = _post(f"https://api.wavespeed.ai/api/v3/{model}",
                {"prompt": prompt, "aspect_ratio": aspect}, headers)
    data = out.get("data", out)
    for _ in range(90):
        outputs = data.get("outputs") or []
        if outputs:
            Path(out_png).write_bytes(_get(outputs[0], {}))
            log_spend("wavespeed", PRICES["wavespeed_image_mid"], model)
            return
        status = data.get("status", "")
        if status in ("failed", "error"):
            raise RuntimeError(f"WaveSpeed fallo: {data}")
        time.sleep(2)
        data = json.loads(_get(
            f"https://api.wavespeed.ai/api/v3/predictions/{data['id']}/result",
            headers)).get("data", {})
    raise RuntimeError("WaveSpeed tardo demasiado en una imagen")

# ---------- Higgsfield: clip de video (ganchos) ----------
def higgsfield_clip(cfg, prompt, out_mp4, seconds=5, aspect="16:9"):
    a = api_cfg(cfg)
    if not a.get("higgsfield_key"):
        raise RuntimeError("Falta la clave de Higgsfield (id:secret) en config.json")
    model = a.get("higgsfield_video_model", "wan-3-0/text-to-video")
    headers = {"Authorization": f"Key {a['higgsfield_key']}"}
    out = _post(f"https://api.higgsfield.ai/{model}",
                {"prompt": prompt, "duration": seconds, "aspect_ratio": aspect},
                headers)
    status_url = out.get("status_url")
    for _ in range(150):
        time.sleep(4)
        data = json.loads(_get(status_url, headers))
        url = (data.get("video", {}) or {}).get("url") or data.get("output_url")
        if url:
            Path(out_mp4).write_bytes(_get(url, {}, timeout=300))
            log_spend("higgsfield", seconds*PRICES["higgsfield_video_s"], model)
            return
        if data.get("status") in ("failed", "error"):
            raise RuntimeError(f"Higgsfield fallo: {data}")
    raise RuntimeError("Higgsfield tardo demasiado en un clip")
